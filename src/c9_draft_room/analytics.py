"""Statistics, explainable draft model and coach recommendations.

Every number returned here carries its sample size (n). Small samples are flagged, never hidden.
"""
from __future__ import annotations

import math
from collections import Counter, defaultdict
from itertools import combinations
from typing import Iterable

from .draft import FearlessSeries, other

MIN_CHAMP_N = 10       # champion-level win rates below this are flagged low-sample
MIN_PAIR_N = 8         # synergy / counter pairs below this are not ranked
MIN_TEAM_CHAMP_N = 3   # team-level champion stats below this are flagged

# Shrinkage strengths (pseudo-games pulled toward the prior). Larger = more conservative.
K_SIDE, K_TEAM, K_CHAMP, K_TEAM_CHAMP, K_PAIR = 30, 25, 60, 10, 12
# Weights of the explainable Draft Edge (win probability) model, logit scale. Chosen on a chronological
# validation slice (games 55-75%) and then reported on an untouched test slice (last 25%), see backtest().
EDGE_W = {"team": 1.0, "champ": 0.05, "comfort": 0.05, "synergy": 0.03, "counter": 0.05}
# Weights of the draft-assistant priority score (heuristic ranking for prep, not a probability).
REC_W = {"champ": 0.5, "comfort": 0.35, "synergy": 0.35, "counter": 0.35}
W_TEAM = EDGE_W["team"]
W_FAMILIAR, W_DENY, W_FEARLESS = 0.06, 0.25, 0.15
GAME_BUCKETS = ("all", "1", "2", "3", "4", "5", "2+", "3+")


# ---------------------------------------------------------------- helpers
def wilson(wins: int, n: int, z: float = 1.96) -> tuple[float | None, float | None]:
    if n <= 0:
        return None, None
    p = wins / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return round(max(0.0, centre - half), 4), round(min(1.0, centre + half), 4)


def shrink(wins: float, n: float, prior: float, k: float) -> float:
    return (wins + k * prior) / (n + k) if (n + k) > 0 else prior


def logit(p: float) -> float:
    p = min(max(p, 1e-4), 1 - 1e-4)
    return math.log(p / (1 - p))


def sigmoid(x: float) -> float:
    return 1 / (1 + math.exp(-x))


def rate(wins: int, n: int, min_n: int = MIN_CHAMP_N) -> dict:
    lo, hi = wilson(wins, n)
    return {"wins": wins, "n": n, "rate": round(wins / n, 4) if n else None,
            "ci95": [lo, hi], "low_sample": n < min_n}


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{100 * x:.0f}%"


def frac(w: int, n: int) -> str:
    return f"{w}/{n} ({pct(w / n) if n else 'n/a'})"


def game_matches(g: dict, bucket: str | None) -> bool:
    if not bucket or bucket == "all":
        return True
    n = g["game_number"]
    if bucket.endswith("+"):
        return n >= int(bucket[:-1])
    return n == int(bucket)


# ---------------------------------------------------------------- pair tables
class PairTables:
    def __init__(self, games: Iterable[dict]):
        self.syn: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])  # sorted pair -> [n, wins]
        self.ctr: dict[tuple[str, str], list[int]] = defaultdict(lambda: [0, 0])  # (a, b) -> a's [n, wins] vs b
        for g in games:
            for side in ("blue", "red"):
                won = g["winner"] == side
                for a, b in combinations(sorted(set(g[side]["picks"])), 2):
                    rec = self.syn[(a, b)]
                    rec[0] += 1
                    rec[1] += won
            bw = g["winner"] == "blue"
            for a in g["blue"]["picks"]:
                for b in g["red"]["picks"]:
                    r1 = self.ctr[(a, b)]
                    r1[0] += 1
                    r1[1] += bw
                    r2 = self.ctr[(b, a)]
                    r2[0] += 1
                    r2[1] += (not bw)

    def synergy(self, a: str, b: str) -> tuple[int, int]:
        n, w = self.syn.get(tuple(sorted((a, b))), (0, 0))
        return n, w

    def counter(self, a: str, b: str) -> tuple[int, int]:
        n, w = self.ctr.get((a, b), (0, 0))
        return n, w


# ---------------------------------------------------------------- model
class DraftModel:
    """Transparent, additive logit model. Every component is reported with its evidence."""

    def __init__(self, games: list[dict]):
        self.n_games = len(games)
        self.blue_wins = sum(1 for g in games if g["winner"] == "blue")
        self.champ = defaultdict(lambda: [0, 0])          # champ -> [n, wins]
        self.team = defaultdict(lambda: [0, 0])           # team -> [n, wins]
        self.team_side = defaultdict(lambda: [0, 0])      # (team, side)
        self.team_champ = defaultdict(lambda: [0, 0])     # (team, champ)
        self.team_games = Counter()
        for g in games:
            for side in ("blue", "red"):
                t = g[side]["name"]
                won = g["winner"] == side
                for key, table in ((t, self.team), ((t, side), self.team_side)):
                    table[key][0] += 1
                    table[key][1] += won
                for c in g[side]["picks"]:
                    self.champ[c][0] += 1
                    self.champ[c][1] += won
                    self.team_champ[(t, c)][0] += 1
                    self.team_champ[(t, c)][1] += won
        self.pairs = PairTables(games)

    # shrunk estimates
    def p_blue_side(self) -> float:
        return shrink(self.blue_wins, self.n_games, 0.5, K_SIDE)

    def p_team(self, team: str) -> float:
        n, w = self.team.get(team, (0, 0))
        return shrink(w, n, 0.5, K_TEAM)

    def p_champ(self, c: str) -> float:
        n, w = self.champ.get(c, (0, 0))
        return shrink(w, n, 0.5, K_CHAMP)

    def p_team_champ(self, team: str, c: str) -> float:
        n, w = self.team_champ.get((team, c), (0, 0))
        return shrink(w, n, self.p_team(team), K_TEAM_CHAMP)

    def syn_term(self, a: str, b: str) -> tuple[float, int, int]:
        n, w = self.pairs.synergy(a, b)
        exp = (self.p_champ(a) + self.p_champ(b)) / 2
        return logit(shrink(w, n, exp, K_PAIR)) - logit(exp), n, w

    def ctr_term(self, a: str, b: str) -> tuple[float, int, int]:
        n, w = self.pairs.counter(a, b)
        exp = 0.5 + (self.p_champ(a) - self.p_champ(b)) / 2
        return logit(shrink(w, n, exp, K_PAIR)) - logit(exp), n, w

    # component helpers (from the perspective of team on picks vs enemy)
    def champ_parts(self, team: str, c: str, allies: list[str], enemies: list[str], w: dict | None = None) -> dict:
        w = w or REC_W
        n_c, w_c = self.champ.get(c, (0, 0))
        n_tc, w_tc = self.team_champ.get((team, c), (0, 0))
        syn = [(a, *self.syn_term(c, a)) for a in allies if a != c]
        ctr = [(e, *self.ctr_term(c, e)) for e in enemies]
        return {
            "champ": w["champ"] * logit(self.p_champ(c)), "champ_ev": (w_c, n_c),
            "comfort": w["comfort"] * (logit(self.p_team_champ(team, c)) - logit(self.p_team(team))),
            "comfort_ev": (w_tc, n_tc),
            "synergy": w["synergy"] * sum(s[1] for s in syn), "synergy_ev": syn,
            "counter": w["counter"] * sum(s[1] for s in ctr), "counter_ev": ctr,
        }

    def edge(self, blue_team: str, red_team: str, blue_picks: list[str], red_picks: list[str]) -> dict:
        comps = []
        side_l = logit(self.p_blue_side())
        comps.append({"key": "side", "label": "Side baseline", "logit": side_l,
                      "detail": f"Blue side won {frac(self.blue_wins, self.n_games)} of all games in the dataset",
                      "n": self.n_games})
        bt, rt = self.team.get(blue_team, (0, 0)), self.team.get(red_team, (0, 0))
        team_l = EDGE_W["team"] * (logit(self.p_team(blue_team)) - logit(self.p_team(red_team)))
        comps.append({"key": "team", "label": "Team strength (overall win rate, shrunk)", "logit": team_l,
                      "detail": f"{blue_team} {frac(bt[1], bt[0])} vs {red_team} {frac(rt[1], rt[0])}",
                      "n": bt[0] + rt[0]})
        agg = {"champ": 0.0, "comfort": 0.0, "synergy": 0.0, "counter": 0.0}
        details = {k: [] for k in agg}
        for side, team, picks, enemies, sign in (("blue", blue_team, blue_picks, red_picks, 1),
                                                 ("red", red_team, red_picks, blue_picks, -1)):
            for i, c in enumerate(picks):
                parts = self.champ_parts(team, c, picks[:i], [], EDGE_W)
                agg["champ"] += sign * parts["champ"]
                agg["comfort"] += sign * parts["comfort"]
                w, n = parts["champ_ev"]
                details["champ"].append(f"{c} {frac(w, n)}")
                w, n = parts["comfort_ev"]
                if n:
                    details["comfort"].append(f"{team} on {c}: {frac(w, n)}")
            for a, b in combinations(picks, 2):
                t, n, w = self.syn_term(a, b)
                agg["synergy"] += sign * EDGE_W["synergy"] * t
                if n >= MIN_PAIR_N:
                    details["synergy"].append(f"{a}+{b} {frac(w, n)}")
        for b in blue_picks:
            for r in red_picks:
                t, n, w = self.ctr_term(b, r)
                agg["counter"] += EDGE_W["counter"] * t
                if n >= MIN_PAIR_N:
                    details["counter"].append(f"{b} vs {r}: {frac(w, n)} for {b}")
        labels = {"champ": "Champion meta win rates", "comfort": "Team comfort on picks",
                  "synergy": "Ally synergy pairs", "counter": "Lane / matchup counters"}
        for k in ("champ", "comfort", "synergy", "counter"):
            comps.append({"key": k, "label": labels[k], "logit": agg[k],
                          "detail": "; ".join(details[k][:6]) or "no picks yet / no qualifying samples",
                          "n": len(details[k])})
        total = sum(c["logit"] for c in comps)
        p = min(max(sigmoid(total), 0.03), 0.97)
        for c in comps:
            c["logit"] = round(c["logit"], 3)
            c["points"] = round(25 * c["logit"], 1)  # approx. win-% points near 50%
            c["favours"] = "blue" if c["logit"] > 0.005 else ("red" if c["logit"] < -0.005 else "even")
        return {"p_blue": round(p, 4), "p_red": round(1 - p, 4), "logit": round(total, 3), "components": comps,
                "favoured": "blue" if p > 0.5 else ("red" if p < 0.5 else "even"),
                "note": "Additive logit model with Bayesian shrinkage; heuristic estimate, see METHODOLOGY.md"}


# ---------------------------------------------------------------- analytics
class Analytics:
    def __init__(self, games: list[dict], source: str = "grid", info: dict | None = None):
        self.games = sorted(games, key=lambda g: (g.get("date") or "", g["series_id"], g["game_number"]))
        self.source = source
        self.info = info or {}
        self.model = DraftModel(self.games)
        self.champions = sorted({c for g in self.games for s in ("blue", "red")
                                 for c in g[s]["picks"] + g[s]["bans"]})
        tc = Counter()
        for g in self.games:
            tc[g["blue"]["name"]] += 1
            tc[g["red"]["name"]] += 1
        self.team_games = tc
        self.teams = sorted(tc)
        self.tournaments = sorted({g["tournament"] for g in self.games if g["tournament"]})
        self.patches = sorted({g["patch"] for g in self.games if g["patch"]},
                              key=lambda p: [int(x) if x.isdigit() else x for x in p.split(".")])

    # ---------- basics
    def resolve_team(self, name: str | None) -> str | None:
        if not name:
            return None
        if name in self.team_games:
            return name
        low = name.lower()
        for t in self.teams:
            if t.lower() == low:
                return t
        for t in self.teams:
            if low in t.lower():
                return t
        return None

    def default_team(self, preferred: str = "Cloud9 Kia") -> str:
        return self.resolve_team(preferred) or self.team_games.most_common(1)[0][0]

    def default_opponent(self, team: str) -> str:
        opp = Counter()
        for g in self.games:
            if g["blue"]["name"] == team:
                opp[g["red"]["name"]] += 1
            elif g["red"]["name"] == team:
                opp[g["blue"]["name"]] += 1
        return opp.most_common(1)[0][0] if opp else next(t for t in self.teams if t != team)

    def filter(self, team: str | None = None, side: str | None = None, game: str | None = None,
               tournament: str | None = None, patch: str | None = None, opponent: str | None = None) -> list[dict]:
        out = []
        for g in self.games:
            if tournament and tournament != "all" and g["tournament"] != tournament:
                continue
            if patch and patch != "all" and g["patch"] != patch:
                continue
            if not game_matches(g, game):
                continue
            if team:
                s = "blue" if g["blue"]["name"] == team else ("red" if g["red"]["name"] == team else None)
                if s is None or (side and side != "all" and s != side):
                    continue
                if opponent and g[other(s)]["name"] != opponent:
                    continue
            elif side and side != "all":
                pass  # side filter only meaningful for a team
            out.append(g)
        return out

    def overview(self) -> dict:
        g = self.games
        return {
            "source": self.source,
            "mode_label": "GRID Data Mode" if self.source == "grid" else "Demo Mode (synthetic data)",
            "series": len({x["series_id"] for x in g}),
            "games": len(g),
            "teams": len(self.teams),
            "champions": len(self.champions),
            "tournaments": len(self.tournaments),
            "patches": len(self.patches),
            "date_range": [g[0]["date"][:10], g[-1]["date"][:10]] if g else [None, None],
            "blue_side": rate(self.model.blue_wins, self.model.n_games),
            "game_numbers": dict(sorted(Counter(x["game_number"] for x in g).items())),
            "formats": dict(Counter(x.get("series_format") or "unknown" for x in g)),
            "parse_stats": self.info.get("stats"),
        }

    # ---------- champion meta
    def champion_meta(self, games: list[dict] | None = None, min_n: int = MIN_CHAMP_N) -> dict:
        games = self.games if games is None else games
        total_games = len(games)
        rec = defaultdict(lambda: {"picks": 0, "wins": 0, "bans": 0, "blue_picks": 0, "blue_wins": 0,
                                   "red_picks": 0, "red_wins": 0, "g1_picks": 0, "late_picks": 0})
        for g in games:
            for side in ("blue", "red"):
                won = g["winner"] == side
                for c in g[side]["picks"]:
                    r = rec[c]
                    r["picks"] += 1
                    r["wins"] += won
                    r[f"{side}_picks"] += 1
                    r[f"{side}_wins"] += won
                    r["g1_picks" if g["game_number"] == 1 else "late_picks"] += 1
                for c in g[side]["bans"]:
                    rec[c]["bans"] += 1
        g1 = sum(1 for g in games if g["game_number"] == 1)
        late = total_games - g1
        rows = []
        for c, r in rec.items():
            rows.append({
                "champion": c, "picks": r["picks"], "bans": r["bans"],
                "presence": round((r["picks"] + r["bans"]) / total_games, 4) if total_games else None,
                "pick_rate": round(r["picks"] / total_games, 4) if total_games else None,
                "ban_rate": round(r["bans"] / total_games, 4) if total_games else None,
                "win_rate": rate(r["wins"], r["picks"], min_n),
                "blue": rate(r["blue_wins"], r["blue_picks"], min_n),
                "red": rate(r["red_wins"], r["red_picks"], min_n),
                "blue_share": round(r["blue_picks"] / r["picks"], 4) if r["picks"] else None,
                "g1_pick_rate": round(r["g1_picks"] / g1, 4) if g1 else None,
                "late_pick_rate": round(r["late_picks"] / late, 4) if late else None,
            })
        rows.sort(key=lambda x: (-(x["presence"] or 0), x["champion"]))
        return {"games": total_games, "min_n": min_n, "champions": rows}

    def pairs(self, champion: str | None = None, games: list[dict] | None = None, min_n: int = MIN_PAIR_N,
              top: int = 10) -> dict:
        pt = self.model.pairs if games is None else PairTables(games)
        m = self.model
        syn, ctr = [], []
        for (a, b), (n, w) in pt.syn.items():
            if n < min_n or (champion and champion not in (a, b)):
                continue
            exp = (m.p_champ(a) + m.p_champ(b)) / 2
            syn.append({"a": a, "b": b, "n": n, "wins": w, "win_rate": round(w / n, 4),
                        "expected": round(exp, 4), "lift": round(w / n - exp, 4), "ci95": list(wilson(w, n))})
        for (a, b), (n, w) in pt.ctr.items():
            if n < min_n or (champion and a != champion) or (not champion and a > b):
                continue
            ctr.append({"champion": a, "vs": b, "n": n, "wins": w, "win_rate": round(w / n, 4),
                        "ci95": list(wilson(w, n))})
        # Rank by the conservative end of the 95% Wilson interval so tiny samples cannot top the list.
        syn.sort(key=lambda x: (-(x["ci95"][0] - x["expected"]), -x["n"]))
        ctr.sort(key=lambda x: (-abs(x["win_rate"] - 0.5) * math.sqrt(x["n"]), -x["n"]))
        best_ctr = sorted(ctr, key=lambda x: (-x["ci95"][0], -x["n"]))[:top] if champion else ctr[:top]
        worst_ctr = sorted(ctr, key=lambda x: (x["ci95"][1], -x["n"]))[:top] if champion else []
        return {"champion": champion, "min_n": min_n, "ranking": "Wilson 95% bound (conservative)",
                "synergies": syn[:top],
                "anti_synergies": sorted(syn, key=lambda x: (x["ci95"][1] - x["expected"], -x["n"]))[:top],
                "counters": best_ctr, "countered_by": worst_ctr}

    # ---------- team report
    def team_report(self, team: str, side: str | None = None, game: str | None = None,
                    tournament: str | None = None, patch: str | None = None) -> dict:
        games = self.filter(team, side, game, tournament, patch)
        n = len(games)
        wins = 0
        by_side = {"blue": [0, 0], "red": [0, 0]}
        by_num = defaultdict(lambda: [0, 0])
        picks, pick_wins, bans_by, bans_vs = Counter(), Counter(), Counter(), Counter()
        ban_p1 = Counter()
        b1, r5, red_first = Counter(), Counter(), Counter()
        b1_n = r5_n = 0
        players = defaultdict(Counter)
        player_wins = defaultdict(Counter)
        opp = Counter()
        recent = []
        for g in games:
            s = "blue" if g["blue"]["name"] == team else "red"
            us, them = g[s], g[other(s)]
            won = g["winner"] == s
            wins += won
            by_side[s][0] += 1
            by_side[s][1] += won
            by_num[g["game_number"]][0] += 1
            by_num[g["game_number"]][1] += won
            opp[them["name"]] += 1
            for c in us["picks"]:
                picks[c] += 1
                pick_wins[c] += won
            bans_by.update(us["bans"])
            bans_vs.update(them["bans"])
            ban_p1.update(us["bans"][:3])
            if s == "blue" and us["picks"]:
                b1[us["picks"][0]] += 1
                b1_n += 1
            if s == "red" and len(us["picks"]) == 5:
                r5[us["picks"][4]] += 1
                r5_n += 1
                red_first.update(us["picks"][:2])
            for p in us["players"]:
                if p.get("name") and p.get("champion"):
                    players[p["name"]][p["champion"]] += 1
                    player_wins[p["name"]][p["champion"]] += won
            recent.append({"date": g["date"][:10], "opponent": them["name"], "side": s, "game": g["game_number"],
                           "won": won, "picks": us["picks"], "tournament": g["tournament"]})
        series = defaultdict(lambda: {"games": 0, "wins": 0, "unique": set()})
        for g in self.filter(team, None, None, tournament, patch):
            s = "blue" if g["blue"]["name"] == team else "red"
            rec = series[g["series_id"]]
            rec["games"] += 1
            rec["wins"] += g["winner"] == s
            rec["unique"].update(g[s]["picks"])
        s_won = sum(1 for r in series.values() if r["wins"] * 2 > r["games"])
        deep = [r for r in series.values() if r["games"] >= 3]
        g1 = by_num.get(1, [0, 0])
        late = [sum(by_num[k][0] for k in by_num if k >= 2), sum(by_num[k][1] for k in by_num if k >= 2)]
        top_total = sum(picks.values())
        top5 = sum(v for _, v in picks.most_common(5))

        def ranked(counter: Counter, denom: int, winsc: Counter | None = None, k: int = 12) -> list[dict]:
            out = []
            for champ, v in counter.most_common(k):
                row = {"champion": champ, "n": v, "share": round(v / denom, 4) if denom else None}
                if winsc is not None:
                    row["win_rate"] = rate(winsc[champ], v, MIN_TEAM_CHAMP_N)
                out.append(row)
            return out

        player_rows = []
        for p, cnt in players.items():
            total = sum(cnt.values())
            if total < max(3, n // 10):
                continue  # substitutes with a handful of games are hidden from the main view
            player_rows.append({"player": p, "games": total, "unique": len(cnt),
                                "champions": [{"champion": c, "n": v, "wins": player_wins[p][c]}
                                              for c, v in cnt.most_common(8)]})
        player_rows.sort(key=lambda x: -x["games"])
        return {
            "team": team,
            "filters": {"side": side or "all", "game": game or "all", "tournament": tournament or "all",
                        "patch": patch or "all"},
            "games": n,
            "record": rate(wins, n),
            "by_side": {k: rate(v[1], v[0]) for k, v in by_side.items()},
            "by_game_number": {str(k): rate(v[1], v[0]) for k, v in sorted(by_num.items())},
            "game1_vs_late": {"game1": rate(g1[1], g1[0]), "games_2_plus": rate(late[1], late[0])},
            "series": {"n": len(series), "won": s_won,
                       "avg_unique_champs": round(sum(len(r["unique"]) for r in series.values()) / len(series), 2)
                       if series else None,
                       "deep_series_n": len(deep),
                       "deep_series_avg_unique": round(sum(len(r["unique"]) for r in deep) / len(deep), 2)
                       if deep else None},
            "pool": {"unique_champions": len(picks), "comfort_pool": sum(1 for v in picks.values() if v >= 3),
                     "top5_share": round(top5 / top_total, 4) if top_total else None, "total_picks": top_total},
            "top_picks": ranked(picks, n, pick_wins),
            "bans_by_team": ranked(bans_by, n),
            "ban_phase1_priorities": ranked(ban_p1, n, k=8),
            "bans_against": ranked(bans_vs, n),
            "first_picks_blue_b1": ranked(b1, b1_n, k=8),
            "red_first_rotation_r1_r2": ranked(red_first, r5_n, k=8),
            "counter_picks_red_r5": ranked(r5, r5_n, k=8),
            "b1_n": b1_n, "r5_n": r5_n,
            "players": player_rows,
            "opponents": [{"team": t, "games": v} for t, v in opp.most_common(10)],
            "recent": recent[-10:][::-1],
        }

    def head_to_head(self, team: str, opponent: str, **flt) -> dict:
        games = self.filter(team, None, None, flt.get("tournament"), flt.get("patch"), opponent)
        w = sum(1 for g in games if g[("blue" if g["blue"]["name"] == team else "red")]["won"])
        return {"games": len(games), "record": rate(w, len(games), 3),
                "series": len({g["series_id"] for g in games}),
                "list": [{"date": g["date"][:10], "tournament": g["tournament"], "game": g["game_number"],
                          "side": "blue" if g["blue"]["name"] == team else "red",
                          "won": g[("blue" if g["blue"]["name"] == team else "red")]["won"]} for g in games][-12:][::-1]}

    # ---------- coach cards
    def coach_cards(self, team: str, opponent: str, tournament: str | None = None,
                    patch: str | None = None) -> dict:
        team_rep = self.team_report(team, tournament=tournament, patch=patch)
        opp_rep = self.team_report(opponent, tournament=tournament, patch=patch)
        h2h = self.head_to_head(team, opponent, tournament=tournament, patch=patch)
        cards = []
        o_n = opp_rep["games"]
        t_picks = {r["champion"]: r for r in team_rep["top_picks"]}

        # 1. Target bans
        cand = []
        for r in opp_rep["top_picks"]:
            wr = r["win_rate"]
            score = r["n"] / max(o_n, 1) * (0.5 + shrink(wr["wins"], wr["n"], 0.5, 4))
            cand.append((score, r))
        cand.sort(key=lambda x: -x[0])
        ev = []
        for _, r in cand[:3]:
            wr = r["win_rate"]
            ev.append({"text": f"Ban {r['champion']}: {opponent} picked it in {r['n']}/{o_n} games "
                               f"({pct(r['share'])}) and won {frac(wr['wins'], wr['n'])}.",
                       "n": r["n"], "low_sample": r["n"] < MIN_TEAM_CHAMP_N, "champion": r["champion"]})
        # Ban impact: opponent win rate when the champion was banned against them vs when it was open.
        o_games = self.filter(opponent, None, None, tournament, patch)
        for e in ev:
            c = e["champion"]
            banned = [g for g in o_games if c in g[other("blue" if g["blue"]["name"] == opponent else "red")]["bans"]]
            open_ = [g for g in o_games if g not in banned]
            def wins(gs):
                return sum(1 for g in gs if g[("blue" if g["blue"]["name"] == opponent else "red")]["won"])
            wb, wo = wins(banned), wins(open_)
            if banned:
                e["text"] += (f" When {c} was banned against them they won {frac(wb, len(banned))}; "
                              f"otherwise {frac(wo, len(open_))}.")
        cards.append({"id": "target-bans", "category": "Bans", "title": f"Target bans vs {opponent}",
                      "headline": ("Ban " + ", ".join(e["champion"] for e in ev)) if ev else "Not enough data",
                      "evidence": ev, "n": o_n})

        # 2. Side selection
        def sw(rep, s):
            r = rep["by_side"][s]
            return shrink(r["wins"], r["n"], rep["record"]["rate"] or 0.5, 6), r
        tb, tb_r = sw(team_rep, "blue")
        tr, tr_r = sw(team_rep, "red")
        ob, ob_r = sw(opp_rep, "blue")
        orr, or_r = sw(opp_rep, "red")
        blue_edge = (tb - orr)
        red_edge = (tr - ob)
        pick = "blue" if blue_edge >= red_edge else "red"
        gb = self.overview()["blue_side"]
        cards.append({"id": "side", "category": "Side", "title": "Side selection",
                      "headline": f"Take {pick.upper()} side",
                      "evidence": [
                          {"text": f"{team} on Blue: {frac(tb_r['wins'], tb_r['n'])}; on Red: {frac(tr_r['wins'], tr_r['n'])}.",
                           "n": tb_r["n"] + tr_r["n"]},
                          {"text": f"{opponent} on Blue: {frac(ob_r['wins'], ob_r['n'])}; on Red: {frac(or_r['wins'], or_r['n'])}.",
                           "n": ob_r["n"] + or_r["n"]},
                          {"text": f"Shrunk edge if {team} is Blue: {100 * blue_edge:+.1f} pts; if Red: {100 * red_edge:+.1f} pts. "
                                   f"League-wide Blue side: {frac(gb['wins'], gb['n'])}.", "n": gb["n"]},
                      ], "n": team_rep["games"] + o_n})

        # 3. Fearless fatigue / pool depth
        og1, ogl = opp_rep["game1_vs_late"]["game1"], opp_rep["game1_vs_late"]["games_2_plus"]
        tg1, tgl = team_rep["game1_vs_late"]["game1"], team_rep["game1_vs_late"]["games_2_plus"]
        drop = (og1["rate"] or 0) - (ogl["rate"] or 0)
        head = ("Drag the series long: their win rate falls after Game 1" if drop > 0.05 else
                "They hold up in later games; win Game 1 drafts" if drop < -0.05 else
                "No clear Game 1 vs later-game split; attack their comfort picks")
        cards.append({"id": "fearless", "category": "Fearless", "title": "Fearless fatigue & pool depth",
                      "headline": head,
                      "evidence": [
                          {"text": f"{opponent} Game 1: {frac(og1['wins'], og1['n'])}; Games 2+: {frac(ogl['wins'], ogl['n'])}.",
                           "n": og1["n"] + ogl["n"]},
                          {"text": f"{team} Game 1: {frac(tg1['wins'], tg1['n'])}; Games 2+: {frac(tgl['wins'], tgl['n'])}.",
                           "n": tg1["n"] + tgl["n"]},
                          {"text": f"{opponent} pool: {opp_rep['pool']['unique_champions']} champions, {opp_rep['pool']['comfort_pool']} played 3+ times; "
                                   f"top-5 picks = {pct(opp_rep['pool']['top5_share'])} of all {opp_rep['pool']['total_picks']} picks.",
                           "n": opp_rep["pool"]["total_picks"]},
                          {"text": f"{team} pool: {team_rep['pool']['unique_champions']} champions, {team_rep['pool']['comfort_pool']} played 3+ times; "
                                   f"top-5 = {pct(team_rep['pool']['top5_share'])}.", "n": team_rep["pool"]["total_picks"]},
                      ], "n": o_n})

        # 3b. How their draft shifts in deep Fearless games (Game 3-5)
        deep_rep = self.team_report(opponent, game="3+", tournament=tournament, patch=patch)
        g1 = self.team_report(opponent, game="1", tournament=tournament, patch=patch)
        g1_top = {r["champion"] for r in g1["top_picks"][:8]}
        deep_new = [r for r in deep_rep["top_picks"] if r["champion"] not in g1_top][:3]
        ev = []
        if deep_rep["games"]:
            dr = deep_rep["record"]
            ev.append({"text": f"{opponent} in Games 3-5: {frac(dr['wins'], dr['n'])} vs Game 1 {frac(g1['record']['wins'], g1['record']['n'])}.",
                       "n": deep_rep["games"] + g1["games"], "low_sample": deep_rep["games"] < 5})
            ev.append({"text": "Game 1 staples (locked later by Fearless): " +
                               ", ".join(f"{r['champion']} {r['n']}/{g1['games']}" for r in g1["top_picks"][:3]) + ".",
                       "n": g1["games"]})
            if deep_new:
                ev.append({"text": "Deep-game fallbacks they reach for: " +
                                   ", ".join(f"{r['champion']} {r['n']}/{deep_rep['games']}" for r in deep_new) + ".",
                           "n": deep_rep["games"], "low_sample": deep_rep["games"] < 5})
            if deep_rep["bans_by_team"]:
                ev.append({"text": "Their deep-game ban focus: " +
                                   ", ".join(f"{r['champion']} {r['n']}/{deep_rep['games']}" for r in deep_rep["bans_by_team"][:3]) + ".",
                           "n": deep_rep["games"]})
        cards.append({"id": "fearless-shift", "category": "Fearless", "title": "How their draft shifts in Games 3-5",
                      "headline": (f"Prepare answers to {deep_new[0]['champion']} for Games 3-5" if deep_new
                                   else "Not enough deep-series games") if deep_rep["games"] else "No Game 3-5 data",
                      "evidence": ev or [{"text": "No Game 3-5 games in this sample.", "n": 0, "low_sample": True}],
                      "n": deep_rep["games"]})

        # 4. Deny / steal comfort
        steal = []
        for r in opp_rep["top_picks"]:
            mine = t_picks.get(r["champion"])
            if mine and mine["n"] >= 2:
                steal.append((r["n"] + mine["n"], r, mine))
        steal.sort(key=lambda x: -x[0])
        ev = [{"text": f"Steal {r['champion']}: {opponent} {frac(r['win_rate']['wins'], r['n'])}, "
                       f"{team} {frac(m['win_rate']['wins'], m['n'])} on it.",
               "n": r["n"] + m["n"], "low_sample": m["n"] < MIN_TEAM_CHAMP_N, "champion": r["champion"]}
              for _, r, m in steal[:3]]
        if opp_rep["first_picks_blue_b1"]:
            fp = opp_rep["first_picks_blue_b1"][0]
            ev.append({"text": f"Their favourite B1 is {fp['champion']} ({fp['n']}/{opp_rep['b1_n']} Blue games). "
                               f"On Red, deny it with a ban or plan the answer.", "n": opp_rep["b1_n"]})
        cards.append({"id": "steal", "category": "Picks", "title": "Comfort picks to deny or steal",
                      "headline": ("First-pick " + steal[0][1]["champion"]) if steal else "Deny their B1 priority",
                      "evidence": ev, "n": o_n})

        # 5. Counter-pick watch
        ev = []
        for r in opp_rep["counter_picks_red_r5"][:3]:
            ev.append({"text": f"{opponent} last-picked (R5) {r['champion']} in {r['n']}/{opp_rep['r5_n']} Red games.",
                       "n": opp_rep["r5_n"], "champion": r["champion"]})
        for r in opp_rep["red_first_rotation_r1_r2"][:2]:
            ev.append({"text": f"Red first rotation (R1/R2) favourite: {r['champion']} ({r['n']}/{opp_rep['r5_n']}).",
                       "n": opp_rep["r5_n"]})
        cards.append({"id": "counter", "category": "Picks", "title": "Counter-pick (R5) watch",
                      "headline": "Hide your solo-lane counters until B4/B5" if ev else "Not enough Red-side data",
                      "evidence": ev, "n": opp_rep["r5_n"]})

        # 6. Expected bans vs us
        ev = [{"text": f"{r['champion']} is banned against {team} in {r['n']}/{team_rep['games']} games ({pct(r['share'])}).",
               "n": team_rep["games"], "champion": r["champion"]} for r in team_rep["bans_against"][:3]]
        ev += [{"text": f"{opponent}'s own phase-1 ban priority: {r['champion']} ({r['n']}/{o_n}).", "n": o_n}
               for r in opp_rep["ban_phase1_priorities"][:2]]
        cards.append({"id": "expected-bans", "category": "Bans", "title": f"Bans to expect from {opponent}",
                      "headline": "Prepare backups for " + ", ".join(r["champion"] for r in team_rep["bans_against"][:2])
                      if team_rep["bans_against"] else "No ban data", "evidence": ev, "n": team_rep["games"]})

        # 7. Player pool pressure
        shallow = sorted((p for p in opp_rep["players"] if p["games"] >= 5),
                         key=lambda p: p["unique"] / p["games"])[:2]
        ev = []
        for p in shallow:
            tops = ", ".join(f"{c['champion']} ({c['n']})" for c in p["champions"][:3])
            ev.append({"text": f"{p['player']}: {p['unique']} champions in {p['games']} games. Most played: {tops}.",
                       "n": p["games"]})
        cards.append({"id": "players", "category": "Fearless", "title": "Player pool pressure",
                      "headline": f"Target {shallow[0]['player']}'s pool" if shallow else "No player data",
                      "evidence": ev, "n": o_n})

        # 8. Head-to-head
        hr = h2h["record"]
        cards.append({"id": "h2h", "category": "History", "title": "Head-to-head",
                      "headline": f"{team} {hr['wins']}-{hr['n'] - hr['wins']} vs {opponent} in games"
                      if hr["n"] else "No previous meetings in the dataset",
                      "evidence": [{"text": f"{h2h['games']} games across {h2h['series']} series"
                                            + (" (small sample, treat as context only)." if hr["n"] < 5 else "."),
                                    "n": h2h["games"], "low_sample": hr["n"] < 5}], "n": h2h["games"]})
        return {"team": team, "opponent": opponent, "cards": cards, "head_to_head": h2h,
                "team_summary": {"games": team_rep["games"], "record": team_rep["record"], "by_side": team_rep["by_side"]},
                "opponent_summary": {"games": opp_rep["games"], "record": opp_rep["record"], "by_side": opp_rep["by_side"]}}

    # ---------- live draft assistant
    def _pick_value(self, team: str, opponent: str, c: str, allies: list[str], enemies: list[str],
                    fearless_left: bool) -> tuple[float, list[dict]]:
        m = self.model
        parts = m.champ_parts(team, c, allies, enemies)
        reasons = []
        score = 0.0
        w, n = parts["champ_ev"]
        score += parts["champ"]
        reasons.append({"key": "meta", "label": f"Meta WR {frac(w, n)}", "value": round(25 * parts["champ"], 1), "n": n,
                        "low_sample": n < MIN_CHAMP_N})
        w, n = parts["comfort_ev"]
        fam = W_FAMILIAR * min(n, 10) / 10 * 10
        score += parts["comfort"] + fam
        reasons.append({"key": "comfort", "label": f"{team} on it {frac(w, n)}" if n else f"{team} never played it",
                        "value": round(25 * (parts["comfort"] + fam), 1), "n": n, "low_sample": n < MIN_TEAM_CHAMP_N})
        if allies:
            best = max(parts["synergy_ev"], key=lambda x: abs(x[1]), default=None)
            score += parts["synergy"]
            lbl = f"Synergy w/ {best[0]} {frac(best[3], best[2])}" if best and best[2] else "Synergy: no shared games"
            reasons.append({"key": "synergy", "label": lbl, "value": round(25 * parts["synergy"], 1),
                            "n": best[2] if best else 0})
        if enemies:
            best = max(parts["counter_ev"], key=lambda x: abs(x[1]), default=None)
            score += parts["counter"]
            lbl = f"vs {best[0]} {frac(best[3], best[2])}" if best and best[2] else "Matchups: no samples"
            reasons.append({"key": "counter", "label": lbl, "value": round(25 * parts["counter"], 1),
                            "n": best[2] if best else 0})
        on, ow = m.team_champ.get((opponent, c), (0, 0))
        og = max(m.team.get(opponent, (0, 0))[0], 1)
        deny = W_DENY * on / og
        if on:
            score += deny
            reasons.append({"key": "deny", "label": f"Denies {opponent} ({on} picks, {ow}W)",
                            "value": round(25 * deny, 1), "n": on})
        if fearless_left:
            tn = m.team_champ.get((team, c), (0, 0))[0]
            tg = max(m.team.get(team, (0, 0))[0], 1)
            burn = W_FEARLESS * (on / og - tn / tg)
            score += burn
            if abs(burn) > 0.002:
                reasons.append({"key": "fearless", "label": "Fearless: burns their pool" if burn > 0
                                else "Fearless: spends your own comfort", "value": round(25 * burn, 1), "n": on + tn})
        return score, reasons

    def recommend(self, series: FearlessSeries, top: int = 8) -> dict:
        step = series.current_step()
        if step is None:
            return {"step": None, "recommendations": []}
        g = series.current
        side = step["side"]
        team, opponent = g.team_on(side), g.team_on(other(side))
        fearless_left = series.mode == "hard" and series.current_index + 1 < series.best_of
        unavailable = series.unavailable(side, step["type"])
        recs = []
        for c in self.champions:
            if c in unavailable:
                continue
            if step["type"] == "pick":
                score, reasons = self._pick_value(team, opponent, c, g.picks(side), g.picks(other(side)), fearless_left)
            else:
                # banning = removing the champion's value for the opponent (if they can still pick it)
                if c in series.unavailable(other(side), "pick"):
                    continue
                score, reasons = self._pick_value(opponent, team, c, g.picks(other(side)), g.picks(side), False)
                for r in reasons:
                    if r["key"] == "deny":
                        r["label"] = r["label"].replace("Denies", "Protects")
            recs.append({"champion": c, "score": round(score, 4), "edge_points": round(25 * score, 1),
                         "reasons": sorted(reasons, key=lambda item: -abs(item["value"]))[:4]})
        recs.sort(key=lambda item: -item["score"])
        return {"step": step, "team": team, "opponent": opponent, "recommendations": recs[:top],
                "explain": ("Ban value = how much this champion would be worth to " + opponent +
                            " (their comfort, meta win rate, synergy with their picks, matchups vs yours)")
                if step["type"] == "ban" else
                ("Pick value = meta win rate + " + team + " comfort + synergy with allies + matchups vs enemy "
                 "picks + denying " + opponent + "'s comfort (+ Fearless pool burn)")}

    def draft_state(self, series: FearlessSeries) -> dict:
        g = series.current
        step = series.current_step()
        return {
            "series": series.to_dict(),
            "step": step,
            "score": series.score(),
            "decided": series.is_decided(),
            "can_next_game": g.complete and len(series.games) < series.best_of and not series.is_decided(),
            "fearless_locked": series.all_fearless_locked(),
            "unavailable": {"blue_pick": sorted(series.unavailable("blue", "pick")),
                            "red_pick": sorted(series.unavailable("red", "pick")),
                            "ban": sorted(series.unavailable(step["side"] if step else "blue", "ban"))},
            "edge": self.model.edge(g.blue, g.red, g.picks("blue"), g.picks("red")),
            "assistant": self.recommend(series),
        }

    # ---------- validation of the model
    def backtest(self, train_frac: float = 0.75) -> dict:
        games = self.games
        cut = int(len(games) * train_frac)
        train, test = games[:cut], games[cut:]
        if not train or not test:
            return {"error": "not enough games"}
        model = DraftModel(train)
        side_p = model.p_blue_side()
        res = {"model": [0, 0.0, 0.0], "team_only": [0, 0.0, 0.0], "blue_side": [0, 0.0, 0.0]}
        for g in test:
            y = 1 if g["winner"] == "blue" else 0
            p_full = model.edge(g["blue"]["name"], g["red"]["name"], g["blue"]["picks"], g["red"]["picks"])["p_blue"]
            p_team = sigmoid(logit(side_p) + W_TEAM * (logit(model.p_team(g["blue"]["name"]))
                                                      - logit(model.p_team(g["red"]["name"]))))
            for k, p in (("model", p_full), ("team_only", p_team), ("blue_side", side_p)):
                res[k][0] += (p > 0.5) == (y == 1)
                res[k][1] += (p - y) ** 2
                res[k][2] += -(y * math.log(p) + (1 - y) * math.log(1 - p))
        n = len(test)
        return {"train_games": len(train), "test_games": n,
                "split": f"chronological: first {int(train_frac * 100)}% train, last {100 - int(train_frac * 100)}% test",
                "test_from": test[0]["date"][:10], "test_to": test[-1]["date"][:10],
                "results": {k: {"accuracy": round(v[0] / n, 4), "brier": round(v[1] / n, 4),
                                "log_loss": round(v[2] / n, 4)} for k, v in res.items()}}

    def aggregates(self) -> dict:
        """Compact summary for data/aggregates.json (git-ignored; derived from licensed data)."""
        return {"overview": self.overview(),
                "champion_meta_top40": self.champion_meta()["champions"][:40],
                "teams": [{"team": t, "games": self.team_games[t],
                           "record": self.team_report(t)["record"]} for t in self.teams],
                "backtest": self.backtest()}
