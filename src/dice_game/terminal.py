"""Single-key terminal input used by the interactive menus in :mod:`dice_game.cli`.

Uses only the standard library: ``termios`` on Unix and ``msvcrt`` on Windows.
"""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager

UP = "up"
DOWN = "down"
ENTER = "enter"
OTHER = "other"  # any key the menus do not use

KeyReader = Callable[[], str]


def supports_menu(lines: int, columns: int) -> bool:
    """Return whether a live menu of the given size can be drawn."""
    if not (sys.stdin.isatty() and sys.stdout.isatty()):
        return False
    if os.environ.get("TERM") == "dumb":
        return False
    size = shutil.get_terminal_size()
    return size.lines > lines and size.columns > columns


if sys.platform == "win32":
    import msvcrt

    def _read_key() -> str:
        char = msvcrt.getwch()
        if char in ("\x00", "\xe0"):  # prefix of a two-part special key
            return {"H": UP, "P": DOWN}.get(msvcrt.getwch(), OTHER)
        if char == "\x03":
            raise KeyboardInterrupt
        if char == "\x1a":
            raise EOFError
        return ENTER if char == "\r" else char

    @contextmanager
    def key_reader() -> Iterator[KeyReader]:
        """Yield a function that blocks for one key press and returns it."""
        os.system("")  # enables ANSI escape sequences in the Windows console
        yield _read_key

else:
    import select
    import termios
    import tty

    def _read_escape(fd: int) -> str:
        """Decode the rest of an escape sequence (the ESC is already read)."""

        def next_byte() -> bytes:
            # A lone Esc press has nothing following it, so do not block.
            ready, _, _ = select.select([fd], [], [], 0.05)
            return os.read(fd, 1) if ready else b""

        if next_byte() not in (b"[", b"O"):
            return OTHER
        char = next_byte()
        if char in (b"A", b"B"):
            return UP if char == b"A" else DOWN
        # Swallow the parameters of longer sequences such as Delete (ESC [ 3 ~).
        while char and not b"@" <= char <= b"~":
            char = next_byte()
        return OTHER

    def _read_key(fd: int) -> str:
        char = os.read(fd, 1)
        if char in (b"", b"\x04"):  # closed input or Ctrl-D
            raise EOFError
        if char == b"\x1b":
            return _read_escape(fd)
        if char in (b"\r", b"\n"):
            return ENTER
        return char.decode("ascii", errors="replace")

    @contextmanager
    def key_reader() -> Iterator[KeyReader]:
        """Yield a function that blocks for one key press and returns it.

        Terminal settings are always restored on exit, including on Ctrl-C.
        """
        fd = sys.stdin.fileno()
        saved = termios.tcgetattr(fd)
        try:
            tty.setcbreak(fd)
            yield lambda: _read_key(fd)
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, saved)
