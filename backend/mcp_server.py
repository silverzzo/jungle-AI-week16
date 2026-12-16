"""게시판 MCP 서버. host(Claude 앱이나 Agent)가 이 파일을 실행하고 표준 입출력(stdio)으로 대화한다.

표준 출력은 통신 통로라서 print()는 반드시 file=sys.stderr로 쓴다.
"""
import sys
from datetime import datetime, timezone
from time import perf_counter
from typing import Any

from bson import ObjectId
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from openai import OpenAIError, RateLimitError
from pymongo.errors import PyMongoError

from chunks import IMAGE
from db import db
from rag import MIN_SCORE
from search import embed_question, top_chunks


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


# LLM은 함수 이름, docstring, 타입 힌트만 보고 이 tool을 쓸지 정한다
@mcp.tool()
def search_posts(query: str) -> list[dict[str, Any]]:
    """질문이나 검색어(1~500자)와 의미가 가까운 게시글을 찾아 글 ID, 제목, 유사도, 관련 내용을 돌려준다.
    유사도가 높은 순서이며, 관련 글이 없으면 빈 목록이다. 글 전체가 필요하면 결과의 id로 get_post를 쓴다."""
    query = query.strip()
    if not 1 <= len(query) <= 500:
        raise ToolError("query는 1자 이상 500자 이하여야 합니다.")
    try:
        found = top_chunks(embed_question(query))
        by_post = {}
        for c in found:
            if c["score"] >= MIN_SCORE:
                by_post.setdefault(c["post_id"], []).append(c)
        titles = {p["_id"]: p["title"] for p in db.posts.find({"_id": {"$in": list(by_post)}}, {"title": 1})}
    except RateLimitError as e:
        raise ToolError("AI 무료 사용 한도를 넘어 검색할 수 없습니다. 잠시 후 다시 시도해 주세요.") from e
    except OpenAIError as e:
        raise ToolError("AI 서버 오류로 검색할 수 없습니다.") from e
    except PyMongoError as e:
        raise ToolError(DB_ERROR) from e
    return [{"id": str(pid), "title": titles[pid], "score": round(group[0]["score"], 3),
             "chunks": [c["text"] for c in group]} for pid, group in by_post.items()]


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


if __name__ == "__main__":
    mcp.run()  # 기본값이 stdio다
