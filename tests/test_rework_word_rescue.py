"""Regression tests for the Word Rescue rework: big word list, difficulty from word choice, lives, new modes."""

import random
import statistics
from itertools import pairwise

from arcadium.games.base import by_id
from arcadium.games.word_rescue import game as wr
from arcadium.games.word_rescue import words

INFO = by_id("word_rescue")


def _scene(app, mode="Mixed"):
    app.launch(INFO, mode)
    random.seed(5)                      # a launch shuffles, so only now
    app.step(2)
    return app.current_game


def test_word_list_is_big_clean_and_unique():
    mixed = words.pool("Mixed")
    assert len(mixed) >= 1000
    seen = [w for w, _ in mixed]
    assert len(seen) == len(set(seen))
    for w, cat in mixed:
        assert w.isascii() and w.isalpha() and w == w.lower(), w
        assert words.MIN_LEN <= len(w) <= words.MAX_LEN, w
        assert cat in words.CATEGORIES
    # every category word is in the pool (nothing silently dropped by the filters)
    assert sum(len(v) for v in words.CATEGORIES.values()) == len(mixed)


def test_every_category_is_a_selectable_mode_including_nature():
    assert "Nature" in INFO.modes
    assert set(words.CATEGORIES) <= set(INFO.modes)
    assert INFO.modes[0] == "Mixed"
    for name in words.CATEGORIES:
        assert len(words.pool(name)) >= 100, name


def test_nature_mode_serves_nature_words(app):
    game = _scene(app, "Nature")
    assert game.mode == "Nature" and game.category == "Nature"
    assert game.word in words.NATURE
    app.back_to_hub()


def test_difficulty_rises_with_rarer_words_not_longer_ones():
    for mode in ("Mixed", "Animals", "Food"):
        early, late = [], []
        for seed in range(60):
            deal = words.Deal(mode, seed)
            early.append(deal.word(0)[0])
            late.append(deal.word(30)[0])
        assert statistics.mean(map(words.hardness, late)) > statistics.mean(map(words.hardness, early)) + 2
        # the old ramp made words longer; longer words are easier, so late words must not be longer
        assert statistics.mean(map(len, late)) <= statistics.mean(map(len, early))
        assert statistics.mean(map(len, early)) >= 7 and not words.LESS_KNOWN & set(early)         # the first words are friendly


def test_rare_letter_words_rank_harder():
    assert words.hardness("jazz"[:4]) > words.hardness("seasoning"[:9])
    assert words.hardness("quartz"[:6]) > words.hardness("tomatoes"[:8])


def test_no_word_comes_twice_in_a_run_and_deals_follow_the_seed():
    for mode in ("Mixed", "Space"):
        line = [words.Deal(mode, 8).word(n)[0] for n in range(100)]
        assert len(set(line)) == 100
        deal = words.Deal(mode, 8)
        assert line == [deal.word(n)[0] for n in range(100)] != [words.Deal(mode, 9).word(n)[0] for n in range(100)]


def test_a_subject_played_out_starts_again_with_the_words_dealt_longest_ago():
    n = len(words.pool("Travel"))
    for seed in (1, 55):
        deal = words.Deal("Travel", seed)
        line = [deal.word(k)[0] for k in range(n + 80)]
        assert len(set(line)) > n * 0.8
        last: dict[str, int] = {}
        for k, w in enumerate(line):
            assert k - last.get(w, -n) > 60
            last[w] = k
    spare = [deal.word(0, 1)[0] for _ in range(70)]             # and so do the stand-ins
    assert all(a != b for a, b in pairwise(spare))


def test_a_stand_in_is_the_same_for_everybody_who_has_not_had_it():
    same = 0
    for seed in range(60):
        clean, rough = words.Deal("Mixed", seed), words.Deal("Mixed", seed)
        had = {rough.word(2, 1)[0], rough.word(3, 1)[0], rough.word(3, 2)[0]}
        want, got = clean.word(5, 1)[0], rough.word(5, 1)[0]
        assert got == want or want in had
        assert got not in had
        same += got == want
    assert same >= 45


def test_a_lost_word_has_a_stand_in_and_the_next_one_waits_its_turn():
    calm, rough = words.Deal("Food", 5), words.Deal("Food", 5)
    line = [calm.word(n)[0] for n in range(40)]
    seen, easier = [], []
    for n in range(40):
        assert rough.word(n)[0] == line[n]                       # the same place, the same word, whatever was lost
        for lost in range(1, 3 if n % 5 == 2 else 1):
            seen.append(rough.word(n, lost)[0])
            easier.append(words.hardness(seen[-1]) - words.hardness(line[n]))
    assert len(set(seen)) == len(seen) and not set(seen) & set(line)
    assert statistics.mean(easier) < 0


def test_words_met_lately_come_back_last():
    """Seven runs of twenty words, one after another, on a single subject."""
    for mode in ("Animals", "Home"):
        met: list[str] = []
        last: dict[str, int] = {}
        for run in range(7):
            deal = words.Deal(mode, run, met)
            line = [deal.word(n)[0] for n in range(20)]
            ago = sorted(run - last.get(w, -99) for w in line)
            assert ago[0] >= 4 and ago[2] >= 5, (mode, run)
            last |= dict.fromkeys(line, run)
            met = [w for w in met if w not in line] + line


def test_hardness_follows_the_letters_and_what_comes_to_mind():
    assert set(words.LESS_KNOWN) <= {w for w, _ in words.pool("Mixed")}
    order = [w for w, _ in words.ranked("Mixed")]
    for easy, hard in (("trail", "trailhead"), ("raisin", "urchin"), ("zebra", "jazz"), ("strawberry", "yolk"), ("candle", "thimble")):
        assert words.hardness(easy) < words.hardness(hard)
    fifth = len(order) // 5
    assert sum(w in words.LESS_KNOWN for w in order[:fifth]) < sum(w in words.LESS_KNOWN for w in order[-fifth:]) / 4


def test_a_run_gets_harder_all_the_way_and_levels_bring_fewer_balloons():
    curve = [words.target_level(n) for n in range(80)]
    assert curve == sorted(curve) and curve[0] == 0.0 and curve[60] == curve[79] == 1.0
    starts = words.level_starts()
    assert [words.balloons_for(n) for n in starts] == [6, 6, 5, 5, 4, 4]


def _lose_word(game):
    wrong = [c for c in "QWXZJKVBFGHMNPY" if c not in game.letters]
    for ch in wrong[:game.cap]:
        game.guess(ch)
        for _ in range(12):
            game.update(0.05)


def test_one_lost_word_no_longer_ends_the_run(app):
    game = _scene(app)
    assert game.lives == wr.MAX_LIVES
    _lose_word(game)
    for _ in range(80):
        game.update(0.1)
    assert game.lives == wr.MAX_LIVES - 1 and not game.over
    assert game.state == "play" and not game.wrong        # a fresh word is on
    assert game.streak == 0
    app.back_to_hub()


def test_run_ends_when_lives_run_out(app):
    game = _scene(app)
    for _ in range(wr.MAX_LIVES):
        _lose_word(game)
        for _ in range(80):
            game.update(0.1)
    assert game.lives == 0 and game.state == "over"
    app.back_to_hub()


def test_perfect_word_wins_a_life_back_but_not_above_the_cap(app):
    game = _scene(app)
    _lose_word(game)
    for _ in range(80):
        game.update(0.1)
    assert game.lives == wr.MAX_LIVES - 1
    for ch in sorted(set(game.letters)):
        game.guess(ch)
    assert game.lives == wr.MAX_LIVES and game.words_solved == 1
    for _ in range(40):
        game.update(0.1)
    for ch in sorted(set(game.letters)):
        game.guess(ch)
    assert game.lives == wr.MAX_LIVES
    app.back_to_hub()


def test_score_rewards_balloons_kept_more_than_length(app):
    game = _scene(app)
    game.word, game.letters = "star", list("STAR")
    short_clean = game._value()
    game.word, game.letters = "starlight", list("STARLIGHT")
    long_clean = game._value()
    assert 0 < long_clean - short_clean <= 60            # length is worth a little
    game.wrong_count = 2
    game.balloons[0].alive = game.balloons[1].alive = False
    assert long_clean - game._value() > 100              # two lost balloons and the clean sheet cost far more
    app.back_to_hub()


def test_hint_cost_floats_above_the_word_not_over_the_underlines(app):
    game = _scene(app)
    game.use_hint()
    texts = [it for it in game.floaters.items if it[2] == f"-{wr.HINT_COST}"]
    assert texts
    _x, y = game._slot_center(0)
    assert texts[0][1] < y - 20                           # above the letters; the underline sits at y + 36
    app.back_to_hub()
