"""Asking for brief parts with input(), so it works the same in a terminal
Python session and in Jupyter (which shows a text box under the cell).

At each question:  Enter keeps the current answer (or skips),
                   "-" clears it, "+ text" adds to it, "?" shows a hint,
                   "q" stops (answers so far are already saved).
"""

from __future__ import annotations

from typing import Callable

from .brief import CHOICES, QUESTION, QUESTIONS, Brief, purposes_table, purposes_text, question_text

# Replaceable for tests: a function taking a prompt and returning the answer.
input_fn: Callable[[str], str] = input


class NoInput(RuntimeError):
    """Raised when there is nobody to ask (e.g. a notebook run headlessly)."""


class _Stop(Exception):
    pass


def _ask(prompt: str) -> str:
    try:
        return input_fn(prompt)
    except EOFError:
        raise NoInput from None
    except Exception as e:  # IPython's StdinNotImplementedError when input isn't allowed
        if type(e).__name__ == "StdinNotImplementedError":
            raise NoInput from None
        raise


def show(obj) -> None:
    """Rich display in Jupyter, plain print elsewhere."""
    try:
        from IPython.display import display
    except ImportError:
        print(obj)
    else:
        display(obj)


class _Text:
    """Displays as HTML in Jupyter and as plain text in a terminal."""

    def __init__(self, html: str, text: str):
        self._html, self._text = html, text

    def _repr_html_(self):
        return self._html

    def __repr__(self):
        return self._text


HELP = "(Enter keeps · '-' clears · '+ text' adds · '?' hint · 'q' stops)"


def ask_field(brief: Brief, field: str, number: str = "") -> Brief:
    """Ask one question and return the updated brief. Raises _Stop on 'q'."""
    q = QUESTION[field]
    text, hint = question_text(field, brief.purpose)
    current = brief.display_value(field)

    print()
    if field == "purpose":  # the purposes table carries the question itself
        print(f"{number}{q.label}")
        show(_Text(purposes_table(), purposes_text()))
    else:
        print(f"{number}{q.label}{' (optional)' if q.optional else ''}: {text}")
        if q.kind == "choice":
            for i, (k, desc) in enumerate(CHOICES[field].items(), 1):
                print(f"   {i}. {k:6s} {desc}")
    if current:
        print(f"   now: {current}")
    print(f"   {HELP}")

    while True:
        answer = _ask("> ").strip()
        if answer == "":
            return brief
        if answer.lower() in ("q", "quit"):
            raise _Stop
        if answer == "?":
            print(f"   {hint or 'No extra hint for this one.'}")
            continue
        if answer == "-":
            return brief.with_field(field, None)
        try:
            return brief.with_field(field, answer)
        except ValueError as e:
            print(f"   {e}. Try again {HELP}")


def walkthrough(deck, fields: list[str] | None = None, everything: bool = False) -> Brief:
    """Ask the brief questions in order, saving after each answer.

    By default asks only the parts still empty; everything=True asks all of
    them (showing the current answer, so Enter keeps it)."""
    b = deck.get_brief()
    todo = fields or [q.field for q in QUESTIONS if everything or getattr(b, q.field) is None]
    if not todo:
        print("Every part of the brief is filled in. deck.brief_walkthrough(everything=True) goes through them all again.")
        return b
    try:
        for i, f in enumerate(todo, 1):
            new = ask_field(deck.get_brief(), f, number=f"[{i}/{len(todo)}] ")
            deck._set_brief(new)
    except _Stop:
        print("Stopped. Answers so far are saved.")
    except NoInput:
        print("\nCan't ask questions here (no input available). Set parts directly instead, "
              "e.g. deck.brief('audience', 'Steering group, 5 people').")
    return deck.get_brief()


def ask_one(deck, field: str) -> Brief:
    try:
        deck._set_brief(ask_field(deck.get_brief(), field))
    except _Stop:
        pass
    except NoInput:
        direct = "deck.purpose('decide')" if field == "purpose" else f"deck.brief({field!r}, 'your text')"
        print(f"\nCan't ask here (no input available). Use {direct}.")
    return deck.get_brief()


def ask_yes(prompt: str, default: bool = True) -> bool:
    try:
        a = _ask(f"{prompt} [{'Y/n' if default else 'y/N'}] ").strip().lower()
    except NoInput:
        return False
    return default if a == "" else a.startswith("y")
