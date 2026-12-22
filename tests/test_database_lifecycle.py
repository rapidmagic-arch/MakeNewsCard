import sqlite3

import pytest

from meditip.core.db import connect


def test_connection_commits_and_closes(tmp_path):
    path = tmp_path / "lifecycle.db"
    with connect(path) as con:
        con.execute("CREATE TABLE sample (value INTEGER)")
        con.execute("INSERT INTO sample VALUES (1)")
    with pytest.raises(sqlite3.ProgrammingError):
        con.execute("SELECT 1")
    with connect(path) as check:
        assert check.execute("SELECT value FROM sample").fetchone()[0] == 1


def test_connection_rolls_back_and_closes(tmp_path):
    path = tmp_path / "rollback.db"
    with connect(path) as con:
        con.execute("CREATE TABLE sample (value INTEGER)")
    with pytest.raises(RuntimeError):
        with connect(path) as con:
            con.execute("INSERT INTO sample VALUES (1)")
            raise RuntimeError("rollback")
    with pytest.raises(sqlite3.ProgrammingError):
        con.execute("SELECT 1")
    with connect(path) as check:
        assert check.execute("SELECT COUNT(*) FROM sample").fetchone()[0] == 0
