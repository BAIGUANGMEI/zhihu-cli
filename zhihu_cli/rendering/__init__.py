"""Rendering pipeline for zhihu-cli.

Converts Zhihu HTML content to terminal output with optional media support
(images via Kitty graphics protocol, formulas via Zhihu's equation endpoint).

Usage::

    from zhihu_cli.rendering import render_html

    render_html(html_string, client=zhihu_client, media=True, formula=True)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from .renderer import DocumentRenderer

if TYPE_CHECKING:
    from zhihu_cli.client import ZhihuClient


def render_html(
    html: str,
    *,
    client: ZhihuClient | None = None,
    media: bool = True,
    formula: bool = True,
) -> None:
    """Render HTML content to terminal with optional media support.

    Args:
        html: Raw HTML string from Zhihu API.
        client: Authenticated client (required for media/formula fetching).
        media: If True, attempt to render images via Kitty protocol.
        formula: If True, attempt to render LaTeX formulas as images.
    """
    DocumentRenderer(client=client).render(html, media=media, formula=formula)


__all__ = ["render_html", "DocumentRenderer"]