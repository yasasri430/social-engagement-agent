"""Load data/seed.json into Hindsight to simulate ~4 weeks of account history.

Usage:
    python seed.py            # reset bank, configure it, retain everything
    python seed.py --no-reset # append without deleting the bank first

Pending comments (``pending_comments``) are deliberately NOT retained: they are
the "new" comments the agent must handle in the demo.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import logging
from pathlib import Path
from typing import Any, Callable

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")

from memory import MemoryRecord, comment_record, edit_record, get_memory, post_record  # noqa: E402

SEED_FILE = Path(__file__).parent / "data" / "seed.json"


def load_seed() -> dict[str, Any]:
    return json.loads(SEED_FILE.read_text(encoding="utf-8"))


def build_records(seed: dict[str, Any]) -> list[MemoryRecord]:
    """Turn raw seed data into natural-language memories, oldest first."""
    posts = {p["id"]: p for p in seed["posts"]}
    avg_reach = sum(p["reach"] for p in seed["posts"]) / len(seed["posts"])
    records = [post_record(p, avg_reach) for p in seed["posts"]]
    records += [comment_record(c, posts.get(c["post_id"]), c.get("reply")) for c in seed["comments"]]
    records += [edit_record(e) for e in seed["edits"]]
    records.sort(key=lambda r: r.timestamp or "")
    return records


async def seed_all(reset: bool = True, progress: Callable[[int, int, str], None] | None = None) -> dict[str, Any]:
    mem = get_memory()
    seed = load_seed()
    records = build_records(seed)
    total = len(records)
    report = progress or (lambda done, tot, msg: None)

    if reset:
        report(0, total, "resetting memory bank")
        await mem.reset()
    report(0, total, "configuring bank mission + directives")
    await mem.setup_bank()

    done = 0
    batch = 20
    for i in range(0, total, batch):
        chunk = records[i : i + batch]
        await mem.retain_many(chunk, batch_size=batch)
        done += len(chunk)
        report(done, total, f"retained {done}/{total} memories")
    counts = {k: sum(1 for r in records if r.kind == k) for k in ("post", "comment", "edit")}
    return {"backend": mem.backend, "bank_id": mem.bank_id, "retained": done, **counts}


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--no-reset", action="store_true", help="append instead of wiping the bank first")
    args = ap.parse_args()

    async def go() -> None:
        try:
            result = await seed_all(reset=not args.no_reset,
                                    progress=lambda d, t, m: print(f"[{d:>3}/{t}] {m}", flush=True))
            print("done:", result)
        finally:
            await get_memory().close()

    asyncio.run(go())


if __name__ == "__main__":
    main()
