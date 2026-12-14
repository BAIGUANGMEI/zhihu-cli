"""Tests for P0 bug regressions, read-article, answer-post, and comment workflows."""

from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest
from click.testing import CliRunner

from zhihu_cli.cli import cli
from zhihu_cli.client import ZhihuClient

_CLIENT_PATCH = "zhihu_cli.client.ZhihuClient"


def _make_mock_client(**methods) -> MagicMock:
    mc = MagicMock()
    mc.__enter__ = MagicMock(return_value=mc)
    mc.__exit__ = MagicMock(return_value=False)
    for name, value in methods.items():
        setattr(mc, name, MagicMock(return_value=value))
    return mc


def _make_response(status_code: int = 200, json_data=None, text: str = ""):
    resp = MagicMock()
    resp.status_code = status_code
    resp.text = text or (json.dumps(json_data) if json_data is not None else "")
    if json_data is not None:
        resp.json.return_value = json_data
    else:
        resp.json.side_effect = ValueError("No JSON")
    return resp


class TestWhoamiGenderFix:
    """Issue #16: Zhihu API uses 1=Male, 0=Female, -1=unspecified."""

    @pytest.mark.parametrize(
        ("gender_code", "expected"),
        [(1, "Male"), (0, "Female"), (-1, "—")],
    )
    def test_whoami_gender_mapping(self, saved_cookies, gender_code, expected):
        info = {
            "name": "Tester",
            "url_token": "tester",
            "gender": gender_code,
            "answer_count": 1,
            "articles_count": 2,
            "follower_count": 3,
            "following_count": 4,
            "voteup_count": 5,
            "thanked_count": 6,
        }
        mc = _make_mock_client(get_self_info=info)
        with patch(_CLIENT_PATCH, return_value=mc):
            result = CliRunner().invoke(cli, ["whoami"])
        assert result.exit_code == 0
        assert expected in result.output


class TestFeedsPinAndMarkupRegression:
    """Issue #13: feeds must handle pin list content and escape Rich markup brackets."""

    def test_feeds_handles_pin_list_content_and_preserves_brackets(self, saved_cookies):
        feed_payload = {
            "data": [
                {
                    "target": {
                        "id": "2076442033854719829",
                        "type": "pin",
                        "author": {"name": "乌合之野"},
                        "content": [
                            {"type": "text", "content": "<p>一条想法内容 [酷]</p>"},
                            {"type": "image", "url": "https://pic.zhimg.com/x.jpg"},
                        ],
                    }
                }
            ]
        }
        mc = _make_mock_client(get_feed=feed_payload)
        with patch(_CLIENT_PATCH, return_value=mc):
            result = CliRunner().invoke(cli, ["feeds", "-l", "1", "-c", "0"])

        assert result.exit_code == 0
        assert "[pin]" in result.output
        assert "一条想法内容 [酷]" in result.output


class TestReadArticle:
    """Issue #4: Read Zhuanlan articles by ID or full URL."""

    def test_read_article_by_url(self, saved_cookies):
        article_data = {
            "id": 1234567890,
            "title": "知乎专栏测试 [原创]",
            "author": {"name": "作者甲"},
            "content": "<p>正文第一段</p><p>正文第二段</p>",
            "voteup_count": 120,
            "comment_count": 3,
        }
        mc = _make_mock_client(get_article=article_data)
        with patch(_CLIENT_PATCH, return_value=mc):
            result = CliRunner().invoke(
                cli,
                ["read-article", "https://zhuanlan.zhihu.com/p/1234567890?utm_psn=abc"],
            )

        assert result.exit_code == 0
        mc.get_article.assert_called_once_with("1234567890")
        assert "知乎专栏测试 [原创]" in result.output
        assert "作者甲" in result.output
        assert "正文第一段" in result.output

    def test_read_article_json_and_comments(self, saved_cookies):
        article_data = {"id": 999, "title": "Art", "content": "<p>Body</p>"}
        comments_page = {
            "data": [{"content": "<p>好文章 [赞]</p>", "vote_count": 7}],
            "paging": {"is_end": True},
        }
        mc = _make_mock_client(
            get_article=article_data,
            get_article_comments=comments_page,
        )
        with patch(_CLIENT_PATCH, return_value=mc):
            json_res = CliRunner().invoke(cli, ["read-article", "999", "--json"])
            assert json_res.exit_code == 0
            assert json.loads(json_res.output)["title"] == "Art"

            cmt_res = CliRunner().invoke(cli, ["read-article", "999", "--comments"])
            assert cmt_res.exit_code == 0
            assert "好文章 [赞]" in cmt_res.output

    def test_read_article_invalid_ref_fails(self, saved_cookies):
        result = CliRunner().invoke(cli, ["read-article", "not-a-valid-url"])
        assert result.exit_code != 0
        assert "Invalid article" in result.output

    def test_client_get_article_falls_back_to_zhuanlan_api(self):
        client = ZhihuClient({"z_c0": "tok", "_xsrf": "xsrf", "d_c0": "dc0"})
        fail_resp = _make_response(404, text="not found")
        ok_resp = _make_response(200, json_data={"id": 42, "title": "Fallback"})
        with patch.object(
            client._session, "get", side_effect=[fail_resp, ok_resp],
        ) as mock_get:
            art = client.get_article("42")
        assert art["title"] == "Fallback"
        assert "zhuanlan.zhihu.com/api/articles/42" in mock_get.call_args_list[1][0][0]


class TestAnswerPostAndCommentCli:
    """Issue #11: answer-post & comment with preview-only default and --execute guard."""

    def test_answer_post_defaults_to_preview_without_client(self):
        with patch("zhihu_cli.commands.interact._get_client") as get_client:
            result = CliRunner().invoke(
                cli,
                ["answer-post", "https://www.zhihu.com/question/555", "--content", "我的回答"],
            )
        assert result.exit_code == 0
        assert "Dry-run preview" in result.output
        assert "555" in result.output
        get_client.assert_not_called()

    def test_answer_post_execute_from_file(self, saved_cookies, tmp_path):
        md_file = tmp_path / "ans.txt"
        md_file.write_text("第一段\n第二段", encoding="utf-8")
        mc = _make_mock_client(create_answer={"id": 8888})
        with patch(_CLIENT_PATCH, return_value=mc):
            result = CliRunner().invoke(
                cli,
                ["answer-post", "555", "--file", str(md_file), "--execute"],
            )
        assert result.exit_code == 0
        assert "8888" in result.output
        mc.create_answer.assert_called_once_with("555", "第一段\n第二段")

    @pytest.mark.parametrize(
        "extra_args",
        [
            [],
            ["--content", "a", "--file", "b.txt"],
            ["--content", "   "],
            ["--content", "hi", "--dry-run", "--execute"],
        ],
    )
    def test_answer_post_invalid_flag_combinations(self, extra_args):
        result = CliRunner().invoke(cli, ["answer-post", "555", *extra_args])
        assert result.exit_code != 0

    def test_readonly_blocks_answer_post_and_comment_execute(self):
        with patch("zhihu_cli.commands.interact._get_client") as get_client:
            r1 = CliRunner().invoke(
                cli,
                ["--readonly", "answer-post", "555", "--content", "hi", "--execute"],
            )
            r2 = CliRunner().invoke(
                cli,
                ["--readonly", "comment", "answer", "777", "--content", "hi", "--execute"],
            )
        assert r1.exit_code != 0
        assert "read-only mode" in r1.output.lower()
        assert r2.exit_code != 0
        assert "read-only mode" in r2.output.lower()
        get_client.assert_not_called()

    def test_readonly_allows_answer_post_preview(self):
        with patch("zhihu_cli.commands.interact._get_client") as get_client:
            res = CliRunner().invoke(
                cli,
                ["--readonly", "answer-post", "555", "--content", "preview only"],
            )
        assert res.exit_code == 0
        assert "Dry-run preview" in res.output
        get_client.assert_not_called()

    def test_comment_preview_and_execute(self, saved_cookies):
        with patch("zhihu_cli.commands.interact._get_client") as get_client:
            preview = CliRunner().invoke(
                cli,
                [
                    "comment",
                    "article",
                    "https://zhuanlan.zhihu.com/p/321",
                    "--content",
                    "写得不错",
                ],
            )
        assert preview.exit_code == 0
        assert "Dry-run preview" in preview.output
        get_client.assert_not_called()

        mc = _make_mock_client(create_comment={"id": "c999"})
        with patch(_CLIENT_PATCH, return_value=mc):
            executed = CliRunner().invoke(
                cli,
                [
                    "comment",
                    "answer",
                    "777",
                    "--content",
                    "赞同",
                    "--reply-to",
                    "111",
                    "--execute",
                ],
            )
        assert executed.exit_code == 0
        assert "c999" in executed.output
        mc.create_comment.assert_called_once_with(
            "answer", "777", "赞同", reply_comment_id="111",
        )


class TestClientAnswerAndCommentPost:
    def test_create_answer_wraps_paragraphs_and_retries_signed_403(self):
        client = ZhihuClient({"z_c0": "tok", "_xsrf": "xsrf", "d_c0": "dc0_val"})
        unsigned = _make_response(
            403, json_data={"error": {"code": 10003, "message": "请求参数异常"}},
        )
        ok = _make_response(200, json_data={"id": 9001})
        with patch.object(
            client._session, "post", side_effect=[unsigned, ok],
        ) as mock_post:
            res = client.create_answer("100", "第一段\n第二段")

        assert res == {"id": 9001}
        assert mock_post.call_count == 2
        sent_body = json.loads(mock_post.call_args_list[0].kwargs["data"].decode("utf-8"))
        assert sent_body["content"] == "<p>第一段</p><p>第二段</p>"
        retry_headers = mock_post.call_args_list[1].kwargs["headers"]
        assert retry_headers["x-zse-93"] == "101_3_3.0"
        assert retry_headers["x-zse-96"].startswith("2.0_")

    def test_create_comment_routes_root_and_child_and_validates_type(self):
        client = ZhihuClient({"z_c0": "tok", "_xsrf": "xsrf", "d_c0": "dc0_val"})
        ok = _make_response(200, json_data={"id": "c1"})
        with patch.object(client._session, "post", return_value=ok) as mock_post:
            client.create_comment("answer", "777", "hello")
            assert "/comment_v5/answers/777/root_comment" in mock_post.call_args[0][0]

            client.create_comment("article", "888", "reply", reply_comment_id="55")
            assert "/comment_v5/comment/55/child_comment" in mock_post.call_args[0][0]

        with pytest.raises(ValueError, match="Unsupported comment target type"):
            client.create_comment("unknown", "1", "hi")
