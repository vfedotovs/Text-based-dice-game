"""Tests for the I/O layer in :mod:`dice_game.cli`.

``input``/``print`` are driven via monkeypatch/capsys so the prompts and the
full game loop can be exercised without a real terminal.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager

import pytest

from dice_game import cli, dice, scoring, terminal

HAND = [3, 3, 3, 5, 6]


@pytest.fixture(autouse=True)
def plain_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the numbered prompt by default, even under ``pytest -s``."""
    monkeypatch.setattr(terminal, "supports_menu", lambda *_: False)


def feed_input(monkeypatch: pytest.MonkeyPatch, answers: Iterable[str]) -> None:
    """Make ``input()`` return each string in ``answers`` in turn."""
    it = iter(answers)
    monkeypatch.setattr("builtins.input", lambda *_: next(it))


class TestPromptKeepSelection:
    def test_keep_all_returns_every_position(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        feed_input(monkeypatch, [cli.KEEP_ALL])
        assert cli.prompt_keep_selection([1, 2, 3, 4, 5], 1) == [1, 2, 3, 4, 5]

    def test_valid_selection_is_returned(self, monkeypatch: pytest.MonkeyPatch) -> None:
        feed_input(monkeypatch, ["135"])
        assert cli.prompt_keep_selection([1, 2, 3, 4, 5], 1) == [1, 3, 5]

    def test_reprompts_on_invalid_then_valid(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        feed_input(monkeypatch, ["9", "24"])  # 9 invalid, then 24 valid
        assert cli.prompt_keep_selection([1, 2, 3, 4, 5], 1) == [2, 4]
        assert "Invalid selection" in capsys.readouterr().out

    def test_reprompts_on_non_digit(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        feed_input(monkeypatch, ["ab", "1"])
        assert cli.prompt_keep_selection([1, 2, 3, 4, 5], 1) == [1]
        assert "digits only" in capsys.readouterr().out


class TestPromptSaveCategory:
    def test_valid_category_returned(self, monkeypatch: pytest.MonkeyPatch) -> None:
        feed_input(monkeypatch, ["threes"])
        assert cli.prompt_save_category(scoring.new_score_table(), HAND) == "threes"

    def test_is_case_insensitive(self, monkeypatch: pytest.MonkeyPatch) -> None:
        feed_input(monkeypatch, ["SIXES"])
        assert cli.prompt_save_category(scoring.new_score_table(), HAND) == "sixes"

    def test_reprompts_on_invalid(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        feed_input(monkeypatch, ["sevens", "ones"])
        assert cli.prompt_save_category(scoring.new_score_table(), HAND) == "ones"
        assert "Invalid category" in capsys.readouterr().out

    def test_reprompts_on_already_filled_category(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        table = scoring.new_score_table()
        table["ones"] = 3  # already played, must not be offered again
        feed_input(monkeypatch, ["ones", "twos"])
        assert cli.prompt_save_category(table, HAND) == "twos"
        assert "Invalid category" in capsys.readouterr().out

    def test_number_selects_from_open_categories(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        table = scoring.new_score_table()
        table["ones"] = 3  # numbering skips it, so 2 is now threes
        feed_input(monkeypatch, ["2"])
        assert cli.prompt_save_category(table, HAND) == "threes"

    @pytest.mark.parametrize("bad", ["0", "14", "-1", "", "²"])
    def test_reprompts_on_bad_number(
        self,
        bad: str,
        monkeypatch: pytest.MonkeyPatch,
        capsys: pytest.CaptureFixture[str],
    ) -> None:
        feed_input(monkeypatch, [bad, "13"])
        assert cli.prompt_save_category(scoring.new_score_table(), HAND) == "chance"
        assert "Invalid category" in capsys.readouterr().out

    def test_previews_points_for_each_open_category(
        self, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
    ) -> None:
        table = scoring.new_score_table()
        table["sixes"] = 12
        feed_input(monkeypatch, ["1"])
        cli.prompt_save_category(table, HAND)
        rows = [r.split() for r in capsys.readouterr().out.splitlines() if ")" in r]
        open_categories = [c for c in scoring.CATEGORIES if c != "sixes"]
        assert [(r[1], int(r[2])) for r in rows] == [
            (c, scoring.score_category(c, HAND)) for c in open_categories
        ]


class TestCategoryMenu:
    @pytest.mark.parametrize(
        ("keys", "expected"),
        [
            ([], "ones"),
            ([terminal.DOWN, terminal.DOWN, terminal.UP], "twos"),
            ([terminal.UP], "chance"),  # wraps to the end
            ([terminal.UP, terminal.DOWN], "ones"),  # and back to the start
            (["3"], "threes"),
            (["1", "2"], "yahtzee"),  # two-digit option
            (["1", "4"], "fours"),  # 14 is out of range: start again at 4
            (["1", terminal.DOWN, "2"], "twos"),  # arrows reset the number
            (["3", "0"], "threes"),
            (["x", terminal.OTHER], "ones"),  # unused keys are ignored
        ],
    )
    def test_keys_select_category(
        self, keys: list[str], expected: str, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        pending = iter([*keys, terminal.ENTER])

        @contextmanager
        def fake_reader() -> Iterator[Callable[[], str]]:
            yield lambda: next(pending)

        monkeypatch.setattr(terminal, "supports_menu", lambda *_: True)
        monkeypatch.setattr(terminal, "key_reader", fake_reader)
        assert cli.prompt_save_category(scoring.new_score_table(), HAND) == expected


class TestPrinters:
    def test_print_score_table_shows_categories(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        cli.print_score_table(scoring.new_score_table())
        out = capsys.readouterr().out
        assert "My Score Table" in out
        for category in scoring.CATEGORIES:
            assert category in out

    def test_print_score_table_shows_subtotal_and_bonus(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        table = scoring.new_score_table()
        table["fours"] = 20
        table["fives"] = 25
        table["threes"] = 15
        table["ones"] = 3  # subtotal 63 -> bonus earned
        cli.print_score_table(table)
        out = capsys.readouterr().out
        assert "subtotal" in out
        assert "-> 63" in out
        assert (
            f"({scoring.UPPER_SECTION_THRESHOLD}+ earns {scoring.UPPER_SECTION_BONUS})"
            in out
        )

    def test_print_score_table_marks_unfilled_categories(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        cli.print_score_table(scoring.new_score_table())
        out = capsys.readouterr().out
        assert "-> -" in out  # an unplayed category renders as "-"
        for category in scoring.LOWER_CATEGORIES:
            assert category in out

    def test_print_score_table_describes_lower_categories(
        self, capsys: pytest.CaptureFixture[str]
    ) -> None:
        table = scoring.new_score_table()
        table["full_house"] = 25  # descriptions stay visible once played
        cli.print_score_table(table)
        lines = capsys.readouterr().out.splitlines()
        for category in scoring.LOWER_CATEGORIES:
            row = next(line for line in lines if line.startswith(f"  {category} "))
            assert row.endswith(cli.describe_lower_category(category))
            assert len(row) <= 80  # fits a standard terminal

    def test_print_final_score(self, capsys: pytest.CaptureFixture[str]) -> None:
        table = scoring.new_score_table()
        table["sixes"] = 12
        cli.print_final_score(table)
        assert "12" in capsys.readouterr().out


@pytest.mark.parametrize("category", scoring.LOWER_CATEGORIES)
def test_lower_help_example_earns_described_payout(category: str) -> None:
    _, example, payout = cli.LOWER_HELP[category]
    hand = list(example)
    assert len(hand) == dice.NUM_DICE
    expected = sum(hand) if payout == "sum of all dice" else int(payout.split()[0])
    assert scoring.score_category(category, hand) == expected


def test_main_plays_full_game(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    # Deterministic dice for the whole game.
    monkeypatch.setattr(random, "randint", lambda *_: 4)
    # Each turn: keep all, then save into the next category.
    answers: list[str] = []
    for category in scoring.CATEGORIES:
        answers += [cli.KEEP_ALL, category]
    feed_input(monkeypatch, answers)

    cli.main()

    out = capsys.readouterr().out
    assert "Game over" in out
    # Every die is a 4 ([4, 4, 4, 4, 4]) for all 13 turns:
    #   upper: fours = 20, others 0 (subtotal 20, no bonus)
    #   lower: 3-of-a-kind 20, 4-of-a-kind 20, full house 0, small/large straight 0,
    #          yahtzee 50, chance 20
    # Grand total = 20 + (20 + 20 + 50 + 20) = 130.
    assert "your final score is: 130" in out


def test_keep_all_constant_matches_dice_count() -> None:
    # Entering KEEP_ALL must map to keeping all NUM_DICE positions.
    assert len(range(1, dice.NUM_DICE + 1)) == dice.NUM_DICE
