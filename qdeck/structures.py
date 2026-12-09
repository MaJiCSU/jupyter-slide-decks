"""Presentation structures: loading the YAML library and suggesting one.

Built-in structures live in qdeck/structures/*.yml. Add your own by putting
YAML files in <deck>/structures/ or ~/.config/qdeck/structures/ (a file with
the same name as a built-in one replaces it). Format:

    title: What / So what / Now what
    purposes: [know, act]        # first one is the best fit
    minutes: [3, 20]             # range it works well for
    audience: any                # small / large / any
    read: false                  # true if it works well as a read-ahead
    summary: one line shown in suggestions
    why: why this structure works
    sections:
      - key: what                # slide key used by scaffold
        title: What's new        # draft slide title
        role: ask                # optional: ask / answer / attention / benefit / credibility
        prompt: >                # guidance; may use {audience} {objective}
          ...                    # {attention} {benefit} {credibility} {minutes}
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from .brief import Brief

BUILTIN_DIR = Path(__file__).parent / "structures"
USER_DIR = Path("~/.config/qdeck/structures").expanduser()
ROLES = {"ask", "answer", "attention", "benefit", "credibility"}


@dataclass
class Section:
    key: str
    title: str
    prompt: str = ""
    role: str | None = None


@dataclass
class Structure:
    name: str
    title: str
    purposes: list[str]
    sections: list[Section]
    minutes: tuple[float, float] | None = None
    audience: str = "any"
    read: bool = False
    summary: str = ""
    why: str = ""
    source: Path | None = None

    @classmethod
    def from_file(cls, path: Path) -> "Structure":
        d = yaml.safe_load(path.read_text()) or {}
        try:
            sections = [Section(key=s["key"], title=s.get("title", s["key"]),
                                prompt=" ".join(str(s.get("prompt", "")).split()),
                                role=s.get("role")) for s in d["sections"]]
        except (KeyError, TypeError) as e:
            raise ValueError(f"{path}: each section needs at least a 'key' ({e})") from None
        for s in sections:
            if s.role and s.role not in ROLES:
                raise ValueError(f"{path}: section {s.key!r} has unknown role {s.role!r} (use one of {sorted(ROLES)})")
        mins = d.get("minutes")
        return cls(name=path.stem, title=d.get("title", path.stem), purposes=list(d.get("purposes", [])),
                   sections=sections, minutes=tuple(mins) if mins else None,
                   audience=d.get("audience", "any"), read=bool(d.get("read", False)),
                   summary=d.get("summary", ""), why=d.get("why", ""), source=path)

    def _repr_html_(self) -> str:
        rows = "".join(
            f"<tr><td><code>{s.key}</code></td><td style='text-align:left'><b>{_e(s.title)}</b>"
            f"{' <i>(' + s.role + ')</i>' if s.role else ''}</td><td style='text-align:left'>{_e(s.prompt)}</td></tr>"
            for s in self.sections)
        mins = f"{self.minutes[0]:g}–{self.minutes[1]:g} min" if self.minutes else ""
        return (f"<div style='font-family:sans-serif'><b>{_e(self.title)}</b> <code>{self.name}</code> "
                f"<span style='color:#666'>{', '.join(self.purposes)} · {mins} · audience: {self.audience}</span>"
                f"<br>{_e(self.summary)}<br><i>{_e(self.why)}</i>"
                f"<table><tr><th>key</th><th>slide</th><th>prompt</th></tr>{rows}</table></div>")


def load_structures(extra_dirs: list[Path] | None = None) -> dict[str, Structure]:
    """Built-ins, then ~/.config/qdeck/structures, then extra_dirs (later wins)."""
    found: dict[str, Structure] = {}
    for d in [BUILTIN_DIR, USER_DIR, *(extra_dirs or [])]:
        if d and Path(d).is_dir():
            for p in sorted(Path(d).glob("*.y*ml")):
                found[p.stem] = Structure.from_file(p)
    return found


@dataclass
class Suggestion:
    structure: Structure
    score: int
    reasons: list[str] = field(default_factory=list)


def recommend(brief: Brief, structures: dict[str, Structure], top: int = 3) -> list[Suggestion]:
    """Rank structures for a brief. Purpose matters most; time, audience size
    and read-ahead mode adjust the order."""
    out = []
    for s in structures.values():
        score, why = 0, []
        if brief.purpose:
            if brief.purpose not in s.purposes:
                continue
            if s.purposes[0] == brief.purpose:
                score += 3
                why.append(f"made for '{brief.purpose}'")
            else:
                score += 2
                why.append(f"also works for '{brief.purpose}'")
        if brief.minutes and s.minutes:
            lo, hi = s.minutes
            if lo <= brief.minutes <= hi:
                score += 1
                why.append(f"fits {brief.minutes} min")
            else:
                score -= 2
                why.append(f"designed for {lo:g}–{hi:g} min")
        if brief.size and s.audience != "any":
            if brief.size == s.audience:
                score += 1
                why.append(f"suits a {brief.size} audience")
            else:
                score -= 1
                why.append(f"better for a {s.audience} audience")
        if brief.mode in ("read", "both") and s.read:
            score += 1
            why.append("works well as a read-ahead")
        out.append(Suggestion(s, score, why))
    out.sort(key=lambda x: (-x.score, x.structure.name))
    return out[:top] if top else out


class Suggestions(list):
    """List of Suggestion that displays as a table in Jupyter."""

    def __init__(self, items, brief: Brief):
        super().__init__(items)
        self.brief = brief

    def _repr_html_(self) -> str:
        if not self:
            return "<i>No structure matches this brief. Try deck.structures() to see them all.</i>"
        rows = "".join(
            f"<tr><td>{i}</td><td style='text-align:left'><b>{_e(s.structure.title)}</b><br>"
            f"<code>deck.scaffold(\"{s.structure.name}\")</code></td>"
            f"<td style='text-align:left'>{_e(s.structure.summary)}<br><span style='color:#666'>{_e('; '.join(s.reasons))}</span></td>"
            f"<td style='text-align:left'>{' → '.join(_e(x.title) for x in s.structure.sections)}</td></tr>"
            for i, s in enumerate(self, 1))
        head = "" if self.brief.purpose else "<p style='color:#a60'>No purpose in the brief yet, so this is unranked.</p>"
        return (f"<div style='font-family:sans-serif'>{head}<table><tr><th>#</th><th>structure</th>"
                f"<th>why</th><th>slides</th></tr>{rows}</table></div>")

    def __repr__(self) -> str:
        return "\n".join(f"{i}. {s.structure.name}: {s.structure.title} ({'; '.join(s.reasons)})"
                         for i, s in enumerate(self, 1))


def _e(s) -> str:
    return html.escape(str(s))
