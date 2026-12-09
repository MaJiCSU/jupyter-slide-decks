"""The Deck: a folder of slide files plus the order they go in.

    mytalk/
      deck.yml            title/author + slide order        (qdeck writes)
      deck.qmd            front matter + ordered includes   (qdeck writes)
      _format.yml         shared Quarto settings            (yours to edit)
      _reader-notes.html  reader-notes button/panel          (yours to edit)
      slides/<key>.qmd    one file per slide                (qdeck writes)
      assets/<key>/       that slide's images               (qdeck writes)
      deck.html, deck.pptx                                  (build output)
"""

from __future__ import annotations

import re
import shutil
import textwrap
from pathlib import Path
from typing import Any, Iterable, Sequence

import yaml

from . import ask, templates
from .brief import QUESTION, Brief
from .checks import Findings, run_checks
from .content import AssetWriter, to_markdown
from .preview import HTMLView, iframe_html, quarto_render, url_for
from .structures import ROLES, Structure, Suggestions, load_structures, recommend

_UNSET = object()
KEY_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
META_FIELDS = ("title", "subtitle", "author", "date")


class Deck:
    def __init__(
        self,
        path: str | Path,
        title: str | None = None,
        *,
        subtitle: str | None = None,
        author: str | None = None,
        date: str | None = None,
        theme: str = "simple",
    ):
        """Open the deck folder at ``path``, creating it if needed.

        Metadata given here updates the deck; omitted values are kept.
        ``theme`` is only used when the folder is first created (after that,
        edit ``_format.yml``).
        """
        self.root = Path(path).expanduser().resolve()
        (self.root / "slides").mkdir(parents=True, exist_ok=True)
        (self.root / "assets").mkdir(exist_ok=True)
        self._write_if_missing("_format.yml", templates.FORMAT_YML.format(theme=theme))
        self._write_if_missing("_reader-notes.html", templates.READER_NOTES_HTML)
        self._write_if_missing(".gitignore", "_preview*\n_standalone*\ndeck_files/\n")
        self._write_if_missing("_qdeck.lua", templates.QDECK_LUA)
        fmt = (self.root / "_format.yml").read_text()
        if "_qdeck.lua" not in fmt or "mermaid-format" not in fmt:
            print(f"Note: {self.root.name}/_format.yml predates diagram support. For tidy Mermaid diagrams add\n"
                  "  under revealjs:  mermaid-format: svg\n"
                  "  under pptx:      filters: [quarto, _qdeck.lua]")

        self.meta: dict[str, Any] = {}
        self.order: list[str] = []
        self.roles: dict[str, str] = {}
        self._brief = Brief()
        self._load()
        for k, v in dict(title=title, subtitle=subtitle, author=author, date=date).items():
            if v is not None:
                self.meta[k] = v
        self._save()

    # --- adding and arranging slides ---------------------------------------

    def slide(
        self,
        key: str,
        title: str | None = None,
        *content: Any,
        columns: Sequence[Any] | None = None,
        widths: Sequence[str] | None = None,
        notes: str | None = None,
        reader: Any = None,
        classes: Iterable[str] = (),
        attrs: dict[str, str] | None = None,
        role: str | None = None,
        at: int | None = None,
        after: str | None = None,
        before: str | None = None,
        preview: bool = True,
    ) -> "SlideView":
        """Create or replace the slide called ``key``.

        content   items stacked top to bottom: str (markdown), matplotlib
                  figure, DataFrame/Styler, Path to an image, or
                  qdeck.Figure/Image/Table for options.
        columns   side-by-side columns instead (or after content): a list where
                  each entry is one item or a list of items. ``widths`` e.g.
                  ["60%", "40%"]. Two columns use pptx's "Two Content" layout.
        notes     speaker notes (presenter view in reveal.js; notes pane in pptx).
        reader    reader notes: hidden behind the Notes button / R key in
                  reveal.js; added to the notes pane in pptx (for now).
        classes, attrs   extra reveal.js slide classes/attributes, e.g.
                  classes=["center"], attrs={"background-color": "#223"}.
        role      what the slide does for the brief, used by deck.check():
                  "ask", "answer", "attention", "benefit" or "credibility".
                  Kept when the slide is re-run without one; role="" clears it.
        at / after / before   position (at is 1-based). A new slide without
                  one goes at the end; an existing slide keeps its place.
        """
        self._check_key(key)
        if role:
            if role not in ROLES:
                raise ValueError(f"role must be one of {sorted(ROLES)}")
            self.roles[key] = role
        elif role == "":
            self.roles.pop(key, None)
        assets = AssetWriter(self.root, key)
        assets.reset()

        body = [to_markdown(c, assets) for c in content]
        if columns:
            body.append(self._columns_md(columns, widths, assets))
        reader_md = self._items_md(reader, assets)

        text = self._heading(2, title, key, classes, attrs)
        for block in body:
            if block:
                text += block + "\n\n"
        text += self._notes_md(notes, reader_md)
        self._write_slide(key, text)
        self._place(key, at, after, before)
        return SlideView(self, key, preview)

    def section(self, key: str, title: str, *content: Any, notes: str | None = None,
                at: int | None = None, after: str | None = None, before: str | None = None,
                preview: bool = True) -> "SlideView":
        """A section divider slide (pptx "Section Header" layout)."""
        self._check_key(key)
        self.roles.pop(key, None)
        assets = AssetWriter(self.root, key)
        assets.reset()
        text = self._heading(1, title, key, (), None)
        for c in content:
            md = to_markdown(c, assets)
            if md:
                text += md + "\n\n"
        text += self._notes_md(notes, "")
        self._write_slide(key, text)
        self._place(key, at, after, before)
        return SlideView(self, key, preview)

    def remove(self, key: str) -> None:
        """Delete a slide and its assets."""
        self._key_or_raise(key)
        self.order.remove(key)
        self.roles.pop(key, None)
        (self.root / "slides" / f"{key}.qmd").unlink(missing_ok=True)
        shutil.rmtree(self.root / "assets" / key, ignore_errors=True)
        for f in self.root.glob(f"_preview-{key}.html"):
            f.unlink()
        self._save()

    def move(self, key: str, *, at: int | None = None, after: str | None = None,
             before: str | None = None) -> None:
        self._key_or_raise(key)
        self.order.remove(key)
        self._place(key, at, after, before, force=True)

    @property
    def keys(self) -> list[str]:
        return list(self.order)

    def __len__(self) -> int:
        return len(self.order)

    def title_of(self, key: str) -> str:
        path = self.root / "slides" / f"{key}.qmd"
        first = path.read_text().splitlines()[0] if path.exists() else ""
        return re.sub(r"\s*\{#.*\}\s*$", "", first.lstrip("#").strip())

    def source_of(self, key: str) -> str:
        path = self.root / "slides" / f"{key}.qmd"
        return path.read_text() if path.exists() else ""

    def _heading_line(self, key: str) -> str:
        src = self.source_of(key)
        return src.splitlines()[0] if src else ""

    def is_draft(self, key: str) -> bool:
        return ".qd-draft" in self._heading_line(key)

    def is_section(self, key: str) -> bool:
        return self._heading_line(key).startswith("# ")

    # --- planning: brief, structures, drafts, checks ----------------------------

    def purpose(self, name: str | None = None) -> Brief:
        """Choose the presentation's purpose.

        deck.purpose("decide") sets it (a number 1-6 or the start of the name
        also works). deck.purpose() lists the six purposes, asks you to pick
        one, then offers to go through the rest of the brief.
        """
        if name is not None:
            self._set_brief(self._brief.with_field("purpose", name))
            return self._brief
        before = self._brief.purpose
        ask.ask_one(self, "purpose")
        if self._brief.purpose and self._brief.purpose != before and self._brief.missing():
            if ask.ask_yes("Carry on with the rest of the brief now?"):
                return ask.walkthrough(self)
        return self._brief

    def brief(self, part: str | None = None, text: Any = _UNSET, *, reset: bool = False, **parts) -> Brief:
        """Show, ask about, or change the presentation brief (saved in deck.yml).

        deck.brief()                         show it as a checklist
        deck.brief("audience")               ask the audience question
        deck.brief("audience", "Board, 6")   set it
        deck.brief("audience", "+ and CFO")  add to what's there
        deck.brief("credibility", "")        clear it
        deck.brief(minutes=15, mode="live")  set several at once
        deck.brief(reset=True)               start again

        Parts, in the order deck.brief_walkthrough() asks them: purpose,
        objective, audience, attention, benefit, credibility, minutes, mode,
        size. Each has a plain question; deck.brief("<part>") shows it.
        """
        if reset:
            self._set_brief(Brief())
        if part is not None:
            if part not in QUESTION:
                raise KeyError(f"no brief part {part!r}; parts are {', '.join(QUESTION)}")
            if text is _UNSET:
                return ask.ask_one(self, part)
            self._set_brief(self._brief.with_field(part, text))
        b = self._brief
        for k, v in parts.items():
            b = b.with_field(k, v)
        if parts:
            self._set_brief(b)
        return self._brief

    def brief_walkthrough(self, everything: bool = False) -> Brief:
        """Ask the brief questions still unanswered, one after another
        (everything=True asks all of them; Enter keeps an answer)."""
        return ask.walkthrough(self, everything=everything)

    def get_brief(self) -> Brief:
        return self._brief

    def _set_brief(self, brief: Brief) -> None:
        self._brief = brief
        self._save()

    def structures(self) -> dict[str, Structure]:
        """All structures: built-in, ~/.config/qdeck/structures, <deck>/structures."""
        return load_structures([self.root / "structures"])

    def structure(self, name: str) -> Structure:
        """One structure (displays its slides and prompts)."""
        all_ = self.structures()
        if name not in all_:
            raise KeyError(f"no structure {name!r}; available: {sorted(all_)}")
        return all_[name]

    def recommend(self, top: int = 3) -> Suggestions:
        """Suggest structures for the brief (top=0 lists every match)."""
        return Suggestions(recommend(self._brief, self.structures(), top), self._brief)

    def scaffold(self, name: str, *, prefix: str = "", overwrite: bool = False) -> "Storyline":
        """Add draft slides for a structure, in order, at the end of the deck.

        Each draft shows the structure's prompt (filled in from the brief) and
        is replaced when you call deck.slide() with the same key. Existing
        finished slides with those keys are left alone unless overwrite=True;
        existing drafts are refreshed. ``prefix`` namespaces the keys, e.g.
        prefix="q3-" gives "q3-what", "q3-so-what"...
        """
        st = self.structure(name)
        values = self._brief.placeholders()
        skipped = []
        for sec in st.sections:
            key = prefix + sec.key
            if key in self.order and not self.is_draft(key) and not overwrite:
                skipped.append(key)
                continue
            prompt = sec.prompt.format_map(_KeepMissing(values))
            title = st.title.replace('"', "'")
            body = f'::: {{.callout-tip title="Draft · {title}"}}\n{prompt}\n\n{self._brief_lines(sec.role)}\n:::'
            reader = f"*{st.title}*: {st.why}" if st.why else None
            self.slide(key, sec.title, body, classes=["qd-draft"], role=sec.role or "",
                       reader=reader, preview=False)
        if skipped:
            print(f"kept existing slides: {', '.join(skipped)} (overwrite=True to replace)")
        return self.storyline()

    def _brief_lines(self, role: str | None) -> str:
        """The parts of the brief relevant to a draft slide, as markdown."""
        b = self._brief
        picks = [("Audience", b.audience)]
        picks += {
            "attention": [("Attention hook", b.attention)],
            "benefit": [("Benefit", b.benefit)],
            "credibility": [("Credibility", b.credibility)],
            "answer": [("Objective", b.objective), ("Benefit", b.benefit)],
            "ask": [("Objective", b.objective)],
        }.get(role or "", [])
        lines = [f"**{label}:** {value}" for label, value in picks if value]
        return ("*From your brief*  \n" + "  \n".join(lines)) if lines else ""

    def storyline(self) -> "Storyline":
        """The slide titles in order: read alone, they should tell the story."""
        return Storyline(self)

    def check(self) -> Findings:
        """Gentle checks against the brief: the ask, drafts, time, wordy
        slides, label-style titles."""
        return Findings(run_checks(self))

    # --- viewing and building -----------------------------------------------

    def show(self, ref: int | str) -> HTMLView:
        """Preview one slide (by 1-based number or key) in the cell."""
        key = self._resolve(ref)
        return SlideView(self, key, preview=True)

    def build(self, formats: Sequence[str] = ("revealjs", "pptx"), *, standalone: bool = False) -> dict[str, Path]:
        """Render the whole deck to deck.html / deck.pptx.

        ``standalone=True`` also writes deck-standalone.html: one file with
        everything inlined (about 4 MB). It works offline, can be emailed, and
        opens in JupyterLab's HTML viewer (after "Trust HTML"). deck.html
        can't, because Jupyter refuses the viewer's requests for deck_files/.
        """
        self._write_deck_qmd()
        out = {}
        for fmt in formats:
            secs = quarto_render(self.root, "deck.qmd", fmt)
            ext = {"revealjs": "html"}.get(fmt, fmt)
            out[fmt] = self.root / f"deck.{ext}"
            print(f"{fmt:10s} -> {out[fmt]}  ({secs:.1f}s)")
        if standalone:
            # Render from a copy: an embedded render deletes <input>_files/,
            # and deck.html still needs deck_files/.
            tmp = self.root / "_standalone.qmd"
            tmp.write_text((self.root / "deck.qmd").read_text())
            try:
                secs = quarto_render(self.root, tmp.name, "revealjs", output="deck-standalone.html",
                                     extra=["-M", "embed-resources:true"])
            finally:
                tmp.unlink(missing_ok=True)
            out["standalone"] = self.root / "deck-standalone.html"
            print(f"{'standalone':10s} -> {out['standalone']}  ({secs:.1f}s)")
        return out

    def present(self, start: int | str | None = None, *, build: bool = True, height: int = 540) -> HTMLView:
        """Build the reveal.js deck and show it in the cell, with a link to
        open it full-size in a browser tab (F = fullscreen, S = speaker view,
        R = reader notes)."""
        if build:
            self.build(("revealjs",))
        frag = self._resolve(start) if start is not None else ""
        url = url_for(self.root, "deck.html", frag)
        return HTMLView(iframe_html(url, f"<b>{self.root.name}</b> &middot; {len(self)} slides", height),
                        f"deck: {url}")

    def _repr_html_(self) -> str:
        rows = "".join(
            f"<tr><td>{i}</td><td><code>{k}</code></td><td style='text-align:left'>{self.title_of(k)}</td>"
            f"<td>{self.roles.get(k, '')}</td><td>{'draft' if self.is_draft(k) else ''}</td></tr>"
            for i, k in enumerate(self.order, 1)
        )
        title = self.meta.get("title", self.root.name)
        return (f"<b>{title}</b> ({len(self)} slides, {self.root})"
                f"<table><tr><th>#</th><th>key</th><th>title</th><th>role</th><th></th></tr>{rows}</table>")

    def __repr__(self) -> str:
        return f"Deck({str(self.root)!r}, slides={self.order})"

    # --- internals --------------------------------------------------------------

    def _render_preview(self, key: str) -> str:
        qmd = "---\nmetadata-files: [_format.yml]\n---\n\n" + f"{{{{< include slides/{key}.qmd >}}}}\n"
        (self.root / "_preview.qmd").write_text(qmd)
        out = f"_preview-{key}.html"
        quarto_render(self.root, "_preview.qmd", "revealjs", output=out)
        return out

    def _heading(self, level: int, title: str | None, key: str, classes: Iterable[str], attrs: dict | None) -> str:
        parts = [f"#{key}"] + [f".{c}" for c in classes]
        parts += [f'{k}="{v}"' for k, v in (attrs or {}).items()]
        return f"{'#' * level} {title or ''} {{{' '.join(parts)}}}\n\n"

    def _columns_md(self, columns: Sequence[Any], widths: Sequence[str] | None, assets: AssetWriter) -> str:
        if widths and len(widths) != len(columns):
            raise ValueError("widths must have one entry per column")
        default = f"{100 // len(columns)}%"
        out = ":::: {.columns}\n"
        for i, col in enumerate(columns):
            w = widths[i] if widths else default
            out += f'::: {{.column width="{w}"}}\n{self._items_md(col, assets)}\n:::\n'
        return out + "::::"

    @staticmethod
    def _items_md(items: Any, assets: AssetWriter) -> str:
        if items is None:
            return ""
        if not isinstance(items, (list, tuple)):
            items = [items]
        return "\n\n".join(md for md in (to_markdown(i, assets) for i in items) if md)

    @staticmethod
    def _notes_md(notes: str | None, reader_md: str) -> str:
        text = ""
        if reader_md:
            # reveal.js: hidden panel content. pptx: dropped here, see below.
            text += f'::: {{.content-visible when-format="html"}}\n::: {{.reader-notes}}\n{reader_md}\n:::\n:::\n\n'
        notes_md = textwrap.dedent(notes).strip() if notes else ""
        if notes_md or reader_md:
            text += "::: {.notes}\n"
            if notes_md:
                text += notes_md + "\n\n"
            if reader_md:
                # pptx has no hidden panel yet, so reader notes go in the notes pane.
                text += ('::: {.content-visible unless-format="html"}\n'
                         f"**Reader notes**\n\n{reader_md}\n:::\n")
            text += ":::\n"
        return text

    def _write_slide(self, key: str, text: str) -> None:
        (self.root / "slides" / f"{key}.qmd").write_text(text.rstrip() + "\n")

    def _place(self, key: str, at: int | None, after: str | None, before: str | None, force: bool = False) -> None:
        given = sum(x is not None for x in (at, after, before))
        if given > 1:
            raise ValueError("give at most one of at / after / before")
        if key in self.order and not given and not force:
            self._save()
            return
        if key in self.order:
            self.order.remove(key)
        if at is not None:
            idx = max(0, min(at - 1, len(self.order)))
        elif after is not None:
            idx = self.order.index(self._key_or_raise(after)) + 1
        elif before is not None:
            idx = self.order.index(self._key_or_raise(before))
        else:
            idx = len(self.order)
        self.order.insert(idx, key)
        self._save()

    def _resolve(self, ref: int | str) -> str:
        if isinstance(ref, int):
            if not 1 <= ref <= len(self.order):
                raise IndexError(f"slide {ref} doesn't exist (deck has {len(self.order)})")
            return self.order[ref - 1]
        return self._key_or_raise(ref)

    def _key_or_raise(self, key: str) -> str:
        if key not in self.order:
            raise KeyError(f"no slide {key!r}; slides are {self.order}")
        return key

    @staticmethod
    def _check_key(key: str) -> None:
        if not KEY_RE.match(key):
            raise ValueError(f"slide key {key!r} must start with a letter and use only letters, digits, - and _")

    def _write_if_missing(self, name: str, text: str) -> None:
        p = self.root / name
        if not p.exists():
            p.write_text(text)

    def _load(self) -> None:
        p = self.root / "deck.yml"
        if p.exists():
            data = yaml.safe_load(p.read_text()) or {}
            self.meta = {k: data[k] for k in META_FIELDS if data.get(k) is not None}
            self.order = [k for k in data.get("slides", []) if (self.root / "slides" / f"{k}.qmd").exists()]
            self.roles = {k: v for k, v in (data.get("roles") or {}).items() if k in self.order}
            self._brief = Brief.from_dict(data.get("brief"))

    def _save(self) -> None:
        data = dict(self.meta)
        if not self._brief.is_empty:
            data["brief"] = self._brief.to_dict()
        roles = {k: self.roles[k] for k in self.order if k in self.roles}
        if roles:
            data["roles"] = roles
        data["slides"] = self.order
        (self.root / "deck.yml").write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True))
        self._write_deck_qmd()

    def _write_deck_qmd(self) -> None:
        front = {**self.meta, "metadata-files": ["_format.yml"]}
        # (a comment in the body would become an empty slide, so it goes in the YAML)
        text = ("---\n# Generated by qdeck from deck.yml: edits here are overwritten.\n"
                + yaml.safe_dump(front, sort_keys=False, allow_unicode=True) + "---\n\n")
        text += "".join(f"{{{{< include slides/{k}.qmd >}}}}\n\n" for k in self.order)
        (self.root / "deck.qmd").write_text(text)


class SlideView(HTMLView):
    """Returned by Deck.slide(): displays a rendered preview of that slide."""

    def __init__(self, deck: Deck, key: str, preview: bool):
        self.deck, self.key = deck, key
        n = deck.order.index(key) + 1
        label = f"slide {n}/{len(deck)} &middot; <code>{key}</code>"
        if preview:
            out = deck._render_preview(key)
            url = url_for(deck.root, out, key)
            super().__init__(iframe_html(url, label), f"slide {n} {key!r}: {url}")
        else:
            super().__init__(f"<div style='font:12px sans-serif'>saved {label}</div>", f"slide {n} {key!r}")

    @property
    def path(self) -> Path:
        return self.deck.root / "slides" / f"{self.key}.qmd"

    @property
    def source(self) -> str:
        """The generated .qmd text, handy for seeing what was written."""
        return self.path.read_text()


class _KeepMissing(dict):
    """format_map helper: unknown {names} stay as they are."""

    def __missing__(self, key):
        return "{" + key + "}"


class Storyline(HTMLView):
    """Slide titles in order, with roles and drafts marked. The headline test:
    read alone, the titles should tell the story."""

    def __init__(self, deck: Deck):
        import html as _html

        b = deck.get_brief()
        lines, items = [], []
        for i, k in enumerate(deck.keys, 1):
            title = deck.title_of(k) or "(no title)"
            role = deck.roles.get(k)
            draft = deck.is_draft(k)
            tag = (f" [{role}]" if role else "") + (" (draft)" if draft else "")
            lines.append(f"{i:2d}. {'## ' if deck.is_section(k) else ''}{title}{tag}")
            style = "color:#999;font-style:italic" if draft else ""
            t = _html.escape(title)
            t = f"<b>{t}</b>" if deck.is_section(k) else t
            badge = (f" <span style='font-size:80%;background:#e8eefc;color:#2a5db0;border-radius:8px;padding:0 6px'>{role}</span>"
                     if role else "")
            items.append(f"<li style='{style}'>{t}{badge}{' <small>draft</small>' if draft else ''}"
                         f" <code style='color:#888;font-size:80%'>{k}</code></li>")
        head = ""
        if b.objective:
            head = f"<div><b>Objective:</b> {_html.escape(b.objective)}</div>"
        html_str = (f"<div style='font-family:sans-serif'>{head}<ol style='margin-top:4px'>{''.join(items)}</ol></div>"
                    if items else "<i>No slides yet.</i>")
        text = (f"Objective: {b.objective}\n" if b.objective else "") + "\n".join(lines)
        super().__init__(html_str, text)
