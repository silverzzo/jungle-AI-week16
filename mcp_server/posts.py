import re

from .api_client import BoardError, fetch_post


async def get_post(client, post_id, include_comments=True):
    if not re.fullmatch(r"[0-9a-fA-F]{24}", post_id):
        raise BoardError("INVALID_POST_ID", "게시글 ID는 24자리 16진수여야 합니다.")

    data = await fetch_post(client, post_id)
    try:
        if data["id"] != post_id.lower():
            raise ValueError
        post = {key: data[key] for key in ("title", "author", "body", "tags", "created_at")}
        comments = data["comments"]
        if not isinstance(comments, list):
            raise ValueError
        post["post_id"] = data["id"]
        post["comments"] = [
            {key: item[key] for key in ("author", "body", "created_at")}
            for item in comments
        ] if include_comments else None
        return post
    except (KeyError, TypeError, ValueError) as exc:
        raise BoardError("INVALID_RESPONSE", "게시글 응답 형식이 올바르지 않습니다.") from exc
