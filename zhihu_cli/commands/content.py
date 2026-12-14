"""Content browsing commands: search, hot, question, answer, read-article, feed, topic."""

from __future__ import annotations

import json
import sys

import click

from ..display import (
    console,
    escape_markup,
    format_count,
    format_stats_line,
    make_table,
    print_error,
    print_info,
    strip_html,
)
from ._common import get_client as _get_client
from ._common import parse_entity_id

_ARTICLE_URL_PATTERNS = (
    r"zhuanlan\.zhihu\.com/p/(\d+)",
    r"zhihu\.com/api/v4/articles/(\d+)",
)


def _limit_feed_data(results: dict, limit: int) -> list:
    """Honor the CLI limit when the recommendation endpoint returns a full batch."""
    data = results.get("data") or []
    return data[: max(limit, 0)]


@click.command()
@click.argument("query")
@click.option("-t", "--type", "search_type", default="general",
              type=click.Choice(["general", "people", "topic"]),
              help="Search scope")
@click.option("-l", "--limit", default=10, help="Max results", show_default=True)
@click.option("-a", "--answers", default=3, help="Answers per question (0=hide)", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
def search(query: str, search_type: str, limit: int, answers: int, as_json: bool):
    """Search Zhihu content."""
    with _get_client() as client:
        try:
            results = client.search(query, search_type=search_type, limit=limit)
            data = results.get("data", [])
        except Exception as e:
            print_error(f"Search failed: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(results, indent=2, ensure_ascii=False))
            return

        # 跳过知乎插入的推广/AI 卡片（如 ai_zhida），它们没有标题和 ID
        def _has_displayable_object(item: object) -> bool:
            if not isinstance(item, dict):
                return False
            obj = item.get("object") if "object" in item else item
            return isinstance(obj, dict) and any(
                obj.get(key) for key in ("title", "name", "id")
            )

        data = [item for item in data if _has_displayable_object(item)]

        if not data:
            print_info(f'No results for "{query}"')
            return

        for idx, item in enumerate(data, 1):
            obj = item.get("object", item)
            item_type = item.get("type", obj.get("type", "—"))
            item_id = str(obj.get("id", "—"))
            title = strip_html(obj.get("title", obj.get("name", "—")))

            console.print()
            console.print(
                f"[title]  {idx}. {escape_markup(f'[{item_type}] {title}')}  [/title]"
            )
            console.print(f"  [dim]ID: {escape_markup(item_id)}[/dim]")

            # pick useful info snippet
            if "follower_count" in obj:
                console.print(f"  {format_count(obj['follower_count'])} followers")
            elif "excerpt" in obj:
                console.print(f"  {escape_markup(strip_html(obj['excerpt']))}")
            elif "answer_count" in obj:
                console.print(f"  {format_count(obj['answer_count'])} answers")

            # Show answers for answer/question type results
            if answers > 0 and item_type == "search_result" and item_id != "—":
                q_id = obj.get("question", {}).get("id", item_id)
                try:
                    ans_result = client.get_question_answers(
                        str(q_id), limit=answers,
                    )
                    ans_data = ans_result.get("data", [])
                except Exception:
                    ans_data = []

                if ans_data:
                    for a in ans_data:
                        a_author = escape_markup(a.get("author", {}).get("name", "—"))
                        a_content = escape_markup(
                            strip_html(a.get("excerpt", a.get("content", "")))
                        )
                        a_upvotes = format_count(a.get("voteup_count", 0))
                        console.print(
                            f"    [dim]{a_author}:[/dim] {a_content}"
                            f"  [dim]{a_upvotes} upvotes[/dim]"
                        )

        console.print()


@click.command()
@click.option("-l", "--limit", default=50, help="Number of hot questions", show_default=True)
@click.option("-a", "--answers", default=3, help="Answers per question (0=hide)", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
def hot(limit: int, answers: int, as_json: bool):
    """Show trending questions (热榜)."""
    with _get_client() as client:
        try:
            results = client.get_hot_list(limit=limit)
            data = results.get("data", [])
        except Exception as e:
            print_error(f"Failed to fetch hot list: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(results, indent=2, ensure_ascii=False))
            return

        if not data:
            print_info("Hot list is empty")
            return

        for idx, item in enumerate(data, 1):
            target = item.get("target", item.get("question", item))
            title = strip_html(target.get("title", "—"))
            q_id = target.get("id", "")
            reaction = item.get("reaction", {})
            heat = item.get("detail_text", "")
            if not heat:
                pv = reaction.get("pv", reaction.get("new_pv", 0))
                heat = format_count(pv) + " views" if pv else "—"

            console.print()
            console.print(f"[title]  {idx}. {escape_markup(title)}  [/title]")
            console.print(f"  [dim]{escape_markup(heat)}[/dim]")

            if answers > 0 and q_id:
                try:
                    ans_result = client.get_question_answers(
                        str(q_id), limit=answers,
                    )
                    ans_data = ans_result.get("data", [])
                except Exception:
                    ans_data = []

                if ans_data:
                    for a in ans_data:
                        a_author = escape_markup(a.get("author", {}).get("name", "—"))
                        a_excerpt = escape_markup(
                            strip_html(a.get("excerpt", a.get("content", "")))
                        )
                        a_upvotes = format_count(a.get("voteup_count", 0))
                        console.print(
                            f"    [dim]{a_author}:[/dim] {a_excerpt}"
                            f"  [dim]{a_upvotes} upvotes[/dim]"
                        )
                else:
                    console.print("    [dim]No answers[/dim]")

        console.print()


@click.command()
@click.argument("question_id", type=int)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
def question(question_id: int, as_json: bool):
    """View question details."""
    with _get_client() as client:
        try:
            q = client.get_question(question_id)
        except Exception as e:
            print_error(f"Failed to fetch question: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(q, indent=2, ensure_ascii=False))
            return

        title = strip_html(q.get("title", "—"))
        detail = strip_html(q.get("detail", "—"))

        console.print()
        console.print(f"[title]  {escape_markup(title)}  [/title]")
        console.print()
        if detail and detail != "—":
            console.print(escape_markup(detail))
            console.print()

        stats = format_stats_line({
            "Answers": q.get("answer_count", 0),
            "Followers": q.get("follower_count", 0),
            "Views": q.get("visit_count", 0),
        })
        console.print(stats)
        console.print()


@click.command()
@click.argument("question_id", type=int)
@click.option("-l", "--limit", default=5, help="Number of answers", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
@click.option("--sort", "sort_by", default="default",
              type=click.Choice(["default", "created"]),
              help="Sort order")
def answers(question_id: int, limit: int, as_json: bool, sort_by: str):
    """List answers for a question."""
    with _get_client() as client:
        try:
            results = client.get_question_answers(question_id, limit=limit, sort_by=sort_by)
            data = results.get("data", [])
        except Exception as e:
            print_error(f"Failed to fetch answers: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(results, indent=2, ensure_ascii=False))
            return

        if not data:
            print_info("No answers yet")
            return

        table = make_table(f" Answers — Q{question_id} ")
        table.add_column("#", style="dim", width=4)
        table.add_column("Author", width=14)
        table.add_column("Excerpt", ratio=1)
        table.add_column("Upvotes", width=10, justify="right")

        for i, ans in enumerate(data, 1):
            author = ans.get("author", {}).get("name", "Anonymous")
            excerpt = strip_html(ans.get("excerpt", ans.get("content", "—")))
            upvotes = format_count(ans.get("voteup_count", 0))
            table.add_row(str(i), author, excerpt, f"[bold]{upvotes}[/bold]")

        console.print()
        console.print(table)
        console.print()


@click.command()
@click.argument("answer_id", type=int)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
@click.option("-c", "--comments", is_flag=True, help="Show comments")
@click.option("-l", "--limit", default=0, help="Number of comments (0=all)", show_default=True)
def answer(answer_id: int, as_json: bool, comments: bool, limit: int):
    """Read a specific answer."""
    with _get_client() as client:
        try:
            ans = client.get_answer(answer_id)
        except Exception as e:
            print_error(f"Failed to fetch answer: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(ans, indent=2, ensure_ascii=False))
            return

        author = ans.get("author", {}).get("name", "Anonymous")
        content = strip_html(ans.get("content", "—"))

        console.print()
        console.print(f"[title]  Answer by {escape_markup(author)}  [/title]")
        console.print()
        console.print(escape_markup(content))
        console.print()

        stats = format_stats_line({
            "Upvotes": ans.get("voteup_count", 0),
            "Comments": ans.get("comment_count", 0),
        })
        console.print(stats)
        console.print()

        if comments:
            try:
                if limit <= 0:
                    # Fetch all comments via pagination
                    all_comments = []
                    offset = 0
                    page_size = 20
                    while True:
                        result = client.get_answer_comments(
                            str(answer_id), offset=offset, limit=page_size,
                        )
                        c_data = result.get("data", [])
                        all_comments.extend(c_data)
                        paging = result.get("paging", {})
                        if paging.get("is_end", True) or not c_data:
                            break
                        offset += len(c_data)
                    c_data = all_comments
                else:
                    result = client.get_answer_comments(str(answer_id), limit=limit)
                    c_data = result.get("data", [])
            except Exception as e:
                print_error(f"Failed to fetch comments: {e}")
                return

            if not c_data:
                print_info("No comments")
                return

            for i, c in enumerate(c_data, 1):
                c_content = escape_markup(strip_html(c.get("content", "")))
                c_likes = format_count(c.get("vote_count", 0))
                console.print(f"  [dim]{i}.[/dim] {c_content}  [dim]{c_likes} likes[/dim]")
            console.print()


@click.command()
@click.option("-l", "--limit", default=10, help="Number of items", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
def feed(limit: int, as_json: bool):
    """Show recommended feed (推荐)."""
    with _get_client() as client:
        try:
            results = client.get_feed(limit=limit)
            data = _limit_feed_data(results, limit)
        except Exception as e:
            print_error(f"Failed to fetch feed: {e}")
            sys.exit(1)

        if as_json:
            output = dict(results)
            output["data"] = data
            click.echo(json.dumps(output, indent=2, ensure_ascii=False))
            return

        if not data:
            print_info("Feed is empty")
            return

        table = make_table(" Recommended Feed ")
        table.add_column("ID", style="dim", min_width=12)
        table.add_column("Type", width=8)
        table.add_column("Title / Excerpt", ratio=1)
        table.add_column("Author", width=14)

        for item in data:
            target = item.get("target", {})
            item_type = target.get("type", "—")
            item_id = str(target.get("id", "—"))
            title = strip_html(
                target.get("title", "")
                or target.get("question", {}).get("title", "")
                or strip_html(target.get("excerpt", "—"))
            )
            author = target.get("author", {}).get("name", "—")
            table.add_row(item_id, item_type, title, author)

        console.print()
        console.print(table)
        console.print()


@click.command()
@click.option("-l", "--limit", default=6, help="Number of feed items", show_default=True)
@click.option(
    "-c", "--comment-limit", default=10,
    help="Comments per item (0=hide)", show_default=True,
)
def feeds(limit: int, comment_limit: int):
    """Show recommended feed with comments (推荐+评论)."""
    with _get_client() as client:
        try:
            results = client.get_feed(limit=limit)
            data = _limit_feed_data(results, limit)
        except Exception as e:
            print_error(f"Failed to fetch feed: {e}")
            sys.exit(1)

        if not data:
            print_info("Feed is empty")
            return

        for idx, item in enumerate(data, 1):
            target = item.get("target", {})
            item_type = target.get("type", "—")
            item_id = str(target.get("id", "—"))
            title = strip_html(
                target.get("title", "")
                or target.get("question", {}).get("title", "")
                or target.get("excerpt_title", "")
                or target.get("excerpt", "")
            ) or "—"
            author = target.get("author", {}).get("name", "—")

            console.print()
            console.print(
                f"[title]  {idx}. {escape_markup(f'[{item_type}] {title}')}  [/title]"
            )
            console.print(
                f"  [dim]ID: {escape_markup(item_id)}  Author: {escape_markup(author)}[/dim]"
            )

            if item_type == "answer":
                try:
                    ans = client.get_answer(item_id)
                    content = strip_html(ans.get("content", ""))
                except Exception:
                    content = strip_html(target.get("excerpt", ""))
            else:
                content = strip_html(target.get("content", target.get("excerpt", "")))

            if content:
                console.print(f"  {escape_markup(content)}")

            if comment_limit > 0 and item_type == "answer":
                try:
                    c_result = client.get_answer_comments(item_id, limit=comment_limit)
                    c_data = c_result.get("data", [])
                except Exception:
                    c_data = []

                if c_data:
                    for i, c in enumerate(c_data, 1):
                        c_content = escape_markup(strip_html(c.get("content", "")))
                        c_likes = format_count(c.get("vote_count", 0))
                        console.print(
                            f"    [dim]{i}.[/dim] {c_content}  [dim]{c_likes} likes[/dim]"
                        )
                else:
                    console.print("    [dim]No comments[/dim]")

        console.print()


@click.command()
@click.argument("topic_id", type=int)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
def topic(topic_id: int, as_json: bool):
    """View topic details and hot questions."""
    with _get_client() as client:
        try:
            t = client.get_topic(topic_id)
        except Exception as e:
            print_error(f"Failed to fetch topic: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(t, indent=2, ensure_ascii=False))
            return

        name = t.get("name", "—")
        intro = strip_html(t.get("introduction", ""))

        console.print()
        console.print(f"[title]  # {escape_markup(name)}  [/title]")
        if intro:
            console.print()
            console.print(escape_markup(intro))

        stats = format_stats_line({
            "Followers": t.get("followers_count", 0),
            "Questions": t.get("questions_count", 0),
        })
        console.print()
        console.print(stats)

        # Hot questions under this topic
        try:
            hot_q = client.get_topic_hot_questions(topic_id, limit=10)
            q_data = hot_q.get("data", [])
        except Exception:
            q_data = []

        if q_data:
            table = make_table(" Hot Questions ")
            table.add_column("#", style="dim", width=4)
            table.add_column("Question", ratio=1)
            table.add_column("Answers", width=10, justify="right")

            seen: set[str] = set()
            i = 0
            for item in q_data:
                if not isinstance(item, dict):
                    continue
                # topic feeds 可能直接返回问题，也可能返回热门回答（问题在 target.question）
                raw_target = item.get("target")
                target = raw_target if isinstance(raw_target, dict) else item
                if target.get("type") == "answer":
                    raw_question = target.get("question")
                    question = raw_question if isinstance(raw_question, dict) else {}
                else:
                    question = target
                q_title = strip_html(question.get("title") or "—")
                if q_title == "—":
                    continue
                q_id = str(question.get("id") or "")
                dedup_key = f"id:{q_id}" if q_id else f"title:{q_title}"
                if dedup_key in seen:
                    continue
                seen.add(dedup_key)
                i += 1
                answer_count = question.get("answer_count")
                q_answers = (
                    format_count(answer_count)
                    if answer_count is not None else "—"
                )
                table.add_row(str(i), q_title, q_answers)

            if i > 0:
                console.print()
                console.print(table)

        console.print()


@click.command("read-article")
@click.argument("article_ref")
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
@click.option("-c", "--comments", is_flag=True, help="Show comments")
@click.option("-l", "--limit", default=0, help="Number of comments (0=all)", show_default=True)
def read_article(article_ref: str, as_json: bool, comments: bool, limit: int):
    """Read a Zhihu Zhuanlan article by ID or URL (查看专栏文章)."""
    article_id = parse_entity_id(
        article_ref,
        entity_name="article",
        url_patterns=_ARTICLE_URL_PATTERNS,
    )
    with _get_client() as client:
        try:
            art = client.get_article(article_id)
        except Exception as e:
            print_error(f"Failed to fetch article: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(art, indent=2, ensure_ascii=False))
            return

        title = strip_html(art.get("title", "—")) or "—"
        author = (art.get("author") or {}).get("name", "Anonymous")
        content = strip_html(art.get("content", art.get("excerpt", "—"))) or "—"

        console.print()
        console.print(f"[title]  {escape_markup(title)}  [/title]")
        console.print(f"  [dim]Author: {escape_markup(author)}  ID: {article_id}[/dim]")
        console.print()
        console.print(escape_markup(content))
        console.print()

        stats = format_stats_line({
            "Upvotes": art.get("voteup_count", 0),
            "Comments": art.get("comment_count", 0),
        })
        console.print(stats)
        console.print()

        if comments:
            try:
                if limit <= 0:
                    all_comments = []
                    offset = 0
                    page_size = 20
                    while True:
                        result = client.get_article_comments(
                            article_id, offset=offset, limit=page_size,
                        )
                        c_data = result.get("data", [])
                        all_comments.extend(c_data)
                        paging = result.get("paging", {})
                        if paging.get("is_end", True) or not c_data:
                            break
                        offset += len(c_data)
                    c_data = all_comments
                else:
                    result = client.get_article_comments(article_id, limit=limit)
                    c_data = result.get("data", [])
            except Exception as e:
                print_error(f"Failed to fetch comments: {e}")
                return

            if not c_data:
                print_info("No comments")
                return

            for i, c in enumerate(c_data, 1):
                c_content = escape_markup(strip_html(c.get("content", "")))
                c_likes = format_count(c.get("vote_count", c.get("like_count", 0)))
                console.print(f"  [dim]{i}.[/dim] {c_content}  [dim]{c_likes} likes[/dim]")
            console.print()
