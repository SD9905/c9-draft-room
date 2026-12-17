"""Real GRID data tests. Skipped automatically when GRID_DATA_DIR is not available."""
import pytest

from c9_draft_room.analytics import Analytics
from c9_draft_room.ingest import final_states, ingest, read_series_index

from conftest import grid_dir

GRID = grid_dir()
pytestmark = pytest.mark.skipif(GRID is None, reason="GRID_DATA_DIR not set / GRID starter repo not cloned")


@pytest.fixture(scope="module")
def full():
    data = ingest(GRID)
    return data, Analytics(data["games"], source="grid", info=data)


def test_series_index_has_745_lol_series():
    assert len(read_series_index(GRID)) == 745


def test_single_file_final_state_structure():
    row = read_series_index(GRID)[0]
    states = final_states(GRID / row["file"])
    assert states and states[-1]["games"]
    g = states[-1]["games"][0]
    assert len(g["draftActions"]) == 20
    assert {t["side"] for t in g["teams"]} == {"blue", "red"}


def test_full_ingest_counts(full):
    data, a = full
    st = data["stats"]
    assert st["series_files"] == 745
    assert st["series_status"].get("ok", 0) + st["series_status"].get("invalid", 0) == 745
    assert st["games"] > 1500
    for g in data["games"]:
        assert len(g["blue"]["picks"]) == 5 and len(g["red"]["picks"]) == 5
        assert g["winner"] in ("blue", "red") and g["blue"]["won"] != g["red"]["won"]
        assert 1 <= g["game_number"] <= 5


def test_real_games_follow_hard_fearless(full):
    data, _ = full
    by_series = {}
    for g in data["games"]:
        by_series.setdefault(g["series_id"], []).append(g)
    multi = [s for s in by_series.values() if len(s) > 1]
    clean = 0
    for s in multi:
        seen, ok = set(), True
        for g in sorted(s, key=lambda x: x["game_number"]):
            p = set(g["blue"]["picks"]) | set(g["red"]["picks"])
            ok &= not (p & seen)
            seen |= p
        clean += ok
    assert clean / len(multi) > 0.9  # 2025-26 pro play uses Fearless Draft


def test_cloud9_kia_present_with_real_stats(full):
    _, a = full
    assert a.resolve_team("Cloud9 Kia") == "Cloud9 Kia"
    r = a.team_report("Cloud9 Kia")
    assert r["games"] >= 100 and r["top_picks"] and r["players"]
    opp = a.default_opponent("Cloud9 Kia")
    cc = a.coach_cards("Cloud9 Kia", opp)
    assert cc["head_to_head"]["games"] > 0
