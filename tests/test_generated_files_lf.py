"""Hash-pinned or committed files the tooling generates must not depend on the platform newline.

On Windows ``Path.write_text`` turns ``\\n`` into ``\\r\\n``: ``golden --update`` would commit CRLF
into a ``-text`` fixture.
"""

from __future__ import annotations

from pathlib import Path

from src.evaluation.__main__ import main as evaluation_cli

ROOT = Path(__file__).resolve().parents[1]
DS = ROOT / "tests" / "fixtures" / "evaluation" / "datasets" / "synthetic-ai-filter-50"
FIXTURE_PROFILE = ROOT / "tests" / "fixtures" / "ai_filter_benchmark" / "profile.yaml"




def test_golden_update_writes_lf(tmp_path):
    out = tmp_path / "golden.json"
    assert evaluation_cli(["golden", str(DS), str(out), "--update", "--profile", str(FIXTURE_PROFILE)]) == 0
    raw = out.read_bytes()
    assert b"\r" not in raw
    assert raw.endswith(b"\n")
