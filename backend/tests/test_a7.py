from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

from .support import CERTIFICATES, EAST, WEST, assert_error, bearer

REVOKE = f"{CERTIFICATES}/1/revoke"


def assert_revoked_once(db, since):
    assert [tuple(row) for row in db.execute(
        "SELECT id, status FROM certificates ORDER BY id"
    )] == [(1, "REVOKED"), (2, "ACTIVE")]
    events = [tuple(row) for row in db.execute(
        """SELECT a.tenant_id, a.certificate_id, admins.email, a.event_type, a.occurred_at_utc
           FROM certificate_audit a JOIN admins ON admins.id = a.admin_id ORDER BY a.id"""
    )]
    assert [event[:4] for event in events] == [
        (1, 1, "alice@east.test", "ISSUED"), (2, 2, "bob@west.test", "ISSUED"),
        (1, 1, "alice@east.test", "REVOKED"),
    ]
    assert events[0][-1] == events[1][-1] == "2026-01-10T13:30:00Z"
    revoked_at = datetime.fromisoformat(events[-1][-1])
    assert revoked_at.utcoffset() == timedelta(0)
    assert since - timedelta(seconds=1) <= revoked_at <= datetime.now(timezone.utc)


def test_a7_sequential_revocation_preserves_original_audit_event(client, db):
    since = datetime.now(timezone.utc)
    headers = bearer(EAST)
    first = client.post(REVOKE, headers=headers)
    assert first.status_code == 200, first.json
    assert first.json["status"] == "REVOKED"
    assert_revoked_once(db, since)
    original = tuple(db.execute("SELECT * FROM certificate_audit WHERE event_type = 'REVOKED'").fetchone())

    retry = client.post(REVOKE, headers=headers)
    assert retry.status_code == 200, retry.json
    assert retry.json == first.json
    assert_revoked_once(db, since)
    assert tuple(db.execute("SELECT * FROM certificate_audit WHERE event_type = 'REVOKED'").fetchone()) == original
    detail = client.get(f"{CERTIFICATES}/1", headers=headers)
    assert detail.status_code == 200, detail.json
    assert detail.json["status"] == "REVOKED"


def test_a7_concurrent_revocations_write_one_audit_event(app, db):
    ready = Barrier(2, timeout=5)
    since = datetime.now(timezone.utc)

    def revoke():
        with app.test_client() as client:
            ready.wait()
            response = client.post(REVOKE, headers=bearer(EAST))
            return response.status_code, response.json

    with ThreadPoolExecutor(max_workers=2) as pool:
        requests = [pool.submit(revoke) for _ in range(2)]
        first, retry = [request.result(timeout=10) for request in requests]
    assert first[0] == retry[0] == 200, (first, retry)
    assert first[1] == retry[1]
    assert first[1]["status"] == "REVOKED"
    assert_revoked_once(db, since)


def test_a7_bob_cannot_revoke_east_certificate(client, db):
    assert_error(client.post(REVOKE, headers=bearer(WEST)), 404, "not_found")
    assert db.execute("SELECT status FROM certificates WHERE id = 1").fetchone()[0] == "ACTIVE"
    assert db.execute("SELECT count(*) FROM certificate_audit WHERE event_type = 'REVOKED'").fetchone()[0] == 0
