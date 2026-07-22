"""Formula rendering — download formula images from Zhihu's equation endpoint.

Primary rendering path: download the rendered formula image from
``https://www.zhihu.com/equation?tex=<encoded>`` and display via Kitty protocol.

Fallback: display the raw LaTeX source as text.
"""

from __future__ import annotations

from .kitty import is_kitty_available, render_image
from .media_fetcher import MediaFetcher


class FormulaRenderer:
    """Render LaTeX formulas as images (via Kitty protocol) or text.

    Args:
        fetcher: A ``MediaFetcher`` instance used to download formula images.
    """

    def __init__(self, fetcher: MediaFetcher) -> None:
        self._fetcher = fetcher
        self._kitty = is_kitty_available()

    def render(self, tex: str) -> str | None:
        """Render a LaTeX formula.

        If Kitty is available and the formula image can be downloaded, the
        image is displayed and ``None`` is returned. Otherwise, a formatted
        text fallback is returned.

        Args:
            tex: The LaTeX formula source.

        Returns:
            ``None`` if the formula was rendered as an image, or a formatted
            text string (e.g. ``"$$ E=mc^2 $$"``) as fallback.
        """
        if self._kitty:
            path = self._fetcher.fetch_formula(tex)
            if path is not None and render_image(path):
                return None

        # Fallback: display TeX source
        return f"$$ {tex} $$"