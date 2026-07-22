"""Document renderer — orchestrates the full rendering pipeline.

HTML → ``HtmlParser`` → ``DocumentBlock`` list → ``GraphicsRenderer`` → terminal output.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .graphics import GraphicsRenderer
from .html_parser import HtmlParser
from .media_fetcher import MediaFetcher

if TYPE_CHECKING:
    from zhihu_cli.client import ZhihuClient


class DocumentRenderer:
    """Orchestrates the full rendering pipeline.

    Args:
        client: An authenticated ``ZhihuClient``, or ``None`` for text-only
            rendering (no media download).
    """

    def __init__(self, client: ZhihuClient | None = None) -> None:
        self._parser = HtmlParser()
        self._fetcher = MediaFetcher(client)
        self._graphics = GraphicsRenderer(self._fetcher)

    def render(
        self,
        html: str,
        *,
        media: bool = True,
        formula: bool = True,
    ) -> None:
        """Parse and render HTML content to terminal output.

        Args:
            html: Raw HTML string from Zhihu API.
            media: If True, attempt to render images via Kitty protocol.
            formula: If True, attempt to render LaTeX formulas as images.
        """
        blocks = self._parser.parse(html)
        self._graphics.render(blocks, media=media, formula=formula)