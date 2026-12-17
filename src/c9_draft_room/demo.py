"""Synthetic demo dataset, generated purely in code (no GRID data involved).

Lets anyone run the app out of the box. Teams other than the Cloud9 Kia placeholder are fictional
and every number is simulated. The UI labels this clearly as Demo Mode.
"""
from __future__ import annotations

import math
import random

from .draft import DRAFT_SEQUENCE, FearlessSeries, other

ROLES = {
    "top": ["Aatrox", "K'Sante", "Rumble", "Jax", "Gnar", "Renekton", "Ambessa", "Jayce", "Gragas", "Sion", "Ornn", "Camille"],
    "jungle": ["Vi", "Xin Zhao", "Wukong", "Skarner", "Sejuani", "Maokai", "Pantheon", "Nidalee", "Lee Sin", "Viego", "Trundle", "Poppy", "Kindred", "Zyra", "Ivern", "Elise"],
    "mid": ["Azir", "Taliyah", "Orianna", "Sylas", "Yone", "Ahri", "Viktor", "Aurora", "Corki", "Galio", "Hwei", "Syndra", "LeBlanc", "Akali", "Tristana", "Ryze"],
    "bot": ["Kalista", "Varus", "Ashe", "Ezreal", "Jinx", "Kai'Sa", "Xayah", "Corki", "Zeri", "Lucian", "Miss Fortune", "Sivir", "Caitlyn", "Draven", "Aphelios", "Smolder"],
    "support": ["Rell", "Rakan", "Nautilus", "Alistar", "Braum", "Leona", "Renata Glasc", "Poppy", "Karma", "Neeko", "Bard", "Lulu", "Thresh", "Milio", "Rumble", "Seraphine"],
}
ROLE_ORDER = ["top", "jungle", "mid", "bot", "support"]
TEAMS = ["Cloud9 Kia", "Azure Wolves", "Iron Lynx", "Nova Tide", "Crimson Owls", "Solar Vanguard",
         "Harbor Kings", "Frostbyte", "Echo Five", "Atlas Rising"]
TOURNAMENTS = ["Demo League - Split 1", "Demo League - Split 2", "Demo League - Playoffs"]
PATCHES = ["D1.1", "D1.2", "D1.3", "D1.4"]


def _champ_power(rng: random.Random) -> dict[str, float]:
    champs = sorted({c for v in ROLES.values() for c in v})
    return {c: rng.gauss(0, 0.25) for c in champs}


def _make_team(rng: random.Random, name: str, idx: int) -> dict:
    strength = 0.55 if name == "Cloud9 Kia" else rng.gauss(0, 0.45)
    players = []
    for r in ROLE_ORDER:
        pool = rng.sample(ROLES[r], k=rng.randint(4, 7))
        weights = [rng.uniform(0.4, 1.0) * (1.6 if i < 2 else 1.0) for i in range(len(pool))]
        players.append({"name": f"{name.split()[0][:3].upper()}-{r[:3].capitalize()}", "role": r,
                        "pool": pool, "weights": weights})
    return {"name": name, "id": str(1000 + idx), "strength": strength, "players": players,
            "red_bias": rng.gauss(0, 0.15)}


def _choose(rng: random.Random, options: list[tuple[str, float]]) -> str | None:
    options = [(c, max(w, 1e-3)) for c, w in options]
    if not options:
        return None
    total = sum(w for _, w in options)
    x = rng.uniform(0, total)
    for c, w in options:
        x -= w
        if x <= 0:
            return c
    return options[-1][0]


def _draft_game(rng, series: FearlessSeries, teams: dict, power: dict) -> list[dict]:
    g = series.current
    filled = {"blue": {}, "red": {}}
    order = []
    while not g.complete:
        step = series.current_step()
        side = step["side"]
        me, opp = teams[g.team_on(side)], teams[g.team_on(other(side))]
        if step["type"] == "ban":
            unavailable = series.unavailable(side, "ban") | series.unavailable(other(side), "pick")
            opts = []
            for p in opp["players"]:
                for c, w in zip(p["pool"], p["weights"]):
                    if c not in unavailable:
                        opts.append((c, w * (1 + power[c])))
            choice = _choose(rng, opts)
        else:
            unavailable = series.unavailable(side, "pick")
            need = [r for r in ROLE_ORDER if r not in filled[side]]
            role = rng.choice(need)
            player = next(p for p in me["players"] if p["role"] == role)
            opts = [(c, w * (1 + power[c])) for c, w in zip(player["pool"], player["weights"]) if c not in unavailable]
            if not opts:
                opts = [(c, 0.3) for c in ROLES[role] if c not in unavailable]
            if not opts:
                opts = [(c, 0.1) for c in power if c not in unavailable]
            choice = _choose(rng, opts)
            filled[side][role] = (player["name"], choice)
        series.apply(choice)
        order.append({"seq": step["index"] + 1, "type": step["type"], "side": side, "champion": choice})
    return order, filled


def generate_demo_games(seed: int = 9, n_series: int = 220) -> list[dict]:
    rng = random.Random(seed)
    power = _champ_power(rng)
    teams = {n: _make_team(rng, n, i) for i, n in enumerate(TEAMS)}
    games = []
    for s in range(n_series):
        a, b = rng.sample(TEAMS, 2)
        if s % 4 == 0 and "Cloud9 Kia" not in (a, b):
            a = "Cloud9 Kia" if b != "Cloud9 Kia" else a
        t_idx = min(2, s * 3 // n_series)
        best_of = 5 if t_idx == 2 else 3
        patch = PATCHES[min(3, s * 4 // n_series)]
        series = FearlessSeries(best_of, "hard", a, b)
        day = 1 + s // 3
        for gn in range(1, best_of + 1):
            order, filled = _draft_game(rng, series, teams, power)
            g = series.current
            lg = 0.12 + teams[g.blue]["strength"] - teams[g.red]["strength"] - teams[g.red]["red_bias"]
            lg += sum(power[c] for c in g.picks("blue")) - sum(power[c] for c in g.picks("red"))
            lg -= 0.08 * (gn - 1) * (1 if teams[g.blue]["strength"] > teams[g.red]["strength"] else -1)
            winner = "blue" if rng.random() < 1 / (1 + math.exp(-lg)) else "red"
            series.set_winner(winner)
            rec = {"series_id": f"demo-{s:04d}", "game_id": f"demo-{s:04d}-{gn}", "game_number": gn,
                   "series_format": f"best-of-{best_of}", "tournament": TOURNAMENTS[t_idx], "stage": "Demo",
                   "date": f"2026-{1 + day // 28:02d}-{1 + day % 28:02d}T18:{gn:02d}:00Z", "patch": patch,
                   "duration_s": rng.randint(1500, 2400), "winner": winner, "draft": order, "draft_standard": True}
            for side in ("blue", "red"):
                t = teams[g.team_on(side)]
                rec[side] = {"team_id": t["id"], "name": t["name"], "won": winner == side,
                             "picks": g.picks(side), "bans": g.bans(side), "kills": None,
                             "players": [{"id": f"{t['id']}-{r}", "name": filled[side][r][0],
                                          "champion": filled[side][r][1]} for r in ROLE_ORDER]}
            games.append(rec)
            if series.is_decided():
                break
            loser_side = other(winner)
            series.next_game(swap=rng.random() < 0.6 and loser_side == "red")
    return games
