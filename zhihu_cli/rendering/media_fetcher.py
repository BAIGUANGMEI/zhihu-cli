"""Media fetching and caching for images and formula images.

Downloads media from Zhihu URLs and caches them locally using SHA256 keys.
"""

from __future__ import annotations

import hashlib
import logging
from pathlib import Path
from typing import TYPE_CHECKING

import requests

from zhihu_cli.config import CONFIG_DIR, DEFAULT_TIMEOUT

if TYPE_CHECKING:
    from zhihu_cli.client import ZhihuClient

logger = logging.getLogger(__name__)

MEDIA_CACHE_DIR = CONFIG_DIR / "cache" / "media"
FORMULA_CACHE_DIR = CONFIG_DIR / "cache" / "formula"


class MediaFetcher:
    """Download and cache media files (images, formula images).

    Uses the authenticated client session when available, falling back to
    anonymous requests.

    Args:
        client: An authenticated ``ZhihuClient``, or ``None`` for anonymous
            downloads (rate limits may apply).
    """

    def __init__(self, client: ZhihuClient | None = None) -> None:
        self._client = client
        self._session: requests.Session | None = None
        MEDIA_CACHE_DIR.mkdir(parents=True, exist_ok=True)
        FORMULA_CACHE_DIR.mkdir(parents=True, exist_ok=True)

    def _get_session(self) -> requests.Session:
        """Get a requests session (preferring the client's session)."""
        if self._client is not None:
            return self._client._session
        if self._session is None:
            self._session = requests.Session()
        return self._session

    def _cache_key(self, data: str) -> str:
        """Return the SHA256 hex digest of *data*."""
        return hashlib.sha256(data.encode("utf-8")).hexdigest()

    def fetch_image(self, url: str) -> Path | None:
        """Download an image to the media cache.

        Args:
            url: The image URL to download.

        Returns:
            The local cache ``Path`` if successful, ``None`` otherwise.
        """
        key = self._cache_key(url)
        # Infer extension from URL
        ext = _url_extension(url)
        cache_path = MEDIA_CACHE_DIR / f"{key}{ext}"

        if cache_path.exists():
            return cache_path

        try:
            resp = self._get_session().get(
                url, stream=True, timeout=DEFAULT_TIMEOUT
            )
            resp.raise_for_status()
            cache_path.write_bytes(resp.content)
            logger.debug("Cached image: %s", cache_path)
            return cache_path
        except requests.RequestException as e:
            logger.warning("Failed to download image %s: %s", url, e)
            return None

    def fetch_formula(self, tex: str) -> Path | None:
        """Download a formula image from Zhihu's equation endpoint.

        Uses the URL pattern ``https://www.zhihu.com/equation?tex=<encoded>``.

        Args:
            tex: The LaTeX formula string.

        Returns:
            The local cache ``Path`` if successful, ``None`` otherwise.
        """
        import urllib.parse

        encoded = urllib.parse.quote(tex)
        url = f"https://www.zhihu.com/equation?tex={encoded}"

        key = self._cache_key(tex)
        cache_path = FORMULA_CACHE_DIR / f"{key}.png"

        if cache_path.exists():
            return cache_path

        try:
            resp = self._get_session().get(
                url, stream=True, timeout=DEFAULT_TIMEOUT
            )
            if resp.status_code == 200 and len(resp.content) > 100:
                cache_path.write_bytes(resp.content)
                logger.debug("Cached formula: %s", cache_path)
                return cache_path
            logger.warning(
                "Formula endpoint returned status %s for tex=%s",
                resp.status_code,
                tex,
            )
            return None
        except requests.RequestException as e:
            logger.warning("Failed to download formula %s: %s", tex, e)
            return None


def _url_extension(url: str) -> str:
    """Extract a file extension from a URL, defaulting to ``.jpg``."""
    path = url.split("?")[0].split("#")[0].rstrip("/")
    if "." in path:
        ext = path[path.rfind("."):]
        if len(ext) <= 6 and all(c.isalnum() or c == "." for c in ext):
            return ext
    return ".jpg"