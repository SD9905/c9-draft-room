"""Paths and settings. Everything is configurable through environment variables."""
from __future__ import annotations

import os
import pathlib

PKG_DIR = pathlib.Path(__file__).resolve().parent
PROJECT_DIR = PKG_DIR.parent.parent
STATIC_DIR = PKG_DIR / "static"


def local_data_dir() -> pathlib.Path:
    """Directory for locally generated, git-ignored caches (never committed)."""
    return pathlib.Path(os.environ.get("C9DR_DATA_DIR", PROJECT_DIR / "data"))


def grid_data_dir() -> pathlib.Path:
    """Local clone of cloud9esports/stl-hackathon-2026-grid-starter (kept OUTSIDE this repo)."""
    env = os.environ.get("GRID_DATA_DIR") or os.environ.get("STL_DATA_DIR")
    if env:
        return pathlib.Path(env).expanduser()
    return PROJECT_DIR.parent / "stl-hackathon-2026-grid-starter"


def games_cache_path() -> pathlib.Path:
    return local_data_dir() / "grid_games.json"


def aggregates_path() -> pathlib.Path:
    return local_data_dir() / "aggregates.json"


def mode() -> str:
    """auto (default) | grid | demo"""
    return os.environ.get("C9DR_MODE", "auto").strip().lower()


DEFAULT_TEAM = os.environ.get("C9DR_DEFAULT_TEAM", "Cloud9 Kia")
