"""Interaction commands: vote, follow, publish, delete, collections, notifications."""

from __future__ import annotations

import json
import sys
from urllib.parse import parse_qs, urlparse

import click

from ..client import COMMENT_TARGET_PLURALS
from ..display import (
    console,
    escape_markup,
    format_count,
    make_table,
    print_error,
    print_hint,
    print_info,
    print_success,
    print_warning,
    strip_html,
)
from ._common import ensure_writable as _ensure_writable
from ._common import get_client as _get_client
from ._common import load_text_input, parse_entity_id

_QUESTION_URL_PATTERNS = (r"zhihu\.com/question/(\d+)",)
_TARGET_URL_PATTERNS: dict[str, tuple[str, ...]] = {
    "answer": (r"zhihu\.com/question/\d+/answer/(\d+)", r"zhihu\.com/answer/(\d+)"),
    "article": (r"zhuanlan\.zhihu\.com/p/(\d+)", r"zhihu\.com/api/v4/articles/(\d+)"),
}


def _resolve_execution_mode(dry_run: bool, execute: bool) -> bool:
    """Validate --dry-run / --execute flags and return True only when executing."""
    if dry_run and execute:
        raise click.UsageError("Use either --dry-run or --execute, not both.")
    return execute


@click.command()
@click.argument("answer_id", type=int)
@click.option("--up", "action", flag_value="up", default=True, help="Upvote (default)")
@click.option("--neutral", "action", flag_value="neutral", help="Cancel vote")
def vote(answer_id: int, action: str):
    """Vote on an answer."""
    _ensure_writable("voting")
    with _get_client() as client:
        try:
            if action == "up":
                client.vote_up(answer_id)
                print_success(f"Upvoted answer [bold]{answer_id}[/bold]")
            else:
                client.vote_neutral(answer_id)
                print_success(f"Cancelled vote on answer [bold]{answer_id}[/bold]")
        except Exception as e:
            print_error(f"Vote failed: {e}")
            sys.exit(1)


@click.command("follow-question")
@click.argument("question_id", type=int)
@click.option("--unfollow", is_flag=True, help="Unfollow instead")
def follow_question(question_id: int, unfollow: bool):
    """Follow or unfollow a question."""
    _ensure_writable("following questions")
    with _get_client() as client:
        try:
            if unfollow:
                client.unfollow_question(question_id)
                print_success(f"Unfollowed question [bold]{question_id}[/bold]")
            else:
                client.follow_question(question_id)
                print_success(f"Followed question [bold]{question_id}[/bold]")
        except Exception as e:
            print_error(f"Operation failed: {e}")
            sys.exit(1)


@click.command()
@click.option("-l", "--limit", default=10, help="Number of items", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
def collections(limit: int, as_json: bool):
    """List your collections (收藏夹)."""
    with _get_client() as client:
        try:
            results = client.get_collections(limit=limit)
            data = results.get("data", [])
        except Exception as e:
            print_error(f"Failed to fetch collections: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(results, indent=2, ensure_ascii=False))
            return

        if not data:
            print_info("No collections found")
            return

        table = make_table(" My Collections ")
        table.add_column("#", style="dim", width=4)
        table.add_column("Title", ratio=1)
        table.add_column("Items", width=10, justify="right")

        for i, col in enumerate(data, 1):
            title = col.get("title", "—")
            count = format_count(col.get("item_count", col.get("answer_count", 0)))
            table.add_row(str(i), title, count)

        console.print()
        console.print(table)
        console.print()


def _format_notification_line(n: dict) -> str:
    """Format a single notification (v2/recent) for display."""
    content = n.get("content") or {}
    actors = content.get("actors") or []
    verb = (content.get("verb") or "").strip()
    target = content.get("target") or {}
    target_text = strip_html(target.get("text", ""))
    names = ", ".join(a.get("name", "") for a in actors if a.get("name"))
    if names and verb:
        line = f"{names} {verb}"
    elif target_text:
        line = target_text
    else:
        line = verb or "—"
    if target_text and line != target_text:
        line = f"{line} · {target_text}"
    return line.strip() or "—"


@click.command()
@click.option("-l", "--limit", default=10, help="Number of items", show_default=True)
@click.option("--offset", default=0, help="Pagination offset (from paging.next)", show_default=True)
@click.option("--json", "as_json", is_flag=True, help="Output raw JSON")
def notifications(limit: int, offset: int, as_json: bool):
    """Show recent notifications (v2/recent)."""
    with _get_client() as client:
        try:
            results = client.get_notifications(limit=limit, offset=offset)
            data = results.get("data", [])
            paging = results.get("paging", {})
        except Exception as e:
            print_error(f"Failed to fetch notifications: {e}")
            sys.exit(1)

        if as_json:
            click.echo(json.dumps(results, indent=2, ensure_ascii=False))
            return

        if not data:
            print_info("No notifications")
            return

        table = make_table(" Notifications ")
        table.add_column("#", style="dim", width=4)
        table.add_column("Read", width=5)
        table.add_column("Content", ratio=1)

        for i, n in enumerate(data, 1):
            is_read = "✓" if n.get("is_read") else "·"
            line = _format_notification_line(n)
            table.add_row(str(i), is_read, line)

        console.print()
        console.print(table)
        next_url = paging.get("next") or ""
        if not paging.get("is_end") and next_url and "offset=" in next_url:
            try:
                qs = parse_qs(urlparse(next_url).query)
                next_offset = (qs.get("offset") or [None])[0]
                if next_offset:
                    print_hint(f"Next page: zhihu notifications --offset {next_offset} -l {limit}")
            except Exception:
                pass
        console.print()


@click.command()
@click.argument("title")
@click.option("-d", "--detail", default="", help="Question description")
@click.option("-t", "--topic", "topics", multiple=True, help="Topic ID (repeatable)")
@click.option("-i", "--image", "images", multiple=True, help="Image file path (repeatable)")
def ask(title: str, detail: str, topics: tuple[str, ...], images: tuple[str, ...]):
    """Post a new question (发布提问)."""
    _ensure_writable("posting a question")
    title = title.strip()
    if not title:
        print_error("Title cannot be empty")
        sys.exit(1)
    # 知乎要求提问标题以问号结尾，否则返回 400 MalformRequestException
    if not title.endswith(("?", "？")):
        print_hint("知乎要求提问标题以问号结尾，已自动补充「？」")
        title += "？"

    with _get_client() as client:
        try:
            image_infos = None
            if images:
                image_infos = []
                for img_path in images:
                    print_info(f"Uploading image: {img_path}")
                    info = client.upload_image(img_path, source="question")
                    image_infos.append(info)

            result = client.create_question(
                title=title,
                detail=detail,
                topic_ids=list(topics) if topics else None,
                image_infos=image_infos,
            )
            qid = result.get("id", "")
            if qid:
                print_success(
                    f"Question created!  ID: [bold]{qid}[/bold]\n"
                    f"  https://www.zhihu.com/question/{qid}"
                )
            else:
                print_warning("Question may have been created but no ID returned")
        except Exception as e:
            print_error(f"Failed to create question: {e}")
            sys.exit(1)


@click.command()
@click.argument("title")
@click.option("-c", "--content", default="", help="Pin body content (optional)")
@click.option("-i", "--image", "images", multiple=True, help="Image file path (repeatable)")
def pin(title: str, content: str, images: tuple[str, ...]):
    """Write a new pin / thought (发布想法). Title and content, payload similar to question."""
    _ensure_writable("publishing a pin")
    if not title.strip():
        print_error("Title cannot be empty")
        sys.exit(1)

    with _get_client() as client:
        try:
            image_infos = None
            if images:
                image_infos = []
                for img_path in images:
                    print_info(f"Uploading image: {img_path}")
                    info = client.upload_image(img_path, source="pin")
                    image_infos.append(info)

            result = client.create_pin(
                title=title.strip(),
                content=content.strip(),
                image_infos=image_infos,
            )
            pid = result.get("id", "")
            if pid:
                print_success(
                    f"Pin published!  ID: [bold]{pid}[/bold]\n"
                    f"  https://www.zhihu.com/pin/{pid}"
                )
            else:
                print_warning("Pin may have been created but no ID returned")
        except Exception as e:
            print_error(f"Failed to create pin: {e}")
            sys.exit(1)


@click.command()
@click.argument("title")
@click.argument("content")
@click.option("-t", "--topic", "topics", multiple=True, help="Topic ID (repeatable)")
@click.option("-i", "--image", "images", multiple=True, help="Image file path (repeatable)")
def article(title: str, content: str, topics: tuple[str, ...], images: tuple[str, ...]):
    """Publish a new article (发布文章)."""
    _ensure_writable("publishing an article")
    if not title.strip():
        print_error("Title cannot be empty")
        sys.exit(1)
    if not content.strip():
        print_error("Content cannot be empty")
        sys.exit(1)

    with _get_client() as client:
        try:
            body = f"<p>{content.strip()}</p>"
            image_infos = None
            if images:
                image_infos = []
                for img_path in images:
                    print_info(f"Uploading image: {img_path}")
                    info = client.upload_image(img_path, source="article")
                    image_infos.append(info)

            result = client.create_article(
                title=title.strip(),
                content=body,
                image_infos=image_infos,
                topic_ids=list(topics) if topics else None,
            )
            aid = result.get("id", "")
            if aid:
                print_success(
                    f"Article published!  ID: [bold]{aid}[/bold]\n"
                    f"  https://zhuanlan.zhihu.com/p/{aid}"
                )
            else:
                print_warning("Article may have been published but no ID returned")
        except Exception as e:
            print_error(f"Failed to publish article: {e}")
            sys.exit(1)


@click.command("delete-question")
@click.argument("question_id", type=str)
@click.option("-y", "--yes", "skip_confirm", is_flag=True, help="Skip confirmation")
def delete_question(question_id: str, skip_confirm: bool):
    """Delete your own question (删除自己发布的提问)."""
    _ensure_writable("deleting a question")
    if not skip_confirm:
        click.confirm(f"Delete question {question_id}? This cannot be undone.", abort=True)
    with _get_client() as client:
        try:
            ok = client.delete_question(question_id)
            if ok:
                print_success(f"Question [bold]{question_id}[/bold] deleted")
            else:
                print_error("Delete request was not accepted by the server")
                sys.exit(1)
        except Exception as e:
            print_error(f"Delete failed: {e}")
            sys.exit(1)


@click.command("delete-pin")
@click.argument("pin_id", type=str)
@click.option("-y", "--yes", "skip_confirm", is_flag=True, help="Skip confirmation")
def delete_pin(pin_id: str, skip_confirm: bool):
    """Delete your own pin / thought (删除自己发布的想法)."""
    _ensure_writable("deleting a pin")
    if not skip_confirm:
        click.confirm(f"Delete pin {pin_id}? This cannot be undone.", abort=True)
    with _get_client() as client:
        try:
            ok = client.delete_pin(pin_id)
            if ok:
                print_success(f"Pin [bold]{pin_id}[/bold] deleted")
            else:
                print_error("Delete request was not accepted by the server")
                sys.exit(1)
        except Exception as e:
            print_error(f"Delete failed: {e}")
            sys.exit(1)


@click.command("delete-article")
@click.argument("article_id", type=str)
@click.option("-y", "--yes", "skip_confirm", is_flag=True, help="Skip confirmation")
def delete_article_cmd(article_id: str, skip_confirm: bool):
    """Delete your own article (删除自己发布的文章)."""
    _ensure_writable("deleting an article")
    if not skip_confirm:
        click.confirm(f"Delete article {article_id}? This cannot be undone.", abort=True)
    with _get_client() as client:
        try:
            ok = client.delete_article(article_id)
            if ok:
                print_success(f"Article [bold]{article_id}[/bold] deleted")
            else:
                print_error("Delete request was not accepted by the server")
                sys.exit(1)
        except Exception as e:
            print_error(f"Delete failed: {e}")
            sys.exit(1)


@click.command("answer-post")
@click.argument("question_ref")
@click.option("--content", default=None, help="Answer text or HTML content")
@click.option(
    "--file", "file_path", default=None,
    help="Read answer content from a local UTF-8 file",
)
@click.option("--dry-run", is_flag=True, help="Preview without publishing (default)")
@click.option("--execute", is_flag=True, help="Actually publish the answer to Zhihu")
def answer_post(
    question_ref: str,
    content: str | None,
    file_path: str | None,
    dry_run: bool,
    execute: bool,
):
    """Post an answer to a question (preview-only unless --execute is passed)."""
    should_execute = _resolve_execution_mode(dry_run, execute)
    if should_execute:
        _ensure_writable("posting an answer")

    question_id = parse_entity_id(
        question_ref,
        entity_name="question",
        url_patterns=_QUESTION_URL_PATTERNS,
    )
    body = load_text_input(content, file_path)

    if not should_execute:
        print_info(f"Dry-run preview — no request sent (question {question_id})")
        console.print(f"  Target: https://www.zhihu.com/question/{question_id}")
        console.print(f"  Length: {len(body)} chars")
        console.print(f"  Preview: {escape_markup(body[:200])}")
        print_hint("Re-run with [bold]--execute[/bold] to publish this answer.")
        return

    with _get_client() as client:
        try:
            result = client.create_answer(question_id, body)
            aid = result.get("id", "")
            if aid:
                print_success(
                    f"Answer published!  ID: [bold]{aid}[/bold]\n"
                    f"  https://www.zhihu.com/question/{question_id}/answer/{aid}"
                )
            else:
                print_warning("Answer may have been published but no ID returned")
        except Exception as e:
            print_error(f"Failed to publish answer: {e}")
            sys.exit(1)


@click.command()
@click.argument("target_type", type=click.Choice(sorted(COMMENT_TARGET_PLURALS)))
@click.argument("target_ref")
@click.option("--content", default=None, help="Comment text content")
@click.option(
    "--file", "file_path", default=None,
    help="Read comment text from a local UTF-8 file",
)
@click.option(
    "--reply-to", "reply_to", default=None,
    help="Optional parent comment ID to reply to",
)
@click.option("--dry-run", is_flag=True, help="Preview without publishing (default)")
@click.option("--execute", is_flag=True, help="Actually post the comment to Zhihu")
def comment(
    target_type: str,
    target_ref: str,
    content: str | None,
    file_path: str | None,
    reply_to: str | None,
    dry_run: bool,
    execute: bool,
):
    """Post a comment on an answer or article (preview-only unless --execute)."""
    should_execute = _resolve_execution_mode(dry_run, execute)
    if should_execute:
        _ensure_writable(f"commenting on {target_type}")

    target_id = parse_entity_id(
        target_ref,
        entity_name=target_type,
        url_patterns=_TARGET_URL_PATTERNS.get(target_type, ()),
    )
    if reply_to is not None and not reply_to.strip().isdigit():
        raise click.BadParameter(
            f"Invalid comment ID: {reply_to!r}", param_hint="--reply-to",
        )
    body = load_text_input(content, file_path)

    if not should_execute:
        print_info(f"Dry-run preview — no request sent ({target_type} {target_id})")
        if reply_to:
            console.print(f"  Reply to comment: {reply_to.strip()}")
        console.print(f"  Length: {len(body)} chars")
        console.print(f"  Preview: {escape_markup(body[:200])}")
        print_hint("Re-run with [bold]--execute[/bold] to post this comment.")
        return

    with _get_client() as client:
        try:
            result = client.create_comment(
                target_type,
                target_id,
                body,
                reply_comment_id=reply_to.strip() if reply_to else None,
            )
            cid = result.get("id", "")
            if cid:
                print_success(f"Comment posted!  ID: [bold]{cid}[/bold]")
            else:
                print_warning("Comment may have been posted but no ID returned")
        except Exception as e:
            print_error(f"Failed to post comment: {e}")
            sys.exit(1)
