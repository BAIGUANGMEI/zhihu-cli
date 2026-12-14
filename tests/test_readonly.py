"""Safety tests for the global read-only mode."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from click.testing import CliRunner

from zhihu_cli.cli import cli


@pytest.mark.parametrize("flag", ["--readonly", "--read-only"])
@pytest.mark.parametrize(
    "command_args",
    [
        ["ask", "标题"],
        ["pin", "标题"],
        ["article", "标题", "正文"],
        ["vote", "123"],
        ["follow-question", "123"],
        ["delete-question", "123", "--yes"],
        ["delete-pin", "123", "--yes"],
        ["delete-article", "123", "--yes"],
    ],
)
def test_readonly_blocks_mutations_before_client_creation(flag, command_args):
    """Read-only mode must block every remote mutation before auth/client setup."""
    with patch("zhihu_cli.commands.interact._get_client") as get_client:
        result = CliRunner().invoke(cli, [flag, *command_args])

    assert result.exit_code != 0
    assert "read-only mode" in result.output.lower()
    assert "not authenticated" not in result.output.lower()
    get_client.assert_not_called()


def test_readonly_allows_read_only_commands(tmp_path, monkeypatch):
    """The global guard must not block local/read-only commands."""
    config_dir = tmp_path / ".zhihu-cli"
    config_dir.mkdir()
    monkeypatch.setattr("zhihu_cli.config.CONFIG_DIR", config_dir)
    monkeypatch.setattr("zhihu_cli.config.COOKIE_FILE", config_dir / "cookies.json")
    monkeypatch.setattr("zhihu_cli.auth.CONFIG_DIR", config_dir)
    monkeypatch.setattr("zhihu_cli.auth.COOKIE_FILE", config_dir / "cookies.json")

    result = CliRunner().invoke(cli, ["--readonly", "status"])

    assert result.exit_code == 1
    assert "not authenticated" in result.output.lower()
    assert "read-only mode" not in result.output.lower()


def test_readonly_blocks_ask_before_question_mark_hint():
    """Read-only mode must reject `ask` before mutating or hinting about title."""
    with patch("zhihu_cli.commands.interact._get_client") as get_client:
        result = CliRunner().invoke(cli, ["--readonly", "ask", "没有问号的标题"])

    assert result.exit_code != 0
    assert "read-only mode" in result.output.lower()
    assert "自动补充" not in result.output
    get_client.assert_not_called()


def test_readonly_allows_collections_query(saved_cookies):
    """Read-only mode must still allow read commands in interact.py."""
    from unittest.mock import MagicMock

    client = MagicMock()
    client.__enter__ = MagicMock(return_value=client)
    client.__exit__ = MagicMock(return_value=False)
    client.get_collections.return_value = {"data": []}

    with patch("zhihu_cli.client.ZhihuClient", return_value=client):
        result = CliRunner().invoke(cli, ["--readonly", "collections", "--json"])

    assert result.exit_code == 0
    assert '"data": []' in result.output
    client.get_collections.assert_called_once()


@pytest.mark.parametrize(
    ("method_name", "args"),
    [
        ("vote_up", ("123",)),
        ("vote_neutral", ("123",)),
        ("follow_question", ("123",)),
        ("unfollow_question", ("123",)),
        ("upload_image", ("/nonexistent.jpg",)),
        ("create_question", ("Title?",)),
        ("create_pin", ("Title",)),
        ("create_article", ("Title", "Body")),
        ("create_answer", ("123", "Body")),
        ("create_comment", ("answer", "123", "Nice")),
        ("delete_question", ("123",)),
        ("delete_pin", ("123",)),
        ("delete_article", ("123",)),
    ],
)
def test_client_readonly_defense_in_depth_blocks_mutations(method_name, args):
    """ZhihuClient(readonly=True) must block every remote write without HTTP calls."""
    from zhihu_cli.client import ZhihuClient
    from zhihu_cli.exceptions import ReadOnlyError

    client = ZhihuClient({"z_c0": "tok", "_xsrf": "xsrf", "d_c0": "dc0"}, readonly=True)
    with (
        patch.object(client._session, "post") as mock_post,
        patch.object(client._session, "delete") as mock_delete,
        patch.object(client._session, "put") as mock_put,
        patch.object(client._session, "patch") as mock_patch,
    ):
        with pytest.raises(ReadOnlyError):
            getattr(client, method_name)(*args)

    mock_post.assert_not_called()
    mock_delete.assert_not_called()
    mock_put.assert_not_called()
    mock_patch.assert_not_called()
