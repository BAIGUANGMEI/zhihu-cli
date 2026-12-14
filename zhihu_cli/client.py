"""Zhihu API client using requests.

Uses Zhihu's web API endpoints with cookie-based authentication.
All operations use HTTP requests, no browser automation needed after login.
"""

from __future__ import annotations

import base64
import email.utils
import hashlib
import hmac
import json
import logging
import time
import uuid
from pathlib import Path
from typing import Any

import requests
from PIL import Image

from .config import (
    DEFAULT_TIMEOUT,
    ZHIHU_API_V4,
    ZHIHU_CONTENT_DRAFTS_URL,
    ZHIHU_CONTENT_PUBLISH_URL,
    ZHIHU_IMAGE_API,
    ZHIHU_OSS_UPLOAD_URL,
    ZHIHU_ZHUANLAN_API,
    get_browser_headers,
)
from .exceptions import DataFetchError, LoginError, ReadOnlyError
from .sign import ZSE93, sign_url

logger = logging.getLogger(__name__)

# Supported target types for comment_v5 API (extensible mapping)
COMMENT_TARGET_PLURALS: dict[str, str] = {
    "answer": "answers",
    "article": "articles",
}


class ZhihuClient:
    """Requests-based Zhihu API client.

    Uses cookie authentication to access Zhihu's V4 API.
    """

    def __init__(self, cookie_dict: dict, *, readonly: bool = False):
        self._readonly = readonly
        self._session = requests.Session()
        self._session.headers.update(get_browser_headers())
        for name, value in cookie_dict.items():
            self._session.cookies.set(name, value, domain=".zhihu.com")
        # CSRF token required by write APIs
        xsrf = cookie_dict.get("_xsrf", "")
        if xsrf:
            self._session.headers["x-xsrftoken"] = xsrf

    def _ensure_writable(self, action: str) -> None:
        """Defense-in-depth guard blocking remote mutations when readonly=True."""
        if self._readonly:
            raise ReadOnlyError(
                f"Read-only mode blocks {action}; no request was sent"
            )

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()
        return False

    def close(self):
        """Close the session."""
        self._session.close()
        logger.info("Session closed.")

    def _get(self, url: str, params: dict | None = None) -> Any:
        """Make a GET request and return JSON response."""
        try:
            resp = self._session.get(url, params=params, timeout=DEFAULT_TIMEOUT)
        except requests.RequestException as e:
            raise DataFetchError(f"Request failed: {e}") from e

        # Some endpoints (question/topic detail, topic feeds) require the
        # x-zse-96 signature and answer with 403 code 10003 without it.
        if resp.status_code == 403 and self._needs_signature(resp):
            headers = self._signature_headers(url, params)
            try:
                resp = self._session.get(
                    url, params=params, headers=headers, timeout=DEFAULT_TIMEOUT,
                )
            except requests.RequestException as e:
                raise DataFetchError(f"Request failed: {e}") from e

        if resp.status_code == 401:
            raise LoginError("Session expired or not logged in")
        if resp.status_code == 403:
            raise LoginError("Access denied — check login status")
        if resp.status_code != 200:
            raise DataFetchError(
                f"API request failed with status {resp.status_code}: {resp.text[:200]}"
            )

        try:
            return resp.json()
        except ValueError as e:
            raise DataFetchError(f"Invalid JSON response: {e}") from e

    @staticmethod
    def _needs_signature(resp: requests.Response) -> bool:
        """Return True if Zhihu rejected the request for a missing signature."""
        try:
            payload = resp.json()
        except ValueError:
            return False
        if not isinstance(payload, dict):
            return False
        error = payload.get("error")
        if not isinstance(error, dict):
            return False
        return (
            error.get("code") == 10003
            or "请求参数异常" in str(error.get("message", ""))
        )

    def _signature_headers(
        self,
        url: str,
        params: dict | None = None,
        body: str | None = None,
    ) -> dict[str, str]:
        """Build x-zse-93 / x-zse-96 headers for a GET or POST request."""
        full_url = requests.Request("GET", url, params=params).prepare().url or url
        d_c0 = self._session.cookies.get("d_c0") or ""
        return {"x-zse-93": ZSE93, "x-zse-96": sign_url(full_url, d_c0, body=body)}

    def _post_json(
        self,
        url: str,
        payload: dict[str, Any],
        *,
        action: str,
        extra_headers: dict[str, str] | None = None,
    ) -> dict:
        """POST JSON payload with read-only guard and x-zse-96 403 retry."""
        self._ensure_writable(action)
        raw_body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
        headers: dict[str, str] = {"Content-Type": "application/json; charset=utf-8"}
        if extra_headers:
            headers.update(extra_headers)
        try:
            resp = self._session.post(
                url,
                data=raw_body.encode("utf-8"),
                headers=headers,
                timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"{action} failed: {e}") from e

        if resp.status_code == 403 and self._needs_signature(resp):
            signed_headers = {**headers, **self._signature_headers(url, body=raw_body)}
            try:
                resp = self._session.post(
                    url,
                    data=raw_body.encode("utf-8"),
                    headers=signed_headers,
                    timeout=DEFAULT_TIMEOUT,
                )
            except requests.RequestException as e:
                raise DataFetchError(f"{action} failed: {e}") from e

        if resp.status_code == 401:
            raise LoginError("Session expired or not logged in")
        if resp.status_code == 403:
            raise LoginError(f"Access denied while {action} — check login status")
        if resp.status_code not in (200, 201):
            raise DataFetchError(
                f"{action} failed ({resp.status_code}): {resp.text[:200]}"
            )
        try:
            data = resp.json()
            return data if isinstance(data, dict) else {"data": data}
        except ValueError:
            return {}

    # ===== Self Info =====

    def get_self_info(self) -> dict:
        """Get current user's profile info."""
        url = f"{ZHIHU_API_V4}/me"
        result = self._get(url)
        if not isinstance(result, dict):
            return {}
        return result

    # ===== Search =====

    def search(self, keyword: str, search_type: str = "general",
               offset: int = 0, limit: int = 20) -> dict:
        """Search Zhihu content.

        Args:
            keyword: Search keyword.
            search_type: Type of search ('general', 'topic', 'people').
            offset: Pagination offset.
            limit: Number of results per page.
        """
        url = f"{ZHIHU_API_V4}/search_v3"
        params = {
            "gk_version": "gz-gaokao",
            "t": search_type,
            "q": keyword,
            "correction": 1,
            "offset": offset,
            "limit": limit,
            "filter_fields": "lc_idx",
            "lc_idx": 0,
            "show_all_topics": 0,
            "search_source": "Normal",
        }
        return self._get(url, params=params)

    # ===== Hot List =====

    def get_hot_list(self, limit: int = 50) -> dict:
        """Get Zhihu hot list (热榜)."""
        url = f"{ZHIHU_API_V4}/creators/rank/hot"
        params = {"domain": "0", "limit": limit}
        try:
            result = self._get(url, params=params)
        except DataFetchError:
            # Fallback to billboard API
            url = "https://www.zhihu.com/api/v3/feed/topstory/hot-lists/total"
            params = {"limit": limit}
            result = self._get(url, params=params)

        if isinstance(result, dict):
            return result
        return {"data": result if isinstance(result, list) else []}

    # ===== Question Detail =====

    def get_question(self, question_id: str) -> dict:
        """Get question detail."""
        url = f"{ZHIHU_API_V4}/questions/{question_id}"
        params = {
            "include": (
                "data[*].author,answer_count,follower_count,"
                "visit_count,comment_count,created_time,"
                "updated_time,detail,topics"
            ),
        }
        return self._get(url, params=params)

    # ===== Question Answers =====

    def get_question_answers(self, question_id: str,
                             offset: int = 0, limit: int = 20,
                             sort_by: str = "default") -> dict:
        """Get answers for a question.

        Args:
            question_id: The question ID.
            offset: Pagination offset.
            limit: Number of answers per page.
            sort_by: Sort order ('default' or 'updated').
        """
        url = f"{ZHIHU_API_V4}/questions/{question_id}/answers"
        params = {
            "include": (
                "data[*].content,voteup_count,comment_count,"
                "created_time,updated_time,author"
            ),
            "offset": offset,
            "limit": limit,
            "sort_by": sort_by,
        }
        return self._get(url, params=params)

    # ===== Answer Detail =====

    def get_answer(self, answer_id: str) -> dict:
        """Get a single answer detail."""
        url = f"{ZHIHU_API_V4}/answers/{answer_id}"
        params = {
            "include": (
                "content,voteup_count,comment_count,"
                "created_time,updated_time,author,question"
            ),
        }
        return self._get(url, params=params)

    # ===== User Profile =====

    def get_user_profile(self, url_token: str) -> dict:
        """Get user profile by url_token.

        Args:
            url_token: The user's URL token (from zhihu.com/people/<url_token>).
        """
        url = f"{ZHIHU_API_V4}/members/{url_token}"
        params = {
            "include": (
                "answer_count,articles_count,follower_count,"
                "following_count,voteup_count,thanked_count,"
                "favorite_count,favorited_count,"
                "gender,badge,description,business,educations,"
                "employments,locations"
            ),
        }
        return self._get(url, params=params)

    # ===== User Answers =====

    def get_user_answers(self, url_token: str,
                         offset: int = 0, limit: int = 20,
                         sort_by: str = "created") -> dict:
        """Get a user's answers.

        Args:
            url_token: The user's URL token.
            offset: Pagination offset.
            limit: Number of answers per page.
            sort_by: Sort order ('created' or 'voteups').
        """
        url = f"{ZHIHU_API_V4}/members/{url_token}/answers"
        params = {
            "include": (
                "data[*].content,voteup_count,comment_count,"
                "created_time,question"
            ),
            "offset": offset,
            "limit": limit,
            "sort_by": sort_by,
        }
        return self._get(url, params=params)

    # ===== User Articles =====

    def get_user_articles(self, url_token: str,
                          offset: int = 0, limit: int = 20,
                          sort_by: str = "created") -> dict:
        """Get a user's articles (涓撴爮鏂囩珷).

        Args:
            url_token: The user's URL token.
            offset: Pagination offset.
            limit: Number of articles per page.
            sort_by: Sort order ('created' or 'voteups').
        """
        url = f"{ZHIHU_API_V4}/members/{url_token}/articles"
        params = {
            "include": (
                "data[*].content,voteup_count,comment_count,"
                "created_time,updated_time"
            ),
            "offset": offset,
            "limit": limit,
            "sort_by": sort_by,
        }
        return self._get(url, params=params)

    # ===== Followers / Following =====

    def get_followers(self, url_token: str,
                      offset: int = 0, limit: int = 20) -> dict:
        """Get a user's followers."""
        url = f"{ZHIHU_API_V4}/members/{url_token}/followers"
        params = {
            "include": "data[*].answer_count,articles_count,follower_count",
            "offset": offset,
            "limit": limit,
        }
        return self._get(url, params=params)

    def get_following(self, url_token: str,
                      offset: int = 0, limit: int = 20) -> dict:
        """Get a user's following."""
        url = f"{ZHIHU_API_V4}/members/{url_token}/followees"
        params = {
            "include": "data[*].answer_count,articles_count,follower_count",
            "offset": offset,
            "limit": limit,
        }
        return self._get(url, params=params)

    # ===== Feed =====

    def get_feed(self, limit: int = 20) -> dict:
        """Get recommended feed from homepage."""
        url = "https://www.zhihu.com/api/v3/feed/topstory/recommend"
        params = {
            "page_number": 1,
            "limit": limit,
            "action": "down",
        }
        result = self._get(url, params=params)
        if isinstance(result, dict):
            return result
        return {"data": result if isinstance(result, list) else []}

    # ===== Topics =====

    def get_topic(self, topic_id: str) -> dict:
        """Get topic detail."""
        url = f"{ZHIHU_API_V4}/topics/{topic_id}"
        return self._get(url)

    def get_topic_hot_questions(self, topic_id: str,
                                offset: int = 0, limit: int = 10) -> dict:
        """Get hot questions under a topic."""
        url = f"{ZHIHU_API_V4}/topics/{topic_id}/feeds/essence"
        params = {"offset": offset, "limit": limit}
        return self._get(url, params=params)

    # ===== Article Detail (专栏文章) =====

    def get_article(self, article_id: str) -> dict:
        """Get a Zhuanlan article's details and body content."""
        url = f"{ZHIHU_API_V4}/articles/{article_id}"
        params = {
            "include": (
                "title,content,excerpt,voteup_count,comment_count,"
                "created,updated,author,topics"
            ),
        }
        try:
            result = self._get(url, params=params)
        except DataFetchError:
            fallback_url = f"{ZHIHU_ZHUANLAN_API}/articles/{article_id}"
            result = self._get(fallback_url)
        return result if isinstance(result, dict) else {}

    def get_article_comments(
        self,
        article_id: str,
        offset: int = 0,
        limit: int = 20,
        order: str = "normal",
    ) -> dict:
        """Get comments on a Zhuanlan article."""
        url = f"{ZHIHU_API_V4}/articles/{article_id}/comments"
        params = {
            "offset": offset,
            "limit": limit,
            "order": order,
            "status": "open",
        }
        return self._get(url, params=params)

    # ===== Comments =====

    def get_answer_comments(self, answer_id: str,
                            offset: int = 0, limit: int = 20,
                            order: str = "normal") -> dict:
        """Get comments on an answer.

        Args:
            answer_id: The answer ID.
            offset: Pagination offset.
            limit: Number of comments per page.
            order: Sort order ('normal' or 'reverse').
        """
        url = f"{ZHIHU_API_V4}/answers/{answer_id}/comments"
        params = {
            "offset": offset,
            "limit": limit,
            "order": order,
            "status": "open",
        }
        return self._get(url, params=params)

    # ===== Vote =====

    def vote_up(self, answer_id: str) -> bool:
        """Vote up an answer."""
        self._ensure_writable("voting")
        url = f"{ZHIHU_API_V4}/answers/{answer_id}/voters"
        try:
            resp = self._session.post(url, json={"type": "up"}, timeout=DEFAULT_TIMEOUT)
            return resp.status_code == 200
        except requests.RequestException as e:
            logger.error("Vote up failed: %s", e)
            return False

    def vote_neutral(self, answer_id: str) -> bool:
        """Cancel vote on an answer."""
        self._ensure_writable("cancelling vote")
        url = f"{ZHIHU_API_V4}/answers/{answer_id}/voters"
        try:
            resp = self._session.post(url, json={"type": "neutral"}, timeout=DEFAULT_TIMEOUT)
            return resp.status_code == 200
        except requests.RequestException as e:
            logger.error("Vote cancel failed: %s", e)
            return False

    # ===== Follow Question =====

    def follow_question(self, question_id: str) -> bool:
        """Follow a question."""
        self._ensure_writable("following questions")
        url = f"{ZHIHU_API_V4}/questions/{question_id}/followers"
        try:
            resp = self._session.post(url, timeout=DEFAULT_TIMEOUT)
            return resp.status_code in (200, 204)
        except requests.RequestException as e:
            logger.error("Follow question failed: %s", e)
            return False

    def unfollow_question(self, question_id: str) -> bool:
        """Unfollow a question."""
        self._ensure_writable("unfollowing questions")
        url = f"{ZHIHU_API_V4}/questions/{question_id}/followers"
        try:
            resp = self._session.delete(url, timeout=DEFAULT_TIMEOUT)
            return resp.status_code in (200, 204)
        except requests.RequestException as e:
            logger.error("Unfollow question failed: %s", e)
            return False

    # ===== Image Upload =====

    def upload_image(self, file_path: str,
                     source: str = "article") -> dict:
        """Upload an image to Zhihu and return image info.

        Handles the full flow: register → OSS upload → poll → return info.

        Args:
            file_path: Path to the image file.
            source: Upload context ('article', 'pin', etc.).

        Returns:
            Dict with keys: src, original_src, watermark, watermark_src.
        """
        self._ensure_writable("uploading an image")
        path = Path(file_path)
        if not path.is_file():
            raise DataFetchError(f"Image file not found: {file_path}")

        image_data = path.read_bytes()
        md5_hex = hashlib.md5(image_data).hexdigest()

        # Step 1: Register image with Zhihu
        try:
            resp = self._session.post(
                ZHIHU_IMAGE_API,
                json={"image_hash": md5_hex, "source": source},
                timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"Image registration failed: {e}") from e
        if resp.status_code != 200:
            raise DataFetchError(
                f"Image registration failed ({resp.status_code}): {resp.text[:200]}"
            )
        data = resp.json()
        upload_file = data["upload_file"]
        image_id = upload_file["image_id"]
        state = upload_file["state"]

        # Step 2: Upload to OSS if needed
        if state == 2:
            obj_key = upload_file["object_key"]
            self._upload_to_oss(obj_key, image_data, data["upload_token"])
        elif state != 1:
            raise DataFetchError(f"Unexpected image state: {state}")

        # Step 3: Poll until image processing completes
        image_info = self._poll_image(str(image_id))

        # Step 4: Get image dimensions
        try:
            with Image.open(path) as img:
                image_info["width"], image_info["height"] = img.size
        except Exception:
            image_info.setdefault("width", 0)
            image_info.setdefault("height", 0)

        return image_info

    def _upload_to_oss(self, obj_key: str, data: bytes,
                       token: dict) -> None:
        """Upload image data to Alibaba Cloud OSS."""
        content_type = "image/jpeg"
        date = email.utils.formatdate(usegmt=True)
        security_token = token["access_token"]
        access_id = token["access_id"]
        access_key = token["access_key"]

        string_to_sign = (
            f"PUT\n\n{content_type}\n{date}\n"
            f"x-oss-security-token:{security_token}\n"
            f"/zhihu-pics/{obj_key}"
        )
        signature = base64.b64encode(
            hmac.new(
                access_key.encode(), string_to_sign.encode(), hashlib.sha1
            ).digest()
        ).decode()

        headers = {
            "Content-Type": content_type,
            "Date": date,
            "x-oss-security-token": security_token,
            "Authorization": f"OSS {access_id}:{signature}",
        }
        try:
            resp = requests.put(
                f"{ZHIHU_OSS_UPLOAD_URL}/{obj_key}",
                data=data, headers=headers, timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"OSS upload failed: {e}") from e
        if resp.status_code != 200:
            raise DataFetchError(
                f"OSS upload failed ({resp.status_code}): {resp.text[:200]}"
            )

    def _poll_image(self, image_id: str, max_attempts: int = 60,
                    interval: float = 2.0) -> dict:
        """Poll image status until processing completes."""
        for _ in range(max_attempts):
            try:
                resp = self._session.get(
                    f"{ZHIHU_IMAGE_API}/{image_id}", timeout=DEFAULT_TIMEOUT,
                )
            except requests.RequestException as e:
                raise DataFetchError(f"Image poll failed: {e}") from e
            if resp.status_code != 200:
                raise DataFetchError(
                    f"Image poll failed ({resp.status_code}): {resp.text[:200]}"
                )
            data = resp.json()
            if data.get("status") == "success":
                return {
                    "src": data["src"],
                    "original_src": data["original_src"],
                    "watermark": data.get("watermark", "watermark"),
                    "watermark_src": data.get("watermark_src", ""),
                }
            time.sleep(interval)
        raise DataFetchError("Image processing timed out")

    # ===== Helpers =====

    @staticmethod
    def _build_img_html(image_infos: list[dict]) -> str:
        """Build HTML img tags from image info dicts."""
        tags = []
        for info in image_infos:
            src = info["src"]
            original = info.get("original_src", src)
            wm = info.get("watermark", "watermark")
            wm_src = info.get("watermark_src", "")
            w = info.get("width", 0)
            h = info.get("height", 0)
            tags.append(
                f'<img src="{src}" data-caption="" data-size="normal"'
                f' data-rawwidth="{w}" data-rawheight="{h}"'
                f' data-watermark="{wm}" data-original-src="{original}"'
                f' data-watermark-src="{wm_src}"'
                f' data-private-watermark-src=""/>'
            )
        return "".join(tags)

    def _create_content_draft(self, action: str) -> str:
        """Create a content draft and return the content_id."""
        self._ensure_writable(f"creating {action} draft")
        try:
            resp = self._session.post(
                ZHIHU_CONTENT_DRAFTS_URL, json={"action": action},
                timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"Create draft failed: {e}") from e
        if resp.status_code == 401:
            raise LoginError("Session expired or not logged in")
        if resp.status_code != 200:
            raise DataFetchError(
                f"Create draft failed ({resp.status_code}): {resp.text[:200]}"
            )
        data = resp.json()
        content_id = data.get("data", {}).get("content_id", "")
        if not content_id:
            raise DataFetchError("Draft created but no content_id returned")
        return str(content_id)

    def _content_publish(self, payload: dict) -> dict:
        """Post to the unified content/publish endpoint."""
        self._ensure_writable("publishing content")
        headers = {"x-requested-with": "fetch"}
        try:
            resp = self._session.post(
                ZHIHU_CONTENT_PUBLISH_URL, json=payload,
                headers=headers, timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"Publish failed: {e}") from e

        if resp.status_code == 401:
            raise LoginError("Session expired or not logged in")
        if resp.status_code not in (200, 201):
            raise DataFetchError(
                f"Publish failed ({resp.status_code}): {resp.text[:200]}"
            )
        try:
            data = resp.json()
        except ValueError:
            return {}
        code = data.get("code")
        if code is not None and code != 0:
            msg = data.get("message") or data.get("toast_message") or "Unknown error"
            raise DataFetchError(f"Publish failed: {msg}")
        result_str = data.get("data", {}).get("result", "")
        if result_str:
            try:
                return json.loads(result_str)
            except (ValueError, TypeError):
                pass
        return data

    # ===== Create Question =====

    def create_question(self, title: str, detail: str = "",
                        topic_ids: list[str] | None = None,
                        image_infos: list[dict] | None = None) -> dict:
        """Create a new question.

        Args:
            title: Question title.
            detail: Question detail / description (HTML supported).
            topic_ids: List of topic IDs to tag on the question.
            image_infos: Optional list of image info dicts from upload_image.

        Returns:
            API response dict (contains question id on success).
        """
        self._ensure_writable("posting a question")
        if image_infos:
            html = detail + self._build_img_html(image_infos)
            payload = {
                "action": "question",
                "data": {
                    "title": {"title": title},
                    "topic": {"topics": list(topic_ids) if topic_ids else []},
                    "hybrid": {
                        "html": html,
                        "textLength": len(detail),
                    },
                    "extra_info": {"publisher": "pc"},
                    "questionConfig": {"type": "0"},
                    "draft": {"disabled": 1},
                },
            }
            return self._content_publish(payload)

        url = f"{ZHIHU_API_V4}/questions"
        payload_simple: dict[str, Any] = {
            "title": title,
            "detail": detail,
        }
        if topic_ids:
            payload_simple["topic_url_tokens"] = topic_ids
        try:
            resp = self._session.post(url, json=payload_simple, timeout=DEFAULT_TIMEOUT)
        except requests.RequestException as e:
            raise DataFetchError(f"Create question failed: {e}") from e

        if resp.status_code == 401:
            raise LoginError("Session expired or not logged in")
        if resp.status_code not in (200, 201):
            raise DataFetchError(
                f"Create question failed ({resp.status_code}): {resp.text[:200]}"
            )
        try:
            return resp.json()
        except ValueError:
            return {}

    # ===== Create Pin (想法) =====

    def create_pin(self, title: str, content: str = "",
                   image_infos: list[dict] | None = None) -> dict:
        """Create a new pin (想法).

        Args:
            title: Pin title (similar to question title).
            content: Pin body content (optional, HTML supported when using images).
            image_infos: Optional list of image info dicts from upload_image.

        Returns:
            API response dict (contains pin id on success).
        """
        if image_infos:
            return self._create_pin_with_images(title, content, image_infos)

        # No images: use content/publish API with same payload shape as with-images
        draft_id = self._create_content_draft("pin")
        body_html = f"<p>{content.strip()}</p>" if content.strip() else ""
        text_len = len(content.strip())
        payload = {
            "action": "pin",
            "data": {
                "publish": {
                    "traceId": f"{int(time.time() * 1000)},{uuid.uuid4()}",
                },
                "commentsPermission": {"comment_permission": "all"},
                "extra_info": {"view_permission": "all", "publisher": "pc"},
                "draft": {"disabled": 1, "id": draft_id},
                "title": {"title": title},
                "hybrid": {
                    "html": body_html,
                    "textLength": text_len,
                },
            },
        }
        return self._content_publish(payload)

    def _create_pin_with_images(self, title: str, content: str,
                                image_infos: list[dict]) -> dict:
        """Create a pin with images via the content/publish API.
        Payload structure aligned with question: title + hybrid (html/content).
        """
        draft_id = self._create_content_draft("pin")
        medias = [
            {
                "image": {
                    "width": info.get("width", 0),
                    "height": info.get("height", 0),
                    "url": info["src"],
                    "originalUrl": info.get("original_src", info["src"]),
                    "watermark": info.get("watermark", "watermark"),
                    "watermarkUrl": info.get("watermark_src", ""),
                }
            }
            for info in image_infos
        ]
        img_html = self._build_img_html(image_infos)
        html = content + img_html if content else img_html
        payload = {
            "action": "pin",
            "data": {
                "publish": {"traceId": f"{int(time.time() * 1000)},{uuid.uuid4()}"},
                "commentsPermission": {"comment_permission": "all"},
                "extra_info": {"view_permission": "all", "publisher": "pc"},
                "draft": {"disabled": 1, "id": draft_id},
                "title": {"title": title},
                "hybrid": {
                    "html": html,
                    "textLength": len(title) + len(content),
                },
                "media": {"medias": medias},
            },
        }
        return self._content_publish(payload)

    # ===== Create Article (专栏文章) =====

    def create_article(self, title: str, content: str,
                        topic_ids: list[str] | None = None,
                        image_infos: list[dict] | None = None) -> dict:
        """Create and publish a new article.

        Workflow: create draft → set title/content → publish.
        When images are provided, uses the content/publish API instead.

        Args:
            title: Article title.
            content: Article body (HTML).
            topic_ids: Optional list of topic IDs.
            image_infos: Optional list of image info dicts from upload_image.

        Returns:
            API response dict (contains article id on success).
        """
        self._ensure_writable("publishing an article")
        if image_infos:
            html = content + self._build_img_html(image_infos)
            draft_id = self._create_content_draft("article")
            payload = {
                "action": "article",
                "data": {
                    "title": {"title": title},
                    "hybrid": {
                        "html": html,
                        "textLength": len(content),
                    },
                    "extra_info": {"publisher": "pc"},
                    "draft": {"disabled": 1, "id": draft_id},
                    "commentsPermission": {"comment_permission": "anyone"},
                },
            }
            return self._content_publish(payload)

        base = ZHIHU_ZHUANLAN_API

        # Step 1: create draft
        try:
            resp = self._session.post(
                f"{base}/articles/drafts", json={}, timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"Create article draft failed: {e}") from e
        if resp.status_code == 401:
            raise LoginError("Session expired or not logged in")
        if resp.status_code != 200:
            raise DataFetchError(
                f"Create article draft failed ({resp.status_code}): {resp.text[:200]}"
            )
        try:
            draft = resp.json()
        except ValueError as e:
            raise DataFetchError(f"Invalid draft response: {e}") from e
        draft_id = draft.get("id", "")
        if not draft_id:
            raise DataFetchError("Draft created but no ID returned")

        # Step 2: update draft with title and content
        patch_data: dict[str, Any] = {"title": title, "content": content}
        if topic_ids:
            patch_data["topics"] = topic_ids
        try:
            resp = self._session.patch(
                f"{base}/articles/{draft_id}/draft",
                json=patch_data,
                timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"Update article draft failed: {e}") from e
        if resp.status_code not in (200, 204):
            raise DataFetchError(
                f"Update article draft failed ({resp.status_code}): {resp.text[:200]}"
            )

        # Step 3: publish
        publish_data = {"column": None, "commentPermission": "anyone"}
        try:
            resp = self._session.put(
                f"{base}/articles/{draft_id}/publish",
                json=publish_data,
                timeout=DEFAULT_TIMEOUT,
            )
        except requests.RequestException as e:
            raise DataFetchError(f"Publish article failed: {e}") from e
        if resp.status_code == 401:
            raise LoginError("Session expired or not logged in")
        if resp.status_code != 200:
            raise DataFetchError(
                f"Publish article failed ({resp.status_code}): {resp.text[:200]}"
            )
        try:
            return resp.json()
        except ValueError:
            return {}

    # ===== Create Answer & Comment =====

    @staticmethod
    def _format_answer_html(content: str) -> str:
        """Wrap plain text paragraphs into HTML <p> tags unless HTML is already provided."""
        stripped = content.strip()
        if "<p" in stripped or "<div" in stripped or "<br" in stripped:
            return stripped
        paragraphs = [line.strip() for line in stripped.splitlines() if line.strip()]
        return "".join(f"<p>{p}</p>" for p in paragraphs)

    def create_answer(
        self,
        question_id: str,
        content: str,
        *,
        comment_permission: str = "all",
    ) -> dict:
        """Publish a new answer to a question."""
        url = f"{ZHIHU_API_V4}/questions/{question_id}/answers"
        payload: dict[str, Any] = {
            "content": self._format_answer_html(content),
            "comment_permission": comment_permission,
            "reshipment_settings": "allowed",
        }
        return self._post_json(
            url,
            payload,
            action="posting an answer",
            extra_headers={"Referer": f"https://www.zhihu.com/question/{question_id}"},
        )

    def create_comment(
        self,
        target_type: str,
        target_id: str,
        content: str,
        *,
        reply_comment_id: str | None = None,
    ) -> dict:
        """Publish a comment on an answer or article (or reply to a comment)."""
        plural = COMMENT_TARGET_PLURALS.get(target_type)
        if not plural:
            supported = ", ".join(sorted(COMMENT_TARGET_PLURALS))
            raise ValueError(
                f"Unsupported comment target type: {target_type!r} (expected one of: {supported})"
            )
        if reply_comment_id:
            url = f"{ZHIHU_API_V4}/comment_v5/comment/{reply_comment_id}/child_comment"
            payload: dict[str, Any] = {
                "content": content.strip(),
                "reply_comment_id": str(reply_comment_id),
            }
        else:
            url = f"{ZHIHU_API_V4}/comment_v5/{plural}/{target_id}/root_comment"
            payload = {"content": content.strip()}
        return self._post_json(url, payload, action=f"commenting on {target_type}")

    # ===== Delete Own Content =====

    def delete_question(self, question_id: str) -> bool:
        """Delete a question created by the current user.

        Returns True if the server accepted the delete (200/204).
        """
        self._ensure_writable("deleting a question")
        url = f"{ZHIHU_API_V4}/questions/{question_id}"
        try:
            resp = self._session.delete(url, timeout=DEFAULT_TIMEOUT)
            if resp.status_code == 401:
                raise LoginError("Session expired or not logged in")
            if resp.status_code == 403:
                raise DataFetchError("No permission to delete this question")
            return resp.status_code in (200, 204)
        except requests.RequestException as e:
            raise DataFetchError(f"Delete question failed: {e}") from e

    def delete_pin(self, pin_id: str) -> bool:
        """Delete a pin (想法) created by the current user.

        Returns True if the server accepted the delete (200/204).
        """
        self._ensure_writable("deleting a pin")
        url = f"{ZHIHU_API_V4}/pins/{pin_id}"
        try:
            resp = self._session.delete(url, timeout=DEFAULT_TIMEOUT)
            if resp.status_code == 401:
                raise LoginError("Session expired or not logged in")
            if resp.status_code == 403:
                raise DataFetchError("No permission to delete this pin")
            return resp.status_code in (200, 204)
        except requests.RequestException as e:
            raise DataFetchError(f"Delete pin failed: {e}") from e

    def delete_article(self, article_id: str) -> bool:
        """Delete an article created by the current user (专栏文章).

        Returns True if the server accepted the delete (200/204).
        """
        self._ensure_writable("deleting an article")
        base = ZHIHU_ZHUANLAN_API
        url = f"{base}/articles/{article_id}"
        try:
            resp = self._session.delete(url, timeout=DEFAULT_TIMEOUT)
            if resp.status_code == 401:
                raise LoginError("Session expired or not logged in")
            if resp.status_code == 403:
                raise DataFetchError("No permission to delete this article")
            return resp.status_code in (200, 204)
        except requests.RequestException as e:
            raise DataFetchError(f"Delete article failed: {e}") from e

    # ===== Collections =====

    def get_collections(self, offset: int = 0, limit: int = 20) -> dict:
        """Get current user's collections."""
        me = self.get_self_info()
        url_token = me.get("url_token", "")
        if not url_token:
            raise LoginError("Cannot retrieve user info — confirm login status")
        url = f"{ZHIHU_API_V4}/members/{url_token}/favlists"
        params = {"offset": offset, "limit": limit}
        return self._get(url, params=params)

    # ===== Notifications =====

    def get_notifications(self, limit: int = 10, offset: int = 0,
                          entry_name: str = "all") -> dict:
        """Get recent notifications (v2/recent).

        Returns dict with ``paging`` (is_end, next, previous) and ``data`` list.
        Use ``offset`` from paging.next for pagination.
        """
        url = f"{ZHIHU_API_V4}/notifications/v2/recent"
        params = {"limit": limit, "entry_name": entry_name, "offset": offset}
        return self._get(url, params=params)
