"""Parse GRID League of Legends series feeds into compact, normalised game records.

Reads ONLY from a local clone of cloud9esports/stl-hackathon-2026-grid-starter (GRID_DATA_DIR).
The resulting cache is derived from licensed data and is written to the git-ignored data/ folder.
"""
from __future__ import annotations

import csv
import json
import pathlib
import time
from concurrent.futures import ProcessPoolExecutor
from typing import Iterator

from .draft import DRAFT_SIDES, DRAFT_TYPES

FULL_MARKERS = ('"includesFullState":true', '"includesFullState": true')


def open_zst_lines(path: pathlib.Path) -> Iterator[str]:
    """Stream a .jsonl.zst file line by line (never loads the whole file)."""
    try:  # Python 3.14+ standard library
        from compression import zstd  # type: ignore
        with zstd.open(path, "rt", encoding="utf-8") as fh:
            yield from fh
            return
    except ImportError:
        pass
    import zstandard  # pip install zstandard
    with zstandard.open(path, "rt", encoding="utf-8") as fh:
        yield from fh


def read_series_index(grid_dir: pathlib.Path) -> list[dict]:
    with open(grid_dir / "lol" / "series.csv", newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def read_team_names(grid_dir: pathlib.Path) -> dict[str, str]:
    """Canonical (latest) LoL team names keyed by GRID team id, from meta/teams.csv."""
    path = grid_dir / "meta" / "teams.csv"
    if not path.exists():
        return {}
    with open(path, newline="", encoding="utf-8") as fh:
        return {r["team_id"]: r["name"] for r in csv.DictReader(fh) if r.get("title") == "lol"}


def final_states(path: pathlib.Path) -> list[dict]:
    """Return the last full seriesState of every feed session in one series file."""
    sessions: list[dict | None] = []
    for line in open_zst_lines(path):
        if not any(m in line for m in FULL_MARKERS):
            continue
        env = json.loads(line)
        for ev in env.get("events", []):
            if not ev.get("includesFullState") or "seriesState" not in ev:
                continue
            if ev.get("type") == "grid-started-feed" or not sessions:
                sessions.append(None)
            sessions[-1] = ev["seriesState"]
    return [s for s in sessions if s]


def _side_of(team_ids: dict[str, str], drafter_id: str | None) -> str | None:
    return team_ids.get(str(drafter_id)) if drafter_id is not None else None


def normalize_series(state: dict, row: dict, team_names: dict[str, str]) -> list[dict]:
    """Convert one final seriesState into game records (one per finished game)."""
    out = []
    games = sorted(state.get("games") or [], key=lambda gm: gm.get("sequenceNumber") or 0)
    for number, g in enumerate(games, start=1):
        teams = g.get("teams") or []
        by_side = {t.get("side"): t for t in teams}
        if not g.get("finished") or set(by_side) != {"blue", "red"}:
            continue
        winners = [t for t in teams if t.get("won")]
        if len(winners) != 1:
            continue
        team_ids = {str(t["id"]): t["side"] for t in teams}
        draft = []
        for a in sorted(g.get("draftActions") or [], key=lambda act: act.get("sequenceNumber") or 0):
            drafter = (a.get("drafter") or {}).get("id")
            champ = (a.get("draftable") or {}).get("name")
            draft.append({"seq": a.get("sequenceNumber"), "type": a.get("type"),
                          "side": _side_of(team_ids, drafter), "champion": champ})
        sides = {}
        for side in ("blue", "red"):
            t = by_side[side]
            players = [{"id": str(p.get("id")), "name": p.get("name"),
                        "champion": (p.get("character") or {}).get("name")} for p in t.get("players") or []]
            picks = [d["champion"] for d in draft if d["type"] == "pick" and d["side"] == side and d["champion"]]
            if len(picks) != 5:  # fall back to the box score if the draft feed is incomplete
                picks = [p["champion"] for p in players if p["champion"]]
            bans = [d["champion"] for d in draft if d["type"] == "ban" and d["side"] == side and d["champion"]]
            tid = str(t["id"])
            sides[side] = {"team_id": tid, "name": team_names.get(tid) or t.get("name") or tid,
                           "won": bool(t.get("won")), "picks": picks, "bans": bans, "players": players,
                           "kills": t.get("kills")}
        standard = (len(draft) == 20 and [d["side"] for d in draft] == DRAFT_SIDES
                    and [d["type"] for d in draft] == DRAFT_TYPES)
        out.append({
            "series_id": str(state.get("id")),
            "game_id": str(g.get("id")),
            "game_number": number,
            "series_format": state.get("format"),
            "tournament": row.get("event") or "",
            "stage": row.get("stage") or "",
            "date": g.get("startedAt") or row.get("scheduled_start") or "",
            "patch": (g.get("titleVersion") or {}).get("name") or "",
            "duration_s": (g.get("clock") or {}).get("currentSeconds"),
            "winner": winners[0]["side"],
            "blue": sides["blue"],
            "red": sides["red"],
            "draft": draft,
            "draft_standard": standard,
        })
    return out


def parse_series_file(args: tuple) -> dict:
    path, row, team_names = args
    try:
        states = final_states(pathlib.Path(path))
    except Exception as exc:  # corrupt file etc.
        return {"series_id": row.get("series_id"), "status": "error", "error": repr(exc), "games": []}
    if not states:
        return {"series_id": row.get("series_id"), "status": "empty", "games": []}
    valid = [s for s in states if s.get("valid")]
    if not valid:
        return {"series_id": row.get("series_id"), "status": "invalid", "games": []}
    state = valid[-1]
    return {"series_id": row.get("series_id"), "status": "ok", "sessions": len(states),
            "games": normalize_series(state, row, team_names)}


def ingest(grid_dir: pathlib.Path, workers: int = 0, limit: int | None = None, progress=None) -> dict:
    """Parse every LoL series listed in lol/series.csv. Returns a dict with games + parse stats."""
    grid_dir = pathlib.Path(grid_dir)
    if not (grid_dir / "lol" / "series.csv").exists():
        raise FileNotFoundError(f"{grid_dir} does not look like stl-hackathon-2026-grid-starter (lol/series.csv missing)")
    rows = read_series_index(grid_dir)
    if limit:
        rows = rows[:limit]
    names = read_team_names(grid_dir)
    jobs = [(str(grid_dir / r["file"]), r, names) for r in rows]
    t0 = time.time()
    results = []
    if workers == 1 or len(jobs) < 4:
        results = [parse_series_file(j) for j in jobs]
    else:
        with ProcessPoolExecutor(max_workers=workers or None) as ex:
            for i, res in enumerate(ex.map(parse_series_file, jobs, chunksize=4), start=1):
                results.append(res)
                if progress and i % 50 == 0:
                    progress(i, len(jobs))
    games = [g for r in results for g in r["games"]]
    status = {}
    for r in results:
        status[r["status"]] = status.get(r["status"], 0) + 1
    return {
        "source": "grid",
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "parse_seconds": round(time.time() - t0, 1),
        "stats": {
            "series_files": len(rows),
            "series_status": status,
            "series_used": len({g["series_id"] for g in games}),
            "games": len(games),
            "games_with_standard_20_step_draft": sum(1 for g in games if g["draft_standard"]),
            "multi_session_series": sum(1 for r in results if r.get("sessions", 1) > 1),
        },
        "games": games,
    }


def save_cache(data: dict, path: pathlib.Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, separators=(",", ":")), encoding="utf-8")
    tmp.replace(path)


def load_cache(path: pathlib.Path) -> dict:
    return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
