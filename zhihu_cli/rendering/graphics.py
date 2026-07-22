"""Graphics renderer — convert document blocks to terminal output.

Handles text rendering via Rich, images via Kitty graphics protocol,
and formulas via the formula renderer.
"""

from __future__ import annotations

import re
from pathlib import Path

from rich.console import Console
from rich.markup import render as rich_render
from rich.syntax import Syntax
from rich.text import Text

from .formula import FormulaRenderer
from .kitty import is_kitty_available, render_image
from .media_fetcher import MediaFetcher
from .model import DocumentBlock, FormulaBlock, ImageBlock, TextBlock

console = Console()


class GraphicsRenderer:
    """Render a list of ``DocumentBlock`` objects to terminal output.

    Args:
        fetcher: A ``MediaFetcher`` instance for downloading images/formulas.
    """

    def __init__(self, fetcher: MediaFetcher) -> None:
        self._fetcher = fetcher
        self._kitty = is_kitty_available()
        self._formula_renderer = FormulaRenderer(fetcher)

    def render(
        self,
        blocks: list[DocumentBlock],
        *,
        media: bool = True,
        formula: bool = True,
    ) -> None:
        """Render a list of blocks to the terminal.

        Args:
            blocks: The document blocks to render.
            media: If True, attempt to render images via Kitty protocol.
            formula: If True, attempt to render formulas as images.
        """
        for block in blocks:
            if isinstance(block, TextBlock):
                self._render_text_block(block, formula=formula)
            elif isinstance(block, ImageBlock):
                self._render_image_block(block, media=media)
            elif isinstance(block, FormulaBlock):
                self._render_formula_block(block, formula=formula)

    def _render_text_block(self, block: TextBlock, *, formula: bool = True) -> None:
        """Render a text block, handling Rich markup, code blocks, and formulas."""
        content = block.content

        # Handle code blocks with language
        if content.startswith("[code:") and "]" in content:
            close = content.index("]")
            lang = content[6:close]
            code = content[close + 1:]
            end_tag = f"[/code:{lang}]"
            if code.endswith(end_tag):
                code = code[: -len(end_tag)]
            try:
                syntax = Syntax(
                    code, lang, theme="monokai",
                    line_numbers=False, word_wrap=True,
                )
                console.print(syntax)
                return
            except Exception:
                pass

        # Handle plain code blocks
        if content.startswith("[code]") and content.endswith("[/code]"):
            code = content[6:-7]
            try:
                syntax = Syntax(
                    code, "text", theme="monokai",
                    line_numbers=False, word_wrap=True,
                )
                console.print(syntax)
                return
            except Exception:
                pass

        # Handle blockquotes
        if content.startswith("[blockquote]") and content.endswith("[/blockquote]"):
            text = content[12:-13]
            from rich.panel import Panel
            console.print(Panel(Text(text.strip()), border_style="dim", padding=(1, 2)))
            return

        # Handle inline formulas
        if "[formula]" in content and formula:
            self._render_mixed_content(content, formula=formula)
            return

        # Normal Rich markup
        try:
            text = rich_render(content)
            if text.plain:
                console.print(text, highlight=False)
        except Exception:
            plain = _strip_markup(content)
            if plain:
                console.print(plain, highlight=False)

    def _render_mixed_content(self, content: str, *, formula: bool = True) -> None:
        """Render text content that may contain ``[formula]...[/formula]`` markers.

        Splits the content at formula markers, rendering text parts via Rich
        and formula parts via the formula renderer.
        """
        pattern = re.compile(r"\[formula\](.*?)\[/formula\]")
        parts = pattern.split(content)
        for i, part in enumerate(parts):
            if not part:
                continue
            if i % 2 == 0:
                # Text part
                if part.strip():
                    try:
                        text = rich_render(part)
                        if text.plain:
                            console.print(text, end="", highlight=False)
                    except Exception:
                        console.print(_strip_markup(part), end="", highlight=False)
            else:
                # Formula part
                tex = part
                result = self._formula_renderer.render(tex)
                if result is not None:
                    console.print(result, end="", highlight=False)
        # Ensure newline after mixed content
        console.print()

    def _render_image_block(self, block: ImageBlock, *, media: bool) -> None:
        """Render an image block."""
        if media and self._kitty:
            path = self._fetcher.fetch_image(block.url)
            if path is not None and render_image(path):
                # Print caption if available
                if block.caption:
                    console.print(f"  [dim]{block.caption}[/dim]")
                return

        # Fallback: text placeholder
        alt = block.alt or "图片"
        fallback = f" [图片] {alt} ({block.url}) "
        if block.caption:
            fallback += f"\n  {block.caption}"
        console.print(fallback, highlight=False)

    def _render_formula_block(self, block: FormulaBlock, *, formula: bool) -> None:
        """Render a formula block."""
        if formula:
            text = self._formula_renderer.render(block.tex)
            if text is None:
                return  # Image was rendered
        else:
            text = f"$$ {block.tex} $$"

        console.print(text, highlight=False)


def _strip_markup(content: str) -> str:
    """Strip Rich markup tags from a string."""
    import re
    return re.sub(r"\[/?\w+(:\w+)?\]", "", content)