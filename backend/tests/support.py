import csv
import io

EAST = "demo-east"
WEST = "demo-west"
CERTIFICATES = "/api/certificates"
EXPORT = f"{CERTIFICATES}/export.csv"
BULK = f"{CERTIFICATES}/bulk-issue"
CSV_COLUMNS = ["learner_name", "course_title", "serial_number", "issue_date"]


def bearer(token):
    return {"Authorization": f"Bearer {token}"}


def issue(client, key, course=1, token=EAST, headers=None):
    return client.post(
        BULK, json={"courseId": course},
        headers={**bearer(token), "Idempotency-Key": key, **(headers or {})},
    )


def assert_error(response, status, code):
    assert response.status_code == status, response.get_data(as_text=True)
    assert response.json["error"]["code"] == code
    assert response.json["error"]["message"]


def csv_rows(body):
    reader = csv.reader(io.StringIO(body.decode("utf-8"), newline=""))
    assert next(reader, None) == CSV_COLUMNS
    return list(reader)


def export_rows(response):
    assert response.status_code == 200, response.get_data(as_text=True)
    assert response.mimetype == "text/csv"
    assert response.mimetype_params["charset"].lower() == "utf-8"
    assert response.headers["Content-Disposition"].startswith("attachment")
    assert response.headers["Content-Disposition"].split("filename=", 1)[1].strip('"') == "certificates.csv"
    return csv_rows(response.data)


def add_enrollment(db, number, *, course=1, tenant=1, name=None, status="COMPLETED"):
    db.execute("INSERT INTO learners VALUES (?, ?, ?)", (number, tenant, name or f"Learner {number}"))
    db.execute("INSERT INTO enrollments VALUES (?, ?, ?, ?, ?)", (number, tenant, course, number, status))


def add_certificate(db, number, utc, local_date, *, tenant=1, course=1, name=None, serial=None):
    add_enrollment(db, number, course=course, tenant=tenant, name=name)
    db.execute(
        "INSERT INTO certificates VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE')",
        (number, tenant, number, serial or f"FIXTURE-{number}", utc, local_date),
    )
    db.execute(
        """INSERT INTO certificate_audit (tenant_id, certificate_id, admin_id, event_type, occurred_at_utc)
           VALUES (?, ?, ?, 'ISSUED', ?)""",
        (tenant, number, tenant, utc),
    )
