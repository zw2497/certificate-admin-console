from contextlib import closing

import pytest

from backend.app import create_app
from backend.db import connect


@pytest.fixture
def app(tmp_path):
    return create_app({"TESTING": True, "DATABASE": tmp_path / "test.sqlite3"})


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def db(app):
    """Inspection connection to the same real SQLite file as the app."""
    with closing(connect(app.config["DATABASE"])) as connection:
        yield connection
