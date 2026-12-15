"""Generate a standalone SQLite database for the export acceptance test."""

import argparse
import os
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from .db import connect, initialize

EAST_CERTIFICATES = 100_000
DEFAULT_DEMO = Path(__file__).resolve().parent.parent / "data" / "demo.sqlite3"


def seed_stress(database):
    database = Path(database).absolute()
    configured_demo = Path(os.environ.get("CERT_DATABASE", DEFAULT_DEMO)).resolve()
    if database.resolve() in (DEFAULT_DEMO.resolve(), configured_demo):
        raise ValueError("Choose a database path separate from the configured demo database.")
    if database.exists() or database.is_symlink():
        raise FileExistsError(database)

    database.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=database.parent) as directory:
        staging = Path(directory) / "stress.sqlite3"
        initialize(staging)
        with closing(connect(staging)) as connection, connection:
            connection.execute("BEGIN IMMEDIATE")
            # The demo seed already supplies one East certificate and one West control.
            ids = range(100, 100 + EAST_CERTIFICATES - 1)
            connection.executemany(
                "INSERT INTO learners (id, tenant_id, name) VALUES (?, 1, ?)",
                ((number, "Jordan Gray" if number % 5 == 0 else "Morgan Lee") for number in ids),
            )
            connection.executemany(
                """INSERT INTO enrollments (id, tenant_id, course_id, learner_id, status)
                   VALUES (?, 1, 1, ?, 'COMPLETED')""",
                ((number, number) for number in ids),
            )
            connection.executemany(
                """INSERT INTO certificates
                   (id, tenant_id, enrollment_id, serial_number, issued_at_utc, issued_local_date, status)
                   VALUES (?, 1, ?, ?, ?, ?, 'ACTIVE')""",
                (
                    (
                        number, number, f"EAST-STRESS-{number:06d}",
                        f"2026-01-{10 + number % 4:02d}T13:30:00Z",
                        f"2026-01-{11 + number % 4:02d}",
                    )
                    for number in ids
                ),
            )
            connection.execute(
                """INSERT INTO certificate_audit
                   (tenant_id, certificate_id, admin_id, event_type, occurred_at_utc)
                   SELECT tenant_id, id, 1, 'ISSUED', issued_at_utc
                   FROM certificates WHERE tenant_id = 1 AND id >= 100"""
            )
        # Closing the last SQLite connection checkpoints WAL before publishing the file.
        # A hard link publishes the finished database without replacing an existing file.
        os.link(staging, database)
    return database


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="New path, for example data/stress.sqlite3")
    args = parser.parse_args()
    try:
        database = seed_stress(args.database)
    except (ValueError, OSError) as error:
        parser.error(str(error))
    print(f"Created {database} with {EAST_CERTIFICATES:,} East certificates and one West control.")


if __name__ == "__main__":
    main()
