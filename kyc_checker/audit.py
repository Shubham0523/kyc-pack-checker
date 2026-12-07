"""Append-only, hash-chained audit log (JSON Lines).

Each entry stores the hash of the previous one, so editing or deleting a past
entry breaks the chain and `verify()` reports where. Entries never contain raw
PII: only counts, token ids and payload hashes.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

GENESIS = "0" * 64


def _hash(entry: dict) -> str:
    body = {k: v for k, v in entry.items() if k != "hash"}
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


class AuditLog:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.touch(exist_ok=True)

    def _last_hash(self) -> str:
        last = GENESIS
        with self.path.open() as f:
            for line in f:
                if line.strip():
                    last = json.loads(line)["hash"]
        return last

    def write(self, event: str, **details) -> dict:
        entry = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "event": event,
            "details": details,
            "prev": self._last_hash(),
        }
        entry["hash"] = _hash(entry)
        with self.path.open("a") as f:
            f.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry

    def entries(self) -> list[dict]:
        with self.path.open() as f:
            return [json.loads(l) for l in f if l.strip()]

    def verify(self) -> tuple[bool, str]:
        prev = GENESIS
        for i, e in enumerate(self.entries(), 1):
            if e.get("prev") != prev:
                return False, f"entry {i}: chain broken (prev hash does not match)"
            if _hash(e) != e.get("hash"):
                return False, f"entry {i}: content was modified"
            prev = e["hash"]
        return True, f"{len(self.entries())} entries, chain intact"
