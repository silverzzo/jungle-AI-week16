"""게시글 데이터를 검색용 RAG 문서로 변환합니다."""


def document_sections(post):
    tags = list(post.get("tags") or [])
    comments = sorted(post.get("comments") or [], key=lambda comment: comment["created_at"])
    return (
        f"제목: {post['title']}",
        post["body"],
        tags,
        [f"{comment.get('author') or '익명'}: {comment['body']}" for comment in comments],
    )


def tags_line(tags):
    return f"태그: {', '.join(tags) if tags else '없음'}"


def build_rag_document(post):
    """MongoDB 게시글에서 검색용 텍스트와 원본 참조 정보를 만듭니다."""
    title, body, tags, comments = document_sections(post)
    comment_lines = ["댓글:", *comments] if comments else ["댓글: 없음"]
    return {
        "text": "\n".join([title, f"본문: {body}", tags_line(tags), *comment_lines]),
        "metadata": {"post_id": str(post["_id"]), "tags": tags},
    }
