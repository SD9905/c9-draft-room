"use strict";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const pct = (x, d = 0) => (x === null || x === undefined) ? "–" : (100 * x).toFixed(d) + "%";
const enc = encodeURIComponent;
const S = { meta: null, sc: { side: "all" }, draft: null, draftState: null, metaSort: "presence", metaDir: -1, metaSel: null };

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) { let m = r.statusText; try { m = (await r.json()).detail || m; } catch (e) {} throw new Error(m); }
  return r.json();
}
function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(t._h); t._h = setTimeout(() => t.classList.remove("show"), 2600); }

// ---------- champion badge (original, no Riot assets) ----------
function hue(name) { let h = 0; for (const c of name) h = (h * 31 + c.charCodeAt(0)) % 360; return h; }
function initials(name) { const p = name.replace(/[^A-Za-z ]/g, "").split(" ").filter(Boolean); return (p.length > 1 ? p[0][0] + p[1][0] : name.replace(/[^A-Za-z]/g, "").slice(0, 2)).toUpperCase(); }
function badge(name, cls = "") { if (!name) return `<span class="ch ${cls}" style="background:#1a2338"></span>`; const h = hue(name); return `<span class="ch ${cls}" title="${esc(name)}" style="background:linear-gradient(135deg,hsl(${h} 60% 42%),hsl(${(h + 40) % 360} 65% 28%))">${initials(name)}</span>`; }
function wrCls(r) { return r === null || r === undefined ? "" : r >= 0.55 ? "hi" : r <= 0.45 ? "lo" : ""; }
function wrText(w) { if (!w || !w.n) return "–"; return `<span class="wr ${wrCls(w.rate)}">${pct(w.rate)}</span> <span class="dim">${w.wins}/${w.n}</span>${w.low_sample ? '<span class="flag">low n</span>' : ""}`; }

function fillSelect(sel, items, value, allLabel) {
  const el = typeof sel === "string" ? $(sel) : sel;
  el.innerHTML = (allLabel ? `<option value="all">${allLabel}</option>` : "") + items.map((i) => { const v = typeof i === "string" ? i : i.value; const l = typeof i === "string" ? i : i.label; return `<option value="${esc(v)}">${esc(l)}</option>`; }).join("");
  if (value !== undefined) el.value = value;
}
function segVal(id) { const b = $(`#${id} button.on`); return b ? b.dataset.v : null; }
function segBind(id, fn) { $$(`#${id} button`).forEach((b) => b.addEventListener("click", () => { $$(`#${id} button`).forEach((x) => x.classList.remove("on")); b.classList.add("on"); fn(b.dataset.v); })); }
function q(params) { return Object.entries(params).filter(([, v]) => v && v !== "all").map(([k, v]) => `${k}=${enc(v)}`).join("&"); }

// ---------- navigation ----------
function show(view) {
  $$("#tabs button").forEach((b) => b.classList.toggle("active", b.dataset.view === view));
  $$(".view").forEach((v) => v.classList.toggle("active", v.id === "view-" + view));
  if (location.hash.split("/")[0] !== "#" + view) history.replaceState(null, "", "#" + view);
  if (view === "meta" && !S.metaLoaded) loadMeta();
  if (view === "method" && !S.methodLoaded) loadMethod();
  if (view === "draft" && !S.draftState) refreshDraft();
}

// ---------- boot ----------
async function boot() {
  S.meta = await api("/api/meta");
  const m = S.meta, ov = m.overview;
  const modeEl = $("#mode");
  modeEl.classList.add(ov.source === "grid" ? "grid" : "demo");
  $("#modeText").textContent = ov.source === "grid"
    ? `GRID Data Mode · ${ov.series} series · ${ov.games} games · ${ov.date_range[0]} → ${ov.date_range[1]}`
    : `Demo Mode · synthetic data (${ov.games} games) · point GRID_DATA_DIR at the GRID repo for real stats`;
  const teams = m.teams.map((t) => ({ value: t.name, label: `${t.name} (${t.games})` }));
  const games = [["all","All games"],["1","Game 1"],["2","Game 2"],["3","Game 3"],["4","Game 4"],["5","Game 5"],["2+","Games 2–5"],["3+","Games 3–5 (deep)"]].map(([v,l]) => ({ value: v, label: l }));
  fillSelect("#sc-team", teams, m.default_opponent);
  fillSelect("#sc-game", games, "all");
  fillSelect("#sc-tour", m.tournaments, "all", "All tournaments");
  fillSelect("#sc-patch", m.patches, "all", "All patches");
  fillSelect("#hw-team", teams, m.default_team);
  fillSelect("#hw-opp", teams, m.default_opponent);
  fillSelect("#hw-tour", m.tournaments, "all", "All tournaments");
  fillSelect("#hw-patch", m.patches, "all", "All patches");
  fillSelect("#dr-blue", teams, m.default_team);
  fillSelect("#dr-red", teams, m.default_opponent);
  fillSelect("#mt-game", games, "all");
  fillSelect("#mt-tour", m.tournaments, "all", "All tournaments");
  fillSelect("#mt-patch", m.patches, "all", "All patches");

  $$("#tabs button").forEach((b) => b.addEventListener("click", () => show(b.dataset.view)));
  ["#sc-team", "#sc-game", "#sc-tour", "#sc-patch"].forEach((s) => $(s).addEventListener("change", loadScouting));
  segBind("sc-side", () => loadScouting());
  $("#sc-md").onclick = () => exportBrief("md", true);
  $("#sc-json").onclick = () => exportBrief("json", true);
  ["#hw-team", "#hw-opp", "#hw-tour", "#hw-patch"].forEach((s) => $(s).addEventListener("change", loadHowToWin));
  $("#hw-md").onclick = () => exportBrief("md", false);
  $("#hw-draft").onclick = () => { $("#dr-blue").value = $("#hw-team").value; $("#dr-red").value = $("#hw-opp").value; newSeries(); show("draft"); };
  ["#mt-game", "#mt-tour", "#mt-patch", "#mt-min"].forEach((s) => $(s).addEventListener("change", loadMeta));
  $("#mt-search").addEventListener("input", renderMetaTable);
  bindDraft();
  newSeries(false);
  await Promise.all([loadScouting(), loadHowToWin()]);
  const h = location.hash.replace("#", "");
  const [view, arg] = h.split("/");
  if (["scouting", "howtowin", "draft", "meta", "method"].includes(view)) show(view);
  if (view === "draft" && arg === "demo") await demoDraft();
  document.body.dataset.ready = "1";
}

// ---------- scouting ----------
function rankedBars(rows, opts = {}) {
  if (!rows || !rows.length) return '<div class="empty">No data for this filter</div>';
  const max = Math.max(...rows.map((r) => r.n));
  return rows.slice(0, opts.k || 8).map((r) => `<div class="barrow">${badge(r.champion)}<span>${esc(r.champion)}</span><div class="bar ${opts.cls || ""}"><i style="width:${(100 * r.n / max).toFixed(1)}%"></i></div><span class="val">${opts.wr && r.win_rate ? wrText(r.win_rate) : `${r.n} · ${pct(r.share)}`}</span></div>`).join("");
}
function panel(title, n, body, cls = "") { return `<div class="panel ${cls}"><div class="panel-h">${title}<span class="n">${n}</span></div>${body}</div>`; }
function kpi(k, w, sub) { return `<div class="kpi"><div class="k">${k}</div><div class="v">${w}</div><div class="s">${sub || ""}</div></div>`; }
function rateKpi(k, r) { return kpi(k, r && r.n ? `<span class="wr ${wrCls(r.rate)}">${pct(r.rate)}</span>` : "–", r ? `${r.wins}W – ${r.n - r.wins}L · n=${r.n}${r.low_sample ? ' <span class="flag">low n</span>' : ""}` : ""); }

async function loadScouting() {
  const team = $("#sc-team").value;
  const params = { side: segVal("sc-side"), game: $("#sc-game").value, tournament: $("#sc-tour").value, patch: $("#sc-patch").value };
  let r;
  try { r = await api(`/api/team/${enc(team)}?${q(params)}`); } catch (e) { toast(e.message); return; }
  S.scouting = r;
  $("#sc-kpis").innerHTML = [
    rateKpi("Record", r.record), rateKpi("Blue side", r.by_side.blue), rateKpi("Red side", r.by_side.red),
    rateKpi("Game 1", r.game1_vs_late.game1), rateKpi("Games 2–5", r.game1_vs_late.games_2_plus),
    kpi("Series won", r.series.n ? `${r.series.won}/${r.series.n}` : "–", r.series.n ? `${pct(r.series.won / r.series.n)} · tournament/patch filter only` : ""),
    kpi("Champion pool", r.pool.unique_champions, `${r.pool.comfort_pool} played 3+ times`),
    kpi("Fearless depth", r.series.avg_unique_champs ?? "–", `avg unique champs / series · deep (3+ games): ${r.series.deep_series_avg_unique ?? "–"} (n=${r.series.deep_series_n})`),
  ].join("");
  const gn = Object.entries(r.by_game_number);
  const cols = gn.length ? `<div class="cols">${gn.map(([k, v]) => `<div class="col"><span class="p ${wrCls(v.rate)}">${pct(v.rate)}</span><div class="b" style="height:${Math.max(4, 100 * (v.rate || 0))}%"></div><span class="l">G${k} · n=${v.n}</span></div>`).join("")}</div>` : '<div class="empty">No games</div>';
  const players = r.players.length ? `<div class="players">${r.players.map((p) => `<div class="player"><div class="nm">${esc(p.player)}<small>${p.unique} champs / ${p.games} g</small></div>${p.champions.slice(0, 5).map((c) => `<span class="chip">${badge(c.champion)}${esc(c.champion)} <b>${c.n}</b></span>`).join("")}</div>`).join("")}</div>` : '<div class="empty">No player data</div>';
  const recent = r.recent.length ? `<div class="recent">${r.recent.map((g) => `<div class="rg"><span class="wl ${g.won ? "w" : "l"}">${g.won ? "W" : "L"}</span><span class="dim">${g.date} · G${g.game}</span><span>vs <b>${esc(g.opponent)}</b> <span class="sidechip ${g.side}">${g.side.toUpperCase()}</span></span><span style="display:flex;gap:2px">${g.picks.slice(0, 3).map((c) => badge(c, "")).join("")}</span></div>`).join("")}</div>` : '<div class="empty">No games</div>';
  $("#sc-grid").innerHTML = [
    panel("Top picks · win rate", `n=${r.games} games`, rankedBars(r.top_picks, { wr: true, k: 10 })),
    panel("Target bans (bans by " + esc(team) + ")", `n=${r.games}`, rankedBars(r.bans_by_team, { cls: "redb", k: 10 })),
    panel("Bans against " + esc(team) + " (respect bans)", `n=${r.games}`, rankedBars(r.bans_against, { cls: "redb", k: 10 })),
    panel("Blue first pick (B1)", `n=${r.b1_n} blue games`, rankedBars(r.first_picks_blue_b1, { cls: "blueb" })),
    panel("Red counter-pick (R5)", `n=${r.r5_n} red games`, rankedBars(r.counter_picks_red_r5, { cls: "redb" })),
    panel("Win rate by game number", "Fearless fatigue", cols),
    panel("Player champion pools", "players with 3+ games", players),
    panel("Phase-1 ban priorities", `first 3 bans · n=${r.games}`, rankedBars(r.ban_phase1_priorities, { cls: "redb" })),
    panel("Recent games", "latest 10", recent),
  ].join("");
}

function exportBrief(fmt, fromScouting) {
  let team, opp, extra = {};
  if (fromScouting) {
    opp = $("#sc-team").value; team = S.meta.default_team;
    if (opp === team) { opp = S.meta.default_opponent; }
    extra = { side: segVal("sc-side"), game: $("#sc-game").value, tournament: $("#sc-tour").value, patch: $("#sc-patch").value };
  } else {
    team = $("#hw-team").value; opp = $("#hw-opp").value; extra = { tournament: $("#hw-tour").value, patch: $("#hw-patch").value };
  }
  window.location = `/api/export/scouting?${q({ team, opponent: opp, format: fmt, ...extra })}`;
}

// ---------- how to win ----------
async function loadHowToWin() {
  const team = $("#hw-team").value, opp = $("#hw-opp").value;
  if (team === opp) { toast("Pick two different teams"); return; }
  let r;
  try { r = await api(`/api/matchup?${q({ team, opponent: opp, tournament: $("#hw-tour").value, patch: $("#hw-patch").value })}`); } catch (e) { toast(e.message); return; }
  const h = r.head_to_head.record, ts = r.team_summary, os = r.opponent_summary;
  $("#hw-head").innerHTML = `<div><div class="tm">${esc(team)}</div><div class="rec">${ts.record.wins}–${ts.games - ts.record.wins} overall (${pct(ts.record.rate)}, n=${ts.games}) · Blue ${pct(ts.by_side.blue.rate)} · Red ${pct(ts.by_side.red.rate)}</div></div>
    <div class="mid"><div class="h">${h.n ? `${h.wins} – ${h.n - h.wins}` : "–"}</div><div class="rec">head-to-head games (n=${h.n})</div></div>
    <div><div class="tm r">${esc(opp)}</div><div class="rec" style="text-align:right">${os.record.wins}–${os.games - os.record.wins} overall (${pct(os.record.rate)}, n=${os.games}) · Blue ${pct(os.by_side.blue.rate)} · Red ${pct(os.by_side.red.rate)}</div></div>`;
  $("#hw-cards").innerHTML = r.cards.filter((c) => c.id !== "h2h").map((c) => `<div class="card ${c.category}"><div class="cat">${esc(c.category)}</div><div class="ttl">${esc(c.title)}</div><div class="hl">${esc(c.headline)}</div><ul>${c.evidence.map((e) => `<li>${esc(e.text)}<span class="nb">n=${e.n}</span>${e.low_sample ? '<span class="flag">low n</span>' : ""}</li>`).join("")}</ul></div>`).join("");
}

// ---------- draft simulator ----------
function newSeries(refresh = true) {
  const blue = $("#dr-blue").value, red = $("#dr-red").value;
  S.draft = { best_of: +segVal("dr-bo"), mode: segVal("dr-mode"), games: [{ blue, red, actions: [], winner: null }] };
  S.draftState = null;
  if (refresh) refreshDraft();
}
function cur() { return S.draft.games[S.draft.games.length - 1]; }
async function refreshDraft() {
  if (!S.draft) newSeries(false);
  try {
    S.draftState = await api("/api/draft/state", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(S.draft) });
  } catch (e) { toast(e.message); return false; }
  renderDraft();
  return true;
}
async function act(champ) {
  const g = cur();
  if (g.actions.length >= 20) { toast("Draft complete: record a winner or start the next game"); return false; }
  g.actions.push(champ);
  const ok = await refreshDraft();
  if (!ok) { g.actions.pop(); await refreshDraft(); }
  return ok;
}
async function autoStep() {
  const st = S.draftState; if (!st || !st.step) { toast("Draft complete"); return false; }
  const rec = st.assistant.recommendations[0]; if (!rec) return false;
  return act(rec.champion);
}
async function autoGame(delay = 40) {
  while (S.draftState && S.draftState.step) { if (!(await autoStep())) break; if (delay) await new Promise((r) => setTimeout(r, delay)); }
}
async function setWinner(side) { cur().winner = side; await refreshDraft(); }
async function nextGame() {
  const st = S.draftState; const g = cur();
  if (!g.winner) g.winner = st.edge.p_blue >= 0.5 ? "blue" : "red";  // model favourite if not recorded
  const loserTakesBlue = $("#dr-loserblue") ? $("#dr-loserblue").checked : true;
  const loser = g.winner === "blue" ? g.red : g.blue, winnerTeam = g.winner === "blue" ? g.blue : g.red;
  const blue = loserTakesBlue ? loser : g.blue, red = loserTakesBlue ? winnerTeam : g.red;
  S.draft.games.push({ blue, red, actions: [], winner: null });
  const ok = await refreshDraft();
  if (!ok) { S.draft.games.pop(); g.winner = null; await refreshDraft(); }
}
function bindDraft() {
  $("#dr-auto").onclick = autoStep;
  $("#dr-autogame").onclick = () => autoGame();
  $("#dr-undo").onclick = async () => { const g = cur(); if (g.actions.length) g.actions.pop(); else if (S.draft.games.length > 1) { S.draft.games.pop(); cur().winner = null; } await refreshDraft(); };
  $("#dr-reset").onclick = async () => { const g = cur(); g.actions = []; g.winner = null; await refreshDraft(); };
  $("#dr-resetseries").onclick = () => newSeries();
  $("#dr-blue").onchange = () => { if ($("#dr-blue").value === $("#dr-red").value) { toast("Blue and Red must differ"); return; } newSeries(); };
  $("#dr-red").onchange = $("#dr-blue").onchange;
  segBind("dr-bo", () => newSeries());
  segBind("dr-mode", (v) => { S.draft.mode = v; refreshDraft(); });
  $("#dr-search").addEventListener("input", renderPool);
  $("#dr-hidelocked").addEventListener("change", renderPool);
}
function slotHtml(st, g, side, kind) {
  const seq = S.meta.draft_sequence;
  const idxs = seq.filter((s) => s.side === side && s.type === kind).map((s) => s.index);
  const active = st.step ? st.step.index : -1;
  if (kind === "ban") return `<div class="bans">${idxs.map((i) => { const c = g.actions[i]; return `<div class="banslot ${c ? "filled" : ""} ${i === active ? "slot-active" : ""}" title="${seq[i].label}">${c ? badge(c) : `<span class="dim small">${seq[i].slot}</span>`}</div>`; }).join("")}</div>`;
  return `<div class="picks">${idxs.map((i) => { const c = g.actions[i]; return `<div class="pickslot ${i === active ? "slot-active" : ""}"><span class="sl">${seq[i].slot}</span>${c ? badge(c, "lg") + `<div><div class="cn">${esc(c)}</div><div class="pl">${esc(seq[i].phase)}</div></div>` : `<span class="dim small">${i === active ? "Picking…" : "—"}</span>`}</div>`; }).join("")}</div>`;
}
function renderDraft() {
  const st = S.draftState; if (!st) return;
  const ser = st.series, g = ser.games[ser.games.length - 1], gi = ser.games.length - 1;
  // series bar
  const pills = [];
  for (let i = 0; i < ser.best_of; i++) {
    const gg = ser.games[i];
    let inner = `Game ${i + 1}`;
    if (gg) { inner += gg.winner ? ` <span class="w ${gg.winner}">${esc(gg.winner === "blue" ? gg.blue : gg.red)}</span>` : (gg.actions.length === 20 ? " · drafted" : ` · ${gg.actions.length}/20`); }
    pills.push(`<div class="gpill ${i === gi ? "cur" : ""} ${gg && gg.actions.length === 20 ? "done" : ""}">${inner}</div>`);
  }
  const sc = st.score; const names = Object.keys(sc);
  const modeTxt = { hard: "Hard Fearless", soft: "Soft Fearless", off: "Standard draft" }[ser.mode];
  $("#dr-series").innerHTML = pills.join("") + `<div class="scorebox"><span class="muted small">${modeTxt} · Bo${ser.best_of}</span>${names.map((n) => `${esc(n)} <span style="color:var(--c9)">${sc[n]}</span>`).join(' <span class="dim">–</span> ')}</div>`;
  // team columns
  const lockedB = st.fearless_locked[g.blue] || [], lockedR = st.fearless_locked[g.red] || [];
  const col = (side, team, locked) => `<div><div class="lbl">${side} side</div><div class="tn">${esc(team)}</div></div>
    <div class="lbl">Bans</div>${slotHtml(st, g, side, "ban")}
    <div class="lbl">Picks</div>${slotHtml(st, g, side, "pick")}
    <div class="lbl">Fearless-locked for ${esc(team)} (${locked.length})</div><div class="locked-list">${locked.length ? locked.map((c) => badge(c)).join("") : '<span class="dim small">none yet (Game 1)</span>'}</div>`;
  $("#dr-bluecol").innerHTML = col("blue", g.blue, lockedB);
  $("#dr-redcol").innerHTML = col("red", g.red, lockedR);
  // step banner
  const seq = S.meta.draft_sequence;
  const dots = seq.map((s, i) => `<i class="${s.side === "blue" ? "b" : "r"} ${i < g.actions.length ? "done" : ""} ${st.step && i === st.step.index ? "cur" : ""}" title="${s.label}"></i>`).join("");
  const sb = $("#dr-step");
  if (st.step) {
    sb.className = "stepbanner " + st.step.side;
    sb.innerHTML = `<div><div class="ph">Game ${st.step.game_number} · ${esc(st.step.phase)}</div><div class="act"><span class="sidechip ${st.step.side}">${st.step.slot}</span> ${esc(st.step.team)} to ${st.step.type.toUpperCase()}</div></div><div class="steps">${dots}</div>`;
  } else {
    sb.className = "stepbanner";
    const canNext = st.can_next_game;
    sb.innerHTML = `<div><div class="ph">Game ${gi + 1} draft complete</div><div class="act">${st.decided ? "Series decided 🏆" : "Record the result"}</div></div>
      <div class="winbtns">${st.decided ? "" : `<button class="btn sm ghost" onclick="setWinner('blue')">${esc(g.blue)} won</button><button class="btn sm ghost" onclick="setWinner('red')">${esc(g.red)} won</button>`}
      ${canNext ? `<label class="chk"><input type="checkbox" id="dr-loserblue" checked> loser takes Blue</label><button class="btn sm" id="dr-next" onclick="nextGame()">Next Game in Series →</button>` : ""}</div><div class="steps">${dots}</div>`;
  }
  renderPool();
  // edge
  const e = st.edge;
  $("#dr-edge").innerHTML = `<div class="gauge"><div class="gb" style="width:${(100 * e.p_blue).toFixed(1)}%">${esc(g.blue)} ${pct(e.p_blue)}</div><div class="gr">${pct(e.p_red)} ${esc(g.red)}</div></div>
    ${e.components.map((c) => `<div class="comp"><span class="cl">${esc(c.label)}</span><span class="cv ${c.favours}">${c.points > 0 ? "+" : ""}${c.points}</span><span class="cd">${esc(c.detail)}</span></div>`).join("")}
    <div class="muted small" style="margin-top:8px">Points ≈ win-% swing toward Blue (+) or Red (−). Sum of logit terms with Bayesian shrinkage; see Method &amp; Data.</div>`;
  // recommendations
  const a = st.assistant;
  if (!a.step) { $("#dr-recs").innerHTML = '<div class="empty">Draft complete. Use “Next Game in Series” to continue the Fearless series.</div>'; $("#dr-recfor").textContent = ""; return; }
  $("#dr-recfor").textContent = `for ${a.team} · ${a.step.label}`;
  $("#dr-recs").innerHTML = `<div class="muted small" style="margin-bottom:8px">${esc(a.explain)}</div>` + a.recommendations.map((r, i) => `<div class="recitem" data-c="${esc(r.champion)}">${badge(r.champion, "lg")}<div style="flex:1;min-width:0"><div style="display:flex;gap:8px"><span class="rn">${i + 1}. ${esc(r.champion)}</span><span class="rs">${r.edge_points > 0 ? "+" : ""}${r.edge_points}</span></div><div class="reasons">${r.reasons.map((x) => `<span class="reason ${x.value > 0.05 ? "pos" : x.value < -0.05 ? "neg" : ""}" title="n=${x.n}">${esc(x.label)} · ${x.value > 0 ? "+" : ""}${x.value}${x.low_sample ? " · low n" : ""}</span>`).join("")}</div></div></div>`).join("");
  $$("#dr-recs .recitem").forEach((el) => el.addEventListener("click", () => act(el.dataset.c)));
}
function renderPool() {
  const st = S.draftState; if (!st) return;
  const ser = st.series, g = ser.games[ser.games.length - 1];
  const side = st.step ? st.step.side : "blue", kind = st.step ? st.step.type : "pick";
  const team = side === "blue" ? g.blue : g.red;
  const locked = new Set(kind === "ban" && ser.mode !== "hard" ? [] : (st.fearless_locked[team] || []));
  const used = new Set(g.actions.filter(Boolean));
  const recs = new Map((st.assistant.recommendations || []).map((r, i) => [r.champion, i + 1]));
  const term = $("#dr-search").value.trim().toLowerCase(), hide = $("#dr-hidelocked").checked;
  const html = S.meta.champions.filter((c) => !term || c.toLowerCase().includes(term)).map((c) => {
    const isL = locked.has(c), isU = used.has(c);
    if (hide && (isL || isU)) return "";
    const cls = isU ? "used" : isL ? "locked" : recs.has(c) ? "rec" : "";
    const title = isL ? `${c}: locked by Fearless Draft (picked earlier in the series)` : isU ? `${c}: already used this game` : c;
    return `<div class="champ ${cls}" data-c="${esc(c)}" title="${esc(title)}">${recs.has(c) && !isL && !isU ? `<span class="rk">#${recs.get(c)}</span>` : ""}${badge(c, "lg")}<span class="nm">${esc(c)}</span></div>`;
  }).join("");
  $("#dr-pool").innerHTML = html || '<div class="empty">No champion matches</div>';
  $$("#dr-pool .champ").forEach((el) => el.addEventListener("click", () => {
    if (el.classList.contains("locked")) { toast(el.dataset.c + " is locked by Fearless Draft"); return; }
    if (el.classList.contains("used")) { toast(el.dataset.c + " is already picked or banned"); return; }
    if (!S.draftState.step) { toast("Draft complete"); return; }
    act(el.dataset.c);
  }));
}
async function demoDraft() {
  // scripted demo for screenshots / quick judging: full Game 1, then 13 steps of Game 2
  await refreshDraft();
  await autoGame(0);
  await nextGame();
  for (let i = 0; i < 13; i++) await autoStep();
}

// ---------- meta explorer ----------
async function loadMeta() {
  S.metaLoaded = true;
  const params = { game: $("#mt-game").value, tournament: $("#mt-tour").value, patch: $("#mt-patch").value, min_n: $("#mt-min").value };
  try { S.metaData = await api("/api/champions?" + q(params)); } catch (e) { toast(e.message); return; }
  renderMetaTable();
}
const META_COLS = [
  ["champion", "Champion"], ["presence", "Presence"], ["pick_rate", "Pick %"], ["ban_rate", "Ban %"], ["win_rate", "Win rate"],
  ["ci", "95% CI"], ["blue", "Blue WR"], ["red", "Red WR"], ["blue_share", "Blue share"], ["g1_pick_rate", "G1 pick %"], ["late_pick_rate", "G2+ pick %"],
];
function renderMetaTable() {
  const d = S.metaData; if (!d) return;
  const term = $("#mt-search").value.trim().toLowerCase();
  const key = S.metaSort, dir = S.metaDir;
  const val = (r) => key === "champion" ? r.champion : key === "win_rate" ? (r.win_rate.low_sample ? -1 : r.win_rate.rate) : key === "blue" || key === "red" ? (r[key].rate ?? -1) : key === "ci" ? (r.win_rate.ci95[0] ?? -1) : (r[key] ?? -1);
  const rows = d.champions.filter((r) => !term || r.champion.toLowerCase().includes(term)).sort((a, b) => { const x = val(a), y = val(b); return (x > y ? 1 : x < y ? -1 : 0) * dir; });
  $("#mt-count").textContent = `${rows.length} champions · ${d.games} games · win rates flagged below n=${d.min_n}`;
  const maxP = Math.max(...d.champions.map((r) => r.presence || 0));
  $("#mt-table").innerHTML = `<thead><tr>${META_COLS.map(([k, l]) => `<th data-k="${k}">${l}${k === key ? (dir > 0 ? " ▲" : " ▼") : ""}</th>`).join("")}</tr></thead><tbody>${rows.map((r) => `<tr data-c="${esc(r.champion)}" class="${S.metaSel === r.champion ? "sel" : ""}"><td><span class="cname">${badge(r.champion)}${esc(r.champion)}</span></td><td><span class="mini"><i style="width:${100 * r.presence / maxP}%"></i></span>${pct(r.presence, 1)}</td><td>${pct(r.pick_rate, 1)}</td><td>${pct(r.ban_rate, 1)}</td><td>${wrText(r.win_rate)}</td><td class="dim">${r.win_rate.n ? `${pct(r.win_rate.ci95[0])}–${pct(r.win_rate.ci95[1])}` : "–"}</td><td>${wrText(r.blue)}</td><td>${wrText(r.red)}</td><td>${pct(r.blue_share)}</td><td>${pct(r.g1_pick_rate, 1)}</td><td>${pct(r.late_pick_rate, 1)}</td></tr>`).join("")}</tbody>`;
  $$("#mt-table th").forEach((th) => th.addEventListener("click", () => { const k = th.dataset.k; if (S.metaSort === k) S.metaDir *= -1; else { S.metaSort = k; S.metaDir = k === "champion" ? 1 : -1; } renderMetaTable(); }));
  $$("#mt-table tbody tr").forEach((tr) => tr.addEventListener("click", () => loadPairs(tr.dataset.c)));
}
async function loadPairs(c) {
  S.metaSel = c; renderMetaTable();
  let p; try { p = await api(`/api/pairs?champion=${enc(c)}&top=8`); } catch (e) { toast(e.message); return; }
  const pr = (rows, f) => rows.length ? rows.map(f).join("") : '<div class="empty">No pair reaches the minimum sample</div>';
  $("#mt-pairs").innerHTML = `<div class="panel-h"><span class="cname">${badge(c, "lg")} ${esc(c)}</span><span class="n">pairs with n ≥ ${p.min_n}</span></div>
    <h4>Best synergies (same team)</h4>${pr(p.synergies, (s) => { const o = s.a === c ? s.b : s.a; return `<div class="pr"><span class="cname">${badge(o)}${esc(o)}</span><span class="wr ${wrCls(s.win_rate)}">${pct(s.win_rate)} <span class="dim">${s.wins}/${s.n}</span></span><span class="val">${s.lift > 0 ? "+" : ""}${(100 * s.lift).toFixed(0)}</span></div>`; })}
    <h4>Favourable matchups (vs enemy)</h4>${pr(p.counters, (s) => `<div class="pr"><span class="cname">${badge(s.vs)}${esc(s.vs)}</span><span class="wr ${wrCls(s.win_rate)}">${pct(s.win_rate)} <span class="dim">${s.wins}/${s.n}</span></span><span class="val"></span></div>`)}
    <h4>Unfavourable matchups</h4>${pr(p.countered_by, (s) => `<div class="pr"><span class="cname">${badge(s.vs)}${esc(s.vs)}</span><span class="wr ${wrCls(s.win_rate)}">${pct(s.win_rate)} <span class="dim">${s.wins}/${s.n}</span></span><span class="val"></span></div>`)}
    <div class="muted small" style="margin-top:10px">Ranked by the conservative end of the 95% Wilson interval, so small samples cannot top the list. Lift = pair win rate minus the average of both champions' shrunk win rates.</div>`;
}

// ---------- method ----------
async function loadMethod() {
  S.methodLoaded = true;
  const ov = S.meta.overview; let bt = null;
  try { bt = await api("/api/backtest"); } catch (e) {}
  const ps = ov.parse_stats || {};
  const btRows = bt && bt.results ? Object.entries(bt.results).map(([k, v]) => `<tr><td>${{ model: "Draft Edge (full model)", team_only: "Team strength + side only", blue_side: "Always pick Blue (baseline)" }[k]}</td><td>${pct(v.accuracy, 1)}</td><td>${v.brier}</td><td>${v.log_loss}</td></tr>`).join("") : "";
  $("#md-body").innerHTML = `<div class="panel method"><h3>Dataset</h3><table class="simple">
    <tr><td>Mode</td><td><b>${esc(ov.mode_label)}</b></td></tr><tr><td>Series / games</td><td>${ov.series} / ${ov.games}</td></tr>
    <tr><td>Teams · champions</td><td>${ov.teams} · ${ov.champions}</td></tr><tr><td>Tournaments · patches</td><td>${ov.tournaments} · ${ov.patches}</td></tr>
    <tr><td>Date range</td><td>${ov.date_range[0]} → ${ov.date_range[1]}</td></tr><tr><td>Blue side win rate</td><td>${wrText(ov.blue_side)}</td></tr>
    <tr><td>Games by number</td><td>${Object.entries(ov.game_numbers).map(([k, v]) => `G${k}: ${v}`).join(" · ")}</td></tr>
    ${ps.series_files ? `<tr><td>Parse stats</td><td>${ps.series_files} series files · status ${esc(JSON.stringify(ps.series_status))} · ${ps.games_with_standard_20_step_draft}/${ps.games} games with the exact 20-step order</td></tr>` : ""}
    </table></div>
    <div class="panel method"><h3>Is the Draft Edge any good? (honest backtest)</h3>${bt && bt.results ? `<p class="small muted">${esc(bt.split)} · train n=${bt.train_games}, test n=${bt.test_games} (${bt.test_from} → ${bt.test_to})</p><table class="simple"><tr><th>Model</th><th>Accuracy</th><th>Brier</th><th>Log loss</th></tr>${btRows}</table><p class="small">Draft-level champion stats add little predictive power beyond team strength on unseen games, so the edge model keeps their weights small and shows every term. Treat it as an explainable prep aid, not an oracle.</p>` : "Not available"}</div>
    <div class="panel method"><h3>Fearless Draft rules</h3><ul><li><b>Hard Fearless</b> (default): a champion picked by either team in an earlier game is locked for both teams for the rest of the series (picks and bans).</li><li><b>Soft Fearless</b>: a team cannot re-pick champions it picked itself earlier; the opponent still can.</li><li>Bans never lock champions. Draft order: Ban 1 B-R-B-R-B-R · Pick 1 B-R-R-B-B-R · Ban 2 R-B-R-B · Pick 2 R-B-B-R.</li></ul></div>
    <div class="panel method"><h3>Data licence</h3><p>GRID series files are © GRID eSports GmbH and Riot Games, Inc.; metadata © Cloud9 Esports, Inc. They are licensed only to hackathon participants for building and judging a project. This app reads them from a <b>local clone</b> (GRID_DATA_DIR); derived caches live in the git-ignored <code>data/</code> folder and are never committed or uploaded. Demo Mode uses fully synthetic data generated in code.</p></div>`;
}

window.setWinner = setWinner; window.nextGame = nextGame;
boot().catch((e) => { console.error(e); toast("Failed to load: " + e.message); });
