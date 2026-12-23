import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv


BASE_DIR = Path(__file__).resolve().parent.parent

load_dotenv(BASE_DIR / ".env", interpolate=False)


def get_required_env(name: str) -> str:
    value = os.getenv(name)

    if not value:
        raise ValueError(
            f"Missing required environment variable: {name}"
        )

    return value


def get_connection() -> psycopg.Connection:
    return psycopg.connect(
        host=get_required_env("DB_HOST"),
        port=int(get_required_env("DB_PORT")),
        dbname=get_required_env("DB_NAME"),
        user=get_required_env("DB_USER"),
        password=get_required_env("DB_PASSWORD"),
        connect_timeout=10,
        application_name="jobintel",
    )


def test_connection() -> None:
    with get_connection() as connection:
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT
                    current_database(),
                    current_user,
                    version();
                """
            )

            result = cursor.fetchone()

            if result is None:
                raise RuntimeError("No database response received.")

            database, user, version = result

            print("Database connection successful")
            print(f"Database: {database}")
            print(f"User: {user}")
            print(f"Version: {version}")


if __name__ == "__main__":
    test_connection()
