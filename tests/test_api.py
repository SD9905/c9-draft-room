import pytest
from fastapi.testclient import TestClient

from c9_draft_room.server import create_app


@pytest.fixture(scope="module")
def client(demo):
    return TestClient(create_app(demo))


def test_health_and_meta(client):
    assert client.get("/api/health").json()["ok"] is True
    m = client.get("/api/meta").json()
    assert m["overview"]["source"] == "demo"
    assert m["default_team"] == "Cloud9 Kia"
    assert len(m["draft_sequence"]) == 20 and m["champions"]


def test_index_and_static(client):
    r = client.get("/")
    assert r.status_code == 200 and "C9" in r.text
    assert client.get("/static/app.js").status_code == 200
    assert client.get("/static/app.css").status_code == 200


def test_teams_and_champions(client):
    assert any(t["name"] == "Cloud9 Kia" for t in client.get("/api/teams").json())
    c = client.get("/api/champions?game=2%2B&min_n=5").json()
    assert c["games"] > 0 and c["min_n"] == 5
    assert client.get("/api/champions?team=Cloud9%20Kia&side=blue").status_code == 200
    assert client.get("/api/champions?side=purple").status_code == 422
    assert client.get("/api/champions?game=7").status_code == 422


def test_team_report_endpoint(client):
    r = client.get("/api/team/Cloud9%20Kia?side=red&game=1").json()
    assert r["filters"]["side"] == "red" and r["games"] == r["by_side"]["red"]["n"]
    assert client.get("/api/team/NoSuchTeam").status_code == 404
    assert client.get("/api/team/Cloud9%20Kia?tournament=nope").status_code == 422


def test_matchup_and_pairs(client, demo):
    r = client.get("/api/matchup?team=Cloud9%20Kia&opponent=Iron%20Lynx").json()
    assert r["opponent"] == "Iron Lynx" and len(r["cards"]) == 9
    assert client.get("/api/matchup").status_code == 200
    assert client.get("/api/matchup?team=Cloud9%20Kia&opponent=Cloud9%20Kia").status_code == 422
    champ = demo.champions[0]
    assert client.get(f"/api/pairs?champion={champ}").json()["champion"] == champ
    assert client.get("/api/pairs?champion=Nope").status_code == 404


def test_draft_state_flow(client, demo):
    body = {"best_of": 3, "mode": "hard", "games": [{"blue": "Cloud9 Kia", "red": "Iron Lynx", "actions": []}]}
    st = client.post("/api/draft/state", json=body).json()
    assert st["step"]["label"] == "B1 ban" and st["step"]["team"] == "Cloud9 Kia"
    assert st["assistant"]["recommendations"]
    for _ in range(20):
        body["games"][0]["actions"].append(st["assistant"]["recommendations"][0]["champion"])
        st = client.post("/api/draft/state", json=body).json()
    assert st["step"] is None and st["can_next_game"] is True
    g1_picks = [c for i, c in enumerate(body["games"][0]["actions"]) if st["series"]["games"][0]["actions"] and i in (6, 7, 8, 9, 10, 11, 16, 17, 18, 19)]
    body["games"][0]["winner"] = "red"
    body["games"].append({"blue": "Cloud9 Kia", "red": "Iron Lynx", "actions": []})
    st = client.post("/api/draft/state", json=body).json()
    assert set(st["fearless_locked"]["Cloud9 Kia"]) == set(g1_picks)
    assert set(g1_picks) <= set(st["unavailable"]["blue_pick"])
    # illegal: picking a Fearless-locked champion in game 2
    body["games"][1]["actions"] = [None] * 6 + [g1_picks[0]]
    r = client.post("/api/draft/state", json=body)
    assert r.status_code == 400 and "Fearless" in r.json()["detail"]


def test_draft_state_validation(client):
    bad = {"best_of": 4, "mode": "hard", "games": [{"blue": "Cloud9 Kia", "red": "Iron Lynx", "actions": []}]}
    assert client.post("/api/draft/state", json=bad).status_code == 400
    unk = {"best_of": 3, "mode": "hard", "games": [{"blue": "Cloud9 Kia", "red": "Ghosts", "actions": []}]}
    assert client.post("/api/draft/state", json=unk).status_code == 404
    champ = {"best_of": 3, "mode": "hard", "games": [{"blue": "Cloud9 Kia", "red": "Iron Lynx", "actions": ["NotAChamp"]}]}
    assert client.post("/api/draft/state", json=champ).status_code == 400


def test_exports(client):
    md = client.get("/api/export/scouting?team=Cloud9%20Kia&opponent=Iron%20Lynx&format=md")
    assert md.status_code == 200 and md.text.startswith("# Scouting brief: Cloud9 Kia vs Iron Lynx")
    assert "attachment" in md.headers["content-disposition"]
    js = client.get("/api/export/scouting?team=Cloud9%20Kia&opponent=Iron%20Lynx&format=json").json()
    assert js["opponent"] == "Iron Lynx" and js["coach_cards"]
    assert client.get("/api/export/scouting?format=pdf").status_code == 422


def test_backtest_endpoint(client):
    assert "results" in client.get("/api/backtest").json()
