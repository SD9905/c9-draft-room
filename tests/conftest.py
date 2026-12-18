import os
import pathlib

import pytest

from c9_draft_room.analytics import Analytics
from c9_draft_room.demo import generate_demo_games


@pytest.fixture(scope="session")
def demo():
    return Analytics(generate_demo_games(), source="demo")


def grid_dir():
    env = os.environ.get("GRID_DATA_DIR") or os.environ.get("STL_DATA_DIR")
    p = pathlib.Path(env) if env else pathlib.Path(__file__).resolve().parents[2] / "stl-hackathon-2026-grid-starter"
    return p if (p / "lol" / "series.csv").exists() else None


def _g(sid, num, blue, red, bp, rp, winner, bb=None, rb=None, date="2025-01-01"):
    return {"series_id": sid, "game_id": f"{sid}-{num}", "game_number": num, "series_format": "best-of-3",
            "tournament": "T1" if sid < "s3" else "T2", "stage": "", "date": date, "patch": "15.1" if sid < "s3" else "15.2",
            "winner": winner, "draft": [], "draft_standard": True,
            "blue": {"team_id": blue, "name": blue, "won": winner == "blue", "picks": bp, "bans": bb or [], "players": []},
            "red": {"team_id": red, "name": red, "won": winner == "red", "picks": rp, "bans": rb or [], "players": []}}


@pytest.fixture()
def tiny():
    """Hand-made 4-game dataset with known answers."""
    comp_a = ["Aatrox", "Vi", "Azir", "Kalista", "Rell"]
    comp_b = ["Gnar", "Sejuani", "Orianna", "Varus", "Nautilus"]
    comp_c = ["Jax", "Skarner", "Yone", "Ezreal", "Leona"]
    games = [
        _g("s1", 1, "Alpha", "Beta", comp_a, comp_b, "blue", ["Corki", "Ashe", "Jayce"], ["Rumble", "Ahri", "Taliyah"], "2025-01-01"),
        _g("s1", 2, "Beta", "Alpha", comp_b[:], comp_c, "red", ["Corki"], ["Rumble"], "2025-01-01"),
        _g("s2", 1, "Alpha", "Gamma", comp_a, comp_c, "red", ["Corki"], [], "2025-01-02"),
        _g("s3", 1, "Gamma", "Alpha", comp_b, comp_a, "red", [], ["Ashe"], "2025-01-03"),
    ]
    return Analytics(games, source="demo")
