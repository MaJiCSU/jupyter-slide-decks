"""The presentation brief: purpose, objective, audience and the ABC hooks.

The brief is saved in deck.yml so it travels with the deck. It shapes the
structure suggestions, the draft slides and the checks, but nothing requires it.
Each part has a plain-language question (see QUESTIONS) so it can be filled in
one part at a time, in any order, and refined later.
"""

from __future__ import annotations

import html
from dataclasses import asdict, dataclass, fields

# purpose -> (what the audience does afterwards, objective sentence pattern)
PURPOSES: dict[str, tuple[str, str]] = {
    "decide":     ("chooses between options (the decider is in the room)",
                   "After this, <decider> will decide/approve <what>"),
    "act":        ("does something specific afterwards",
                   "After this, <audience> will <do what> by <when>"),
    "contribute": ("brings ideas or helps solve a problem",
                   "After this, <audience> will suggest <what> by <when>"),
    "know":       ("is up to date and reassured",
                   "After this, <audience> will know <status> and expect <next>"),
    "learn":      ("can do or understand something new",
                   "After this, <audience> will be able to <skill>"),
    "believe":    ("sees something differently",
                   "After this, <audience> will believe <idea>"),
}

OBJECTIVE_EXAMPLES = {
    "decide": "After this, the steering group will approve option B (£40k) for the pilot rollout",
    "act": "After this, team leads will book their teams onto the security training by 30 June",
    "contribute": "After this, the design group will send two ideas for cutting onboarding time by Friday",
    "know": "After this, the sponsors will know the pilot is on track and expect results in March",
    "learn": "After this, analysts will be able to build slides straight from their own notebooks",
    "believe": "After this, the department will see automation as a help, not a threat",
}

# purposes whose deck should end with an explicit ask
NEEDS_ASK = {"decide", "act", "contribute"}

MODES = {
    "live": "presented live: slides stay sparse, detail goes in speaker notes",
    "read": "read without a presenter: the detail goes in reader notes",
    "both": "presented, then shared: sparse slides plus full reader notes",
}

SIZES = {"small": "a few people, often including the decider", "large": "a wide or mixed audience"}


@dataclass(frozen=True)
class Question:
    field: str
    label: str
    question: str
    hint: str = ""
    kind: str = "text"          # text / choice / number
    optional: bool = False


# In the order they are asked. Purpose comes first because it tailors the rest.
QUESTIONS: list[Question] = [
    Question("purpose", "Purpose", "What should the audience do differently afterwards?", kind="choice"),
    Question("objective", "Objective",
             "Finish the sentence: \"After this, <audience> will ...\"",
             "Name who, and what they'll do, decide or know. If you can't write this, the deck isn't ready yet."),
    Question("audience", "Audience",
             "Who will be there (or reading)? What do they already know, and what do they care or worry about?"),
    Question("attention", "Attention (A)",
             "Why should they listen now? What problem, risk, change or opportunity will catch their attention?",
             "Their problem, not yours: a cost, a deadline, a surprise number."),
    Question("benefit", "Benefit (B)",
             "What's in it for them? What do they gain, avoid, or get to stop worrying about?"),
    Question("credibility", "Credibility (C)",
             "Why should they believe you? Experience, data, a pilot, who else agrees.", optional=True),
    Question("minutes", "Time", "How many minutes do you have?", kind="number"),
    Question("mode", "Mode", "Will it be presented live, read without you, or both?", kind="choice"),
    Question("size", "Audience size", "A small group (often including the decider), or a large / mixed audience?",
             kind="choice", optional=True),
]
QUESTION = {q.field: q for q in QUESTIONS}
CHOICES = {"purpose": PURPOSES, "mode": MODES, "size": SIZES}


def question_text(field: str, purpose: str | None) -> tuple[str, str]:
    """(question, hint) for a field, tailored to the purpose where it helps."""
    q = QUESTION[field]
    text, hint = q.question, q.hint
    if field == "objective" and purpose:
        hint = f"e.g. {OBJECTIVE_EXAMPLES[purpose]}"
    if field == "audience" and purpose == "decide":
        text = "Who makes the decision, and who else will be there? What do they already know, and what worries them?"
    if field == "audience" and purpose == "learn":
        text = "Who are the learners? What can they already do, and why will they need this?"
    return text, hint


def parse_choice(field: str, value: str) -> str:
    """Accept a number, the full name, or an unambiguous start of it."""
    options = list(CHOICES[field])
    v = str(value).strip().lower()
    if v.isdigit() and 1 <= int(v) <= len(options):
        return options[int(v) - 1]
    matches = [o for o in options if o.startswith(v)] if v else []
    if len(matches) == 1:
        return matches[0]
    raise ValueError(f"{field} must be one of {', '.join(options)} (or 1-{len(options)}), not {value!r}")


@dataclass
class Brief:
    purpose: str | None = None
    objective: str | None = None
    audience: str | None = None
    size: str | None = None          # "small" / "large"
    attention: str | None = None     # A: why they should listen now
    benefit: str | None = None       # B: what's in it for them
    credibility: str | None = None   # C: why believe you
    minutes: int | None = None
    mode: str | None = None          # "live" / "read" / "both"

    def __post_init__(self):
        for f in ("purpose", "mode", "size"):
            v = getattr(self, f)
            if v is not None:
                setattr(self, f, parse_choice(f, v))
        if self.minutes is not None:
            try:
                m = float(self.minutes)
            except (TypeError, ValueError):
                raise ValueError(f"minutes must be a number, not {self.minutes!r}") from None
            if m <= 0:
                raise ValueError("minutes must be a positive number")
            self.minutes = int(m) if m == int(m) else m

    @classmethod
    def from_dict(cls, d: dict | None) -> "Brief":
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in names})

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}

    def updated(self, **changes) -> "Brief":
        """Copy with the given fields changed (None values are ignored)."""
        d = asdict(self)
        d.update({k: v for k, v in changes.items() if v is not None})
        return Brief(**d)

    def with_field(self, field: str, value) -> "Brief":
        """Copy with one field set. "" or None clears it; text starting with
        "+" is added to the existing text."""
        if field not in QUESTION:
            raise KeyError(f"no brief field {field!r}; fields are {', '.join(QUESTION)}")
        d = asdict(self)
        if isinstance(value, str):
            value = value.strip()
            if value.startswith("+") and QUESTION[field].kind == "text":
                extra = value[1:].strip()
                value = f"{d[field]} {extra}".strip() if d[field] else extra
        d[field] = value if value not in ("", None) else None
        return Brief(**d)

    @property
    def is_empty(self) -> bool:
        return not self.to_dict()

    def missing(self, include_optional: bool = False) -> list[str]:
        return [q.field for q in QUESTIONS
                if getattr(self, q.field) is None and (include_optional or not q.optional)]

    def placeholders(self) -> dict[str, str]:
        """Values for {audience}, {objective}... in structure prompts."""
        missing = "(not in brief yet)"
        return {
            "audience": self.audience or "the audience",
            "objective": self.objective or missing,
            "attention": self.attention or missing,
            "benefit": self.benefit or missing,
            "credibility": self.credibility or missing,
            "minutes": str(self.minutes) if self.minutes else missing,
        }

    def display_value(self, field: str) -> str | None:
        v = getattr(self, field)
        if v is None:
            return None
        if field == "purpose":
            return f"{v}: the audience {PURPOSES[v][0]}"
        if field == "mode":
            return f"{v}: {MODES[v]}"
        if field == "size":
            return f"{v}: {SIZES[v]}"
        if field == "minutes":
            return f"{v} min"
        return str(v)

    # --- display: a checklist with the command to change each part ------------

    def __str__(self) -> str:
        lines = ["Presentation brief"]
        for q in QUESTIONS:
            v = self.display_value(q.field)
            mark = "✓" if v else ("·" if q.optional else "○")
            lines.append(f"  {mark} {q.label:16s} {v if v else '(to do' + (', optional' if q.optional else '') + ')'}")
        todo = self.missing()
        if todo:
            lines.append(f"Next: deck.brief({todo[0]!r}) asks the next question; "
                         f"deck.brief_walkthrough() asks everything still missing.")
        else:
            lines.append("Change any part with deck.brief('<part>'), e.g. deck.brief('benefit'). "
                         "Next: deck.recommend().")
        return "\n".join(lines)

    __repr__ = __str__

    def _repr_html_(self) -> str:
        rows = []
        for q in QUESTIONS:
            v = self.display_value(q.field)
            cmd = f"<code style='color:#888;font-size:85%'>deck.brief(\"{q.field}\")</code>"
            if v:
                cell = _esc(v)
                mark = "<span style='color:#262'>✓</span>"
            else:
                text, hint = question_text(q.field, self.purpose)
                cell = f"<span style='color:#a60'>{_esc(text)}</span>" + (" <i>(optional)</i>" if q.optional else "")
                mark = "<span style='color:#aaa'>○</span>"
            rows.append(f"<tr><td>{mark}</td><th style='text-align:left;padding-right:1em;vertical-align:top'>{q.label}</th>"
                        f"<td style='text-align:left'>{cell}</td><td style='text-align:left'>{cmd}</td></tr>")
        todo = self.missing()
        foot = (f"Next: <code>deck.brief(\"{todo[0]}\")</code>, or <code>deck.brief_walkthrough()</code> for everything still missing."
                if todo else "Complete. Next: <code>deck.recommend()</code>. Change any part with <code>deck.brief(\"&lt;part&gt;\")</code>.")
        return (f"<div style='font-family:sans-serif'><b>Presentation brief</b><table>{''.join(rows)}</table>"
                f"<div style='color:#555;font-size:90%'>{foot}</div></div>")


def purposes_text() -> str:
    lines = ["What should the audience do differently afterwards?"]
    for i, (k, (desc, _)) in enumerate(PURPOSES.items(), 1):
        lines.append(f"  {i}. {k:11s} the audience {desc}")
    return "\n".join(lines)


def purposes_table() -> str:
    rows = "".join(f"<tr><td>{i}</td><td><code>{k}</code></td><td style='text-align:left'>the audience {v[0]}</td>"
                   f"<td style='text-align:left'><i>{_esc(OBJECTIVE_EXAMPLES[k])}</i></td></tr>"
                   for i, (k, v) in enumerate(PURPOSES.items(), 1))
    return (f"<div style='font-family:sans-serif'><b>What should the audience do differently afterwards?</b>"
            f"<table><tr><th>#</th><th>purpose</th><th>afterwards…</th><th>example objective</th></tr>{rows}</table></div>")


def _esc(s: str) -> str:
    return html.escape(str(s))
