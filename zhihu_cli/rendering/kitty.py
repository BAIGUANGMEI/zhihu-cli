"""Kitty graphics protocol detection and image rendering.

Uses the ``kitten icat`` subprocess to display images in Kitty-compatible terminals.
"""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

logger = logging.getLogger(__name__)


def is_kitty_available() -> bool:
    """Check if the terminal supports the Kitty graphics protocol.

    Returns ``True`` when all of the following are true:

    - ``KITTY_WINDOW_ID`` is set (running inside Kitty)
    - ``kitten`` is on ``PATH``
    - Not running over SSH (disabled by default for remote sessions)
    """
    if "KITTY_WINDOW_ID" not in os.environ:
        return False
    if _is_ssh_session():
        return False
    if not _find_kitten():
        return False
    return True


def render_image(path: Path) -> bool:
    """Display an image file using ``kitten icat``.

    Args:
        path: Absolute path to the image file.

    Returns:
        ``True`` if the image was displayed successfully, ``False`` on error.
    """
    if not path.exists():
        logger.warning("Image not found: %s", path)
        return False

    try:
        # Use --place to keep cursor position, --transfer-mode stream for SSH
        cmd = [
            _find_kitten(),
            "icat",
            "--silent",
            "--place", "0x0@0x0",
            str(path.resolve()),
        ]
        subprocess.run(cmd, check=True, timeout=10)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError, TimeoutError) as e:
        logger.warning("kitten icat failed: %s", e)
        return False


def _is_ssh_session() -> bool:
    """Detect if running in an SSH session."""
    return bool(os.environ.get("SSH_CLIENT") or os.environ.get("SSH_TTY"))


def _find_kitten() -> str | None:
    """Locate the ``kitten`` binary on ``PATH``."""
    # On NixOS/macOS, kitten may be in a different location
    for candidate in ("kitten", "kitten.exe"):
        try:
            import shutil
            if shutil.which(candidate):
                return candidate
        except Exception:
            pass
    return None
