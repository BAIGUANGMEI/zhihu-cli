"""Graphics renderer — convert document blocks to terminal output."""

from __future__ import annotations
from pathlib import Path
from rich.console import Console
from rich.markup import render as rich_render
from rich.syntax import Syntax
from rich.text import Text
from .kitty import is_kitty_available, render_image
from .media_fetcher import MediaFetcher
from .model import DocumentBlock, ImageBlock, TextBlock

console = Console()


class GraphicsRenderer:
    def __init__(self, fetcher: MediaFetcher) -> None:
        self._fetcher = fetcher
        self._kitty = is_kitty_available()

    def render(self, blocks: list[DocumentBlock], *, media: bool = True) -> None:
        for block in blocks:
            if isinstance(block, TextBlock):
                self._render_text_block(block)
            elif isinstance(block, ImageBlock):
                self._render_image_block(block, media=media)

    def _render_text_block(self, block: TextBlock) -> None:
        content = block.content
        if content.startswith("[code:") and "]" in content:
            close = content.index("]")
            lang = content[6:close]
            code = content[close + 1:]
            end_tag = f"[/code:{lang}]"
            if code.endswith(end_tag):
                code = code[: -len(end_tag)]
            try:
                console.print(Syntax(code, lang, theme="monokai", line_numbers=False, word_wrap=True))
                return
            except Exception:
                pass
        if content.startswith("[code]") and content.endswith("[/code]"):
            code = content[6:-7]
            try:
                console.print(Syntax(code, "text", theme="monokai", line_numbers=False, word_wrap=True))
                return
            except Exception:
                pass
        if content.startswith("[blockquote]") and content.endswith("[/blockquote]"):
            text = content[12:-13]
            from rich.panel import Panel
            console.print(Panel(Text(text.strip()), border_style="dim", padding=(1, 2)))
            return
        try:
            text = rich_render(content)
            if text.plain:
                console.print(text, highlight=False)
        except Exception:
            plain = _strip_markup(content)
            if plain:
                console.print(plain, highlight=False)

    def _render_image_block(self, block: ImageBlock, *, media: bool) -> None:
        if media and self._kitty:
            path = self._fetcher.fetch_image(block.url)
            if path is not None and render_image(path):
                if block.caption:
                    console.print(f"  [dim]{block.caption}[/dim]")
                return
        alt = block.alt or "图片"
        fallback = f" [图片] {alt} ({block.url}) "
        if block.caption:
            fallback += f"\n  {block.caption}"
        console.print(fallback, highlight=False)


def _strip_markup(content: str) -> str:
    import re
    return re.sub(r"\[/?(?:\w+(?::\w+)?)\]", "", content)