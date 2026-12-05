"""Profile API routes.

GET  /api/profile  — read the profile in effect as JSON
PUT  /api/profile  — validate via JobSearchProfile, write profile.local.yaml
POST /api/profile/domains/resolve — how the search reads line-of-work labels (nothing saved)

The profile in effect is config/profile.local.yaml when it exists, otherwise
the tracked default config/profile.yaml (see src/config_files.py). Saves
always go to the personal profile.local.yaml, so the tracked default is never
rewritten by the UI.
"""

from __future__ import annotations

from pathlib import Path

import yaml
from fastapi import APIRouter, HTTPException

from src.api.schemas import DomainResolutionOut, DomainResolveIn, DomainResolveOut, ProfileIn, ProfileOut
from src.config_files import PROFILE_WRITE_LOCK, local_config_path, resolve_config_path, write_yaml_atomic
from src.geo.profile_migration import backup_profile, migrate_profile_all
from src.models.profile import JobSearchProfile, highest_held_education

router = APIRouter(prefix="/api/profile", tags=["profile"])

_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent.parent
_CONFIG_DIR = _PROJECT_ROOT / "config"
# Tests monkeypatch this to a single file used for both reads and writes.
# None (production) = read the resolved profile, write the local override.
_PROFILE_PATH: Path | None = None


def _read_path() -> Path:
    return _PROFILE_PATH or resolve_config_path(_CONFIG_DIR, "profile.yaml")


def _write_path() -> Path:
    return _PROFILE_PATH or local_config_path(_CONFIG_DIR, "profile.yaml")


@router.get("", response_model=ProfileOut)
def get_profile() -> ProfileOut:
    read_path = _read_path()
    if not read_path.exists():
        raise HTTPException(status_code=404, detail="profile.yaml not found")
    # A v1 profile is shown converted to the distance model (home, radius, remote
    # policy) and to profile v2 (targets, education levels, a pending review), in
    # memory only: a read never writes. The file is converted at pipeline start
    # (src/geo/profile_migration.py) or when the user saves.
    with open(read_path, encoding="utf-8") as f:
        data = yaml.safe_load(f) or {}
    data, _geo_notes, _v2_notes = migrate_profile_all(data)
    return ProfileOut(**data)


@router.post("/domains/resolve", response_model=DomainResolveOut)
def resolve_profile_domains(payload: DomainResolveIn) -> DomainResolveOut:
    """How the search reads each line-of-work label, with the same resolver as the hard filter,
    the scorer and discovery (Phase B B5-C), so the Profile and Onboarding pages can show the
    labels the vocabulary does not know. Read-only: the profile keeps what the user typed."""
    from src.discovery.presets import load_domain_keywords
    from src.pipeline.domain_vocabulary import plain, resolve_domains

    vocabulary = load_domain_keywords(_CONFIG_DIR)
    keys = {plain(key.replace("_", " ")) for key in vocabulary}
    out: list[DomainResolutionOut] = []
    for raw in payload.labels:
        label = str(raw).strip()
        if not label:
            continue
        families = list(resolve_domains([label], vocabulary).families)
        if plain(label.replace("_", " ")) in keys:
            status = "known"
        else:
            status = "resolved" if families else "unresolved"
        out.append(DomainResolutionOut(label=label, status=status, families=families))
    return DomainResolveOut(labels=out)


def _merge_profile_updates(existing: dict, updates: dict) -> dict:
    """Overlay ``updates`` onto ``existing``, merging one level into any
    dict-valued fields (e.g. ``geography``, ``experience``, ``matching``) so a
    request that only sends part of a nested section doesn't blow away the
    rest of it. Scalars and lists in ``updates`` replace the existing value
    outright — that already matches how the UI edits those fields (it always
    sends the full current list/value for anything it touches).
    """
    merged = dict(existing)
    for key, value in updates.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_profile_updates(merged[key], value)
        else:
            merged[key] = value
    return merged


@router.put("", response_model=ProfileOut)
def update_profile(payload: ProfileIn) -> ProfileOut:
    """Validate the incoming payload via JobSearchProfile, then write profile.local.yaml.

    Using a Pydantic round-trip ensures the file always contains valid data
    and that the frontend cannot write arbitrary content.

    This is a merge, not a full replace: fields the request body omits
    entirely are preserved from the on-disk profile instead of being reset to
    schema defaults. A field must be explicitly present in the request body
    (even as ``null``) to be cleared — this is what ``exclude_unset`` checks.
    Without this, any client (UI build, script, or future field) that isn't
    yet aware of a given profile field would silently wipe it on every save.
    """
    # One lock with the migration: read-merge-write never interleaves with another write.
    with PROFILE_WRITE_LOCK:
        existing_data: dict = {}
        read_path = _read_path()
        if read_path.exists():
            with open(read_path, encoding="utf-8") as f:
                existing_data = yaml.safe_load(f) or {}

        # The update lands on the converted view (the one GET shows), so a client
        # unaware of the v2 fields never writes a v1 profile without them.
        geo_notes: list[str] = []
        v2_notes: list[str] = []
        base = existing_data
        if isinstance(existing_data, dict):
            base, geo_notes, v2_notes = migrate_profile_all(existing_data)
        updates = payload.model_dump(exclude_unset=True)
        merged = _merge_profile_updates(base, updates)

        try:
            # Validate through the canonical domain model.
            profile = JobSearchProfile(**merged)
            # One "Diplôme le plus élevé" (#343): every save keeps only the highest held
            # diploma. Done after validation, so malformed stored education still gives a 422.
            # model_copy reruns no validator: the forced values come from the instance above.
            profile = profile.model_copy(update={"education": highest_held_education(profile.education)})
        except Exception as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc

        # The first save seeds profile.local.yaml from the profile in effect
        # (``existing_data`` above), so no current value is lost. Saving over a v1
        # personal profile keeps one-time backups of it, as the migration does.
        write_path = _write_path()
        if read_path == write_path and read_path.exists():
            backup_profile(write_path, bool(geo_notes), bool(v2_notes))
        try:
            write_yaml_atomic(write_path, profile.model_dump())
        except OSError as exc:
            raise HTTPException(status_code=500, detail=f"Could not write {write_path.name}: {exc}") from exc

    return ProfileOut(**profile.model_dump())
