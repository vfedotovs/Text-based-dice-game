"""Tests for :mod:`dice_game.terminal`, using a pseudo-terminal for real bytes."""

from __future__ import annotations

import os
import sys

import pytest

from dice_game import terminal

if sys.platform == "win32":
    pytest.skip("pseudo-terminals need Unix", allow_module_level=True)

import pty
import termios


def test_decodes_keys_and_restores_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    master, slave = pty.openpty()
    try:
        with os.fdopen(slave) as stdin:
            monkeypatch.setattr(sys, "stdin", stdin)
            line_mode = termios.ICANON | termios.ECHO
            assert termios.tcgetattr(slave)[3] & line_mode == line_mode
            with terminal.key_reader() as read_key:
                assert termios.tcgetattr(slave)[3] & line_mode == 0
                # Arrows in both encodings, Delete, a digit, Enter, lone Esc, Ctrl-D.
                os.write(master, b"\x1b[A\x1b[B\x1bOA\x1bOB\x1b[3~7\r")
                assert [read_key() for _ in range(7)] == [
                    terminal.UP,
                    terminal.DOWN,
                    terminal.UP,
                    terminal.DOWN,
                    terminal.OTHER,
                    "7",
                    terminal.ENTER,
                ]
                os.write(master, b"\x1b")
                assert read_key() == terminal.OTHER
                os.write(master, b"\x04")
                with pytest.raises(EOFError):
                    read_key()
            assert termios.tcgetattr(slave)[3] & line_mode == line_mode
    finally:
        os.close(master)


def test_no_menu_without_a_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    with open(os.devnull) as stdin:
        monkeypatch.setattr(sys, "stdin", stdin)
        assert not terminal.supports_menu(1, 1)
