"""Run local quality gates. No hosted model calls or database writes."""
import argparse
from http.client import HTTPConnection
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def monitor():
    conn = HTTPConnection("127.0.0.1", 8090, timeout=15)
    try:
        for path in ("ready", "jobs?page_size=1", "metrics"):
            conn.request("GET", "/api/v1/" + path)
            response = conn.getresponse()
            if response.status != 200:
                raise SystemExit(f"{path} returned HTTP {response.status}")
            data = json.loads(response.read())
            if path == "ready" and data.get("status") != "ready":
                raise SystemExit("Database unavailable")
            if path.startswith("jobs") and len(data["items"]) != 1:
                raise SystemExit("Expected one sample job")
        if not data["pool"]["pool_size"] or not data["routes"]["/jobs"]["requests"]:
            raise SystemExit("Missing pool or job metrics")
        print("Ready. Pool", data["pool"], "Job search", data["routes"]["/jobs"])
    finally:
        conn.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", help="Also check local dashboard readiness and metrics")
    args = parser.parse_args()
    env = os.environ.copy()
    for key in ("JOBINTEL_INTEGRATION", "JOBINTEL_API_INTEGRATION", "GROQ_API_KEY"):
        env.pop(key, None)
    windows = os.name == "nt"
    ai = ROOT / ".venv-ai" / ("Scripts/python.exe" if windows else "bin/python")
    for command in (
        ["docker", "compose", "--profile", "dashboard", "config", "--quiet"],
        [sys.executable, "-m", "pytest", "-q"],
        [str(ai), "-m", "unittest", "semantic.checks"],
        ["npm.cmd" if windows else "npm", "--prefix", "frontend", "test"],
    ):
        subprocess.run(command, cwd=ROOT, env=env, check=True)
    if args.live:
        monitor()


if __name__ == "__main__":
    main()
