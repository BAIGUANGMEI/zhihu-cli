"""Regression tests for feed result limits."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

from click.testing import CliRunner

from zhihu_cli.cli import cli


def test_feed_limit_caps_server_response_before_json_output(saved_cookies):
    """The CLI must honor --limit when Zhihu returns more items than requested."""
    client = MagicMock()
    client.__enter__ = MagicMock(return_value=client)
    client.__exit__ = MagicMock(return_value=False)
    client.get_feed.return_value = {
        "data": [
            {"target": {"id": str(index), "type": "article", "title": f"item-{index}"}}
            for index in range(6)
        ],
    }

    with patch("zhihu_cli.client.ZhihuClient", return_value=client):
        result = CliRunner().invoke(cli, ["feed", "--limit", "1", "--json"])

    assert result.exit_code == 0
    assert len(json.loads(result.output)["data"]) == 1
    client.get_feed.assert_called_once_with(limit=1)


def test_feeds_limit_caps_server_response_before_rendering(saved_cookies):
    """The rich feed view must honor --limit when Zhihu returns extra items."""
    client = MagicMock()
    client.__enter__ = MagicMock(return_value=client)
    client.__exit__ = MagicMock(return_value=False)
    client.get_feed.return_value = {
        "data": [
            {"target": {"id": str(index), "type": "article", "title": f"item-{index}"}}
            for index in range(6)
        ],
    }

    with patch("zhihu_cli.client.ZhihuClient", return_value=client):
        result = CliRunner().invoke(
            cli,
            ["feeds", "--limit", "1", "--comment-limit", "0"],
        )

    assert result.exit_code == 0
    assert "item-0" in result.output
    assert "item-1" not in result.output
    client.get_feed.assert_called_once_with(limit=1)
