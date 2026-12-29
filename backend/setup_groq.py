"""Configure the local API without putting credentials in shell history."""
import getpass
import os
from pathlib import Path
import re
import sys


def main():
    if not sys.stdin.isatty():
        raise SystemExit("Open a private terminal to run this setup.")
    folder = Path(__file__).resolve().parents[1] / ".jobintel-secrets"
    folder.mkdir(mode=0o700, exist_ok=True)
    target = folder / "groq.key"
    print("JobIntel - use only an unbilled Groq Free key with Zero Data Retention.")
    print("Saved locally in .jobintel-secrets/groq.key for the API. Close to cancel.")
    while True:
        key = getpass.getpass("Paste Groq Free key (hidden) and press Enter: ").strip()
        if re.fullmatch(r"gsk_[A-Za-z0-9_-]{20,180}", key):
            break
        print("Invalid key format. Paste the full key only.")
    temp = folder / "groq.tmp"
    with temp.open("x", encoding="ascii") as out:
        os.chmod(temp, 0o600)
        out.write(key)
    temp.replace(target)
    print("Key saved. Close this window.")


if __name__ == "__main__":
    main()
