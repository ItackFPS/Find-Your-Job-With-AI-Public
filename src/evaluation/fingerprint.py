"""Stable fingerprints of the files that define a strategy."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path


def sha256_file(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def strategy_fingerprint(
    files: dict[str, str | Path], extra: dict[str, object] | None = None
) -> tuple[str, dict[str, str]]:
    """Return ``(fingerprint, {logical_name: sha256})`` for the given files.

    A missing file is recorded as the literal ``"missing"`` so that adding or removing a
    config file changes the fingerprint. ``extra`` carries non-file inputs (rule/prompt
    versions, run mode, LLM spec).
    """
    hashes: dict[str, str] = {}
    for name in sorted(files):
        p = Path(files[name])
        hashes[name] = sha256_file(p) if p.is_file() else "missing"
    blob = json.dumps({"files": hashes, "extra": extra}, sort_keys=True, default=str).encode()
    return sha256_bytes(blob), hashes
