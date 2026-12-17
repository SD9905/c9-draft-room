#!/usr/bin/env python3
"""Ingest the GRID LoL series from your local clone of stl-hackathon-2026-grid-starter.

Usage:
    GRID_DATA_DIR=../stl-hackathon-2026-grid-starter python scripts/ingest_grid.py
    python scripts/ingest_grid.py --grid-data-dir /path/to/stl-hackathon-2026-grid-starter

Writes two LOCAL, git-ignored files (derived from licensed data, never commit them):
    data/grid_games.json   normalised per-game drafts and results used by the app
    data/aggregates.json   summary statistics (overview, champion meta, team records, backtest)
"""
from __future__ import annotations

import argparse
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from c9_draft_room import config  # noqa: E402
from c9_draft_room.analytics import Analytics  # noqa: E402
from c9_draft_room.ingest import ingest, save_cache  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--grid-data-dir", default=None, help="defaults to $GRID_DATA_DIR / $STL_DATA_DIR / ../stl-hackathon-2026-grid-starter")
    ap.add_argument("--workers", type=int, default=0, help="parallel processes (0 = all cores)")
    ap.add_argument("--limit", type=int, default=None, help="only parse the first N series (quick test)")
    args = ap.parse_args()
    gdir = pathlib.Path(args.grid_data_dir).expanduser() if args.grid_data_dir else config.grid_data_dir()
    if not (gdir / "lol" / "series.csv").exists():
        print(f"ERROR: {gdir} is not a clone of stl-hackathon-2026-grid-starter (lol/series.csv not found).\n"
              "Clone it next to this project or set GRID_DATA_DIR.", file=sys.stderr)
        return 2
    print(f"Parsing LoL series from {gdir} ...")
    data = ingest(gdir, workers=args.workers, limit=args.limit,
                  progress=lambda i, n: print(f"  {i}/{n} series", flush=True))
    save_cache(data, config.games_cache_path())
    agg = Analytics(data["games"], source="grid", info=data).aggregates()
    config.aggregates_path().write_text(json.dumps(agg, indent=1), encoding="utf-8")
    print(json.dumps(data["stats"], indent=1))
    print(f"Wrote {config.games_cache_path()} and {config.aggregates_path()} (git-ignored) in {data['parse_seconds']} s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
