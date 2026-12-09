"""Gentle checks of a deck against its brief. They report; they never block.

Each finding is ("warn" | "tip", slide key or None, message).
"""

from __future__ import annotations

import html
import re
from typing import TYPE_CHECKING

from .brief import NEEDS_ASK

if TYPE_CHECKING:
    from .deck import Deck

MAX_WORDS = 40          # words on screen (titles, tables, notes excluded)
MAX_BULLETS = 5
SECONDS_PER_SLIDE = 40  # warn when slides outrun the time at faster than this
SHORT_TITLE_WORDS = 3   # titles this short read as labels, not messages

HIDDEN_DIVS = (".notes", "reader-notes", 'unless-format="html"')


def visible_lines(qmd: str) -> list[str]:
    """Lines shown on the slide itself: drops the heading, speaker/reader
    notes, pptx-only blocks and code/raw blocks."""
    out, stack, in_code = [], [], False
    for i, line in enumerate(qmd.splitlines()):
        s = line.strip()
        if i == 0 and s.startswith("#"):
            continue
        if s.startswith("```"):
            in_code = not in_code
            continue
        if in_code:
            continue
        m = re.match(r"^:{3,}\s*(.*)$", s)
        if m:
            if m.group(1):
                stack.append(m.group(1))
            elif stack:
                stack.pop()
            continue
        if any(h in a for a in stack for h in HIDDEN_DIVS):
            continue
        out.append(line)
    return out


def text_stats(qmd: str) -> tuple[int, int]:
    """(words, bullets) visible on a slide. Table rows and images don't count."""
    words = bullets = 0
    for line in visible_lines(qmd):
        s = line.strip()
        if not s or s.startswith("|"):
            continue
        s = re.sub(r"!\[[^\]]*\]\([^)]*\)(\{[^}]*\})?", " ", s)  # images
        if re.match(r"^([-*+]|\d+[.)])\s", s):
            bullets += 1
        words += len(re.findall(r"[A-Za-z][A-Za-z'’-]*", s))
    return words, bullets


def run_checks(deck: "Deck") -> list[tuple[str, str | None, str]]:
    found: list[tuple[str, str | None, str]] = []
    b = deck.get_brief()
    keys = deck.keys
    content = [k for k in keys if not deck.is_section(k)]

    # --- the brief itself
    if b.is_empty:
        found.append(("tip", None, "No brief yet. deck.purpose() starts one and makes the suggestions and checks sharper."))
    else:
        if not b.purpose:
            found.append(("warn", None, "The brief has no purpose: what should the audience do afterwards?"))
        if not b.objective:
            found.append(("warn", None, "The brief has no objective sentence (\"After this, <audience> will ...\")."))
        elif len(b.objective.split()) < 6:
            found.append(("tip", None, f"The objective \"{b.objective}\" is very short. Name the audience and what they'll do."))
        if not b.attention:
            found.append(("tip", None, "No attention hook in the brief: why should they listen now?"))
        if not b.benefit:
            found.append(("tip", None, "No benefit in the brief: what's in it for the audience?"))

    if not keys:
        return found

    # --- drafts left over
    drafts = [k for k in keys if deck.is_draft(k)]
    if drafts:
        found.append(("warn", None, f"{len(drafts)} draft slide(s) still to fill in: {', '.join(drafts)}"))

    # --- the ask
    roles = deck.roles
    asks = [k for k in keys if roles.get(k) == "ask"]
    if b.purpose in NEEDS_ASK:
        if not asks:
            found.append(("warn", None, f"Purpose is '{b.purpose}' but no slide is marked as the ask. "
                                        "Add one with deck.slide(..., role=\"ask\")."))
        elif content and asks[-1] not in content[-2:]:
            found.append(("tip", asks[-1], "The ask isn't near the end. Audiences remember the last thing they hear."))

    # --- answer first for deciders
    answers = [k for k in keys if roles.get(k) == "answer"]
    if b.purpose == "decide" and answers and answers[0] in content and content.index(answers[0]) >= 4:
        found.append(("tip", answers[0], "The recommendation comes late. Deciders usually want it in the first few slides."))

    # --- time
    if b.minutes and len(content) * SECONDS_PER_SLIDE > b.minutes * 60:
        found.append(("warn", None, f"{len(content)} content slides for {b.minutes} min is under "
                                    f"{b.minutes * 60 // len(content)}s each. Cut, or move detail to reader notes."))

    # --- per slide: wordiness and headline titles
    short_titles = []
    for k in content:
        if deck.is_draft(k):
            continue
        words, bullets = text_stats(deck.source_of(k))
        if words > MAX_WORDS:
            found.append(("warn", k, f"{words} words on screen. Move detail to reader= and keep the point."))
        if bullets > MAX_BULLETS:
            found.append(("warn", k, f"{bullets} bullet points. Consider one message plus reader notes."))
        title = deck.title_of(k)
        if not title:
            found.append(("tip", k, "No title. A headline that states the point helps readers."))
        elif len(title.split()) <= SHORT_TITLE_WORDS:
            short_titles.append(k)
    if short_titles:
        found.append(("tip", None, "These titles read as labels rather than messages: "
                                   + ", ".join(f"{k} (\"{deck.title_of(k)}\")" for k in short_titles)
                                   + ". Try a headline that states the point, e.g. \"EMEA drove Q3 growth\"."))
    return found


class Findings(list):
    def _repr_html_(self) -> str:
        if not self:
            return "<div style='font-family:sans-serif;color:#262'>✓ No issues found.</div>"
        icon = {"warn": "<span style='color:#b40'>●</span>", "tip": "<span style='color:#27a'>○</span>"}
        rows = "".join(f"<li>{icon[lvl]} {'<code>' + k + '</code> ' if k else ''}{html.escape(msg)}</li>"
                       for lvl, k, msg in self)
        return f"<div style='font-family:sans-serif'><ul style='list-style:none;padding-left:0'>{rows}</ul></div>"

    def __repr__(self) -> str:
        return "\n".join(f"[{lvl}] {k + ': ' if k else ''}{msg}" for lvl, k, msg in self) or "No issues found."
