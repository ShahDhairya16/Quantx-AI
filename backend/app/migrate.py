"""Apply pending SQL migrations from database/mysql.

Usage, from the backend folder:  python -m app.migrate

001 is the existing legacy-mysql-schema.sql and 002 the demo login; both stay manual, as the
README describes, so this never creates a login. Files numbered 003 and up are applied in order
and recorded in schema_migrations with a checksum, and are never re-run.
"""

from __future__ import annotations

import hashlib
import re
import sys
from pathlib import Path

import pymysql

import app  # noqa: F401  (loads backend/.env)
from app.db import connect

MIGRATIONS_DIR = Path(__file__).resolve().parents[2] / "database" / "mysql"
FIRST_MANAGED_VERSION = 3


def split_statements(sql: str) -> list[str]:
    lines = [line for line in sql.splitlines() if not line.lstrip().startswith("--")]
    statements = [part.strip() for part in re.split(r";[ \t]*(?:\n|$)", "\n".join(lines))]
    # The target database comes from MYSQL_DATABASE, not from the file's USE line.
    return [s for s in statements if s and not s.upper().startswith("USE ")]


def pending_files() -> list[tuple[int, Path]]:
    found = []
    for path in MIGRATIONS_DIR.glob("*.sql"):
        match = re.match(r"(\d+)_", path.name)
        if match and int(match.group(1)) >= FIRST_MANAGED_VERSION:
            found.append((int(match.group(1)), path))
    return sorted(found)


def migrate() -> list[str]:
    applied: list[str] = []
    connection = connect(autocommit=True)
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW TABLES LIKE 'trading_strategies'")
            if not cursor.fetchone():
                raise SystemExit("Base schema not found. Import database/legacy-mysql-schema.sql first.")
            cursor.execute(
                "CREATE TABLE IF NOT EXISTS schema_migrations ("
                " version INT UNSIGNED NOT NULL PRIMARY KEY, file_name VARCHAR(200) NOT NULL,"
                " checksum CHAR(64) NOT NULL,"
                " applied_at_utc DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3)) ENGINE=InnoDB"
            )
            cursor.execute("SELECT version, checksum FROM schema_migrations")
            done = {row["version"]: row["checksum"] for row in cursor.fetchall()}
            for version, path in pending_files():
                sql = path.read_text(encoding="utf-8")
                checksum = hashlib.sha256(sql.encode("utf-8")).hexdigest()
                if version in done:
                    if done[version] != checksum:
                        raise SystemExit(f"{path.name} changed after it was applied. Add a new migration instead.")
                    continue
                for statement in split_statements(sql):
                    cursor.execute(statement)
                cursor.execute(
                    "INSERT INTO schema_migrations (version, file_name, checksum) VALUES (%s, %s, %s)",
                    (version, path.name, checksum),
                )
                applied.append(path.name)
    finally:
        connection.close()
    return applied


if __name__ == "__main__":
    try:
        names = migrate()
    except pymysql.MySQLError as error:
        sys.exit(f"Migration failed: {error}")
    print("Applied: " + ", ".join(names) if names else "Database is already up to date.")
