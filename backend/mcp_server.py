"""게시판 MCP 서버. host(Claude 앱이나 Agent)가 이 파일을 실행하고 표준 입출력(stdio)으로 대화한다.

표준 출력은 통신 통로라서 print()는 반드시 file=sys.stderr로 쓴다.
"""
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from time import perf_counter
from typing import Any

from bson import ObjectId
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from openai import OpenAIError, RateLimitError
from pymongo.errors import PyMongoError

from chunks import IMAGE, body_chunks
from db import db
from embed import as_document
from llm import embed
from rag import MIN_SCORE
from search import embed_question, rank_chunks, top_chunks


class BoardServer(MCPServer):
    async def call_tool(self, name, arguments, context=None):
        """모든 tool 호출을 mcp_logs에 남긴다. 입력 형식이 틀려 함수가 실행되지 않은 호출도 남는다."""
        log = {"tool": name, "arguments": arguments, "created_at": datetime.now(timezone.utc), "ok": False}
        start = perf_counter()
        try:
            result = await super().call_tool(name, arguments, context)
            log["ok"] = True
            return result
        except Exception as e:
            log["error"] = str(e)
            raise
        finally:
            log["ms"] = round((perf_counter() - start) * 1000)
            try:
                db.mcp_logs.insert_one(log)
            except Exception as e:  # 기록에 실패해도 tool 결과는 돌려준다
                print(f"[mcp] 로그 저장 실패: {e}", file=sys.stderr, flush=True)


mcp = BoardServer("jungle-board")
DB_ERROR = "게시판 DB에 연결할 수 없습니다."

DUPLICATE_POSTS = 5
# 글과 글의 비교라 질문과 글을 비교하는 MIN_SCORE보다 높다. 예시 7개에서 중복인 글은 0.831 이상, 아닌 글은 0.722 이하였다
DUPLICATE_MIN_SCORE = 0.75
DRAFT_CHUNKS = 20  # embedding 한도가 1분에 100개라 글 하나가 다 쓰지 않게 한다


@contextmanager
def explain_errors():
    """내부 오류 내용은 감추고, LLM이 사용자에게 전할 이유로 바꾼다."""
    try:
        yield
    except RateLimitError as e:
        raise ToolError("AI 무료 사용 한도를 넘어 실행할 수 없습니다. 잠시 후 다시 시도해 주세요.") from e
    except OpenAIError as e:
        raise ToolError("AI 서버 오류로 실행할 수 없습니다.") from e
    except PyMongoError as e:
        raise ToolError(DB_ERROR) from e


def group_by_post(chunks):
    """점수 순서로 정렬된 조각을 글마다 묶는다. 글 점수는 가장 높은 조각의 점수다."""
    by_post = {}
    for c in chunks:
        by_post.setdefault(c["post_id"], []).append(c)
    titles = {p["_id"]: p["title"] for p in db.posts.find({"_id": {"$in": list(by_post)}}, {"title": 1})}
    return [{"id": str(pid), "title": titles[pid], "score": round(group[0]["score"], 3),
             "chunks": [c["text"] for c in group]} for pid, group in by_post.items()]


# LLM은 함수 이름, docstring, 타입 힌트만 보고 이 tool을 쓸지 정한다
@mcp.tool()
def search_posts(query: str) -> list[dict[str, Any]]:
    """질문이나 검색어(1~500자)와 의미가 가까운 게시글을 찾아 글 ID, 제목, 유사도, 관련 내용을 돌려준다.
    유사도가 높은 순서이며, 관련 글이 없으면 빈 목록이다. 글 전체가 필요하면 결과의 id로 get_post를 쓴다."""
    query = query.strip()
    if not 1 <= len(query) <= 500:
        raise ToolError("query는 1자 이상 500자 이하여야 합니다.")
    with explain_errors():
        return group_by_post([c for c in top_chunks(embed_question(query)) if c["score"] >= MIN_SCORE])


@mcp.tool()
def get_post(post_id: str) -> dict[str, Any]:
    """글 ID로 게시글 하나의 제목, 본문, 작성자, 태그, 댓글을 읽는다. ID를 모르면 search_posts로 먼저 찾는다."""
    if not ObjectId.is_valid(post_id):
        raise ToolError("글 ID 형식이 올바르지 않습니다. ID는 24자리 16진수입니다.")
    try:
        post = db.posts.find_one({"_id": ObjectId(post_id)})
    except PyMongoError as e:
        raise ToolError(DB_ERROR) from e
    if post is None:
        raise ToolError(f"ID가 {post_id}인 글이 없습니다.")
    return {
        "id": post_id,
        "title": post["title"],
        "body": IMAGE.sub("", post["body"]),  # 긴 이미지 주소는 토큰만 쓴다
        "author": post["author"],
        "tags": post["tags"],
        "comments": [{"author": c["author"], "body": c["body"], "created_at": c["created_at"].isoformat()}
                     for c in post["comments"]],
        "created_at": post["created_at"].isoformat(),
    }


@mcp.tool()
def suggest_tags() -> list[dict[str, Any]]:
    """글에 붙일 태그를 추천할 때 먼저 부른다. 게시판에 이미 있는 태그와 태그별 글 수를 많은 순서로 돌려준다.
    이 목록에서 글에 맞는 태그를 고르고, 맞는 것이 없을 때만 새 태그(30자 이하)를 만들어 "새 태그"라고 구분해 알려준다."""
    try:
        return [{"tag": t["_id"], "posts": t["posts"]} for t in db.posts.aggregate([
            {"$unwind": "$tags"},
            {"$group": {"_id": "$tags", "posts": {"$sum": 1}}},
            {"$sort": {"posts": -1, "_id": 1}},
        ])]
    except PyMongoError as e:
        raise ToolError(DB_ERROR) from e


@mcp.tool()
def detect_duplicate(title: str, body: str) -> dict[str, Any]:
    """작성 중인 글의 제목(200자 이하)과 본문(50,000자 이하)을 받아, 내용이 겹칠 수 있는 기존 글을 최대 5개 돌려준다.
    posts는 유사도가 높은 순서이며 chunks는 비슷하다고 나온 기존 글의 일부다. 비어 있으면 비슷한 글이 없다.
    주제만 비슷한 글도 점수가 높으므로 점수로 판정하지 말고, chunks를 작성 중인 글과 비교해
    전체 중복, 부분 중복, 주제만 비슷함 중 무엇인지 이유와 함께 알려준다.
    이미 등록된 글을 넣으면 그 글 자신도 나오므로 뺀다. notice가 있으면 그 내용을 사용자에게 꼭 알린다."""
    title, body = title.strip(), body.strip()
    if not 1 <= len(title) <= 200:
        raise ToolError("title은 1자 이상 200자 이하여야 합니다.")
    if not 1 <= len(body) <= 50_000:
        raise ToolError("body는 1자 이상 50,000자 이하여야 합니다.")
    parts = body_chunks({"title": title, "body": body, "tags": []})
    with explain_errors():
        ranked = rank_chunks(embed([as_document(p) for p in parts[:DRAFT_CHUNKS]]))
        similar = [c for c in ranked if c["kind"] == "body" and c["score"] >= DUPLICATE_MIN_SCORE]
        result = {"posts": group_by_post(similar)[:DUPLICATE_POSTS]}
    if len(parts) > DRAFT_CHUNKS:
        result["notice"] = (f"글이 길어 {len(parts)}개 조각 중 앞의 {DRAFT_CHUNKS}개만 비교했습니다. "
                            "뒷부분의 중복은 확인하지 못했습니다.")
    return result


if __name__ == "__main__":
    mcp.run()  # 기본값이 stdio다
