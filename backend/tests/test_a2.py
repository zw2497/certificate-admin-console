import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from flask import has_request_context, request

from .support import BULK, add_enrollment, issue


def assert_one_operation(db, result, key):
    assert [row["learnerId"] for row in result["outcomes"] if row["status"] == "issued"] == [2, 10]
    assert [tuple(row) for row in db.execute(
        "SELECT tenant_id, enrollment_id FROM certificates ORDER BY enrollment_id"
    )] == [(1, 1), (1, 2), (2, 4), (1, 10)]
    assert [tuple(row) for row in db.execute(
        """SELECT a.tenant_id, c.enrollment_id, a.admin_id, a.event_type
           FROM certificate_audit a JOIN certificates c ON c.id = a.certificate_id
           ORDER BY c.enrollment_id"""
    )] == [(1, 1, 1, "ISSUED"), (1, 2, 1, "ISSUED"), (2, 4, 2, "ISSUED"), (1, 10, 1, "ISSUED")]
    for outcome in result["outcomes"]:
        if outcome["status"] == "issued":
            certificate = db.execute(
                "SELECT id FROM certificates WHERE enrollment_id = ?", (outcome["learnerId"],)
            ).fetchone()
            assert outcome["certificateId"] == certificate["id"]
    operations = db.execute(
        "SELECT admin_id, tenant_id, course_id, idempotency_key, result_json FROM bulk_issue_requests"
    ).fetchall()
    assert [tuple(operation)[:4] for operation in operations] == [(1, 1, 1, key)]
    assert json.loads(operations[0]["result_json"]) == result


def test_a2_sequential_retries_replay_across_clients(client, app, db):
    add_enrollment(db, 10)
    first = issue(client, "sequential")
    assert first.status_code == 200, first.json
    # A fresh client has none of the first client's request or response state.
    with app.test_client() as retry_client:
        retry = issue(retry_client, "sequential")
    assert retry.status_code == 200, retry.json
    assert retry.json == first.json
    assert_one_operation(db, retry.json, "sequential")


def test_a2_concurrent_retry_waits_for_the_same_committed_operation(app, db, monkeypatch):
    add_enrollment(db, 10)
    first_progress = Event()
    first_has_write_lock = Event()
    second_at_begin = Event()
    gate_timed_out = Event()
    connect = sqlite3.connect

    def observed_connect(*args, **kwargs):
        connection = connect(*args, **kwargs)
        if has_request_context() and request.path == BULK:
            caller = request.headers["X-Test-Caller"]

            def observe(sql):
                sql = sql.lstrip().upper()
                if caller == "first" and sql.startswith("INSERT") and "CERTIFICATES" in sql:
                    if connection.in_transaction:
                        first_has_write_lock.set()
                    first_progress.set()
                    if not second_at_begin.wait(3):
                        gate_timed_out.set()
                if caller == "second" and sql.startswith("BEGIN IMMEDIATE"):
                    second_at_begin.set()

            connection.set_trace_callback(observe)
        return connection

    monkeypatch.setattr(sqlite3, "connect", observed_connect)

    def send(caller):
        with app.test_client() as client:
            response = issue(client, "concurrent", headers={"X-Test-Caller": caller})
            return response.status_code, response.json

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(send, "first")
        first.add_done_callback(lambda _: first_progress.set())
        first_progress.wait(5)
        assert first_has_write_lock.is_set(), (
            f"First caller did not reach the certificate INSERT under its write lock. "
            f"Response: {first.result() if first.done() else 'pending'}"
        )
        second = pool.submit(send, "second")
        first_status, first_body = first.result(timeout=10)
        second_status, second_body = second.result(timeout=10)

    assert (first_status, second_status) == (200, 200), (first_body, second_body)
    assert second_at_begin.is_set() and not gate_timed_out.is_set()
    assert first_body == second_body
    assert_one_operation(db, first_body, "concurrent")


def test_a2_replays_even_when_the_first_response_is_discarded(client, app, db):
    add_enrollment(db, 10)
    issue(client, "discarded-response").close()
    operation = db.execute(
        "SELECT result_json FROM bulk_issue_requests WHERE idempotency_key = 'discarded-response'"
    ).fetchone()
    assert operation is not None, "The first request did not commit a replayable result"
    with app.test_client() as retry_client:
        retry = issue(retry_client, "discarded-response")
    assert retry.status_code == 200, retry.json
    assert retry.json == json.loads(operation["result_json"])
    assert_one_operation(db, retry.json, "discarded-response")
