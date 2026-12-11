"""Run isolated Flask food-search timing against a copy of the local catalog."""

import argparse
import json
import shutil
import statistics
import tempfile
import time
from pathlib import Path

from backend.app import create_app
from backend.db import initialize


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--stage", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--database", default="instance/healthtrack.sqlite3")
    parser.add_argument("--runs", type=int, default=30)
    args = parser.parse_args()

    source = Path(args.database).resolve()
    with tempfile.TemporaryDirectory() as directory:
        database = Path(directory) / "benchmark.sqlite3"
        shutil.copy2(source, database)
        initialize(database)
        app = create_app({
            "TESTING": True,
            "DATABASE": str(database),
            "SECRET_KEY": "temporary-benchmark-secret-key-123456789",
            "BCRYPT_ROUNDS": 4,
        })
        client = app.test_client()
        identity = {
            "email": "benchmark@example.invalid",
            "password": "Benchmark123!",
            "name": "성능측정",
        }
        signup = client.post("/api/auth/register", json=identity)
        assert signup.status_code == 201
        token = client.post("/api/auth/login", json=identity).json["access_token"]
        headers = {"Authorization": f"Bearer {token}"}

        results = {}
        for query in ("닭가슴살", "햇반", "김밥"):
            for _ in range(3):
                client.get("/api/foods/search", query_string={"query": query}, headers=headers)
            durations = []
            totals = []
            for _ in range(args.runs):
                started = time.perf_counter()
                response = client.get(
                    "/api/foods/search", query_string={"query": query}, headers=headers
                )
                durations.append((time.perf_counter() - started) * 1000)
                assert response.status_code == 200
                totals.append(response.json["total"])
            assert len(set(totals)) == 1
            results[query] = {
                "matches": totals[0],
                "median_ms": round(statistics.median(durations), 2),
                "p95_ms": round(sorted(durations)[int(args.runs * 0.95) - 1], 2),
                "runs": args.runs,
            }
        app.extensions["engine"].dispose()

    output = {
        "stage": args.stage,
        "method": "Flask test client, copied SQLite catalog, 3 warm-ups and 30 timed authenticated HTTP requests per query",
        "results": results,
    }
    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    Path(args.output).write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(output, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
