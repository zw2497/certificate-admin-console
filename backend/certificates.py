import csv
import io
from contextlib import ExitStack
from datetime import datetime
from zoneinfo import ZoneInfo

from .db import connect

MAX_ID = 2**63 - 1
SORT_COLUMNS = {
    "issueDate": "cert.issued_local_date",
    "learnerName": "learner.name",
    "serialNumber": "cert.serial_number",
}
CERTIFICATE_ROWS = """
    FROM certificates cert
    JOIN enrollments enrollment ON (enrollment.tenant_id, enrollment.id) = (cert.tenant_id, cert.enrollment_id)
    JOIN learners learner ON (learner.tenant_id, learner.id) = (enrollment.tenant_id, enrollment.learner_id)
    JOIN courses course ON (course.tenant_id, course.id) = (enrollment.tenant_id, enrollment.course_id)
"""
CERTIFICATE_FIELDS = "cert.*, learner.name AS learner_name, course.title AS course_title"


def list_query(tenant_id, query, sort, direction):
    fields = CERTIFICATE_ROWS + " WHERE cert.tenant_id = ?"
    params = [tenant_id]
    if query:
        escaped = query.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        fields += " AND (learner.name LIKE ? ESCAPE '\\' OR cert.serial_number LIKE ? ESCAPE '\\')"
        params.extend([f"%{escaped}%"] * 2)
    column = SORT_COLUMNS[sort]
    direction = {"asc": "ASC", "desc": "DESC"}[direction]
    return fields, params, f" ORDER BY {column} {direction}, cert.id {direction}"


def find_certificate(db, tenant_id, certificate_id):
    if certificate_id > MAX_ID:
        return None
    return db.execute(
        "SELECT " + CERTIFICATE_FIELDS + CERTIFICATE_ROWS + " WHERE cert.tenant_id = ? AND cert.id = ?",
        (tenant_id, certificate_id),
    ).fetchone()


def certificate_json(row, zone):
    issued = datetime.fromisoformat(row["issued_at_utc"]).astimezone(zone)
    return {
        "id": row["id"],
        "serialNumber": row["serial_number"],
        "courseTitle": row["course_title"],
        "learnerName": row["learner_name"],
        "issuedLocalDate": row["issued_local_date"],
        "issuedLocalDateTime": issued.isoformat(),
        "status": row["status"],
    }


def tenant_zone(db, tenant_id):
    timezone = db.execute("SELECT timezone FROM tenants WHERE id = ?", (tenant_id,)).fetchone()[0]
    return ZoneInfo(timezone)


def open_export(database, fields, params, ordering, logger):
    resources = ExitStack()
    try:
        db = connect(database)
        resources.callback(db.close)
        db.execute("BEGIN")
        cursor = db.execute(
            "SELECT learner.name, course.title, cert.serial_number, cert.issued_local_date" + fields + ordering,
            params,
        )
        resources.callback(cursor.close)
    except Exception:
        resources.close()
        raise

    def stream():
        buffer = io.StringIO(newline="")
        writer = csv.writer(buffer)
        try:
            writer.writerow(("learner_name", "course_title", "serial_number", "issue_date"))
            yield buffer.getvalue()
            while rows := cursor.fetchmany(1000):
                buffer.seek(0)
                buffer.truncate()
                writer.writerows(rows)
                yield buffer.getvalue()
        except Exception:
            logger.exception("CSV export interrupted")
            raise
        finally:
            resources.close()

    return stream(), resources.close
