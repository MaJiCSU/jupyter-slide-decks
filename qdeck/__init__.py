"""qdeck: build a slide deck one slide at a time from Jupyter, rendered by Quarto.

Each slide is its own file (``slides/<key>.qmd``). ``deck.qmd`` just includes
them in order, so the same files feed the per-slide preview, the reveal.js
deck and the pptx.

    from qdeck import Deck
    deck = Deck("mytalk", title="My talk")
    deck.slide("q3", "Q3 revenue", fig, df, reader="detail for readers")

Planning helpers: deck.purpose(), deck.brief(), deck.brief_walkthrough(),
deck.recommend(), deck.scaffold(name),
deck.storyline(), deck.check().
"""

from .brief import Brief
from .content import Figure, Image, Mermaid, Table
from .deck import Deck
from .preview import config

__all__ = ["Brief", "Deck", "Figure", "Image", "Mermaid", "Table", "config"]
