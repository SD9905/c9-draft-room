# C9 Draft Room

**Fearless Draft organizer + opponent scouting for League of Legends coaches.**
Built for the *Cloud9 x JetBrains: Sky's The Limit Hackathon 2026*, **Category 2: League of Legends Macro Scouting & Draft Management**.

C9 Draft Room replaces the pre-match pick/ban spreadsheet with one fast, local web app for the Cloud9 Kia coaching staff:

| View | What a coach gets |
|---|---|
| **Scouting** | Any team's pick/ban priorities, side split, Game 1 vs Games 2-5 win rates, B1 first picks, R5 counter-picks, phase-1 ban priorities, player champion pools and Fearless depth. Filters: side, game number (G1 ... G5, 2+, 3+), tournament, patch. One-click **Markdown / JSON brief export**. |
| **How to Win** | Automatic **coach action cards** for any matchup (default: Cloud9 Kia vs their most frequent opponent): target bans (with win rate when that champion was banned vs open), side choice, Fearless fatigue, how the opponent's draft shifts in Games 3-5, comfort picks to steal, R5 counter-pick watch, bans to expect, player pool pressure, head-to-head. **Every line cites its numbers and sample size (n).** |
| **Fearless Draft** | Full Bo1/Bo3/Bo5 simulator with the real 20-step tournament order, **Hard Fearless** (default), **Soft Fearless** or standard rules. Champions picked in earlier games are locked and shown as unavailable. A live **Coach Assistant** ranks bans/picks for the active turn, and an explainable **Draft Edge** shows the win estimate term by term. Auto-Step / Auto-Draft Game / Undo / Reset Game / Next Game in Series let you run a whole Bo5 in about 30 seconds. |
| **Meta Explorer** | Presence, pick %, ban %, win rate with 95% Wilson interval, Blue/Red split, Game 1 vs Games 2+ pick rates, and best synergies / matchups per champion (minimum-sample thresholds, ranked conservatively). |
| **Method & Data** | Dataset coverage, parse statistics and an honest chronological backtest of the Draft Edge model. |

![Scouting dashboard](docs/screenshots/01_scouting_dashboard.png)
![How to Win cards](docs/screenshots/02_how_to_win_cards.png)
![Fearless Draft simulator](docs/screenshots/03_fearless_draft_simulator.png)

## Run it (one command)

Requirements: Python 3.10+. No API keys, no paid services, no internet needed at runtime.

```bash
pip install -r requirements.txt
PYTHONPATH=src python -m c9_draft_room            # http://127.0.0.1:8000
```

Or `pip install -e .` and run `c9-draft-room`. Without GRID data the app starts in **Demo Mode** (synthetic data generated in code, clearly labelled in the header), so anyone can try it immediately.

## Use the official GRID data (GRID Data Mode)

The GRID data is licensed to hackathon participants only and is **not** in this repository. Clone it *next to* this project, never inside it:

```
hackathon/
├── stl-hackathon-2026-grid-starter/   <- GRID data repo (never commit it)
└── c9-draft-room/                     <- this repo
```

```bash
git clone https://github.com/cloud9esports/stl-hackathon-2026-grid-starter ../stl-hackathon-2026-grid-starter
python scripts/ingest_grid.py                     # or: GRID_DATA_DIR=/path/to/clone python scripts/ingest_grid.py
PYTHONPATH=src python -m c9_draft_room            # header now shows "GRID Data Mode"
```

`scripts/ingest_grid.py` streams all 745 LoL series (about 10 s on 8 cores) and writes `data/grid_games.json` and `data/aggregates.json`. Both are derived from licensed data, so `data/` is git-ignored. If no cache exists but `GRID_DATA_DIR` points at a clone, the server ingests on first start. Force a mode with `C9DR_MODE=demo|grid` or `--demo`.

**What the parser found in the official data:** 745 series files. 727 are valid; 18 end with GRID's `valid: false` flag and are excluded. That leaves 1,695 games (G1 727, G2 555, G3 307, G4 76, G5 30), 44 teams, 156 champions, 20 events and 28 patches, from 2025-01-15 to 2026-10-13. 1,442 games follow the exact 20-step order; the rest have feed-ordering quirks or skipped bans and are still used (picks are ordered per side). Blue side won 892/1,695 (52.6%). Cloud9 Kia: 142 games, 90-52.

## Architecture

```
GRID .jsonl.zst (local clone, read-only)
   └─ src/c9_draft_room/ingest.py      stream lines, parse only full-state events, keep each session's last state,
                                       drop invalid series, normalise drafts -> data/grid_games.json (git-ignored)
src/c9_draft_room/analytics.py         team reports, champion meta, synergy/counter tables, coach cards,
                                       explainable Draft Edge model, draft assistant, backtest
src/c9_draft_room/draft.py             20-step sequence + FearlessSeries (hard / soft / off), pure Python, fully tested
src/c9_draft_room/demo.py              deterministic synthetic league (Demo Mode)
src/c9_draft_room/server.py            FastAPI: /api/* JSON + static SPA on one port
src/c9_draft_room/static/              vanilla HTML/CSS/JS (no build step, no external assets)
```

API: `GET /api/meta`, `/api/teams`, `/api/team/{team}`, `/api/champions`, `/api/pairs`, `/api/matchup`, `/api/backtest`, `/api/export/scouting?format=md|json`, `POST /api/draft/state` (stateless: the client sends the whole series and the server validates every action with the Fearless rules, then returns locks, the next step, recommendations and the edge). Interactive docs at `/docs`.

## Tests

```bash
pip install pytest httpx
GRID_DATA_DIR=../stl-hackathon-2026-grid-starter python -m pytest -q
```

44 tests: draft order, Hard and Soft Fearless locking across a full Bo5, series limits, replay validation, statistics on a hand-built dataset with known answers, small-sample edge cases, every HTTP endpoint (including illegal Fearless picks returning 400), the demo generator, and real GRID parsing. The GRID tests skip automatically when the data is not present.

## JetBrains tools

Built and verified with **JetBrains PyCharm 2026.3.2** (build `PY-263.9005.85`, free core). Includes ready-to-use run configurations (`.idea/runConfigurations/Run_C9_Draft_Room.xml` and `All_tests.xml`) and passed PyCharm's static code inspection across Python, HTML, and JavaScript after fixing 20 inspection findings — see [AI_SHOWCASE.md](AI_SHOWCASE.md) for the full breakdown.

## Licence and data notice

Code: [MIT](LICENSE). The GRID data (series files © GRID eSports GmbH and Riot Games, Inc.; metadata © Cloud9 Esports, Inc.) is proprietary, is not included, and may only be used under its own LICENSE.md, for this hackathon. Champion badges are original initials, not Riot artwork. League of Legends is a trademark of Riot Games, Inc. This project is not endorsed by Riot Games, Cloud9, GRID or JetBrains.
