"""Shared MySQL access. Uses the same MYSQL_* settings as authentication."""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager

import pymysql
from pymysql.cursors import DictCursor


class DatabaseError(RuntimeError):
    """MySQL is unreachable or the strategy tables have not been created."""


def connect(**overrides) -> pymysql.connections.Connection:
    options = {
        "host": os.getenv("MYSQL_HOST", "127.0.0.1"),
        "port": int(os.getenv("MYSQL_PORT", "3306")),
        "user": os.getenv("MYSQL_USER", "root"),
        "password": os.getenv("MYSQL_PASSWORD", ""),
        "database": os.getenv("MYSQL_DATABASE", "quantx_ai"),
        "charset": "utf8mb4",
        "connect_timeout": 5,
        "read_timeout": 60,
        "write_timeout": 60,
        "cursorclass": DictCursor,
        "autocommit": False,
        # Every timestamp in the strategy tables is UTC.
        "init_command": "SET time_zone = '+00:00'",
    }
    options.update(overrides)
    return pymysql.connect(**options)


@contextmanager
def transaction() -> Iterator[DictCursor]:
    """One connection, one transaction: commit on success, roll back on any error."""
    try:
        connection = connect()
    except (pymysql.MySQLError, ValueError) as exc:
        raise DatabaseError(
            "MySQL is unavailable. Check XAMPP and the MYSQL_* settings in backend/.env."
        ) from exc
    try:
        with connection.cursor() as cursor:
            yield cursor
        connection.commit()
    except pymysql.err.ProgrammingError as exc:
        connection.rollback()
        if exc.args and exc.args[0] == 1146:
            raise DatabaseError(
                "Strategy tables are missing. Run 'python -m app.migrate' from the backend folder."
            ) from exc
        raise
    except pymysql.err.OperationalError as exc:
        connection.rollback()
        if exc.args and exc.args[0] == 1054:
            raise DatabaseError(
                "The database schema is out of date. Run 'python -m app.migrate' from the backend folder."
            ) from exc
        raise DatabaseError("MySQL could not complete the request.") from exc
    except BaseException:
        connection.rollback()
        raise
    finally:
        connection.close()
