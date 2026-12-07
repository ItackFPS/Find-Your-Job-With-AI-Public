"""The tracked config defaults carry no one's personal setup.

Personal values live in the git-ignored config/<name>.local.yaml files (see
src/config_files.py); the Profile page writes there. These
checks catch a personal file committed over a default by mistake.
"""

from __future__ import annotations

from pathlib import Path

CONFIG = Path(__file__).resolve().parents[1] / "config"


def test_profile_default_is_the_example():
    text = (CONFIG / "profile.yaml").read_text(encoding="utf-8")
    assert text.startswith("# Example candidate profile"), "personal profiles belong in profile.local.yaml"


def test_unpinned_evaluation_uses_the_profile_in_effect(tmp_path):
    """A dataset that pins no profile (real exports pin none) is replayed with the
    profile production uses, so the neutral tracked example never silently replaces
    the personal profile.local.yaml."""
    from src.evaluation.runner import default_profile_path

    (tmp_path / "profile.yaml").write_text("example: true\n", encoding="utf-8")
    assert default_profile_path(tmp_path) == str(tmp_path / "profile.yaml")
    (tmp_path / "profile.local.yaml").write_text("mine: true\n", encoding="utf-8")
    assert default_profile_path(tmp_path) == str(tmp_path / "profile.local.yaml")
