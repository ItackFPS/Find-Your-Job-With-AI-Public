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
