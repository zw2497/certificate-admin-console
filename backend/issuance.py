import json
from datetime import datetime, timezone
from uuid import uuid4

from .certificates import tenant_zone


def new_serial():
    return f"CERT-{uuid4().hex.upper()}"


def utc_text(instant):
    return instant.isoformat(timespec="seconds").replace("+00:00", "Z")


def audit(db, actor, certificate_id, event_type, timestamp):
    db.execute(
        """INSERT INTO certificate_audit (tenant_id, certificate_id, admin_id, event_type, occurred_at_utc)
           VALUES (?, ?, ?, ?, ?)""",
        (actor["tenant_id"], certificate_id, actor["id"], event_type, timestamp),
    )


def issue_one(db, actor, enrollment_id, serial, issued_at, local_date):
    db.execute("SAVEPOINT learner_issue")
    insert = db.execute(
        """INSERT INTO certificates (tenant_id, enrollment_id, serial_number, issued_at_utc, issued_local_date, status)
           VALUES (?, ?, ?, ?, ?, 'ACTIVE') ON CONFLICT (serial_number) DO NOTHING""",
        (actor["tenant_id"], enrollment_id, serial, issued_at, local_date),
    )
    if insert.rowcount == 0:
        db.execute("ROLLBACK TO learner_issue")
        certificate_id = None
    else:
        certificate_id = insert.lastrowid
        audit(db, actor, certificate_id, "ISSUED", issued_at)
    db.execute("RELEASE learner_issue")
    return certificate_id


def issue_course(db, actor, course_id, key, serial_factory):
    tenant_id = actor["tenant_id"]
    instant = datetime.now(timezone.utc)
    issued_at = utc_text(instant)
    local_date = instant.astimezone(tenant_zone(db, tenant_id)).date().isoformat()
    enrollments = db.execute(
        """SELECT enrollment.id, enrollment.status, learner.id AS learner_id, learner.name, cert.id AS certificate_id
           FROM enrollments enrollment
           JOIN learners learner ON (learner.tenant_id, learner.id) = (enrollment.tenant_id, enrollment.learner_id)
           LEFT JOIN certificates cert ON (cert.tenant_id, cert.enrollment_id) = (enrollment.tenant_id, enrollment.id)
           WHERE enrollment.tenant_id = ? AND enrollment.course_id = ?
           ORDER BY learner.id""",
        (tenant_id, course_id),
    ).fetchall()

    outcomes = []
    for enrollment in enrollments:
        certificate_id = None
        if enrollment["certificate_id"] is not None:
            status, reason = "skipped", "already_certified"
        elif enrollment["status"] == "INCOMPLETE":
            status, reason = "skipped", "incomplete"
        else:
            certificate_id = issue_one(db, actor, enrollment["id"], serial_factory(), issued_at, local_date)
            status, reason = ("issued", None) if certificate_id is not None else ("failed", "issuance_failed")
        outcomes.append({
            "learnerId": enrollment["learner_id"],
            "learnerName": enrollment["name"],
            "status": status,
            "certificateId": certificate_id,
            "reason": reason,
        })

    result = {"courseId": course_id, "outcomes": outcomes}
    db.execute(
        """INSERT INTO bulk_issue_requests (tenant_id, admin_id, idempotency_key, course_id, result_json, created_at_utc)
           VALUES (?, ?, ?, ?, ?, ?)""",
        (tenant_id, actor["id"], key, course_id, json.dumps(result), issued_at),
    )
    return result
