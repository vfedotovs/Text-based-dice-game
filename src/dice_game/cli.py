"""Command-line interface: all ``print``/``input`` lives here.

Raw key presses are read through :mod:`dice_game.terminal`. This module wires the pure
logic in :mod:`dice_game.dice`, :mod:`dice_game.scoring`, and the orchestration
in :mod:`dice_game.game` together into a playable game.
"""

from __future__ import annotations

from . import dice, game, scoring, terminal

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


def _format_option(number: int, category: str, points: int) -> str:
    """Render one save option with the points it would earn."""
    width = max(map(len, scoring.CATEGORIES))
    return f"{number:>2}) {category.ljust(width)}  {points:>2} points"


def _select_from_menu(options: list[str], read_key: terminal.KeyReader) -> int:
    """Draw ``options`` as a live menu and return the index the player confirms.

    Up/down move the highlight (wrapping around), typing a number jumps to that
    option, and Enter confirms.
    """
    selected = 0
    typed = ""
    first_draw = True
    while True:
        if not first_draw:
            print(f"\x1b[{len(options)}A", end="")  # back to the first option
        first_draw = False
        for index, option in enumerate(options):
            row = f"\x1b[7m> {option}\x1b[0m" if index == selected else f"  {option}"
            print(f"\r\x1b[2K{row}")

        key = read_key()
        if key == terminal.ENTER:
            return selected
        if key in (terminal.UP, terminal.DOWN):
            step = 1 if key == terminal.DOWN else -1
            selected = (selected + step) % len(options)
            typed = ""
        elif key in tuple("0123456789"):
            # Extend the number ("1" then "2" is 12), or start a new one.
            for candidate in (typed + key, key):
                if 1 <= int(candidate) <= len(options):
                    typed = candidate
                    selected = int(candidate) - 1
                    break
            else:
                typed = ""


def _prompt_for_option(options: list[str], categories: list[str]) -> int:
    """Ask for an option by number or category name, looping until valid."""
    for option in options:
        print(f"  {option}")
    while True:
        choice = input(f"Option number (1-{len(options)}) or name: ").strip().lower()
        if choice in categories:
            return categories.index(choice)
        if choice.isdecimal() and 1 <= int(choice) <= len(options):
            return int(choice) - 1
        print("Invalid category, please try again.")


def prompt_save_category(table: scoring.ScoreTable, dice_values: list[int]) -> str:
    """Ask which unfilled category to save to, previewing each one's points.

    Uses a live arrow-key menu when the terminal supports it, and otherwise a
    plain numbered prompt.
    """
    available = [c for c in scoring.CATEGORIES if table[c] is None]
    options = [
        _format_option(number, category, scoring.score_category(category, dice_values))
        for number, category in enumerate(available, start=1)
    ]
    print("\nSave points to which category?")
    if terminal.supports_menu(len(options), max(map(len, options)) + 2):
        print("Use up/down or type a number, then press Enter.")
        with terminal.key_reader() as read_key:
            return available[_select_from_menu(options, read_key)]
    return available[_prompt_for_option(options, available)]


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
        category = prompt_save_category(table, final_dice)
        points = scoring.score_category(category, final_dice)
        table[category] = points
        print(f"\nSaved {points} points to {category}.\n")

    print_score_table(table)
    print_final_score(table)


if __name__ == "__main__":
    main()
