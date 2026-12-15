from contextlib import closing

import pytest

from backend.db import connect, initialize
from backend.seed_stress import DEFAULT_DEMO, seed_stress


def test_demo_matches_brief_and_survives_startup(db, app):
    assert [tuple(row) for row in db.execute(
        "SELECT name, timezone FROM tenants ORDER BY id"
    )] == [("East", "Australia/Sydney"), ("West", "Australia/Perth")]
    assert [tuple(row) for row in db.execute(
        "SELECT tenant_id, email, demo_token FROM admins ORDER BY tenant_id"
    )] == [(1, "alice@east.test", "demo-east"), (2, "bob@west.test", "demo-west")]
    for tenant, serial, date in [(1, "EAST-DEMO-001", "2026-01-11"), (2, "WEST-DEMO-001", "2026-01-10")]:
        rows = db.execute(
            """SELECT c.title, l.name, e.status, cert.serial_number, cert.issued_at_utc,
                      cert.issued_local_date, a.event_type, a.admin_id
               FROM enrollments e JOIN courses c ON c.id = e.course_id
               JOIN learners l ON l.id = e.learner_id
               LEFT JOIN certificates cert ON cert.enrollment_id = e.id
               LEFT JOIN certificate_audit a ON a.certificate_id = cert.id
               WHERE e.tenant_id = ? ORDER BY l.id""",
            (tenant,),
        )
        assert [tuple(row) for row in rows] == [
            ("Safety 101", "Alex Lee", "COMPLETED", serial, "2026-01-10T13:30:00Z", date, "ISSUED", tenant),
            ("Safety 101", "Jamie Chen", "COMPLETED", None, None, None, None, None),
            ("Safety 101", "Sam Rivera", "INCOMPLETE", None, None, None, None, None),
        ]
    db.execute("UPDATE learners SET name = 'Edited demo learner' WHERE id = 1")
    initialize(app.config["DATABASE"])
    assert db.execute("SELECT name FROM learners WHERE id = 1").fetchone()[0] == "Edited demo learner"


def test_stress_database_is_separate_and_has_exactly_100000_east_certificates(tmp_path, monkeypatch):
    demo = tmp_path / "demo.sqlite3"
    monkeypatch.setenv("CERT_DATABASE", str(demo))
    initialize(demo)
    before = demo.read_bytes()
    with pytest.raises(ValueError, match="separate"):
        seed_stress(demo)
    with pytest.raises(ValueError, match="separate"):
        seed_stress(DEFAULT_DEMO)

    dangling = tmp_path / "dangling.sqlite3"
    missing = tmp_path / "missing.sqlite3"
    dangling.symlink_to(missing)
    with pytest.raises(FileExistsError):
        seed_stress(dangling)
    assert not missing.exists()

    stress = seed_stress(tmp_path / "stress.sqlite3")
    assert demo.read_bytes() == before
    with closing(connect(stress)) as db:
        assert [tuple(row) for row in db.execute(
            "SELECT tenant_id, count(*) FROM certificates GROUP BY tenant_id ORDER BY tenant_id"
        )] == [(1, 100_000), (2, 1)]
        assert db.execute("SELECT count(*) FROM certificate_audit WHERE event_type = 'ISSUED'").fetchone()[0] == 100_001
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert [tuple(row) for row in db.execute(
            """SELECT l.name, count(*) FROM learners l JOIN enrollments e ON e.learner_id = l.id
               JOIN certificates c ON c.enrollment_id = e.id
               WHERE l.tenant_id = 1 GROUP BY l.name ORDER BY l.name"""
        )] == [("Alex Lee", 1), ("Jordan Gray", 20_000), ("Morgan Lee", 79_999)]
    with pytest.raises(FileExistsError):
        seed_stress(stress)
    with closing(connect(stress)) as db:
        assert db.execute("SELECT count(*) FROM certificates").fetchone()[0] == 100_001
