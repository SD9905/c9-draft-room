# AI Showcase: How JetBrains PyCharm and AI Built C9 Draft Room

*Submission write-up for the **Best AI-Powered Workflow Story** bonus category (Cloud9 x JetBrains: Sky's The Limit Hackathon 2026).*

## The Problem

Cloud9 Kia coaches prepare drafts in spreadsheets across hundreds of pro series. Our goal was to build a $0-cost, local-first League of Legends scouting and Fearless Draft management tool on top of the 745 official GRID LoL series — with real sample sizes on every insight, an honest win-probability model, and strict compliance with the GRID data license.

## How AI Accelerated the Build

1. **License-first architecture.** Before writing any analytics code, an AI coding agent read `LICENSE.md` and `AGENTS.md` in `stl-hackathon-2026-grid-starter` and enforced three hard constraints from day one: keep the GRID clone strictly outside the project repo, write all derived caches (`data/grid_games.json`, `data/aggregates.json`) to a git-ignored directory, and include a deterministic synthetic **Demo Mode** so judges can run the public repository out of the box.
2. **Fast GRID schema discovery.** Rather than decompressing 356 MB of `.jsonl.zst` feeds to disk, the agent sampled the first and last envelopes of a single series, confirmed that the final `includesFullState: true` event carries complete `draftActions`, and wrote a streaming parser that JSON-decodes only full-state lines. All 745 series parse in ~9 seconds across 8 cores (727 valid series, 1,695 games; 18 invalid series excluded per GRID's `valid` flag).
3. **Test-first Fearless Draft engine.** The 20-step tournament pick/ban sequence and Hard/Soft Fearless locking rules were implemented in pure Python (`src/c9_draft_room/draft.py`) with 13 unit tests (including a full 50-pick Bo5 without repeats and Soft Fearless asymmetry) before building the UI.
4. **Honest model evaluation.** The first explainable win-probability model overfit on a chronological holdout (performing worse than a team-strength-only baseline). Rather than hiding that result, we tuned weights on a chronological validation slice (games 55–75%), evaluated once on the untouched last 424 games (57.5% accuracy, 0.6818 log loss vs 59.0% / 0.6810 team-only), kept draft term weights conservative, and surfaced the full backtest inside the app's **Method & Data** tab.
5. **End-to-end automated verification.** We paired `pytest` (44 tests covering rules, statistics, HTTP API, Demo Mode, and real GRID data) with headless Playwright verification to catch frontend issues (such as an escaped script closing tag) and script a reproducible `#draft/demo` Bo3 Fearless walkthrough.

## How JetBrains PyCharm Was Used

We used **JetBrains PyCharm 2026.3.2 (build PY-263.9005.85, free core)** for project configuration and static code inspection across Python, JavaScript, and HTML:

1. **Ready-to-run IDE project setup (`.idea/runConfigurations/`):**
   - `Run_C9_Draft_Room.xml`: launches `python -m c9_draft_room` with `PYTHONPATH=src` and `GRID_DATA_DIR=$PROJECT_DIR$/../stl-hackathon-2026-grid-starter`.
   - `All_tests.xml`: runs the full `pytest` suite via PyCharm's test runner.
2. **Real PyCharm static inspection (`bin/inspect.sh` with the Default profile):**
   Running PyCharm 2026.3.2's offline inspector across `src/` (13 Python/HTML/CSS/JS files) and `tests/` (6 test modules) surfaced **20 concrete, actionable warnings** that we fixed cleanly:

| PyCharm Inspection | Location | Finding & Fix |
|---|---|---|
| `PyUnusedImportsInspection` (3) | `analytics.py`, `demo.py`, `test_analytics.py` | Removed unused `DRAFT_SEQUENCE` and `Analytics` imports. |
| `PyShadowingNamesInspection` (5) | `ingest.py`, `analytics.py` | Renamed lambda and inner-loop variables (`gm`, `act`, `champ`, `item`) that shadowed outer-scope names. |
| `PyPep8NamingInspection` (7) | `analytics.py`, `tests/conftest.py` | Renamed uppercase local variables (`N`, `T`, `O`, `D`, `A`, `B`, `C`) to lowercase PEP 8 names (`total_games`, `team_rep`, `opp_rep`, `deep_rep`, `comp_a/b/c`). |
| `PyUnusedLocalVariableInspection` (1) | `tests/test_draft.py` | Removed unused assignment to `i` after the final `fill()` call. |
| `PyUnusedParameterInspection` (1) | `tests/test_api.py` | Removed unused `demo` fixture parameter from `test_draft_state_flow`. |
| `HtmlFormInputWithoutLabel` (2) | `static/index.html` | Added `aria-label` attributes to the Draft and Meta search inputs for accessibility. |
| `JSUnusedAssignment` (1) | `static/app.js` | Removed redundant `= {}` initializer in `exportBrief()`. |

3. **Post-fix verification:**
   - Re-ran PyCharm 2026.3.2 inspection on `tests/` → **0 warnings** (down from 6).
   - Re-ran PyCharm 2026.3.2 inspection on `src/` → **0** unused-import, name-shadowing, PEP 8 naming, HTML form-label, and JS unused-assignment warnings (down from 14).
   - Re-ran `pytest -q` against the real GRID corpus → **44/44 passed**.

## Tools Used

| Tool | Role |
|---|---|
| **JetBrains PyCharm 2026.3.2** (`PY-263.9005.85`) | Project run/test configurations (`.idea/runConfigurations/`), static code inspection across Python/HTML/JS (`bin/inspect.sh`), code quality verification |
| **AI Coding Agent** | GRID license compliance design, streaming zstd parser, analytics & Fearless engine, FastAPI + vanilla JS app, test suite, and documentation |
| **FastAPI, uvicorn, zstandard, pytest, Playwright, FFmpeg** | Open-source $0 runtime, automated tests, visual verification, and demo video capture |
