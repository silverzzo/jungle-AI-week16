import re

from .api_client import BoardError, fetch_post, request_json


async def get_post(client, post_id, include_comments=True, comment_limit=None):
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
        if include_comments and comment_limit is not None and len(comments) > comment_limit:
            post["comment_count"] = len(comments)
            comments = comments[:comment_limit]
        post["post_id"] = data["id"]
        post["comments"] = [
            {key: item[key] for key in ("author", "body", "created_at")}
            for item in comments
        ] if include_comments else None
        return post
    except (KeyError, TypeError, ValueError) as exc:
        raise BoardError("INVALID_RESPONSE", "게시글 응답 형식이 올바르지 않습니다.") from exc


async def search_posts(client, **filters):
    data = await request_json(client, "POST", "/api/posts/search", json=filters)
    fields = {"post_id", "title", "author", "tags", "created_at"}
    if (not isinstance(data, dict) or not isinstance(data.get("posts"), list)
            or len(data["posts"]) > 10 or data.get("count") != len(data["posts"])
            or not isinstance(data.get("message"), str)
            or any(not isinstance(p, dict) or set(p) != fields for p in data["posts"])):
        raise BoardError("INVALID_RESPONSE", "게시글 검색 응답 형식이 올바르지 않습니다.")
    return data


async def detect_duplicate(client, **draft):
    data = await request_json(client, "POST", "/api/posts/duplicates", json=draft)
    fields = {"post_id", "title", "similarity", "title_similarity", "body_similarity", "excerpt"}
    if (not isinstance(data, dict) or not isinstance(data.get("candidates"), list)
            or len(data["candidates"]) > 3 or data.get("count") != len(data["candidates"])
            or any(not isinstance(item, dict) or set(item) != fields for item in data["candidates"])):
        raise BoardError("INVALID_RESPONSE", "중복 후보 응답 형식이 올바르지 않습니다.")
    return data
