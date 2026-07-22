"""Tests for the rendering package (zhihu_cli.rendering)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

from zhihu_cli.rendering.graphics import GraphicsRenderer
from zhihu_cli.rendering.kitty import is_kitty_available, render_image
from zhihu_cli.rendering.media_fetcher import MediaFetcher, _url_extension
from zhihu_cli.rendering.model import DocumentBlock, ImageBlock, TextBlock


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


# ═══════════════════════════════════════════════════════════════════════════════
# MediaFetcher
# ═══════════════════════════════════════════════════════════════════════════════


class TestMediaFetcher:
    def test_fetch_image_returns_path_on_success(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.MEDIA_CACHE_DIR",
            tmp_path / "cache" / "media",
        )
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.FORMULA_CACHE_DIR",
            tmp_path / "cache" / "formula",
        )
        fetcher = MediaFetcher()
        mock_resp = MagicMock()
        mock_resp.content = b"fake_image_data"
        mock_resp.raise_for_status.return_value = None
        mock_session = MagicMock()
        mock_session.get.return_value = mock_resp
        fetcher._session = mock_session

        result = fetcher.fetch_image("https://example.com/photo.jpg")
        assert result is not None
        assert result.exists()
        assert result.read_bytes() == b"fake_image_data"

    def test_fetch_image_returns_cached(self, tmp_path, monkeypatch):
        cache_dir = tmp_path / "cache" / "media"
        cache_dir.mkdir(parents=True)
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.MEDIA_CACHE_DIR", cache_dir,
        )
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.FORMULA_CACHE_DIR",
            tmp_path / "cache" / "formula",
        )
        # Pre-create a cached file
        from zhihu_cli.rendering.media_fetcher import _url_extension
        import hashlib
        url = "https://example.com/photo.jpg"
        key = hashlib.sha256(url.encode("utf-8")).hexdigest()
        ext = _url_extension(url)
        cached_file = cache_dir / f"{key}{ext}"
        cached_file.write_bytes(b"cached_data")

        fetcher = MediaFetcher()
        mock_session = MagicMock()
        fetcher._session = mock_session

        result = fetcher.fetch_image(url)
        assert result is not None
        assert result.read_bytes() == b"cached_data"
        # Should NOT have called the network
        mock_session.get.assert_not_called()

    def test_fetch_image_returns_none_on_failure(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.MEDIA_CACHE_DIR",
            tmp_path / "cache" / "media",
        )
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.FORMULA_CACHE_DIR",
            tmp_path / "cache" / "formula",
        )
        fetcher = MediaFetcher()
        import requests
        mock_session = MagicMock()
        mock_session.get.side_effect = requests.RequestException("fail")
        fetcher._session = mock_session

        result = fetcher.fetch_image("https://example.com/photo.jpg")
        assert result is None

    def test_fetch_formula_returns_path_on_success(self, tmp_path, monkeypatch):
        cache_dir = tmp_path / "cache" / "formula"
        cache_dir.mkdir(parents=True)
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.MEDIA_CACHE_DIR",
            tmp_path / "cache" / "media",
        )
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.FORMULA_CACHE_DIR", cache_dir,
        )
        fetcher = MediaFetcher()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"formula_png_data" + b"x" * 100
        mock_session = MagicMock()
        mock_session.get.return_value = mock_resp
        fetcher._session = mock_session

        result = fetcher.fetch_formula("E=mc^2")
        assert result is not None
        assert result.exists()
        assert result.read_bytes() == b"formula_png_data" + b"x" * 100

    def test_fetch_formula_rejects_empty_response(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.MEDIA_CACHE_DIR",
            tmp_path / "cache" / "media",
        )
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.FORMULA_CACHE_DIR",
            tmp_path / "cache" / "formula",
        )
        fetcher = MediaFetcher()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.content = b"  "  # Too short (< 100 bytes)
        mock_session = MagicMock()
        mock_session.get.return_value = mock_resp
        fetcher._session = mock_session

        result = fetcher.fetch_formula("E=mc^2")
        assert result is None

    def test_fetch_formula_uses_client_session(self, tmp_path, monkeypatch):
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.MEDIA_CACHE_DIR",
            tmp_path / "cache" / "media",
        )
        monkeypatch.setattr(
            "zhihu_cli.rendering.media_fetcher.FORMULA_CACHE_DIR",
            tmp_path / "cache" / "formula",
        )
        mock_client = MagicMock()
        mock_client._session = MagicMock()
        fetcher = MediaFetcher(client=mock_client)
        assert fetcher._get_session() is mock_client._session


# ═══════════════════════════════════════════════════════════════════════════════
# Kitty detection
# ═══════════════════════════════════════════════════════════════════════════════


class TestKittyDetection:
    def test_no_env_var(self):
        with patch.dict("os.environ", {}, clear=True):
            assert is_kitty_available() is False

    def test_ssh_session(self):
        with patch.dict(
            "os.environ",
            {"KITTY_WINDOW_ID": "1", "SSH_CLIENT": "192.168.1.1 22 12345"},
        ):
            assert is_kitty_available() is False

    @patch("zhihu_cli.rendering.kitty._find_kitten", return_value=None)
    def test_no_kitten(self, mock_find):
        with patch.dict("os.environ", {"KITTY_WINDOW_ID": "1"}, clear=True):
            assert is_kitty_available() is False

    @patch("zhihu_cli.rendering.kitty._find_kitten", return_value="kitten")
    def test_all_conditions_met(self, mock_find):
        with patch.dict("os.environ", {"KITTY_WINDOW_ID": "1"}, clear=True):
            assert is_kitty_available() is True


class TestRenderImage:
    def test_missing_file(self):
        result = render_image(Path("/nonexistent/image.png"))
        assert result is False

    @patch("zhihu_cli.rendering.kitty.subprocess.run")
    def test_successful_render(self, mock_run, tmp_path):
        img = tmp_path / "test.png"
        img.write_bytes(b"fake_png")
        mock_run.return_value = MagicMock(returncode=0)
        result = render_image(img)
        assert result is True
        mock_run.assert_called_once()

    @patch("zhihu_cli.rendering.kitty.subprocess.run")
    def test_subprocess_failure(self, mock_run, tmp_path):
        import subprocess
        img = tmp_path / "test.png"
        img.write_bytes(b"fake_png")
        mock_run.side_effect = subprocess.CalledProcessError(1, "kitten")
        result = render_image(img)
        assert result is False


# ═══════════════════════════════════════════════════════════════════════════════
# GraphicsRenderer
# ═══════════════════════════════════════════════════════════════════════════════


class TestGraphicsRenderer:
    @patch("zhihu_cli.rendering.graphics.console.print")
    def test_text_block(self, mock_print):
        fetcher = MagicMock()
        renderer = GraphicsRenderer(fetcher)
        blocks = [TextBlock("hello world")]
        renderer.render(blocks, media=False)
        mock_print.assert_called()

    @patch("zhihu_cli.rendering.graphics.console.print")
    def test_image_block_fallback(self, mock_print):
        """When media is disabled, image should render as text."""
        fetcher = MagicMock()
        renderer = GraphicsRenderer(fetcher)
        blocks = [ImageBlock(url="https://example.com/img.jpg", alt="pic")]
        renderer.render(blocks, media=False)
        mock_print.assert_called()
        # Should contain the alt text in the output
        args, _ = mock_print.call_args
        assert "pic" in str(args[0])

    @patch("zhihu_cli.rendering.graphics.console.print")
    def test_empty_content(self, mock_print):
        fetcher = MagicMock()
        renderer = GraphicsRenderer(fetcher)
        blocks: list[DocumentBlock] = []
        renderer.render(blocks)
        mock_print.assert_not_called()

    @patch("zhihu_cli.rendering.graphics.console.print")
    def test_multiple_blocks(self, mock_print):
        fetcher = MagicMock()
        renderer = GraphicsRenderer(fetcher)
        blocks: list[DocumentBlock] = [
            TextBlock("First"),
            TextBlock("Second"),
        ]
        renderer.render(blocks, media=False)
        assert mock_print.call_count >= 2