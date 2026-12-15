import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from flask import current_app, g

from .seed import seed_demo


def connect(database):
    connection = sqlite3.connect(database, isolation_level=None)
    connection.row_factory = sqlite3.Row
    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA synchronous = FULL")
    except sqlite3.Error:
        connection.close()
        raise
    return connection


def get_db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def close_db(_error=None):
    database = g.pop("db", None)
    if database is not None:
        database.close()


@contextmanager
def transaction(connection, *, write=False):
    try:
        connection.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield
        connection.execute("COMMIT")
    except Exception:
        if connection.in_transaction:
            try:
                connection.execute("ROLLBACK")
            except sqlite3.Error:
                current_app.logger.exception("Failed to roll back SQLite transaction")
        raise


def initialize(database):
    database = Path(database)
    database.parent.mkdir(parents=True, exist_ok=True)
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")

    with closing(connect(database)) as connection, connection:
        journal_mode = connection.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if journal_mode != "wal":
            raise RuntimeError(f"Expected SQLite WAL mode, got {journal_mode}")

        connection.executescript("BEGIN IMMEDIATE;\n" + schema)
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        if version == 0:
            seed_demo(connection)
            connection.execute("PRAGMA user_version = 1")
        elif version != 1:
            raise RuntimeError(f"Unsupported database schema version: {version}")
