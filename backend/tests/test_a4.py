from .support import add_enrollment, assert_error, issue


def outcomes(response):
    assert response.status_code == 200, response.json
    assert response.json["courseId"] == 1
    return response.json["outcomes"]


def outcome_fields(rows):
    return [(row["learnerId"], row["learnerName"], row["status"], row["reason"]) for row in rows]


def issued_enrollments(db):
    return [tuple(row) for row in db.execute(
        """SELECT c.enrollment_id, c.status, a.admin_id, a.event_type
           FROM certificates c LEFT JOIN certificate_audit a ON a.certificate_id = c.id
           WHERE c.tenant_id = 1 ORDER BY c.enrollment_id, a.id"""
    )]


def test_a4_reports_each_outcome_and_only_issues_for_eligible_learner(client, db):
    rows = outcomes(issue(client, "outcomes"))
    assert outcome_fields(rows) == [
        (1, "Alex Lee", "skipped", "already_certified"),
        (2, "Jamie Chen", "issued", None),
        (3, "Sam Rivera", "skipped", "incomplete"),
    ]
    assert rows[0]["certificateId"] in (None, 1)
    assert rows[1]["certificateId"] == db.execute("SELECT id FROM certificates WHERE enrollment_id = 2").fetchone()[0]
    assert rows[2]["certificateId"] is None
    expected = [(1, "ACTIVE", 1, "ISSUED"), (2, "ACTIVE", 1, "ISSUED")]
    assert issued_enrollments(db) == expected

    second = outcomes(issue(client, "different-operation-same-course"))
    assert [(row["status"], row["reason"]) for row in second] == [
        ("skipped", "already_certified"), ("skipped", "already_certified"), ("skipped", "incomplete"),
    ]
    assert issued_enrollments(db) == expected


def test_a4_real_serial_collision_fails_one_learner_and_keeps_going(client, app, db):
    add_enrollment(db, 10, name="Next Eligible")
    serials = iter(["EAST-DEMO-001", "RECOVERY-TEST-001"])
    app.config["CERTIFICATE_SERIAL_FACTORY"] = lambda: next(serials)

    rows = outcomes(issue(client, "one-serial-collision"))
    assert outcome_fields(rows) == [
        (1, "Alex Lee", "skipped", "already_certified"),
        (2, "Jamie Chen", "failed", "issuance_failed"),
        (3, "Sam Rivera", "skipped", "incomplete"),
        (10, "Next Eligible", "issued", None),
    ]
    assert rows[1]["certificateId"] is None
    assert rows[-1]["certificateId"] == db.execute(
        "SELECT id FROM certificates WHERE serial_number = 'RECOVERY-TEST-001'"
    ).fetchone()[0]
    assert issued_enrollments(db) == [(1, "ACTIVE", 1, "ISSUED"), (10, "ACTIVE", 1, "ISSUED")]


def test_a4_late_audit_failure_rolls_back_the_entire_operation(client, db):
    add_enrollment(db, 10)
    db.execute(
        """CREATE TRIGGER fail_late_audit BEFORE INSERT ON certificate_audit
           WHEN (SELECT enrollment_id FROM certificates WHERE id = NEW.certificate_id) = 10
           BEGIN SELECT RAISE(ABORT, 'fixture audit failure'); END"""
    )
    failed = issue(client, "retry-after-rollback")
    assert_error(failed, 500, "internal_error")
    assert issued_enrollments(db) == [(1, "ACTIVE", 1, "ISSUED")]
    assert db.execute("SELECT count(*) FROM bulk_issue_requests").fetchone()[0] == 0

    db.execute("DROP TRIGGER fail_late_audit")
    retry = outcomes(issue(client, "retry-after-rollback"))
    assert [row["learnerId"] for row in retry if row["status"] == "issued"] == [2, 10]


def test_a4_revoked_certificate_does_not_make_its_learner_eligible(client, db):
    db.execute("UPDATE certificates SET status = 'REVOKED' WHERE id = 1")
    db.execute(
        """INSERT INTO certificate_audit
           (tenant_id, certificate_id, admin_id, event_type, occurred_at_utc)
           VALUES (1, 1, 1, 'REVOKED', '2026-01-10T14:00:00Z')"""
    )
    rows = outcomes(issue(client, "after-revocation"))
    assert outcome_fields(rows) == [
        (1, "Alex Lee", "skipped", "already_certified"),
        (2, "Jamie Chen", "issued", None),
        (3, "Sam Rivera", "skipped", "incomplete"),
    ]
    assert issued_enrollments(db) == [
        (1, "REVOKED", 1, "ISSUED"), (1, "REVOKED", 1, "REVOKED"), (2, "ACTIVE", 1, "ISSUED"),
    ]
