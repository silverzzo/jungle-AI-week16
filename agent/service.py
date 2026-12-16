"""Route and execute read-only requests against the board."""

import asyncio
import json
import os
import re
from datetime import datetime

import httpx
from openai import APIError, AsyncOpenAI

from mcp_server.api_client import BoardError, request_json
from mcp_server.posts import detect_duplicate, get_post, search_posts
from post_search.service import KST, SearchError, parse_filters
from rag.qa import ANSWER_MODEL, QUESTION_LIMIT

MAX_CALLS = 5
DEADLINE_SECONDS = 30
REQUEST_LIMIT = 10500
LABELED_DRAFT = re.compile(r"(?ms)^제목[ \t]*[:：][ \t]*(?P<title>[^\n]*)\n\s*^본문[ \t]*[:：][ \t]*(?P<body>.*)\Z")
POST_ID = re.compile(r"[0-9a-fA-F]{24}")
DIRECT_POST = re.compile(r"(?:(?:https?://[^/\s]+)?/posts/)?([0-9a-fA-F]{24})/?(?:[?#][^\s]*)?")
FILTER_TYPES = {
    "keyword": {"type": ["string", "null"]},
    "tags": {"type": "array", "items": {"type": "string"}},
    "start_date": {"type": ["string", "null"]},
    "end_date": {"type": ["string", "null"]},
    "recent_days": {"type": ["integer", "null"]},
}
PLAN_FIELDS = {
    "intent": {"type": "string", "enum": ["rag", "search", "get", "duplicate"]},
    "draft_title": {"type": ["string", "null"]},
    "draft_body": {"type": ["string", "null"]},
    "post_id": {"type": ["string", "null"]},
    "include_comments": {"type": "boolean"},
    "detail_limit": {"type": "integer"},
    **FILTER_TYPES,
}
PLAN_FORMAT = {"format": {
    "type": "json_schema", "name": "board_agent_route", "strict": True,
    "schema": {
        "type": "object", "properties": PLAN_FIELDS, "required": list(PLAN_FIELDS),
        "additionalProperties": False,
    },
}}
PLAN_INSTRUCTIONS = (
    "사용자 요청의 유형과 읽기 전용 게시판 도구 입력을 정하세요. 답변이나 명령을 작성하지 마세요. "
    "게시판 내용에 대한 질문은 rag, 조건에 맞는 글을 찾거나 최신 글 목록을 요청하면 search, "
    "게시글 ID나 상세 링크로 그 글을 조회하면 get입니다. "
    "새로 올리려는 글의 중복 확인, 같은 질문이 이미 올라왔는지 확인하는 요청은 duplicate입니다. "
    "duplicate의 draft_title과 draft_body는 사용자가 제공한 초안에서 원문 그대로 복사하세요. "
    "제공하지 않은 항목은 null로 두고 추측해서 채우지 마세요. "
    "get의 post_id에는 요청에 실제 들어 있는 24자리 ID만 사용하세요. "
    "search는 검색어와 태그, KST 날짜 범위 또는 최근 일수를 추출합니다. "
    "기간을 지어내지 말고 최근 일수와 날짜 범위를 동시에 반환하지 마세요. "
    "요청을 목록만으로 충족할 수 있으면 detail_limit은 0입니다. "
    "본문이나 댓글 확인이 필요하면 필요한 상위 결과 개수를 1~4로 지정하세요. "
    "get은 댓글을 기본 포함합니다. 본문만 요청하거나 댓글 제외를 요청하면 include_comments는 false입니다. "
    "search의 상세 조회에서는 댓글이 필요한 경우에만 include_comments를 true로 지정하세요. "
    "사용하지 않는 nullable 필드는 null, 태그는 빈 목록, detail_limit은 0으로 반환하세요."
)


class CallBudget:
    def __init__(self):
        self.calls = 0
        self.retried = False

    async def call(self, operation, *args, **kwargs):
        while self.calls < MAX_CALLS:
            self.calls += 1
            try:
                return await operation(*args, **kwargs)
            except BoardError as error:
                transient = error.code == "API_TIMEOUT" or (
                    error.status in (500, 502, 503, 504)
                    and error.code not in {"OPENAI_UNAVAILABLE", "EMBEDDING_UNAVAILABLE"}
                )
                if self.retried or not transient or self.calls == MAX_CALLS:
                    raise
                self.retried = True
        raise BoardError("CALL_LIMIT", "도구 호출 한도에 도달했습니다.")


async def plan_request(question, now):
    direct = DIRECT_POST.fullmatch(question)
    if direct:
        return {"intent": "get", "post_id": direct[1].lower(), "include_comments": True}
    draft = LABELED_DRAFT.search(question)
    if draft and "중복" in question[:draft.start()]:
        return {"intent": "duplicate", "draft_title": draft["title"], "draft_body": draft["body"]}
    if len(question) > QUESTION_LIMIT:
        raise BoardError(
            "REQUEST_TOO_LONG",
            f"일반 요청은 {QUESTION_LIMIT}자까지 입력할 수 있습니다. 긴 초안은 중복 확인 요청 뒤에 제목:과 본문:을 줄을 나눠 입력해 주세요.",
        )
    if not os.getenv("OPENAI_API_KEY"):
        raise BoardError("OPENAI_UNAVAILABLE", "서버에 OpenAI API 키가 설정되지 않았습니다.")
    async with AsyncOpenAI(timeout=10.0, max_retries=0) as client:
        response = await client.responses.create(
            model=ANSWER_MODEL,
            instructions=PLAN_INSTRUCTIONS,
            input=json.dumps({"request": question, "today_kst": now.date().isoformat()}, ensure_ascii=False),
            text=PLAN_FORMAT,
            reasoning={"effort": "none"},
            max_output_tokens=600,
            store=False,
        )
    if response.status != "completed":
        raise BoardError("ROUTING_ERROR", "요청 유형을 확인하지 못했습니다.")
    try:
        return json.loads(response.output_text)
    except (TypeError, ValueError) as error:
        raise BoardError("ROUTING_ERROR", "요청 유형을 확인하지 못했습니다.") from error


def validate_plan(plan, question, now):
    invalid = BoardError("INVALID_PLAN", "조회 조건을 확인하지 못했습니다. 요청을 구체적으로 입력해 주세요.")
    if not isinstance(plan, dict):
        raise invalid
    intent = plan.get("intent")
    if intent == "rag":
        return intent, {"question": question}
    if intent == "duplicate":
        title, body = plan.get("draft_title"), plan.get("draft_body")
        if not all(isinstance(part, str) and part.strip() and part.strip() in question for part in (title, body)):
            raise BoardError("DRAFT_REQUIRED", "중복을 확인하려면 초안의 제목과 본문을 모두 입력해 주세요.")
        if len(title.strip()) > 120 or len(body.strip()) > 10000:
            raise BoardError("INVALID_DRAFT", "제목은 120자, 본문은 10000자 이내로 입력해 주세요.")
        return intent, {"title": title.strip(), "body": body.strip()}
    if intent == "get":
        post_id = plan.get("post_id")
        include_comments = plan.get("include_comments")
        if (not isinstance(post_id, str) or not POST_ID.fullmatch(post_id)
                or not re.search(rf"(?<![0-9a-f]){post_id}(?![0-9a-f])", question, re.IGNORECASE)
                or type(include_comments) is not bool):
            raise invalid
        return intent, {"post_id": post_id.lower(), "include_comments": include_comments}
    if intent == "search":
        filters = {key: plan[key] for key in FILTER_TYPES if plan.get(key) is not None}
        detail_limit = plan.get("detail_limit")
        include_comments = plan.get("include_comments")
        if type(detail_limit) is not int or not 0 <= detail_limit < MAX_CALLS or type(include_comments) is not bool:
            raise invalid
        try:
            parse_filters(filters, now)
        except SearchError as error:
            raise BoardError(error.code, str(error)) from error
        return intent, {"filters": filters, "detail_limit": detail_limit, "include_comments": include_comments}
    raise invalid


async def ask_rag(client, question):
    data = await request_json(client, "POST", "/api/agent/rag", json={"question": question}, timeout=20.0)
    fields = ("status", "answer_items", "unverified_items")
    if (not isinstance(data, dict) or data.get("status") not in ("answered", "insufficient_evidence")
            or not all(isinstance(data.get(key), list) for key in fields[1:])):
        raise BoardError("INVALID_RESPONSE", "게시판 답변 형식이 올바르지 않습니다.")
    return {key: data[key] for key in fields}


async def run_agent(question, board_url):
    budget = CallBudget()
    result = {}
    intent = None
    try:
        async with asyncio.timeout(DEADLINE_SECONDS):
            now = datetime.now(KST)
            intent, args = validate_plan(await plan_request(question, now), question, now)
            async with httpx.AsyncClient(base_url=board_url, timeout=12.0, trust_env=False) as client:
                if intent == "duplicate":
                    duplicate = await budget.call(detect_duplicate, client, **args)
                    if not duplicate["candidates"]:
                        return {"status": "no_results", "message": "중복으로 의심되는 게시글을 찾지 못했습니다."}
                    return {"status": "answered", "duplicate_candidates": duplicate["candidates"]}
                if intent == "rag":
                    return await budget.call(ask_rag, client, **args)
                if intent == "get":
                    post = await budget.call(get_post, client, **args)
                    return {"status": "answered", "details": [post]}
                search = await budget.call(search_posts, client, **args["filters"])
                if not search["posts"]:
                    return {"status": "no_results", "message": search["message"]}
                result = {"posts": search["posts"], "details": []}
                for post in search["posts"][:args["detail_limit"]]:
                    if budget.calls == MAX_CALLS:
                        raise BoardError("CALL_LIMIT", "도구 호출 한도에 도달했습니다.")
                    if not isinstance(post["post_id"], str) or not POST_ID.fullmatch(post["post_id"]):
                        raise BoardError("INVALID_RESPONSE", "검색 결과의 게시글 ID가 올바르지 않습니다.")
                    detail = await budget.call(
                        get_post, client, post["post_id"], include_comments=args["include_comments"]
                    )
                    result["details"].append(detail)
                return {"status": "answered", **result}
    except TimeoutError:
        return {"status": "tool_error", "code": "DEADLINE", "message": "요청 처리 시간이 30초를 넘었습니다.", **result}
    except BoardError as error:
        status = "tool_error"
        if error.code == "POST_NOT_FOUND" and intent == "get":
            status = "no_results"
        if error.code in {"DRAFT_REQUIRED", "INVALID_DRAFT", "REQUEST_TOO_LONG"}:
            status = "invalid_input"
        return {"status": status, "code": error.code, "message": str(error), **result}
    except APIError:
        return {"status": "tool_error", "code": "ROUTING_ERROR", "message": "요청 유형을 확인하지 못했습니다."}
