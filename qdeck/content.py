"""Turn Python objects (text, figures, tables, images) into Quarto markdown.

Every converter returns a markdown string. Figures and images are written
into the slide's asset folder, which is cleared each time the slide is
rewritten, so re-running a cell never leaves stale files behind.
"""

from __future__ import annotations

import shutil
import textwrap
from dataclasses import dataclass
from pathlib import Path
from typing import Any

IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"}


# --- explicit wrappers, for when you want to pass options -------------------


@dataclass
class Figure:
    """A matplotlib figure with options. ``width`` is a CSS size, e.g. "60%"."""

    fig: Any
    alt: str = ""
    width: str | None = None
    dpi: int = 200


@dataclass
class Image:
    """An image file on disk. It is copied into the deck's assets."""

    path: str | Path
    alt: str = ""
    width: str | None = None


@dataclass
class Mermaid:
    """A Mermaid diagram (flowchart, sequence, timeline, mindmap...).

    Rendered by Quarto: an SVG in reveal.js (live mermaid.js if you remove
    ``mermaid-format: svg`` from _format.yml) and a picture in pptx. Both
    need Chrome or Chromium on the machine (or ``quarto install
    chrome-headless-shell``). In markdown text you can also write the block
    yourself: ```{mermaid} ... ```.

    ``width``/``height`` are in inches (the slide is 13.3 x 7.5).
    """

    code: str
    width: float | None = None
    height: float | None = None
    caption: str | None = None


@dataclass
class Table:
    """A DataFrame (or Styler) with options.

    ``index``: include the index column (default: only if it isn't a plain
    0..n-1 range). ``floatfmt``: format applied to float cells, e.g. "{:,.1f}".
    """

    data: Any
    index: bool | None = None
    floatfmt: str | None = None


# --- conversion ---------------------------------------------------------------


class AssetWriter:
    """Hands out file names in assets/<key>/ for one slide."""

    def __init__(self, deck_root: Path, key: str):
        self.root = deck_root
        self.dir = deck_root / "assets" / key
        self.count = 0

    def reset(self) -> None:
        if self.dir.exists():
            shutil.rmtree(self.dir)

    def new_path(self, suffix: str) -> Path:
        self.dir.mkdir(parents=True, exist_ok=True)
        self.count += 1
        return self.dir / f"{self.count}{suffix}"

    def rel(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()


def to_markdown(item: Any, assets: AssetWriter) -> str:
    """Convert one content item to markdown."""
    if item is None:
        return ""
    if isinstance(item, str):
        return textwrap.dedent(item).strip()
    if isinstance(item, Figure):
        return _figure(item, assets)
    if isinstance(item, Image):
        return _image(item, assets)
    if isinstance(item, Table):
        return _table(item)
    if isinstance(item, Mermaid):
        return _mermaid(item)
    if isinstance(item, Path):
        return _image(Image(item), assets)
    if _is_matplotlib_figure(item):
        return _figure(Figure(item), assets)
    if _is_matplotlib_axes(item):
        return _figure(Figure(item.figure), assets)
    if _is_styler(item) or _is_dataframe(item):
        return _table(Table(item))
    if _is_series(item):
        return _table(Table(item.to_frame()))
    # IPython.display.Markdown / HTML-like objects
    if type(item).__name__ == "Markdown" and hasattr(item, "data"):
        return str(item.data).strip()
    if hasattr(item, "_repr_png_"):
        png = item._repr_png_()
        if png:
            path = assets.new_path(".png")
            path.write_bytes(png)
            return f"![]({assets.rel(path)})"
    raise TypeError(
        f"Don't know how to put a {type(item).__name__} on a slide. "
        "Use a str (markdown), matplotlib figure, DataFrame/Styler, Path, "
        "or qdeck.Figure / qdeck.Image / qdeck.Table."
    )


def _attrs(alt: str = "", width: str | None = None) -> str:
    parts = []
    if alt:
        parts.append(f'fig-alt="{_escape_attr(alt)}"')
    if width:
        parts.append(f'width="{width}"')
    return "{" + " ".join(parts) + "}" if parts else ""


def _figure(f: Figure, assets: AssetWriter) -> str:
    path = assets.new_path(".png")
    f.fig.savefig(path, dpi=f.dpi, bbox_inches="tight")
    return f"![]({assets.rel(path)}){_attrs(f.alt, f.width)}"


def _image(img: Image, assets: AssetWriter) -> str:
    src = Path(img.path).expanduser()
    if not src.exists():
        raise FileNotFoundError(src)
    if src.suffix.lower() not in IMAGE_SUFFIXES:
        raise ValueError(f"{src} doesn't look like an image")
    dest = assets.new_path(src.suffix.lower())
    shutil.copyfile(src, dest)
    return f"![]({assets.rel(dest)}){_attrs(img.alt, img.width)}"


def _mermaid(m: Mermaid) -> str:
    opts = []
    if m.width:
        opts.append(f"%%| fig-width: {m.width:g}")
    if m.height:
        opts.append(f"%%| fig-height: {m.height:g}")
    if m.caption:
        opts.append(f'%%| fig-cap: "{_escape_attr(m.caption)}"')
    body = textwrap.dedent(m.code).strip()
    return "```{mermaid}\n" + "".join(o + "\n" for o in opts) + body + "\n```"


def _table(t: Table) -> str:
    data = t.data
    if _is_styler(data):
        # reveal.js gets the styled HTML; pptx gets a plain (native) table
        # that keeps the Styler's number formatting but not its colours.
        import pandas as pd

        index = t.index
        if index is None:
            index = not isinstance(data.data.index, pd.RangeIndex)
        if not index:
            data.hide(axis="index")
        html = data.to_html()
        plain = _styler_pipe_table(data, index)
        return (
            "::: {.content-visible when-format=\"html\"}\n"
            f"```{{=html}}\n{html}\n```\n"
            ":::\n\n"
            "::: {.content-visible unless-format=\"html\"}\n"
            f"{plain}\n"
            ":::"
        )
    return _pipe_table(data, t.index, t.floatfmt)


def _pipe_table(df, index: bool | None, floatfmt: str | None) -> str:
    import pandas as pd

    if index is None:
        index = not isinstance(df.index, pd.RangeIndex)
    if index:
        df = df.reset_index()

    def cell(v) -> str:
        if pd.api.types.is_scalar(v) and pd.isna(v):
            s = ""
        elif floatfmt and isinstance(v, float):
            s = floatfmt.format(v)
        else:
            s = str(v)
        return s.replace("|", r"\|").replace("\n", " ")

    header = [cell(c) for c in df.columns]
    numeric = [pd.api.types.is_numeric_dtype(df[c]) for c in df.columns]
    align = ["---:" if n else ":---" for n in numeric]
    lines = [
        "| " + " | ".join(header) + " |",
        "|" + "|".join(align) + "|",
    ]
    for row in df.itertuples(index=False):
        lines.append("| " + " | ".join(cell(v) for v in row) + " |")
    return "\n".join(lines)


def _styler_pipe_table(styler, index: bool) -> str:
    """Pipe table from a Styler's formatted text (single-level columns)."""
    import pandas as pd

    sep = "\x1f"
    lines = [ln.split(sep) for ln in styler.to_string(delimiter=sep).splitlines()]
    header, rows = lines[0], lines[1:]
    names = [n for n in styler.data.index.names]
    if index and any(n is not None for n in names) and rows:
        # pandas puts index names on their own row under the header
        nlev = len(names)
        header = [n or "" for n in names] + header[nlev:]
        rows = rows[1:]
    df = styler.data
    numeric = [pd.api.types.is_numeric_dtype(df[c]) for c in df.columns]
    if index:
        numeric = [False] * df.index.nlevels + numeric
    width = len(header)
    numeric = (numeric + [False] * width)[:width]

    def esc(s: str) -> str:
        return s.replace("|", r"\|")

    out = [
        "| " + " | ".join(esc(h) for h in header) + " |",
        "|" + "|".join("---:" if n else ":---" for n in numeric) + "|",
    ]
    for r in rows:
        r = (r + [""] * width)[:width]
        out.append("| " + " | ".join(esc(c) for c in r) + " |")
    return "\n".join(out)


def _escape_attr(s: str) -> str:
    return s.replace("\\", "\\\\").replace('"', '\\"')


def _is_matplotlib_figure(obj) -> bool:
    return type(obj).__module__.startswith("matplotlib") and hasattr(obj, "savefig")


def _is_matplotlib_axes(obj) -> bool:
    return type(obj).__module__.startswith("matplotlib") and hasattr(obj, "figure") and hasattr(obj, "plot")


def _is_dataframe(obj) -> bool:
    return type(obj).__name__ == "DataFrame" and type(obj).__module__.startswith("pandas")


def _is_series(obj) -> bool:
    return type(obj).__name__ == "Series" and type(obj).__module__.startswith("pandas")


def _is_styler(obj) -> bool:
    return type(obj).__name__ == "Styler" and type(obj).__module__.startswith("pandas")
