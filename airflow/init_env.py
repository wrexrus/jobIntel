"""Create private local Airflow configuration once, without printing secrets."""

import base64
import secrets
from pathlib import Path


def main() -> None:
    path = Path(__file__).resolve().parents[1] / ".airflow.env"
    if path.exists():
        print("Keeping existing .airflow.env")
        return
    with path.open("x", encoding="ascii") as stream:
        stream.write(f"AF_METADATA_PASSWORD={secrets.token_hex(32)}\n")
        stream.write(f"AF_JWT_SECRET={secrets.token_hex(48)}\n")
        stream.write(f"AF_API_SECRET={secrets.token_hex(32)}\n")
        key = base64.urlsafe_b64encode(secrets.token_bytes(32)).decode("ascii")
        stream.write(f"AF_FERNET_KEY={key}\n")
    print("Created .airflow.env. Keep it private and retain it with the metadata volume.")


if __name__ == "__main__":
    main()
