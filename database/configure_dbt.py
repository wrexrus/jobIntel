"""Check the dedicated local dbt login before saving its private Compose env file."""

from getpass import getpass
from pathlib import Path

import psycopg


def main() -> None:
    destination = Path(__file__).resolve().parents[1] / ".dbt.env"
    password = getpass("Re-enter the new jobintel_dbt password for Docker: ")
    if not password or "\n" in password or "\r" in password:
        raise ValueError("Expected a nonempty single-line password")
    with psycopg.connect(host="localhost", port=5432, dbname="jobintel",
                         user="jobintel_dbt", password=password, connect_timeout=10) as conn:
        conn.read_only = True
        if conn.execute("SELECT current_user, current_database()").fetchone() != (
            "jobintel_dbt", "jobintel"
        ):
            raise RuntimeError("Unexpected login")
    with destination.open("x", encoding="utf-8") as stream:
        stream.write(f"DBT_ENV_SECRET_PASSWORD={password}\n")
    print("Verified dbt login and saved .dbt.env locally.")


if __name__ == "__main__":
    main()
