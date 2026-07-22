"""Block model for document rendering pipeline.

The pipeline converts Zhihu HTML → list of ``DocumentBlock`` → terminal output.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class DocumentBlock:
    """Base class for all document blocks."""
    pass


@dataclass
class TextBlock(DocumentBlock):
    """A block of text with Rich markup formatting.

    The ``content`` field contains Rich markup strings (``[bold]…[/bold]``,
    ``[italic]…[/italic]``, etc.) that can be rendered via ``rich.markup.render``.
    """
    content: str


@dataclass
class ImageBlock(DocumentBlock):
    """An image to be displayed in the terminal."""
    url: str
    alt: str = ""
    caption: str | None = None


@dataclass
class FormulaBlock(DocumentBlock):
    """A LaTeX formula to be rendered as an image."""
    tex: str


@dataclass
class Document:
    """A parsed document consisting of ordered blocks."""
    blocks: list[DocumentBlock] = field(default_factory=list)