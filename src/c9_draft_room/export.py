"""Markdown / JSON scouting briefs for coaches."""
from __future__ import annotations

from .analytics import Analytics, pct


def _rows(rows, k=8, wr=False):
    out = []
    for r in rows[:k]:
        s = f"{r['champion']} {r['n']}"
        if wr and r.get("win_rate"):
            w = r["win_rate"]
            s += f" ({w['wins']}W, {pct(w['rate'])})"
        out.append(s)
    return ", ".join(out) or "-"


def scouting_brief(a: Analytics, team: str, opponent: str, **flt) -> dict:
    rep = a.team_report(opponent, **flt)
    own = a.team_report(team, **flt)
    cards = a.coach_cards(team, opponent, flt.get("tournament"), flt.get("patch"))
    return {"generated_by": "C9 Draft Room", "data_mode": a.overview()["mode_label"], "team": team,
            "opponent": opponent, "filters": rep["filters"], "opponent_report": rep, "team_report": own,
            "coach_cards": cards["cards"], "head_to_head": cards["head_to_head"]}


def scouting_markdown(a: Analytics, team: str, opponent: str, **flt) -> str:
    b = scouting_brief(a, team, opponent, **flt)
    o = b["opponent_report"]
    f = b["filters"]
    lines = [f"# Scouting brief: {team} vs {opponent}", "",
             f"*{b['data_mode']}* | filters: side={f['side']}, game={f['game']}, tournament={f['tournament']}, patch={f['patch']}",
             "", "## How to win (coach action cards)", ""]
    for c in b["coach_cards"]:
        lines.append(f"### {c['title']}: {c['headline']}")
        for e in c["evidence"]:
            flag = " _(low sample)_" if e.get("low_sample") else ""
            lines.append(f"- {e['text']} (n={e['n']}){flag}")
        lines.append("")
    r = o["record"]
    lines += [f"## {opponent} profile", "",
              f"- Record: {r['wins']}-{r['n'] - r['wins']} ({pct(r['rate'])}, n={r['n']})",
              f"- Blue: {o['by_side']['blue']['wins']}/{o['by_side']['blue']['n']} | Red: {o['by_side']['red']['wins']}/{o['by_side']['red']['n']}",
              f"- Game 1: {o['game1_vs_late']['game1']['wins']}/{o['game1_vs_late']['game1']['n']} | Games 2+: "
              f"{o['game1_vs_late']['games_2_plus']['wins']}/{o['game1_vs_late']['games_2_plus']['n']}",
              f"- Champion pool: {o['pool']['unique_champions']} unique, {o['pool']['comfort_pool']} with 3+ games, top-5 share {pct(o['pool']['top5_share'])}",
              f"- Top picks: {_rows(o['top_picks'], wr=True)}",
              f"- Bans by {opponent}: {_rows(o['bans_by_team'])}",
              f"- Bans against {opponent}: {_rows(o['bans_against'])}",
              f"- B1 first picks (n={o['b1_n']}): {_rows(o['first_picks_blue_b1'])}",
              f"- R5 counter-picks (n={o['r5_n']}): {_rows(o['counter_picks_red_r5'])}", "", "### Player pools", ""]
    for p in o["players"]:
        champs = ", ".join(f"{c['champion']} {c['n']}" for c in p["champions"][:6])
        lines.append(f"- **{p['player']}**: {p['unique']} champions in {p['games']} games: {champs}")
    lines += ["", "---", "Numbers are counts from the selected sample; n = sample size. "
              "Match data provided by GRID; not endorsed by Riot Games."]
    return "\n".join(lines) + "\n"
