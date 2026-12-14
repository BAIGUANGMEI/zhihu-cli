"""Tests for zhihu_cli.sign (x-zse-96 request signing)."""

from __future__ import annotations

from zhihu_cli.sign import ZSE93, sign_url

DC0 = "irRYi8wvLRyPTs8soSC1VT2tVBA2DoLtm4s=|1776848766"


class TestSignUrl:
    def test_known_question_vector(self):
        sig = sign_url(
            "https://www.zhihu.com/api/v4/questions/2113577648928707541",
            DC0,
        )
        assert sig == (
            "2.0_DautwuhlkdMnXQ2xFiyuL7CzvHJJuWof+AJ9kq2UAfFrBQLiZmZeyAdmtWmjt8Ul"
        )

    def test_known_topic_vector(self):
        sig = sign_url("https://www.zhihu.com/api/v4/topics/19550828", DC0)
        assert sig == (
            "2.0_LVTGXuuCzgR7LSlZsvPsZAzp81T1XahDK04w0jrbLNDMG5+Kcq+XtQP=6MZpCFuy"
        )

    def test_prefix(self):
        sig = sign_url("https://www.zhihu.com/api/v4/me", DC0)
        assert sig.startswith("2.0_")

    def test_deterministic(self):
        url = "https://www.zhihu.com/api/v4/topics/19550828/feeds/essence?offset=0&limit=5"
        assert sign_url(url, DC0) == sign_url(url, DC0)

    def test_body_changes_signature(self):
        url = "https://www.zhihu.com/api/v4/answers/1/voters"
        assert sign_url(url, DC0, "{}") != sign_url(url, DC0)

    def test_zse93_constant(self):
        assert ZSE93 == "101_3_3.0"

    def test_relative_path_matches_full_url(self):
        full = "https://www.zhihu.com/api/v4/topics/19550828/feeds/essence?offset=0&limit=5"
        rel = "/api/v4/topics/19550828/feeds/essence?offset=0&limit=5"
        assert sign_url(rel, DC0) == sign_url(full, DC0)

    def test_bare_origin_does_not_fail(self):
        sig = sign_url("https://www.zhihu.com", DC0)
        assert sig == sign_url("/", DC0)
        assert sig.startswith("2.0_")
