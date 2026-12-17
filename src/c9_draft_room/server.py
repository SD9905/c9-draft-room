"""FastAPI app: JSON API + static single-page frontend on one port."""
from __future__ import annotations

import json
from typing import Any

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from . import __version__, config
from .analytics import GAME_BUCKETS, MIN_CHAMP_N, MIN_PAIR_N, Analytics
from .draft import DRAFT_SEQUENCE, DraftError, FearlessSeries
from .export import scouting_brief, scouting_markdown


class GameIn(BaseModel):
    blue: str
    red: str
    actions: list[str | None] = Field(default_factory=list)
    winner: str | None = None


class SeriesIn(BaseModel):
    best_of: int = 3
    mode: str = "hard"
    games: list[GameIn]


def create_app(analytics: Analytics | None = None) -> FastAPI:
    if analytics is None:
        from .store import load_analytics
        analytics = load_analytics()
    a = analytics
    app = FastAPI(title="C9 Draft Room", version=__version__,
                  description="Fearless Draft organizer and opponent scouting for League of Legends coaches.")
    app.state.analytics = a

    def team_or_404(name: str | None, fallback: str | None = None) -> str:
        t = a.resolve_team(name) if name else fallback
        if not t:
            raise HTTPException(404, f"unknown team: {name}")
        return t

    def check_filters(side, game, tournament, patch):
        if side not in (None, "all", "blue", "red"):
            raise HTTPException(422, "side must be all, blue or red")
        if game not in (None, *GAME_BUCKETS):
            raise HTTPException(422, f"game must be one of {GAME_BUCKETS}")
        if tournament not in (None, "all", *a.tournaments):
            raise HTTPException(422, "unknown tournament")
        if patch not in (None, "all", *a.patches):
            raise HTTPException(422, "unknown patch")

    @app.get("/api/health")
    def health() -> dict:
        return {"ok": True, "version": __version__, "source": a.source, "games": len(a.games)}

    @app.get("/api/meta")
    def meta() -> dict:
        team = a.default_team(config.DEFAULT_TEAM)
        return {"overview": a.overview(), "teams": [{"name": t, "games": a.team_games[t]} for t in a.teams],
                "tournaments": a.tournaments, "patches": a.patches, "champions": a.champions,
                "game_buckets": list(GAME_BUCKETS), "default_team": team, "default_opponent": a.default_opponent(team),
                "draft_sequence": DRAFT_SEQUENCE, "thresholds": {"champion_min_n": MIN_CHAMP_N, "pair_min_n": MIN_PAIR_N}}

    @app.get("/api/teams")
    def teams() -> list[dict]:
        return [{"name": t, "games": a.team_games[t]} for t in a.teams]

    @app.get("/api/champions")
    def champions(team: str | None = None, side: str | None = None, game: str | None = None,
                  tournament: str | None = None, patch: str | None = None,
                  min_n: int = Query(MIN_CHAMP_N, ge=1, le=500)) -> dict:
        check_filters(side, game, tournament, patch)
        t = team_or_404(team) if team else None
        return a.champion_meta(a.filter(t, side, game, tournament, patch), min_n=min_n)

    @app.get("/api/pairs")
    def pairs(champion: str | None = None, min_n: int = Query(MIN_PAIR_N, ge=1, le=500),
              top: int = Query(10, ge=1, le=50)) -> dict:
        if champion and champion not in a.champions:
            raise HTTPException(404, f"unknown champion: {champion}")
        return a.pairs(champion, min_n=min_n, top=top)

    @app.get("/api/team/{team}")
    def team_report(team: str, side: str | None = None, game: str | None = None,
                    tournament: str | None = None, patch: str | None = None) -> dict:
        check_filters(side, game, tournament, patch)
        return a.team_report(team_or_404(team), side, game, tournament, patch)

    @app.get("/api/matchup")
    def matchup(team: str | None = None, opponent: str | None = None, tournament: str | None = None,
                patch: str | None = None) -> dict:
        check_filters(None, None, tournament, patch)
        t = team_or_404(team, a.default_team(config.DEFAULT_TEAM))
        o = team_or_404(opponent, a.default_opponent(t))
        if t == o:
            raise HTTPException(422, "team and opponent must differ")
        return a.coach_cards(t, o, tournament, patch)

    @app.post("/api/draft/state")
    def draft_state(body: SeriesIn) -> dict:
        for g in body.games:
            for name in (g.blue, g.red):
                if not a.resolve_team(name):
                    raise HTTPException(404, f"unknown team: {name}")
        try:
            series = FearlessSeries.from_dict(body.model_dump(), champion_pool=a.champions)
        except DraftError as exc:
            raise HTTPException(400, str(exc))
        return a.draft_state(series)

    @app.get("/api/backtest")
    def backtest() -> dict:
        return a.backtest()

    @app.get("/api/export/scouting")
    def export(team: str | None = None, opponent: str | None = None, format: str = "md",
               side: str | None = None, game: str | None = None, tournament: str | None = None,
               patch: str | None = None) -> Any:
        check_filters(side, game, tournament, patch)
        t = team_or_404(team, a.default_team(config.DEFAULT_TEAM))
        o = team_or_404(opponent, a.default_opponent(t))
        flt = {"side": side, "game": game, "tournament": tournament, "patch": patch}
        fname = f"scouting_{t}_vs_{o}".replace(" ", "_")
        if format == "json":
            return JSONResponse(scouting_brief(a, t, o, **flt),
                                headers={"Content-Disposition": f'attachment; filename="{fname}.json"'})
        if format == "md":
            return PlainTextResponse(scouting_markdown(a, t, o, **flt), media_type="text/markdown",
                                     headers={"Content-Disposition": f'attachment; filename="{fname}.md"'})
        raise HTTPException(422, "format must be md or json")

    @app.get("/")
    def index() -> FileResponse:
        return FileResponse(config.STATIC_DIR / "index.html")

    app.mount("/static", StaticFiles(directory=config.STATIC_DIR), name="static")
    return app
