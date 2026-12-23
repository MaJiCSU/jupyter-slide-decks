# qdeck: slide decks from Jupyter, rendered by Quarto

Build a presentation one slide at a time from a working notebook, preview each
slide in the cell, and render the whole deck to **reveal.js** (HTML) and
**PowerPoint** (pptx) from the same source.

**Note:** This project was made with Claude Code and has not been exhaustively checked by human hand as yet.

```python
from qdeck import Deck

deck = Deck("mytalk", "Q3 review")
deck.slide("growth", "EMEA drove the Q3 rise", fig,          # matplotlib figure
           reader="- EMEA +31%\n- NA and APAC flat",          # hidden "slide-doc" notes
           notes="Point at the EMEA line")                    # speaker notes
deck.slide("table", "Q3 by region", columns=[df.style.format("{:.1f}"), "Commentary"])
deck.build()          # mytalk/deck.html + mytalk/deck.pptx
```

## How it works

Each slide is its own file, `slides/<key>.qmd`, with its images in `assets/<key>/`.
`deck.qmd` just includes the slides in order, so re-running a cell replaces
that slide in place. Quarto renders the same files to both formats.

- **Content:** markdown text, matplotlib figures, pandas DataFrames/Stylers
  (native pptx tables), images, and Mermaid diagrams (`Mermaid(...)` or a
  ```` ```{mermaid} ```` block).
- **Reader notes:** detail for people reading the deck later, hidden behind a
  *Notes* button (or the `R` key) in reveal.js and put in the notes pane in pptx.
- **Preview:** each `deck.slide(...)` renders and shows that slide in the cell;
  `deck.present()` shows the whole deck; `deck.build(standalone=True)` also
  writes a single self-contained HTML file.

## Planning a good presentation (optional)

```python
deck.purpose()              # decide / act / contribute / know / learn / believe
deck.brief("audience")      # plain-language questions, one part at a time
deck.recommend()            # structures that fit the brief
deck.scaffold("answer-first")   # draft slides with guidance
deck.storyline()            # the titles alone should tell the story
deck.check()                # gentle warnings: the ask, wordy slides, time...
```

Structures (SCQA, Pyramid, What/So what/Now what, Hero's Journey and more) are
YAML files in `qdeck/structures/`; add your own in `<deck>/structures/` or
`~/.config/qdeck/structures/`.

## Notebooks

- `qdeck_demo.ipynb`: building slides, previewing, diagrams, building the deck.
- `qdeck_planning.ipynb`: purpose, brief, structures, drafts and checks.

## Requirements

- [Quarto](https://quarto.org/docs/get-started/) 1.5 or later on the `PATH`
- Python 3.10+, with `pip install -r requirements.txt`
- Chrome or Chromium for Mermaid diagrams (or `quarto install chrome-headless-shell`)
- In JupyterLab, `jupyter-server-proxy` lets the in-cell preview reach the
  kernel's small file server; without it, previews load from `127.0.0.1` directly.
