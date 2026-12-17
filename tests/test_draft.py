import pytest

from c9_draft_room.draft import DRAFT_SEQUENCE, DraftError, FearlessSeries

POOL = [f"C{i:03d}" for i in range(200)]


def fill(series, start=0):
    """Fill the current game with unique champions not yet unavailable."""
    i = start
    while series.current_step():
        step = series.current_step()
        bad = series.unavailable(step["side"], step["type"])
        while POOL[i] in bad:
            i += 1
        series.apply(POOL[i])
        i += 1
    return i


def test_sequence_is_the_tournament_order():
    assert len(DRAFT_SEQUENCE) == 20
    order = " ".join(f"{s['type'][0]}{s['side'][0]}" for s in DRAFT_SEQUENCE)
    assert order == ("bb br bb br bb br "      # ban phase 1  B1 R1 B2 R2 B3 R3
                     "pb pr pr pb pb pr "      # pick phase 1 B1 R1 R2 B2 B3 R3
                     "br bb br bb "            # ban phase 2  R4 B4 R5 B5
                     "pr pb pb pr")            # pick phase 2 R4 B4 B5 R5
    assert [s["slot"] for s in DRAFT_SEQUENCE[6:12]] == ["B1", "R1", "R2", "B2", "B3", "R3"]
    assert [s["slot"] for s in DRAFT_SEQUENCE[16:]] == ["R4", "B4", "B5", "R5"]
    assert DRAFT_SEQUENCE[12]["phase"] == "Ban Phase 2"


def test_cannot_reuse_champion_within_game():
    s = FearlessSeries(1, "hard", "A", "B")
    s.apply("Ahri")
    with pytest.raises(DraftError):
        s.apply("Ahri")


def test_pick_cannot_be_skipped_but_ban_can():
    s = FearlessSeries(1, "hard", "A", "B")
    s.apply(None)  # skipped ban
    for _ in range(5):
        s.apply(POOL[len(s.current.actions)])
    assert s.current_step()["type"] == "pick"
    with pytest.raises(DraftError):
        s.apply(None)


def test_hard_fearless_locks_picks_for_both_teams_across_bo5():
    s = FearlessSeries(5, "hard", "A", "B")
    picked = set()
    i = 0
    for game in range(5):
        i = fill(s, i)
        g = s.current
        assert len(g.picks()) == 10
        assert not (set(g.picks()) & picked), "a Fearless-locked champion was picked again"
        picked |= set(g.picks())
        if game < 4:
            s.next_game(swap=True)
            # every earlier pick is locked for both sides, for picks AND bans
            for side in ("blue", "red"):
                assert picked <= s.unavailable(side, "pick")
            assert picked <= s.unavailable("blue", "ban")
    assert len(picked) == 50
    assert len(s.games) == 5


def test_hard_fearless_rejects_locked_pick():
    s = FearlessSeries(3, "hard", "A", "B")
    fill(s)
    g1_red_pick = s.games[0].picks("red")[0]
    s.next_game()
    for k in range(6):
        s.apply(f"X{k}")
    with pytest.raises(DraftError, match="Fearless"):
        s.apply(g1_red_pick)  # blue B1 tries a champion red picked in game 1


def test_bans_do_not_lock():
    s = FearlessSeries(3, "hard", "A", "B")
    fill(s)
    banned = s.games[0].bans()[0]
    s.next_game()
    s.apply(banned)  # allowed: bans never lock
    assert s.current.actions == [banned]


def test_soft_fearless_only_locks_own_picks():
    s = FearlessSeries(3, "soft", "A", "B")
    fill(s)
    a_picks = set(s.games[0].picks("blue"))
    b_picks = set(s.games[0].picks("red"))
    s.next_game(swap=True)  # A is now red, B is blue
    assert s.current.blue == "B"
    assert s.unavailable("red", "pick") >= a_picks
    assert not (s.unavailable("red", "pick") & b_picks)
    assert s.unavailable("blue", "pick") >= b_picks
    # B (blue) may pick a champion A used in game 1
    for k in range(6):
        s.apply(f"X{k}")
    s.apply(sorted(a_picks)[0])


def test_standard_mode_has_no_locks():
    s = FearlessSeries(3, "off", "A", "B")
    fill(s)
    s.next_game()
    assert s.unavailable("blue", "pick") == set()


def test_series_flow_and_limits():
    s = FearlessSeries(3, "hard", "A", "B")
    with pytest.raises(DraftError):
        s.next_game()  # draft not complete
    with pytest.raises(DraftError):
        s.set_winner("blue")  # winner before draft complete
    i = fill(s)
    s.set_winner("blue")
    s.next_game()
    i = fill(s, i)
    s.set_winner("blue")
    assert s.is_decided() and s.score() == {"A": 2, "B": 0}
    with pytest.raises(DraftError):
        s.next_game()  # already decided
    with pytest.raises(DraftError):
        s.apply("Anything")  # game complete


def test_bo1_has_one_game_and_teams_must_match():
    s = FearlessSeries(1, "hard", "A", "B")
    fill(s)
    with pytest.raises(DraftError):
        s.next_game()
    s3 = FearlessSeries(3, "hard", "A", "B")
    fill(s3)
    with pytest.raises(DraftError):
        s3.next_game("A", "C")


def test_invalid_config():
    with pytest.raises(DraftError):
        FearlessSeries(2)
    with pytest.raises(DraftError):
        FearlessSeries(3, "chaos")
    with pytest.raises(DraftError):
        FearlessSeries(3, "hard", "A", "A")


def test_roundtrip_and_replay_validation():
    s = FearlessSeries(5, "hard", "A", "B")
    fill(s)
    s.set_winner("red")
    s.next_game(swap=True)
    s.apply("Z1")
    d = s.to_dict()
    s2 = FearlessSeries.from_dict(d)
    assert s2.to_dict() == d
    bad = dict(d)
    bad["games"] = [dict(g) for g in d["games"]]
    bad["games"][1] = dict(bad["games"][1], actions=[bad["games"][0]["actions"][6]] * 1)
    bad["games"][1]["actions"] = ["Q"] * 6 + [d["games"][0]["actions"][6]]
    with pytest.raises(DraftError):
        FearlessSeries.from_dict(bad)


def test_unknown_champion_rejected_with_pool():
    s = FearlessSeries(1, "hard", "A", "B", champion_pool=["Ahri", "Azir"])
    with pytest.raises(DraftError):
        s.apply("Nope")
