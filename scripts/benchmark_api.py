"""Read-only local dashboard benchmark. Compare runs on the same job snapshot."""
from hashlib import sha256
from http.client import HTTPConnection
import json
from statistics import median
from time import perf_counter

PATHS = ["jobs", "jobs?skill=Python", "jobs?deduplicated=true&page=5&sort_by=company_name&order=asc",
         "jobs?search=engineer&location=London", "jobs?page=9999",
         "skills", "overview", "companies", "locations", "trends", "skill-combinations"]


def benchmark():
    client = HTTPConnection("127.0.0.1", 8090, timeout=30)
    samples = {path: [] for path in PATHS}
    hashes = {}
    try:
        for iteration in range(9):
            for path in PATHS:
                start = perf_counter()
                client.request("GET", "/api/v1/" + path)
                response = client.getresponse()
                raw = response.read()
                ms = (perf_counter()-start)*1000
                if response.status != 200:
                    raise RuntimeError(f"{path} returned {response.status}")
                digest = sha256(json.dumps(json.loads(raw), sort_keys=True).encode()).hexdigest()
                if hashes.setdefault(path, digest) != digest:
                    raise RuntimeError(f"{path} changed during benchmark")
                if iteration >= 2:
                    samples[path].append(ms)
        for path in PATHS:
            print(path, round(median(samples[path]), 2), hashes[path])
    finally:
        client.close()


if __name__ == "__main__":
    benchmark()
