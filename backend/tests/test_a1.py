import sqlite3

import pytest

from .support import CERTIFICATES, EAST, EXPORT, WEST, assert_error, bearer, export_rows, issue


def test_a1_bob_lists_only_west(client):
    response = client.get(CERTIFICATES, headers=bearer(WEST), query_string={"q": "Alex Lee"})
    assert response.status_code == 200, response.json
    assert response.json["total"] == 1
    assert [row["serialNumber"] for row in response.json["items"]] == ["WEST-DEMO-001"]

    east_only = client.get(CERTIFICATES, headers=bearer(WEST), query_string={"q": "EAST-DEMO-001"})
    assert east_only.status_code == 200, east_only.json
    assert east_only.json["total"] == 0
    assert east_only.json["items"] == []


def test_a1_bob_exports_only_west(client):
    response = client.get(EXPORT, headers=bearer(WEST), query_string={"q": "Alex Lee"})
    assert export_rows(response) == [["Alex Lee", "Safety 101", "WEST-DEMO-001", "2026-01-10"]]
    east_only = client.get(EXPORT, headers=bearer(WEST), query_string={"q": "EAST-DEMO-001"})
    assert export_rows(east_only) == []


def test_a1_foreign_detail_is_indistinguishable_from_missing(client):
    for token, own, foreign in [(WEST, 2, 1), (EAST, 1, 2)]:
        response = client.get(f"{CERTIFICATES}/{own}", headers=bearer(token))
        assert response.status_code == 200, response.json
        assert response.json["id"] == own
        hidden = client.get(f"{CERTIFICATES}/{foreign}", headers=bearer(token))
        missing = client.get(f"{CERTIFICATES}/9999", headers=bearer(token))
        assert_error(hidden, 404, "not_found")
        assert_error(missing, 404, "not_found")
        assert hidden.json == missing.json


def test_a1_bob_cannot_issue_for_east(client, db):
    response = issue(client, "foreign-course", course=1, token=WEST)
    assert_error(response, 404, "not_found")
    assert [row[0] for row in db.execute("SELECT serial_number FROM certificates ORDER BY id")] == [
        "EAST-DEMO-001", "WEST-DEMO-001",
    ]
    assert [tuple(row) for row in db.execute(
        "SELECT tenant_id, certificate_id, event_type FROM certificate_audit ORDER BY id"
    )] == [(1, 1, "ISSUED"), (2, 2, "ISSUED")]
    assert db.execute("SELECT count(*) FROM bulk_issue_requests").fetchone()[0] == 0


@pytest.mark.parametrize(("course", "learner"), [(2, 2), (1, 5)])
def test_a1_database_rejects_cross_tenant_enrollment(db, course, learner):
    with pytest.raises(sqlite3.IntegrityError, match="FOREIGN KEY"):
        db.execute("INSERT INTO enrollments VALUES (99, 1, ?, ?, 'COMPLETED')", (course, learner))
