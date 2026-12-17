"""Decide between GRID Data Mode and Demo Mode and build the Analytics object."""
from __future__ import annotations

import logging

from . import config
from .analytics import Analytics
from .demo import generate_demo_games
from .ingest import ingest, load_cache, save_cache

log = logging.getLogger("c9_draft_room")


def demo_analytics() -> Analytics:
    games = generate_demo_games()
    return Analytics(games, source="demo", info={"stats": {"note": "synthetic data generated in code"}})


def grid_analytics(allow_ingest: bool = True) -> Analytics | None:
    cache = config.games_cache_path()
    if cache.exists():
        data = load_cache(cache)
        return Analytics(data["games"], source="grid", info=data)
    gdir = config.grid_data_dir()
    if allow_ingest and (gdir / "lol" / "series.csv").exists():
        log.warning("No cache found, parsing GRID data from %s (one-off, ~10-60 s)...", gdir)
        data = ingest(gdir)
        save_cache(data, cache)
        return Analytics(data["games"], source="grid", info=data)
    return None


def load_analytics() -> Analytics:
    m = config.mode()
    if m == "demo":
        return demo_analytics()
    a = grid_analytics()
    if a is not None and a.games:
        return a
    if m == "grid":
        raise SystemExit(f"GRID mode requested but no data found. Set GRID_DATA_DIR (currently {config.grid_data_dir()}).")
    log.warning("GRID data not found -> starting in Demo Mode (synthetic data).")
    return demo_analytics()
