"""Shared helpers for CLI command modules."""

from __future__ import annotations

import re
import sys
from contextlib import contextmanager
from pathlib import Path

import click

from ..auth import cookie_str_to_dict, get_cookie_string
from ..display import print_error


def is_readonly() -> bool:
    """Return True if the root CLI command was invoked with --readonly."""
    context = click.get_current_context(silent=True)
    root_options = context.find_root().obj if context else None
    return bool(root_options and root_options.get("readonly"))


def ensure_writable(action: str) -> None:
    """Reject remote mutations when the root command requested read-only mode."""
    if is_readonly():
        raise click.UsageError(
            f"read-only mode blocks {action}; no request was sent",
        )


@contextmanager
def get_client():
    """Yield an authenticated ZhihuClient respecting global --readonly mode."""
    from ..client import ZhihuClient

    cookie = get_cookie_string()
    if not cookie:
        print_error("Not authenticated — run [bold]zhihu login[/bold]")
        sys.exit(1)
    with ZhihuClient(cookie_str_to_dict(cookie), readonly=is_readonly()) as client:
        yield client


def parse_entity_id(
    value: str,
    *,
    entity_name: str,
    url_patterns: tuple[str, ...] = (),
) -> str:
    """Parse a numeric Zhihu entity ID from a raw ID or matching Zhihu URL."""
    raw = value.strip()
    if raw.isdigit():
        return raw
    for pattern in url_patterns:
        match = re.search(pattern, raw)
        if match:
            return match.group(1)
    raise click.BadParameter(
        f"Invalid {entity_name} ID or URL: {value!r}",
    )


def load_text_input(content: str | None, file_path: str | None) -> str:
    """Resolve mutually exclusive --content / --file options to non-empty text."""
    has_content = content is not None
    has_file = file_path is not None
    if has_content and has_file:
        raise click.UsageError("Use either --content or --file, not both.")
    if not has_content and not has_file:
        raise click.UsageError("Provide content via --content or --file.")

    if has_file:
        path = Path(file_path or "")
        if not path.is_file():
            raise click.BadParameter(f"File not found: {file_path}", param_hint="--file")
        try:
            text = path.read_text(encoding="utf-8")
        except OSError as exc:
            raise click.ClickException(f"Failed to read file {file_path}: {exc}") from exc
    else:
        text = content or ""

    text = text.strip()
    if not text:
        raise click.UsageError("Content cannot be empty.")
    return text
