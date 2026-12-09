"""Regression tests for the Word Rescue rework: big word list, difficulty from word choice, lives, new modes."""

import random
import statistics

from arcadium.games.base import by_id
from arcadium.games.word_rescue import game as wr
from arcadium.games.word_rescue import words

INFO = by_id("word_rescue")


def _scene(app, mode="Mixed"):
    random.seed(5)
    app.launch(INFO, mode)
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
        rng = random.Random(3)
        for _ in range(60):
            early.append(words.pick(mode, 0, set(), rng)[0])
            late.append(words.pick(mode, 18, set(), rng)[0])
        assert statistics.mean(map(words.hardness, late)) > statistics.mean(map(words.hardness, early)) + 2
        # the old ramp made words longer; longer words are easier, so late words must not be longer
        assert statistics.mean(map(len, late)) <= statistics.mean(map(len, early))
        assert min(len(w) for w in early) >= 5          # the first words are friendly


def test_rare_letter_words_rank_harder():
    assert words.hardness("jazz"[:4]) > words.hardness("seasoning"[:9])
    assert words.hardness("quartz"[:6]) > words.hardness("tomatoes"[:8])


def test_repeats_are_rare_and_picks_follow_the_seed():
    rng = random.Random(8)
    used: set[str] = set()
    picks = [words.pick("Mixed", i // 3, used, rng)[0] for i in range(120)]
    assert len(set(picks)) >= 110
    again = random.Random(8)
    used2: set[str] = set()
    assert picks == [words.pick("Mixed", i // 3, used2, again)[0] for i in range(120)]


def test_fewer_misses_are_allowed_later():
    assert [words.balloons_for(n) for n in (0, 4, 5, 9, 10, 40)] == [6, 6, 5, 5, 4, 4]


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
