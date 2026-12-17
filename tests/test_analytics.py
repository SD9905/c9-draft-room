import math

from c9_draft_room.analytics import Analytics, shrink, wilson, rate, game_matches
from c9_draft_room.draft import FearlessSeries


def test_wilson_edge_cases():
    assert wilson(0, 0) == (None, None)
    lo, hi = wilson(0, 5)
    assert lo == 0.0 and 0 < hi < 1
    lo, hi = wilson(5, 5)
    assert hi == 1.0 and 0 < lo < 1
    lo, hi = wilson(50, 100)
    assert lo < 0.5 < hi


def test_rate_flags_small_samples():
    assert rate(0, 0)["rate"] is None
    assert rate(2, 3, 10)["low_sample"] is True
    assert rate(20, 30, 10)["low_sample"] is False


def test_shrink_pulls_toward_prior():
    assert shrink(1, 1, 0.5, 10) < 1.0
    assert math.isclose(shrink(0, 0, 0.42, 10), 0.42)


def test_game_bucket_matching():
    g = {"game_number": 3}
    assert game_matches(g, "3") and game_matches(g, "2+") and game_matches(g, "3+")
    assert not game_matches(g, "1") and game_matches(g, None) and game_matches(g, "all")


def test_team_report_exact_numbers(tiny):
    r = tiny.team_report("Alpha")
    assert r["games"] == 4
    assert r["record"]["wins"] == 4 - 1  # lost only s2 game 1 (Alpha blue, red won)
    assert r["by_side"]["blue"] == {**r["by_side"]["blue"], "wins": 1, "n": 2}
    assert r["by_side"]["red"]["wins"] == 2 and r["by_side"]["red"]["n"] == 2
    assert r["by_game_number"]["1"]["n"] == 3 and r["by_game_number"]["2"]["n"] == 1
    top = {x["champion"]: x for x in r["top_picks"]}
    assert top["Aatrox"]["n"] == 3 and top["Aatrox"]["win_rate"]["wins"] == 2
    assert r["first_picks_blue_b1"][0] == {"champion": "Aatrox", "n": 2, "share": 1.0}
    assert r["counter_picks_red_r5"][0]["n"] == 1  # Leona once and Rell once
    assert r["b1_n"] == 2 and r["r5_n"] == 2
    assert r["pool"]["unique_champions"] == 10
    assert r["series"]["n"] == 3 and r["series"]["won"] == 2


def test_side_and_game_filters(tiny):
    assert tiny.team_report("Alpha", side="red")["games"] == 2
    assert tiny.team_report("Alpha", game="2+")["games"] == 1
    assert tiny.team_report("Alpha", tournament="T2")["games"] == 1
    assert tiny.team_report("Alpha", patch="15.1")["games"] == 3


def test_champion_meta(tiny):
    m = tiny.champion_meta()
    rows = {r["champion"]: r for r in m["champions"]}
    assert m["games"] == 4
    assert rows["Corki"]["bans"] == 3 and rows["Corki"]["presence"] == 0.75
    assert rows["Aatrox"]["picks"] == 3 and rows["Aatrox"]["win_rate"]["wins"] == 2
    assert rows["Aatrox"]["win_rate"]["low_sample"] is True
    assert rows["Aatrox"]["blue"]["n"] == 2 and rows["Aatrox"]["red"]["n"] == 1


def test_pairs_respect_min_n(tiny):
    p = tiny.pairs("Aatrox", min_n=3)
    assert all(s["n"] >= 3 for s in p["synergies"])
    assert any({s["a"], s["b"]} == {"Aatrox", "Vi"} for s in p["synergies"])
    assert tiny.pairs("Aatrox", min_n=99)["synergies"] == []


def test_coach_cards_cite_numbers(demo):
    team = demo.default_team()
    opp = demo.default_opponent(team)
    cc = demo.coach_cards(team, opp)
    ids = {c["id"] for c in cc["cards"]}
    assert {"target-bans", "side", "fearless", "fearless-shift", "steal", "counter", "expected-bans", "players", "h2h"} <= ids
    for c in cc["cards"]:
        assert c["evidence"], c["id"]
        for e in c["evidence"]:
            assert "n" in e and isinstance(e["n"], int)
            assert any(ch.isdigit() for ch in e["text"])


def test_edge_is_explainable_and_bounded(demo):
    t = demo.default_team()
    o = demo.default_opponent(t)
    e = demo.model.edge(t, o, [], [])
    assert 0.03 <= e["p_blue"] <= 0.97 and math.isclose(e["p_blue"] + e["p_red"], 1, abs_tol=1e-6)
    keys = [c["key"] for c in e["components"]]
    assert keys == ["side", "team", "champ", "comfort", "synergy", "counter"]
    total = sum(c["logit"] for c in e["components"])
    assert abs(total - e["logit"]) < 0.01


def test_edge_unknown_team_and_champs_fall_back_to_priors(demo):
    e = demo.model.edge("Nobody", "Nobody2", ["NewChamp"], ["OtherChamp"])
    assert 0.4 < e["p_blue"] < 0.65


def test_recommendations_respect_fearless(demo):
    t = demo.default_team()
    o = demo.default_opponent(t)
    s = FearlessSeries(3, "hard", t, o, champion_pool=demo.champions)
    while s.current_step():
        s.apply(demo.recommend(s)["recommendations"][0]["champion"])
    g1 = set(s.games[0].picks())
    s.next_game()
    while s.current_step():
        recs = demo.recommend(s)["recommendations"]
        assert recs and not ({r["champion"] for r in recs} & g1)
        s.apply(recs[0]["champion"])
    assert not (set(s.games[1].picks()) & g1)


def test_backtest_runs(demo):
    bt = demo.backtest()
    assert bt["test_games"] > 0 and set(bt["results"]) == {"model", "team_only", "blue_side"}
    for v in bt["results"].values():
        assert 0 <= v["accuracy"] <= 1


def test_empty_filter_is_safe(demo):
    t = demo.default_team()
    r = demo.team_report(t, tournament="does-not-exist")
    assert r["games"] == 0 and r["record"]["rate"] is None
    assert demo.champion_meta([])["games"] == 0
