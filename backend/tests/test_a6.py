import errno
import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
from threading import Event, Thread
from time import monotonic
from urllib.parse import urlencode

import pytest
from werkzeug.serving import make_server

from backend.app import create_app
from backend.db import connect
from backend.seed_stress import seed_stress

from .support import CERTIFICATES, EAST, EXPORT, add_certificate, bearer, csv_rows, export_rows

QUERY = {"q": " lee ", "sort": "issueDate", "direction": "asc"}
EXPORT_LIMIT = 60
GATE_LIMIT = 12


def test_a6_filtered_csv_preserves_list_order_across_pages(client, db):
    add_certificate(db, 10, "2026-01-09T13:30:00Z", "2026-01-10", name="Morgan Lee")
    add_certificate(db, 11, "2026-01-09T14:30:00Z", "2026-01-10", name="Jordan Gray")
    headers = bearer(EAST)
    expected = [
        ["Morgan Lee", "Safety 101", "FIXTURE-10", "2026-01-10"],
        ["Alex Lee", "Safety 101", "EAST-DEMO-001", "2026-01-11"],
    ]
    for page, items in [(1, expected[:1]), (2, expected[1:]), (3, [])]:
        response = client.get(
            CERTIFICATES, headers=headers, query_string={**QUERY, "page": page, "pageSize": 1},
        )
        assert response.status_code == 200, response.json
        assert response.json["total"] == 2
        assert response.json["page"] == page
        assert response.json["pageSize"] == 1
        assert [row["serialNumber"] for row in response.json["items"]] == [row[2] for row in items]
    assert export_rows(client.get(EXPORT, headers=headers, query_string=QUERY)) == expected


def test_a6_literal_serial_search_and_csv_quoting(client, db):
    db.execute("INSERT INTO courses VALUES (3, 1, 'First Aid, Level 2')")
    add_certificate(
        db, 10, "2026-01-09T13:30:00Z", "2026-01-10",
        course=3, name='Lee, "MJ"\nJunior', serial="EAST-%_10",
    )
    add_certificate(db, 11, "2026-01-09T13:30:00Z", "2026-01-10", serial="EAST-XX10")
    response = client.get(EXPORT, headers=bearer(EAST), query_string={"q": "east-%_10", "sort": "serialNumber"})
    assert export_rows(response) == [['Lee, "MJ"\nJunior', "First Aid, Level 2", "EAST-%_10", "2026-01-10"]]


def expected_export(database, *, filtered):
    with closing(connect(database)) as db:
        rows = db.execute(
            """SELECT cert.id, l.name, c.title, cert.serial_number, cert.issued_local_date
               FROM certificates cert JOIN enrollments e ON e.id = cert.enrollment_id
               JOIN courses c ON c.id = e.course_id JOIN learners l ON l.id = e.learner_id
               WHERE cert.tenant_id = 1"""
        ).fetchall()
    if filtered:
        rows = [row for row in rows if "lee" in row["name"].lower() or "lee" in row["serial_number"].lower()]
    rows.sort(key=lambda row: (row["issued_local_date"], row["id"]), reverse=not filtered)
    return [list(row)[1:] for row in rows]


class PausedExport:
    """Pause only the marked HTTP response after its first complete CSV data row."""

    def __init__(self, app):
        self.app = app
        self.release = Event()
        self.timeline = {}

    def __call__(self, environ, start_response):
        if environ.get("HTTP_X_TEST_PAUSE_EXPORT") != "yes":
            return self.app(environ, start_response)

        def record_status(status, headers, exc_info=None):
            self.ok = status.startswith("200 ")
            return start_response(status, headers, exc_info)

        return self.pause(self.app(environ, record_status))

    def pause(self, body):
        line_breaks = 0
        paused = False
        try:
            for chunk in body:
                if paused and chunk:
                    self.timeline.setdefault("trailing_data", monotonic())
                line_breaks += chunk.count(b"\n")
                should_pause = self.ok and not paused and line_breaks >= 2
                if should_pause:
                    self.timeline["paused"] = monotonic()
                yield chunk
                if should_pause:
                    if not self.release.wait(GATE_LIMIT):
                        raise TimeoutError("List request did not release the paused export")
                    paused = True
        finally:
            body.close()


@pytest.fixture
def live_export(tmp_path):
    database = seed_stress(tmp_path / "export.sqlite3")
    harness = PausedExport(create_app({"TESTING": True, "DATABASE": database}))
    try:
        server = make_server("127.0.0.1", 0, harness, threaded=True, passthrough_errors=False)
    except (OSError, SystemExit) as error:
        cause = error.__context__ if isinstance(error, SystemExit) else error
        if isinstance(cause, OSError) and cause.errno in (errno.EPERM, errno.EACCES):
            pytest.skip(f"Loopback HTTP server unavailable: {cause}")
        raise

    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield database, server.server_port, harness
    finally:
        harness.release.set()
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


def download(port, url, timeline, *, first_batch=None):
    timeline["started"] = monotonic()
    with closing(HTTPConnection("127.0.0.1", port, timeout=EXPORT_LIMIT)) as client:
        headers = bearer(EAST)
        if first_batch is not None:
            headers["X-Test-Pause-Export"] = "yes"
        client.request("GET", url, headers=headers)
        with client.getresponse() as response:
            assert response.status == 200, (response.status, response.read(1024))
            assert response.headers.get_content_type() == "text/csv"
            parts = []
            if first_batch is not None:
                parts.append(response.readline(4096))
                parts.append(response.readline(4096))
                assert all(part.endswith(b"\n") for part in parts)
                timeline["first_batch"] = monotonic()
                first_batch.set()
            while chunk := response.read1(64 * 1024):
                parts.append(chunk)
                assert monotonic() - timeline["started"] <= EXPORT_LIMIT, "Export exceeded 60 seconds"
    timeline["finished"] = monotonic()
    assert timeline["finished"] - timeline["started"] <= EXPORT_LIMIT
    return b"".join(parts)


@pytest.mark.performance
def test_a6_100000_row_exports_are_ordered_fast_and_allow_concurrent_listing(live_export):
    database, port, harness = live_export
    expected = expected_export(database, filtered=True)
    assert len(expected) == 80_000
    assert len({row[3] for row in expected}) == 4  # ties span many batches
    url = f"{EXPORT}?{urlencode(QUERY)}"
    first_batch = Event()
    first_timing, second_timing, full_timing = {}, {}, {}

    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(download, port, url, first_timing, first_batch=first_batch)
        first.add_done_callback(lambda _: first_batch.set())
        try:
            first_batch.wait(GATE_LIMIT)
            if "first_batch" not in first_timing:
                if first.done():
                    first.result()
                pytest.fail("The first export did not deliver any CSV data before the overlap deadline")
            harness.timeline["list_started"] = monotonic()
            with closing(HTTPConnection("127.0.0.1", port, timeout=5)) as list_client:
                list_query = urlencode({**QUERY, "page": 1, "pageSize": 7})
                list_client.request("GET", f"{CERTIFICATES}?{list_query}", headers=bearer(EAST))
                with list_client.getresponse() as listed:
                    body = listed.read()
                    harness.timeline["list_finished"] = monotonic()
                    assert listed.status == 200, (listed.status, body)
            page = json.loads(body)
            assert (page["page"], page["pageSize"], page["total"]) == (1, 7, len(expected))
            assert [row["serialNumber"] for row in page["items"]] == [row[2] for row in expected[:7]]
        finally:
            harness.timeline["released"] = monotonic()
            harness.release.set()
        first_body = first.result(timeout=EXPORT_LIMIT)

    assert (
        first_timing["started"] <= first_timing["first_batch"] <= harness.timeline["list_started"]
        <= harness.timeline["list_finished"] <= harness.timeline["released"]
        <= harness.timeline["trailing_data"] <= first_timing["finished"]
    )
    assert harness.timeline["paused"] < harness.timeline["list_finished"]

    second_body = download(port, url, second_timing)
    assert csv_rows(first_body) == csv_rows(second_body) == expected
    full_body = download(port, EXPORT, full_timing)
    full_expected = expected_export(database, filtered=False)
    assert len(full_expected) == 100_000
    assert csv_rows(full_body) == full_expected
    for label, timing in [("filtered 1", first_timing), ("filtered 2", second_timing), ("unfiltered", full_timing)]:
        print(f"{label}: {timing['finished'] - timing['started']:.3f}s")
    overlap = {**harness.timeline, **first_timing}
    print("Overlap (seconds from first request):", {
        event: round(timestamp - first_timing["started"], 6) for event, timestamp in overlap.items()
    })
