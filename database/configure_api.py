"""Verify a private API login and save it without overwriting existing settings."""

from getpass import getpass
from pathlib import Path

import psycopg


def main() -> None:
    folder = Path(__file__).resolve().parent
    password = getpass("Re-enter jobintel_api password to verify and save locally: ")
    if not password or any(c in password for c in "\r\n\0"):
        raise ValueError("A nonempty single-line password is required")
    with psycopg.connect(host="localhost", port=5432, dbname="jobintel",
                         user="jobintel_api", password=password, connect_timeout=10) as conn:
        conn.execute((folder / "verify_api.sql").read_text(encoding="utf-8"))
        conn.rollback()
    escaped = password.replace("\\", "\\\\").replace("'", "\\'")
    with (folder.parent / ".api.env").open("x", encoding="utf-8") as stream:
        stream.write("DB_HOST=localhost\nDB_PORT=5432\nDB_NAME=jobintel\n")
        stream.write(f"DB_USER=jobintel_api\nDB_PASSWORD='{escaped}'\n")
    print("Login and permission checks passed. Saved .api.env privately.")


if __name__ == "__main__":
    main()
