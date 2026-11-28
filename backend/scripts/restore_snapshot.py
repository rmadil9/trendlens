"""Load a Qdrant snapshot file into the configured collection.

Used to copy an existing search collection to a new server without embedding
anything again (see deploy/VPS.md). It REPLACES the collection's contents.

Run inside the backend container, which can reach Qdrant:
    python -m scripts.restore_snapshot /tmp/trendlens.snapshot
"""
import os
import sys

import httpx

from src.storage.vector_store import COLLECTION, get_client


def main(path: str) -> None:
    base = f"http://{os.getenv('QDRANT_HOST', 'localhost')}:{os.getenv('QDRANT_PORT', '6333')}"
    with open(path, "rb") as snapshot:
        response = httpx.post(
            f"{base}/collections/{COLLECTION}/snapshots/upload",
            # "snapshot": where both have data, the file wins over what is there
            params={"priority": "snapshot", "wait": "true"},
            files={"snapshot": snapshot},
            timeout=600,
        )
    response.raise_for_status()
    print(f"{COLLECTION}: {get_client().count(COLLECTION).count} points after restore")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m scripts.restore_snapshot <snapshot file>")
    main(sys.argv[1])
