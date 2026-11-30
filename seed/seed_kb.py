"""Seed the YODA knowledge base with the demo documents. Idempotent (skips documents already present by name).

Run inside the mcp_server container:  python -m seed.seed_kb
Exit codes: 0 ok, 2 server unreachable, 3 an ingest failed or the server stopped responding.
"""
import argparse
import sys
import tempfile
import time
from pathlib import Path

import requests

from seed.build_pdfs import build_all

SEED_DIR = Path(__file__).resolve().parent
FFIEC_NAME = "FFIEC IT Handbook - Information Security (2016)"
STANDARD_NAME = "SuperMart Payments Security Standard (Payments Security Policy PSP-01)"
VENDOR_NAME = "SuperMart Crypto Payments Vendor Guide"
INGEST_TIMEOUT_S = 900
WAIT_FOR_SERVER_S = 60


def documents(supermart_dir: Path) -> list[tuple[str, Path]]:
    """(name in the KB, local file) for every seeded document."""
    return [
        (FFIEC_NAME, SEED_DIR / "docs" / "ffiec" / "ffiec_information_security.pdf"),
        (STANDARD_NAME, supermart_dir / "payments_security_standard.pdf"),
        (VENDOR_NAME, supermart_dir / "crypto_payments_vendor_guide.pdf"),
    ]


def _wait_for_server(base_url: str, wait_s: int) -> bool:
    deadline = time.monotonic() + wait_s
    while True:
        try:
            requests.get(f"{base_url}/health", timeout=5).raise_for_status()
            return True
        except requests.RequestException:
            if time.monotonic() >= deadline:
                return False
            time.sleep(2)


def _list(base_url: str) -> list[dict]:
    response = requests.get(f"{base_url}/documents", timeout=30)
    response.raise_for_status()
    return response.json().get("documents", [])


def seed(base_url: str, wait_s: int = WAIT_FOR_SERVER_S) -> int:
    if not (base_url.startswith("http://127.0.0.1") or base_url.startswith("http://localhost")):
        print("seed: --base-url must be http://127.0.0.1... or http://localhost...", file=sys.stderr)
        return 2
    base_url = base_url.rstrip("/")
    if not _wait_for_server(base_url, wait_s):
        print("seed: server unreachable", file=sys.stderr)
        return 2

    with tempfile.TemporaryDirectory() as tmp:
        build_all(Path(tmp))
        succeeded = False
        try:
            existing = {d["name"] for d in _list(base_url)}
            succeeded = True
            for name, path in documents(Path(tmp)):
                if name in existing:
                    print(f"seed: skip (already present): {name}")
                    continue
                response = requests.post(
                    f"{base_url}/documents/ingest/file",
                    json={"file_path": str(path), "doc_name": name},
                    timeout=INGEST_TIMEOUT_S,
                )
                response.raise_for_status()
                result = response.json()
                if result.get("status") not in ("success", "skipped_duplicate") or not result.get("chunk_count"):
                    print(f"seed: ingest failed: {name}", file=sys.stderr)
                    return 3
                print(f"seed: ingested {name} chunks={result['chunk_count']}")
            final = _list(base_url)
        except requests.ConnectionError:
            msg = "server stopped responding during ingest" if succeeded else "server unreachable"
            print(f"seed: {msg}", file=sys.stderr)
            return 3 if succeeded else 2
        except requests.RequestException:
            print("seed: request failed", file=sys.stderr)
            return 3
    chunks = sum(int(d.get("chunk_count", 0)) for d in final)
    print(f"SEED_OK docs={len(final)} chunks={chunks}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8001")
    args = parser.parse_args()
    return seed(args.base_url)


if __name__ == "__main__":
    sys.exit(main())
