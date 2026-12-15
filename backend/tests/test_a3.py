from .support import add_enrollment, assert_error, issue


def operation_state(db):
    return (
        [tuple(row) for row in db.execute("SELECT * FROM certificates ORDER BY id")],
        [tuple(row) for row in db.execute("SELECT * FROM certificate_audit ORDER BY id")],
        [tuple(row) for row in db.execute("SELECT * FROM bulk_issue_requests ORDER BY admin_id, idempotency_key")],
    )


def test_a3_same_key_different_valid_course_does_not_replace_first_operation(client, db):
    db.execute("INSERT INTO courses VALUES (3, 1, 'First Aid')")
    add_enrollment(db, 10, course=3)
    first = issue(client, "bound-to-course")
    assert first.status_code == 200, first.json
    assert first.json["courseId"] == 1
    assert any(outcome["status"] == "issued" for outcome in first.json["outcomes"])
    original = operation_state(db)

    conflict = issue(client, "bound-to-course", course=3)
    assert_error(conflict, 409, "idempotency_conflict")
    assert operation_state(db) == original

    replay = issue(client, "bound-to-course")
    assert replay.status_code == 200, replay.json
    assert replay.json == first.json
    assert operation_state(db) == original

    fresh = issue(client, "legitimate-second-operation", course=3)
    assert fresh.status_code == 200, fresh.json
    assert [(outcome["learnerId"], outcome["status"]) for outcome in fresh.json["outcomes"]] == [(10, "issued")]
