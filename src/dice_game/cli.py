"""Command-line interface: all ``print``/``input`` lives here.

This module is the only place that talks to the terminal. It wires the pure
logic in :mod:`dice_game.dice`, :mod:`dice_game.scoring`, and the orchestration
in :mod:`dice_game.game` together into a playable game.
"""

from __future__ import annotations

from . import dice, game, scoring

KEEP_ALL = "0"

# Lower-section help: category -> (requirement, example hand, payout).
LOWER_HELP: dict[str, tuple[str, tuple[int, ...], str]] = {
    "three_of_a_kind": ("3+ of one number", (3, 3, 3, 5, 6), "sum of all dice"),
    "four_of_a_kind": ("4+ of one number", (2, 2, 2, 2, 5), "sum of all dice"),
    "full_house": (
        "3 of one + 2 of another",
        (2, 2, 6, 6, 6),
        f"{scoring.FULL_HOUSE_SCORE} points",
    ),
    "small_straight": (
        "4 consecutive numbers",
        (3, 2, 4, 4, 5),
        f"{scoring.SMALL_STRAIGHT_SCORE} points",
    ),
    "large_straight": (
        "5 consecutive numbers",
        (1, 2, 3, 4, 5),
        f"{scoring.LARGE_STRAIGHT_SCORE} points",
    ),
    "yahtzee": (
        "all 5 the same number",
        (4, 4, 4, 4, 4),
        f"{scoring.YAHTZEE_SCORE} points",
    ),
    "chance": ("any combination", (1, 3, 4, 6, 6), "sum of all dice"),
}


def _format_value(value: int | None) -> str:
    """Render a category value, showing unfilled categories as ``-``."""
    return "-" if value is None else str(value)


def describe_lower_category(category: str) -> str:
    """Return a one-line description of a lower-section category."""
    requirement, example, payout = LOWER_HELP[category]
    return f"{requirement}, e.g. {'-'.join(map(str, example))} ({payout})"


def print_score_table(table: scoring.ScoreTable) -> None:
    """Print the score table grouped by section, with subtotal and bonus.

    Lower-section rows also describe the combination each category needs.
    """
    print("==== My Score Table ====")
    width = max(len(label) for label in (*table, "subtotal", "bonus"))

    print("  -- Upper section --")
    for category in scoring.UPPER_CATEGORIES:
        print(f"  {category.ljust(width)} -> {_format_value(table[category])}")

    subtotal = scoring.upper_section_subtotal(table)
    bonus = scoring.upper_section_bonus(table)
    print("  " + "-" * (width + 6))
    print(f"  {'subtotal'.ljust(width)} -> {subtotal}")
    print(
        f"  {'bonus'.ljust(width)} -> {bonus}  "
        f"({scoring.UPPER_SECTION_THRESHOLD}+ earns {scoring.UPPER_SECTION_BONUS})"
    )

    print("  -- Lower section --")
    for category in scoring.LOWER_CATEGORIES:
        value = _format_value(table[category]).ljust(2)
        print(
            f"  {category.ljust(width)} -> {value}  {describe_lower_category(category)}"
        )


def prompt_keep_selection(dice_values: list[int], throw_number: int) -> list[int]:
    """Ask which dice to keep, looping until the input is valid.

    Returns the 1-based positions to keep. Entering ``0`` keeps every die and
    ends the turn early.
    """
    while True:
        print(f"\nThrow {throw_number} — current dice: {dice_values}")
        raw = input(
            f"Positions to keep (1-{dice.NUM_DICE}), or {KEEP_ALL} to keep all: "
        ).strip()

        if raw == KEEP_ALL:
            return list(range(1, dice.NUM_DICE + 1))

        try:
            positions = dice.parse_selection(raw)
        except ValueError:
            print("Please enter digits only.")
            continue

        if dice.is_valid_keep_selection(positions):
            return positions

        print("Invalid selection, please try again.")


def prompt_save_category(table: scoring.ScoreTable) -> str:
    """Ask the player which unfilled category to save points to, until valid."""
    available = [c for c in scoring.CATEGORIES if table[c] is None]
    while True:
        choice = (
            input(f"Save points to which category? ({', '.join(available)}): ")
            .strip()
            .lower()
        )
        if choice in available:
            return choice
        print("Invalid category, please try again.")


def print_final_score(table: scoring.ScoreTable) -> None:
    """Print the end-of-game total."""
    print()
    print(f"Game over — your final score is: {scoring.total_score(table)}")


def main() -> None:
    """Run a full single-player game: one turn per scoring category."""
    table = scoring.new_score_table()

    for _ in scoring.CATEGORIES:
        print_score_table(table)
        final_dice = game.play_turn(prompt_keep_selection)
        print(f"\nFinal dice: {final_dice}")
        category = prompt_save_category(table)
        table[category] = scoring.score_category(category, final_dice)

    print_score_table(table)
    print_final_score(table)


if __name__ == "__main__":
    main()
