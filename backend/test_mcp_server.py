import os

os.environ["MONGO_DB"] = "jungle_board_test"  # db를 import하기 전에 테스트 DB로 바꾼다

import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from mcp import Client, StdioServerParameters, stdio_client
from openai import OpenAIError, RateLimitError
from pymongo.errors import PyMongoError

import mcp_server
from db import client, db
from embed import EMBEDDING

NOW = datetime(2026, 12, 14, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def clean_db():
    assert db.name == "jungle_board_test"
    client.drop_database(db.name)
    yield
    client.drop_database(db.name)


def add_post():
    return str(db.posts.insert_one({
        "title": "스택", "body": "앞 ![그림](https://example.com/a.png) 뒤", "author": "나", "tags": ["C"],
        "comments": [{"author": "민수", "body": "좋아요", "created_at": NOW}],
        "created_at": NOW, "embedding": {"model": "m"},
    }).inserted_id)


def call(name, arguments, server=mcp_server.mcp):
    async def run():
        async with Client(server) as c:
            return await c.call_tool(name, arguments)
    return asyncio.run(run())


def test_tool_list_shows_what_the_llm_needs():
    async def run():
        async with Client(mcp_server.mcp) as c:
            return (await c.list_tools()).tools
    tools = {t.name: t for t in asyncio.run(run())}
    assert set(tools) == {"search_posts", "get_post", "suggest_tags", "detect_duplicate"}
    assert '"새 태그"라고 구분' in tools["suggest_tags"].description  # 기존 태그인 척하지 않게 한다
    for name, fields in [("search_posts", ["query"]), ("get_post", ["post_id"]), ("detect_duplicate", ["title", "body"])]:
        schema = tools[name].input_schema
        assert tools[name].description and schema["required"] == fields
        assert all(schema["properties"][f]["type"] == "string" for f in fields)


@pytest.fixture
def questions(monkeypatch):
    """Gemini 대신 가짜 질문 벡터를 준다. 받은 검색어를 돌려준다."""
    seen = []
    monkeypatch.setattr(mcp_server, "embed_question", lambda q: (seen.append(q), [1.0, 0.0])[1])
    return seen


def add_chunks(title, scores):
    """질문 벡터가 [1, 0]이라 벡터의 첫 값이 곧 유사도다."""
    pid = db.posts.insert_one({"title": title, "embedding": EMBEDDING}).inserted_id
    db.chunks.insert_many({"post_id": pid, "kind": "body", "text": f"{title} {s}", "vector": [s, 0.0]} for s in scores)
    return str(pid)


def test_search_groups_chunks_by_post_in_score_order(questions):
    b = add_chunks("B", [0.8])
    a = add_chunks("A", [0.7, 0.9, 0.679])
    result = call("search_posts", {"query": " 스택 "})
    assert result.structured_content["result"] == [
        {"id": a, "title": "A", "score": 0.9, "chunks": ["A 0.9", "A 0.7"]},
        {"id": b, "title": "B", "score": 0.8, "chunks": ["B 0.8"]},
    ]
    assert questions == ["스택"]
    assert db.mcp_logs.find_one()["tool"] == "search_posts"


def test_search_without_match_is_an_empty_list_not_an_error(questions):
    add_chunks("무관", [0.5])
    result = call("search_posts", {"query": "김치찌개"})
    assert not result.is_error and result.structured_content["result"] == []


@pytest.mark.parametrize("query, ok", [("", False), ("  ", False), ("가" * 501, False), ("가" * 500, True)])
def test_search_checks_query_before_calling_gemini(questions, query, ok):
    result = call("search_posts", {"query": query})
    assert result.is_error is not ok and len(questions) == ok
    if not ok:
        assert "500자 이하" in result.content[0].text


LIMIT = RateLimitError.__new__(RateLimitError, "비밀")  # 생성자에 필요한 HTTP 응답 객체 없이 종류만 흉내 낸다


@pytest.mark.parametrize("error, reason", [
    (LIMIT, "한도를 넘어"),
    (OpenAIError("비밀"), "AI 서버 오류"),
    (PyMongoError("비밀"), "DB에 연결할 수 없습니다"),
])
@pytest.mark.parametrize("name, arguments", [
    ("search_posts", {"query": "스택"}), ("detect_duplicate", {"title": "제목", "body": "본문"})])
def test_search_failures_return_a_reason(monkeypatch, name, arguments, error, reason):
    def fail(_):
        raise error
    monkeypatch.setattr(mcp_server, "embed_question", fail)
    monkeypatch.setattr(mcp_server, "embed", fail)
    text = call(name, arguments).content[0].text
    assert reason in text and "비밀" not in text


@pytest.fixture
def drafts(monkeypatch):
    """Gemini 대신 가짜 벡터를 준다. 첫 조각은 [1, 0], 나머지는 [0, 1]이다. 받은 문서를 돌려준다."""
    seen = []
    monkeypatch.setattr(mcp_server, "embed", lambda texts: (
        seen.extend(texts), [[1.0, 0.0]] + [[0.0, 1.0]] * (len(texts) - 1))[1])
    return seen


def sections(n):
    return "\n".join(f"# 소제목{i}\n내용{i}" for i in range(n))


def test_duplicate_returns_close_posts_with_overlapping_chunks(drafts):
    b = add_chunks("B", [0.8])
    a = add_chunks("A", [0.75, 0.9, 0.749])
    add_chunks("무관", [0.7])
    result = call("detect_duplicate", {"title": " 새 글 ", "body": "본문"}).structured_content
    assert result == {"posts": [{"id": a, "title": "A", "score": 0.9, "chunks": ["A 0.9", "A 0.75"]},
                                {"id": b, "title": "B", "score": 0.8, "chunks": ["B 0.8"]}]}
    assert drafts == ["title: 새 글 | text: 본문"]


def test_duplicate_in_a_later_part_is_found(drafts):
    pid = db.posts.insert_one({"title": "뒤", "embedding": EMBEDDING}).inserted_id
    db.chunks.insert_one({"post_id": pid, "kind": "body", "text": "겹침", "vector": [0.1, 0.9]})
    [post] = call("detect_duplicate", {"title": "새 글", "body": sections(2)}).structured_content["posts"]
    assert (post["title"], post["score"]) == ("뒤", 0.9)


def test_duplicate_returns_five_posts_and_ignores_comments(drafts):
    for i, score in enumerate([0.8, 0.81, 0.82, 0.83, 0.84, 0.85]):
        add_chunks(f"글{i}", [score])
    db.chunks.update_one({"text": "글5 0.85"}, {"$set": {"kind": "comments"}})
    add_chunks("글6", [0.76])
    posts = call("detect_duplicate", {"title": "새 글", "body": "본문"}).structured_content["posts"]
    assert [p["title"] for p in posts] == ["글4", "글3", "글2", "글1", "글0"]


@pytest.mark.parametrize("count, cut", [(20, False), (21, True)])
def test_duplicate_tells_when_the_draft_was_cut(drafts, count, cut):
    result = call("detect_duplicate", {"title": "새 글", "body": sections(count)}).structured_content
    assert len(drafts) == 20 and "소제목0" in drafts[0]
    assert ("notice" in result) is cut
    if cut:
        assert "21개 조각 중 앞의 20개만" in result["notice"]


@pytest.mark.parametrize("title, body, reason", [
    (" ", "본문", "title은"), ("가" * 201, "본문", "title은"), ("제목", " ", "body는"), ("제목", "가" * 50_001, "body는")])
def test_duplicate_checks_input_before_calling_gemini(drafts, title, body, reason):
    result = call("detect_duplicate", {"title": title, "body": body})
    assert result.is_error and reason in result.content[0].text and drafts == []


def test_returns_post_without_image_url_and_logs_the_call():
    pid = add_post()
    result = call("get_post", {"post_id": pid})
    assert not result.is_error
    assert result.structured_content == {
        "id": pid, "title": "스택", "body": "앞  뒤", "author": "나", "tags": ["C"],
        "comments": [{"author": "민수", "body": "좋아요", "created_at": NOW.isoformat()}],
        "created_at": NOW.isoformat(),
    }
    [log] = db.mcp_logs.find()
    assert (log["tool"], log["arguments"], log["ok"]) == ("get_post", {"post_id": pid}, True)
    assert log["ms"] >= 0 and "error" not in log


@pytest.mark.parametrize("name, arguments, reason", [
    ("get_post", {"post_id": "123"}, "24자리 16진수"),
    ("get_post", {"post_id": "0" * 24}, "인 글이 없습니다"),
    ("get_post", {"post_id": 3}, "post_id"),
    ("get_post", {}, "post_id"),
    ("없는_tool", {}, "없는_tool"),
])
def test_failures_return_a_reason_and_are_logged(name, arguments, reason):
    result = call(name, arguments)
    assert result.is_error and reason in result.content[0].text
    [log] = db.mcp_logs.find()
    assert (log["tool"], log["arguments"], log["ok"]) == (name, arguments, False)
    assert reason in log["error"]


def test_suggest_tags_lists_existing_tags_by_post_count():
    db.posts.insert_many([{"tags": ["C", "OS"]}, {"tags": ["C"]}, {"tags": ["React"]}, {"tags": []}])
    result = call("suggest_tags", {})
    assert result.structured_content["result"] == [
        {"tag": "C", "posts": 2}, {"tag": "OS", "posts": 1}, {"tag": "React", "posts": 1}]
    assert db.mcp_logs.find_one()["tool"] == "suggest_tags"


class BrokenDB:
    """find_one과 insert_one이 모두 실패하는 DB"""
    def __getattr__(self, _):
        return self

    def __call__(self, *_):
        raise PyMongoError("비밀 주소 10.0.0.1")


def test_db_failure_is_explained_without_internals(monkeypatch):
    monkeypatch.setattr(mcp_server, "db", BrokenDB())
    result = call("get_post", {"post_id": "0" * 24})
    assert result.is_error and "DB에 연결할 수 없습니다" in result.content[0].text
    assert "10.0.0.1" not in result.content[0].text
    result = call("suggest_tags", {})
    assert result.is_error and "DB에 연결할 수 없습니다" in result.content[0].text


def test_log_failure_does_not_lose_the_result(monkeypatch):
    class LogsBroken:
        posts = db.posts
        mcp_logs = BrokenDB()
    pid = add_post()
    monkeypatch.setattr(mcp_server, "db", LogsBroken())
    assert call("get_post", {"post_id": pid}).structured_content["id"] == pid


def test_works_over_real_stdio():
    """host처럼 서버를 별도 프로세스로 켠다."""
    server = stdio_client(StdioServerParameters(
        command=sys.executable, args=[str(Path(mcp_server.__file__))], env={"MONGO_DB": db.name}))
    pid = add_post()
    assert call("get_post", {"post_id": pid}, server).structured_content["title"] == "스택"
    assert db.mcp_logs.count_documents({}) == 1
