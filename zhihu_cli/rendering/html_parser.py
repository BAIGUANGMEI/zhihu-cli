"""Parse Zhihu HTML content into a list of ``DocumentBlock`` objects.

Handles the same HTML tags as the legacy ``html_to_rich()`` in ``display.py``,
plus formula detection (``<span class="ztext-math">``).
"""

from __future__ import annotations

from html import unescape

from bs4 import BeautifulSoup, NavigableString, Tag
from rich.markup import escape as rich_escape

from .model import DocumentBlock, FormulaBlock, ImageBlock, TextBlock


class HtmlParser:
    """Parse Zhihu HTML content into a list of document blocks."""

    def parse(self, html_content: str) -> list[DocumentBlock]:
        """Parse HTML string into a list of document blocks.

        Args:
            html_content: Raw HTML string from Zhihu API.

        Returns:
            A list of ``TextBlock``, ``ImageBlock``, and ``FormulaBlock`` objects.
        """
        if not html_content:
            return [TextBlock("")]

        soup = BeautifulSoup(html_content, "html.parser")
        blocks: list[DocumentBlock] = []
        markup_parts: list[str] = []

        def flush():
            """Flush buffered inline markup as a TextBlock."""
            if markup_parts:
                text = "".join(markup_parts)
                if text.strip():
                    blocks.append(TextBlock(text))
                markup_parts.clear()

        for child in soup.children:
            if isinstance(child, NavigableString):
                text = str(child)
                if text.strip():
                    markup_parts.append(rich_escape(text))
            elif isinstance(child, Tag):
                tag = child.name.lower()

                if tag in ("p", "div"):
                    flush()
                    if tag == "p":
                        markup_parts.append("\n")
                    _process_inline(child, markup_parts)
                    markup_parts.append("\n")

                elif tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
                    flush()
                    markup_parts.append("[bold]")
                    _process_inline(child, markup_parts)
                    markup_parts.append("[/bold]\n")

                elif tag == "blockquote":
                    flush()
                    _process_inline(child, markup_parts)
                    # Wrap in blockquote markers; the renderer will style it
                    text = "".join(markup_parts).strip()
                    if text:
                        blocks.append(TextBlock(f"[blockquote]{text}[/blockquote]"))
                    markup_parts.clear()

                elif tag in ("ul", "ol"):
                    flush()
                    list_text = _build_list_text(child)
                    if list_text:
                        blocks.append(TextBlock(list_text))

                elif tag == "table":
                    flush()
                    table_text = _build_table_text(child)
                    if table_text:
                        blocks.append(TextBlock(table_text))

                elif tag == "pre":
                    flush()
                    code_node = child.find("code") or child
                    code_text = code_node.get_text()
                    lang = ""
                    for cls in code_node.get("class", []):
                        if cls.startswith("language-"):
                            lang = cls.replace("language-", "")
                            break
                    if lang:
                        blocks.append(TextBlock(f"[code:{lang}]{code_text}[/code:{lang}]"))
                    else:
                        blocks.append(TextBlock(f"[code]{code_text}[/code]"))

                elif tag == "hr":
                    flush()
                    blocks.append(TextBlock("─" * 50))

                elif tag == "br":
                    markup_parts.append("\n")

                elif tag == "img":
                    alt = child.get("alt", "图片")
                    src = child.get("src", "")
                    if src:
                        flush()
                        blocks.append(ImageBlock(url=src, alt=alt))
                    else:
                        markup_parts.append(rich_escape(f" {alt} "))

                else:
                    # Unknown tag — recurse into children
                    _process_inline(child, markup_parts)

        flush()
        return blocks


def _process_inline(node, parts: list[str]) -> None:
    """Recursively process inline HTML nodes, appending Rich markup strings.

    Handles: bold, italic, code, links, images, formulas, text, line breaks.
    Escapes user content to prevent Rich markup injection.
    """
    if isinstance(node, NavigableString):
        text = str(node)
        if text:
            parts.append(rich_escape(text))
    elif isinstance(node, Tag):
        tag = node.name.lower()

        if tag in ("b", "strong"):
            parts.append("[bold]")
            for child in node.children:
                _process_inline(child, parts)
            parts.append("[/bold]")
        elif tag in ("i", "em"):
            parts.append("[italic]")
            for child in node.children:
                _process_inline(child, parts)
            parts.append("[/italic]")
        elif tag == "code":
            parts.append("[code]")
            for child in node.children:
                _process_inline(child, parts)
            parts.append("[/code]")
        elif tag == "a":
            href = node.get("href", "")
            inner_parts: list[str] = []
            for child in node.children:
                _process_inline(child, inner_parts)
            link_text = "".join(inner_parts)
            if href:
                parts.append(f"{link_text} ({href})")
            else:
                parts.append(link_text)
        elif tag == "img":
            alt = node.get("alt", "图片")
            src = node.get("src", "")
            if src:
                parts.append(rich_escape(f" {alt} ({src}) "))
            else:
                parts.append(rich_escape(f" {alt} "))
        elif tag == "br":
            parts.append("\n")
        elif tag == "span":
            # Check for formula span
            cls = node.get("class", [])
            if isinstance(cls, str):
                cls = cls.split()
            if "ztext-math" in cls:
                tex = node.get("data-tex", node.get_text(strip=True))
                # Insert a formula marker
                parts.append(f"[formula]{tex}[/formula]")
            else:
                for child in node.children:
                    _process_inline(child, parts)
        else:
            for child in node.children:
                _process_inline(child, parts)


def _build_list_text(tag: Tag) -> str:
    """Build a Rich-markup string for a list (ul/ol)."""
    lines: list[str] = []
    is_ol = tag.name.lower() == "ol"
    index = 1

    for li in tag.find_all("li", recursive=False):
        prefix = f"{index}. " if is_ol else "• "
        line_parts: list[str] = []
        for child in li.children:
            if isinstance(child, Tag) and child.name in ("ul", "ol"):
                line_parts.append("\n")
                nested = _build_list_text(child)
                for nested_line in nested.split("\n"):
                    if nested_line.strip():
                        line_parts.append(f"    {nested_line}\n")
            else:
                _process_inline(child, line_parts)
        lines.append(f"{prefix}{''.join(line_parts)}")
        index += 1

    return "\n".join(lines)


def _build_table_text(tag: Tag) -> str:
    """Build a Rich-markup string for a table."""
    rows: list[list[str]] = []

    for tr in tag.find_all("tr"):
        cells: list[str] = []
        for cell in tr.find_all(["th", "td"]):
            cell_parts: list[str] = []
            _process_inline(cell, cell_parts)
            cell_text = "".join(cell_parts).strip()
            if cell.name == "th":
                cells.append(f"[bold]{cell_text}[/bold]")
            else:
                cells.append(cell_text)
        rows.append(cells)

    if not rows:
        return ""

    # Determine column widths
    col_count = max(len(r) for r in rows)
    col_widths = [0] * col_count
    for row in rows:
        for i, cell in enumerate(row):
            # Strip markup for width calculation
            plain = cell.replace("[bold]", "").replace("[/bold]", "")
            col_widths[i] = max(col_widths[i], len(plain))

    # Build a simple text table
    lines: list[str] = []
    sep = " | ".join("─" * w for w in col_widths)
    for i, row in enumerate(rows):
        padded = []
        for j in range(col_count):
            cell = row[j] if j < len(row) else ""
            plain = cell.replace("[bold]", "").replace("[/bold]", "")
            width = col_widths[j]
            padded.append(cell + " " * (width - len(plain)))
        lines.append(" | ".join(padded))
        if i == 0:
            lines.append(sep)

    return "\n".join(lines)