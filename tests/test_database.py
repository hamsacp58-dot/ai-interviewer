import sqlite3

import pytest

from app.database import connect


def test_connect_closes_connection_after_context():
    with connect() as connection:
        assert connection.execute("SELECT 1").fetchone()[0] == 1

    with pytest.raises(sqlite3.ProgrammingError, match="closed"):
        connection.execute("SELECT 1")
