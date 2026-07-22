"""Tests for the rendering package (zhihu_cli.rendering)."""

from __future__ import annotations

from zhihu_cli.rendering.html_parser import HtmlParser
from zhihu_cli.rendering.media_fetcher import _url_extension
from zhihu_cli.rendering.model import DocumentBlock, FormulaBlock, ImageBlock, TextBlock


# ═══════════════════════════════════════════════════════════════════════════════
# Model
# ═══════════════════════════════════════════════════════════════════════════════


class TestModel:
    def test_text_block(self):
        b = TextBlock("hello")
        assert isinstance(b, DocumentBlock)
        assert b.content == "hello"

    def test_image_block_defaults(self):
        b = ImageBlock(url="https://example.com/img.jpg")
        assert b.url == "https://example.com/img.jpg"
        assert b.alt == ""
        assert b.caption is None

    def test_image_block_with_caption(self):
        b = ImageBlock(url="https://example.com/img.jpg", alt="pic", caption="A caption")
        assert b.alt == "pic"
        assert b.caption == "A caption"

    def test_formula_block(self):
        b = FormulaBlock(tex="E=mc^2")
        assert b.tex == "E=mc^2"

    def test_isinstance_checks(self):
        blocks: list[DocumentBlock] = [
            TextBlock("text"),
            ImageBlock(url="u"),
            FormulaBlock(tex="x"),
        ]
        assert isinstance(blocks[0], TextBlock)
        assert isinstance(blocks[1], ImageBlock)
        assert isinstance(blocks[2], FormulaBlock)


# ═══════════════════════════════════════════════════════════════════════════════
# HtmlParser
# ═══════════════════════════════════════════════════════════════════════════════


class TestHtmlParser:
    def test_empty(self):
        parser = HtmlParser()
        blocks = parser.parse("")
        assert len(blocks) == 1
        assert isinstance(blocks[0], TextBlock)
        assert blocks[0].content == ""

    def test_none(self):
        parser = HtmlParser()
        blocks = parser.parse(None)
        assert len(blocks) == 1
        assert isinstance(blocks[0], TextBlock)
        assert blocks[0].content == ""

    def test_plain_text(self):
        parser = HtmlParser()
        blocks = parser.parse("hello world")
        assert len(blocks) == 1
        assert blocks[0].content == "hello world"

    def test_paragraph(self):
        parser = HtmlParser()
        blocks = parser.parse("<p>Hello</p>")
        assert len(blocks) == 1
        assert isinstance(blocks[0], TextBlock)
        assert "Hello" in blocks[0].content

    def test_bold(self):
        parser = HtmlParser()
        blocks = parser.parse("<p>This is <b>bold</b> text</p>")
        assert len(blocks) == 1
        assert "[bold]" in blocks[0].content
        assert "bold" in blocks[0].content
        assert "[/bold]" in blocks[0].content

    def test_italic(self):
        parser = HtmlParser()
        blocks = parser.parse("<p>This is <i>italic</i> text</p>")
        assert len(blocks) == 1
        assert "[italic]" in blocks[0].content
        assert "italic" in blocks[0].content
        assert "[/italic]" in blocks[0].content

    def test_code(self):
        parser = HtmlParser()
        blocks = parser.parse("<p>Use <code>print()</code> function</p>")
        assert len(blocks) == 1
        assert "[code]" in blocks[0].content
        assert "print()" in blocks[0].content

    def test_link_with_href(self):
        parser = HtmlParser()
        blocks = parser.parse('<a href="https://example.com">Example</a>')
        assert len(blocks) == 1
        assert "Example" in blocks[0].content
        assert "example.com" in blocks[0].content

    def test_image_tag(self):
        parser = HtmlParser()
        blocks = parser.parse('<img src="https://pic.zhihu.com/123.jpg" alt="架构图">')
        assert len(blocks) == 1
        assert isinstance(blocks[0], ImageBlock)
        assert blocks[0].url == "https://pic.zhihu.com/123.jpg"
        assert blocks[0].alt == "架构图"

    def test_image_without_alt(self):
        parser = HtmlParser()
        blocks = parser.parse('<img src="https://pic.zhihu.com/123.jpg">')
        assert len(blocks) == 1
        assert isinstance(blocks[0], ImageBlock)
        assert blocks[0].alt == "图片"

    def test_image_without_src(self):
        """Image with no src should be treated as inline text."""
        parser = HtmlParser()
        blocks = parser.parse('<p><img alt="placeholder"></p>')
        assert len(blocks) == 1
        assert isinstance(blocks[0], TextBlock)

    def test_code_block(self):
        parser = HtmlParser()
        html = '<pre><code class="language-python">print("hello")</code></pre>'
        blocks = parser.parse(html)
        assert len(blocks) == 1
        assert isinstance(blocks[0], TextBlock)
        assert "[code:python]" in blocks[0].content
        assert 'print("hello")' in blocks[0].content

    def test_code_block_no_lang(self):
        parser = HtmlParser()
        html = "<pre><code>plain code</code></pre>"
        blocks = parser.parse(html)
        assert len(blocks) == 1
        assert "[code]" in blocks[0].content
        assert "plain code" in blocks[0].content

    def test_heading(self):
        parser = HtmlParser()
        blocks = parser.parse("<h1>Title</h1>")
        assert len(blocks) == 1
        assert "[bold]" in blocks[0].content
        assert "Title" in blocks[0].content

    def test_blockquote(self):
        parser = HtmlParser()
        blocks = parser.parse("<blockquote>A wise saying</blockquote>")
        assert len(blocks) == 1
        assert "[blockquote]" in blocks[0].content
        assert "A wise saying" in blocks[0].content

    def test_unordered_list(self):
        parser = HtmlParser()
        blocks = parser.parse("<ul><li>Item 1</li><li>Item 2</li></ul>")
        assert len(blocks) == 1
        assert "•" in blocks[0].content
        assert "Item 1" in blocks[0].content
        assert "Item 2" in blocks[0].content

    def test_ordered_list(self):
        parser = HtmlParser()
        blocks = parser.parse("<ol><li>First</li><li>Second</li></ol>")
        assert len(blocks) == 1
        assert "1." in blocks[0].content
        assert "2." in blocks[0].content
        assert "First" in blocks[0].content
        assert "Second" in blocks[0].content

    def test_table(self):
        parser = HtmlParser()
        html = """
        <table>
            <tr><th>Name</th><th>Age</th></tr>
            <tr><td>Alice</td><td>30</td></tr>
        </table>
        """
        blocks = parser.parse(html)
        assert len(blocks) == 1
        assert "[bold]Name[/bold]" in blocks[0].content
        assert "Alice" in blocks[0].content

    def test_hr(self):
        parser = HtmlParser()
        blocks = parser.parse("<hr>")
        assert len(blocks) == 1
        assert "─" in blocks[0].content

    def test_br(self):
        parser = HtmlParser()
        blocks = parser.parse("<p>line1<br>line2</p>")
        assert len(blocks) == 1
        assert "\n" in blocks[0].content

    def test_inline_formula(self):
        parser = HtmlParser()
        html = '<p>Formula: <span class="ztext-math" data-tex="E=mc^2">E=mc^2</span></p>'
        blocks = parser.parse(html)
        assert len(blocks) == 1
        assert "[formula]E=mc^2[/formula]" in blocks[0].content

    def test_inline_formula_without_data_tex(self):
        """Should fall back to the span's text content."""
        parser = HtmlParser()
        html = '<p><span class="ztext-math">x^2</span></p>'
        blocks = parser.parse(html)
        assert len(blocks) == 1
        assert "[formula]x^2[/formula]" in blocks[0].content

    def test_mixed_content(self):
        parser = HtmlParser()
        html = """
        <p>First paragraph</p>
        <p>Second with <b>bold</b> and <i>italic</i></p>
        """
        blocks = parser.parse(html)
        assert len(blocks) == 2
        assert "First paragraph" in blocks[0].content
        assert "Second with" in blocks[1].content
        assert "[bold]" in blocks[1].content

    def test_bracket_injection(self):
        """User content with [brackets] should be escaped."""
        parser = HtmlParser()
        blocks = parser.parse("<p>Use [code] tags</p>")
        assert len(blocks) == 1
        # Rich markup brackets should be escaped
        assert "\\[code]" in blocks[0].content or "[code]" not in blocks[0].content

    def test_unknown_tag_recursion(self):
        """Unknown tags should recurse into children."""
        parser = HtmlParser()
        html = "<div><section><p>Deep text</p></section></div>"
        blocks = parser.parse(html)
        assert len(blocks) >= 1
        assert "Deep text" in blocks[0].content

    def test_img_inside_paragraph(self):
        """Inline images inside a paragraph are rendered as text placeholders."""
        parser = HtmlParser()
        html = '<p>See <img src="https://pic.zhihu.com/1.jpg" alt="图1"> here</p>'
        blocks = parser.parse(html)
        assert len(blocks) == 1
        assert isinstance(blocks[0], TextBlock)
        # The image is rendered as inline text: alt text (url)
        assert "图1" in blocks[0].content


# ═══════════════════════════════════════════════════════════════════════════════
# _url_extension
# ═══════════════════════════════════════════════════════════════════════════════


class TestUrlExtension:
    def test_jpg(self):
        assert _url_extension("https://example.com/photo.jpg") == ".jpg"

    def test_png(self):
        assert _url_extension("https://example.com/photo.png") == ".png"

    def test_gif(self):
        assert _url_extension("https://example.com/animated.gif") == ".gif"

    def test_with_query_string(self):
        assert _url_extension("https://example.com/photo.jpg?w=800&h=600") == ".jpg"

    def test_no_extension(self):
        assert _url_extension("https://example.com/photo") == ".jpg"

    def test_unknown_long_extension(self):
        assert _url_extension("https://example.com/file.tmp") == ".tmp"