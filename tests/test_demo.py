from c9_draft_room.demo import generate_demo_games
from c9_draft_room.draft import DRAFT_SEQUENCE


def test_demo_is_deterministic_and_well_formed():
    a = generate_demo_games()
    b = generate_demo_games()
    assert a == b
    assert len(a) > 300
    for g in a:
        assert g["winner"] in ("blue", "red")
        assert len(g["blue"]["picks"]) == 5 and len(g["red"]["picks"]) == 5
        assert len(g["draft"]) == 20
        assert [d["side"] for d in g["draft"]] == [s["side"] for s in DRAFT_SEQUENCE]
        assert g["blue"]["won"] != g["red"]["won"]


def test_demo_series_obey_hard_fearless():
    games = generate_demo_games()
    by_series = {}
    for g in games:
        by_series.setdefault(g["series_id"], []).append(g)
    for sid, gs in by_series.items():
        seen = set()
        for g in sorted(gs, key=lambda x: x["game_number"]):
            picks = set(g["blue"]["picks"]) | set(g["red"]["picks"])
            assert not (picks & seen), sid
            seen |= picks


def test_demo_contains_cloud9_kia(demo):
    assert "Cloud9 Kia" in demo.teams
    assert demo.overview()["mode_label"].startswith("Demo Mode")
