# AI Showcase: how AI and JetBrains tools built C9 Draft Room

*Bonus entry draft for "Best AI-Powered Workflow Story". Sections marked ✍️ must be completed by Sara with her own genuine JetBrains IDE work before submission.*

## The problem we gave the AI

"Cloud9 Kia coaches prep drafts in spreadsheets. Build a tool that reads 745 official GRID LoL series, explains opponent tendencies with real sample sizes, and simulates Fearless Draft series, at $0 and without breaking the data licence."

## How AI accelerated the build

1. **Reading the licence before the code.** An AI agent first read the GRID `LICENSE.md` and the starter repo's `AGENTS.md`, then turned them into design constraints: data stays in a separate clone, the derived caches go to a git-ignored `data/` folder, and there is a synthetic Demo Mode so the public repo runs without licensed data.
2. **Schema discovery without drowning.** The AI sampled only the first and last envelopes of one series, found that the final `includesFullState` event holds `draftActions`, and wrote a streaming parser that JSON-decodes only full-state lines. All 745 series (about 13 GB decompressed) parse in about 9 seconds.
3. **Test-first draft rules.** The 20-step order and the Hard/Soft Fearless rules were written as pure Python with 13 rule tests (a full Bo5 with 50 unique picks, rejection of locked picks, soft-mode asymmetry) before any UI existed.
4. **Honest modelling.** The AI's first win-probability model looked impressive but overfit: on a chronological holdout it did worse than "team strength only". Instead of hiding that, it tuned weights on a validation slice, reported the untouched test slice, and documented that draft stats add little beyond team strength. The UI therefore shows every term of the estimate.
5. **Debugging a "blank page".** The first screenshots timed out. The AI traced it to an escaped `<\/script>` tag written into the HTML, fixed it, and added a scripted `#draft/demo` route so every screenshot and the demo video are reproducible.

## JetBrains tools ✍️ (Sara: complete with your real steps)

Required by the rules: at least one JetBrains tool. Recommended, all free:

1. Install **PyCharm** (unified, core free) or **IntelliJ IDEA** (unified, core free, no activation).
2. *File → Open* the `c9-draft-room` folder. Create a virtualenv interpreter from `requirements.txt`. Right-click `src` → *Mark Directory as → Sources Root*.
3. Run the app with the included **"Run C9 Draft Room"** configuration and the tests with **"All tests"** (PyCharm's pytest runner). Take a screenshot of the green test tree.
4. Optional but strongest for this prize: enable **Junie / JetBrains AI** (free Junie Lite runs, or the AI Ultimate code emailed after registering) and ask it for one real improvement, for example:
   - "Add a keyboard shortcut: press A to Auto-Step in the draft simulator", or
   - "Write a pytest that checks the Markdown export contains every coach card title".
   Review the diff in the IDE, run the tests, and commit from PyCharm's Git tool window.
5. Use PyCharm's **Git** integration to create the GitHub repo (*VCS → Share Project on GitHub*) and push.

✍️ Write 3-5 sentences here about what you did in the IDE and what Junie/AI changed, with 2-3 screenshots (IDE with the project open, green tests, the Junie diff).

## Tools used

| Tool | What it did |
|---|---|
| PyCharm ✍️ | Project setup, run configurations, pytest runner, Git/GitHub push, code review of AI changes |
| Junie / JetBrains AI ✍️ (if used) | The improvement described above |
| AI coding agent | Licence analysis, GRID schema discovery, parser, analytics, Fearless engine, UI, tests, docs |
| FastAPI, uvicorn, zstandard, pytest, Playwright | Open-source runtime, tests and screenshots ($0) |
