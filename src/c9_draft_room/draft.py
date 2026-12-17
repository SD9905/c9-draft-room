"""Tournament draft sequence and Fearless Draft rules (pure Python, no I/O)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Iterable

# Standard pro draft: 20 actions.
_RAW = [
    ("ban", "blue", "B1", "Ban Phase 1"), ("ban", "red", "R1", "Ban Phase 1"),
    ("ban", "blue", "B2", "Ban Phase 1"), ("ban", "red", "R2", "Ban Phase 1"),
    ("ban", "blue", "B3", "Ban Phase 1"), ("ban", "red", "R3", "Ban Phase 1"),
    ("pick", "blue", "B1", "Pick Phase 1"), ("pick", "red", "R1", "Pick Phase 1"),
    ("pick", "red", "R2", "Pick Phase 1"), ("pick", "blue", "B2", "Pick Phase 1"),
    ("pick", "blue", "B3", "Pick Phase 1"), ("pick", "red", "R3", "Pick Phase 1"),
    ("ban", "red", "R4", "Ban Phase 2"), ("ban", "blue", "B4", "Ban Phase 2"),
    ("ban", "red", "R5", "Ban Phase 2"), ("ban", "blue", "B5", "Ban Phase 2"),
    ("pick", "red", "R4", "Pick Phase 2"), ("pick", "blue", "B4", "Pick Phase 2"),
    ("pick", "blue", "B5", "Pick Phase 2"), ("pick", "red", "R5", "Pick Phase 2"),
]
DRAFT_SEQUENCE: list[dict] = [
    {"index": i, "type": t, "side": s, "slot": slot, "label": f"{slot} {t}", "phase": phase}
    for i, (t, s, slot, phase) in enumerate(_RAW)
]
DRAFT_SIDES = [s["side"] for s in DRAFT_SEQUENCE]
DRAFT_TYPES = [s["type"] for s in DRAFT_SEQUENCE]
FIRST_PICK_INDEX = 6   # B1 pick
LAST_PICK_INDEX = 19   # R5 pick (counter-pick)
MODES = ("hard", "soft", "off")
FORMATS = (1, 3, 5)


class DraftError(ValueError):
    """Raised for any illegal draft or series operation."""


def other(side: str) -> str:
    return "red" if side == "blue" else "blue"


@dataclass
class GameDraft:
    blue: str
    red: str
    actions: list = field(default_factory=list)
    winner: str | None = None  # "blue" | "red" | None

    def _filter(self, kind: str, side: str | None) -> list[str]:
        out = []
        for i, champ in enumerate(self.actions):
            step = DRAFT_SEQUENCE[i]
            if step["type"] == kind and (side is None or step["side"] == side) and champ:
                out.append(champ)
        return out

    def picks(self, side: str | None = None) -> list[str]:
        return self._filter("pick", side)

    def bans(self, side: str | None = None) -> list[str]:
        return self._filter("ban", side)

    def used(self) -> set[str]:
        return {c for c in self.actions if c}

    @property
    def complete(self) -> bool:
        return len(self.actions) == len(DRAFT_SEQUENCE)

    def team_side(self, team: str) -> str | None:
        if team == self.blue:
            return "blue"
        if team == self.red:
            return "red"
        return None

    def team_on(self, side: str) -> str:
        return self.blue if side == "blue" else self.red

    def winner_team(self) -> str | None:
        return None if self.winner is None else self.team_on(self.winner)

    def to_dict(self) -> dict:
        return {"blue": self.blue, "red": self.red, "actions": list(self.actions), "winner": self.winner}


class FearlessSeries:
    """A Bo1/Bo3/Bo5 series with Hard Fearless (default), Soft Fearless or standard ("off") rules.

    Hard Fearless: a champion picked by EITHER team in an earlier game cannot be picked or banned
    by anyone for the rest of the series. Soft Fearless: a team cannot re-pick champions it picked
    itself in an earlier game (the opponent still can). Bans never lock champions.
    """

    def __init__(self, best_of: int = 3, mode: str = "hard", blue: str = "Blue", red: str = "Red",
                 champion_pool: Iterable[str] | None = None):
        if best_of not in FORMATS:
            raise DraftError(f"best_of must be one of {FORMATS}")
        if mode not in MODES:
            raise DraftError(f"mode must be one of {MODES}")
        if not blue or not red or blue == red:
            raise DraftError("blue and red must be two different teams")
        self.best_of = best_of
        self.mode = mode
        self.pool = set(champion_pool) if champion_pool else None
        self.games: list[GameDraft] = [GameDraft(blue, red)]

    # ---------- series state ----------
    @property
    def wins_needed(self) -> int:
        return self.best_of // 2 + 1

    @property
    def current_index(self) -> int:
        return len(self.games) - 1

    @property
    def current(self) -> GameDraft:
        return self.games[-1]

    def score(self) -> dict[str, int]:
        teams = {self.games[0].blue: 0, self.games[0].red: 0}
        for g in self.games:
            w = g.winner_team()
            if w:
                teams[w] += 1
        return teams

    def is_decided(self) -> bool:
        return any(v >= self.wins_needed for v in self.score().values())

    def locked_for(self, game_index: int, team: str) -> set[str]:
        """Champions this team cannot pick in game number game_index+1 because of Fearless rules."""
        if self.mode == "off":
            return set()
        locked: set[str] = set()
        for g in self.games[:game_index]:
            if self.mode == "hard":
                locked.update(g.picks())
            else:
                side = g.team_side(team)
                if side:
                    locked.update(g.picks(side))
        return locked

    def all_fearless_locked(self, game_index: int | None = None) -> dict[str, list[str]]:
        gi = self.current_index if game_index is None else game_index
        g = self.games[gi]
        return {g.blue: sorted(self.locked_for(gi, g.blue)), g.red: sorted(self.locked_for(gi, g.red))}

    def current_step(self) -> dict | None:
        g = self.current
        if g.complete:
            return None
        step = dict(DRAFT_SEQUENCE[len(g.actions)])
        step["team"] = g.team_on(step["side"])
        step["game_index"] = self.current_index
        step["game_number"] = self.current_index + 1
        return step

    def unavailable(self, side: str | None = None, kind: str | None = None) -> set[str]:
        """Champions unavailable for the given side / action type in the current game."""
        g = self.current
        step = self.current_step()
        side = side or (step["side"] if step else "blue")
        kind = kind or (step["type"] if step else "pick")
        out = set(g.used())
        if kind == "pick":
            out |= self.locked_for(self.current_index, g.team_on(side))
        elif self.mode == "hard":
            out |= self.locked_for(self.current_index, g.team_on(side))
        return out

    # ---------- mutations ----------
    def apply(self, champion: str | None) -> dict:
        step = self.current_step()
        if step is None:
            raise DraftError("current game draft is already complete")
        if champion is None or champion == "":
            if step["type"] == "pick":
                raise DraftError("a pick cannot be skipped")
            self.current.actions.append(None)  # skipped ban (allowed in pro play)
            return step
        if self.pool is not None and champion not in self.pool:
            raise DraftError(f"unknown champion: {champion}")
        if champion in self.current.used():
            raise DraftError(f"{champion} is already picked or banned in this game")
        if champion in self.unavailable(step["side"], step["type"]):
            raise DraftError(f"{champion} is locked by Fearless Draft for {step['team']}")
        self.current.actions.append(champion)
        return step

    def undo(self) -> None:
        if self.current.actions:
            self.current.actions.pop()
        elif len(self.games) > 1:
            self.games.pop()

    def set_winner(self, side: str | None) -> None:
        if side not in ("blue", "red", None):
            raise DraftError("winner must be blue, red or null")
        if side and not self.current.complete:
            raise DraftError("cannot record a winner before the draft is complete")
        self.current.winner = side

    def next_game(self, blue: str | None = None, red: str | None = None, swap: bool = False) -> GameDraft:
        if not self.current.complete:
            raise DraftError("finish the current draft before starting the next game")
        if len(self.games) >= self.best_of:
            raise DraftError(f"a best-of-{self.best_of} has at most {self.best_of} games")
        if self.is_decided():
            raise DraftError("the series is already decided")
        prev = self.current
        if blue is None and red is None:
            blue, red = (prev.red, prev.blue) if swap else (prev.blue, prev.red)
        if {blue, red} != {prev.blue, prev.red}:
            raise DraftError("the same two teams must play every game of a series")
        g = GameDraft(blue, red)
        self.games.append(g)
        return g

    # ---------- (de)serialisation ----------
    def to_dict(self) -> dict:
        return {"best_of": self.best_of, "mode": self.mode, "games": [g.to_dict() for g in self.games]}

    @classmethod
    def from_dict(cls, data: dict, champion_pool: Iterable[str] | None = None) -> "FearlessSeries":
        games = data.get("games") or []
        if not games:
            raise DraftError("series needs at least one game")
        first = games[0]
        try:
            best_of = int(data.get("best_of", 3))
        except (TypeError, ValueError):
            raise DraftError("best_of must be 1, 3 or 5")
        s = cls(best_of, str(data.get("mode", "hard")), first.get("blue"), first.get("red"), champion_pool)
        for gi, gd in enumerate(games):
            if gi > 0:
                s.next_game(gd.get("blue"), gd.get("red"))
            actions = gd.get("actions") or []
            if len(actions) > len(DRAFT_SEQUENCE):
                raise DraftError("a game has at most 20 draft actions")
            for a in actions:
                s.apply(a)
            if gd.get("winner"):
                s.set_winner(gd["winner"])
        return s
