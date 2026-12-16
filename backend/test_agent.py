import os

os.environ["MONGO_DB"] = "jungle_board_test"  # db를 import하기 전에 테스트 DB로 바꾼다

import json
import sys
from datetime import datetime, timezone

import pytest
from mcp import StdioServerParameters, stdio_client
from openai import OpenAIError, RateLimitError
from openai.types.chat import ChatCompletionMessage

import agent
import mcp_server
from app import app
from db import client, db

REAL_SERVER = agent.board_server


def use(*calls):
    """tool을 요청하는 LLM 메시지. calls는 (이름, 인자)"""
    return ChatCompletionMessage.model_validate({"role": "assistant", "content": None, "tool_calls": [
        {"id": f"call-{i}", "type": "function",
         "function": {"name": name, "arguments": args if isinstance(args, str) else json.dumps(args)},
         "extra_content": {"google": {"thought_signature": "서명"}}}
        for i, (name, args) in enumerate(calls)]})


def say(text):
    return ChatCompletionMessage(role="assistant", content=text)


@pytest.fixture
def llm(monkeypatch):
    """정해 둔 메시지를 차례로 돌려주는 가짜 LLM. tool은 진짜 MCP 서버가 실행한다(Gemini 호출 없음)."""
    assert db.name == "jungle_board_test"
    client.drop_database(db.name)

    class Fake:
        replies, sent = [], []

        def __call__(self, messages, tools, tool_choice, **options):
            self.sent.append({"messages": json.loads(json.dumps(messages)), "tools": tools, "choice": tool_choice,
                              "options": options})
            reply = self.replies[len(self.sent) - 1]
            if isinstance(reply, Exception):
                raise reply
            return reply, None

    fake = Fake()
    fake.replies, fake.sent = [], []
    monkeypatch.setattr(agent, "chat_message", fake)
    monkeypatch.setattr(agent, "board_server", lambda: mcp_server.mcp)
    monkeypatch.setattr(mcp_server, "embed_question", lambda q: [1.0])
    yield fake
    client.drop_database(db.name)


def ask(question="질문"):
    return app.test_client().post("/api/agent/run", json={"question": question})


def add_post():
    return str(db.posts.insert_one({"title": "스택", "body": "본문", "author": "나", "tags": ["C"], "comments": [],
                                    "created_at": datetime.now(timezone.utc)}).inserted_id)


def test_runs_requested_tool_and_sends_everything_back(llm):
    pid = add_post()
    llm.replies = [use(("get_post", {"post_id": pid})), say("요약입니다")]
    res = ask("요약해줘")
    assert res.status_code == 200
    [tool] = res.json["tools"]
    assert (tool["name"], tool["arguments"], tool["ok"]) == ("get_post", {"post_id": pid}, True)
    assert (res.json["answer"], res.json["type"], res.json["stopped"]) == ("요약입니다", "글 요약", None)

    first, second = llm.sent
    assert {t["function"]["name"] for t in first["tools"]} == {
        "search_posts", "get_post", "suggest_tags", "detect_duplicate"}
    assert first["tools"][0]["function"]["description"] and first["tools"][0]["function"]["parameters"]
    system, user, request, result = second["messages"]
    assert system["content"] == agent.PROMPT and user == {"role": "user", "content": "요약해줘"}
    assert request["tool_calls"][0]["extra_content"]["google"]["thought_signature"] == "서명"
    assert (result["role"], result["tool_call_id"]) == ("tool", "call-0")
    assert json.loads(result["content"])["body"] == "본문"


def test_several_tools_in_one_reply_are_all_run(llm):
    llm.replies = [use(("search_posts", {"query": "스택"}), ("search_posts", {"query": "알고리즘"})), say("답")]
    res = ask().json
    assert [t["arguments"]["query"] for t in res["tools"]] == ["스택", "알고리즘"] and res["type"] == "질문 답변"
    assert [m["tool_call_id"] for m in llm.sent[1]["messages"][3:]] == ["call-0", "call-1"]


def test_last_call_cannot_use_tools(llm):
    llm.replies = [use(("search_posts", {"query": str(i)})) for i in range(4)] + [say("여기까지 찾았습니다")]
    res = ask().json
    assert (res["answer"], res["stopped"], len(res["tools"])) == ("여기까지 찾았습니다", "limit", 4)
    assert [s["choice"] for s in llm.sent] == ["auto"] * 4 + ["none"]
    assert llm.sent[4]["messages"][-1] == {"role": "user", "content": agent.LAST_CALL}
    assert agent.LAST_CALL not in [m["content"] for m in llm.sent[3]["messages"] if "content" in m]


def test_tool_request_in_last_call_is_not_run(llm):
    llm.replies = [use(("search_posts", {"query": str(i)})) for i in range(5)]
    assert ask().status_code == 502
    assert db.mcp_logs.count_documents({}) == 4


def test_same_call_stops_at_once(llm):
    llm.replies = [use(("get_post", {"post_id": "123"})), use(("get_post", '{ "post_id":"123" }')), say("안 불림")]
    res = ask().json
    assert res["stopped"] == "repeat" and len(res["tools"]) == 1 and len(llm.sent) == 2
    assert "반복" in res["answer"] and "24자리 16진수" in res["answer"]  # 앞서 실패한 이유도 알려준다


def test_same_tool_with_other_arguments_is_allowed(llm):
    llm.replies = [use(("search_posts", {"query": "스택"})), use(("search_posts", {"query": "큐"})), say("답")]
    assert ask().json["stopped"] is None


@pytest.mark.parametrize("name, args, reason", [
    ("get_post", {"post_id": "123"}, "24자리 16진수"),
    ("없는_tool", {}, "없는_tool"),
    ("get_post", "{깨진", "JSON 객체가 아니라"),
    ("get_post", "[1]", "JSON 객체가 아니라"),
])
def test_tool_failure_reason_reaches_the_llm(llm, name, args, reason):
    llm.replies = [use((name, args)), say("실패했습니다")]
    [tool] = ask().json["tools"]
    assert not tool["ok"] and reason in tool["error"]
    assert llm.sent[1]["messages"][-1]["content"].startswith("실패: ")
    assert reason in llm.sent[1]["messages"][-1]["content"]


def test_cut_draft_is_shown_even_if_the_llm_omits_it(llm, monkeypatch):
    monkeypatch.setattr(mcp_server, "embed", lambda texts: [[1.0]] * len(texts))
    body = "\n".join(f"# 소제목{i}\n내용" for i in range(21))
    llm.replies = [use(("detect_duplicate", {"title": "제목", "body": body}),
                       ("detect_duplicate", {"title": "제목", "body": "짧다"})), say("중복 없음")]
    res = ask("중복 확인해줘").json
    assert res["type"] == "중복 확인" and "앞의 20개만" in res["tools"][0]["notice"]
    assert "notice" not in res["tools"][1]


@pytest.mark.parametrize("names, label", [
    ([], "분류 안 됨"), (["search_posts"], "질문 답변"), (["search_posts", "get_post"], "글 요약"),
    (["search_posts", "get_post", "suggest_tags"], "태그 추천"),
    (["search_posts", "get_post", "suggest_tags", "detect_duplicate"], "중복 확인"),
])
def test_type_follows_the_tools(names, label):
    assert agent.request_type([{"name": n} for n in names]) == label


def test_run_is_logged(llm):
    llm.replies = [use(("suggest_tags", {})), say("답")]
    ask("태그")
    [log] = db.agent_logs.find()
    assert (log["question"], log["answer"], log["type"]) == ("태그", "답", "태그 추천")
    assert len(log["llm_calls"]) == 2 and log["tools"][0]["name"] == "suggest_tags" and "error" not in log


@pytest.mark.parametrize("real", [False, True])
@pytest.mark.parametrize("error, status", [
    (RateLimitError.__new__(RateLimitError, "한도"), 429), (OpenAIError("오류"), 502)])
def test_llm_failure_is_explained_and_logged(llm, monkeypatch, real, error, status):
    if real:
        monkeypatch.setattr(agent, "board_server", REAL_SERVER)
    llm.replies = [use(("suggest_tags", {})), error]
    assert ask().status_code == status
    [log] = db.agent_logs.find()
    assert type(error).__name__ in log["error"] and len(log["tools"]) == 1


def test_dead_tool_server_is_explained(llm, monkeypatch):
    monkeypatch.setattr(agent, "board_server", lambda: stdio_client(StdioServerParameters(
        command=sys.executable, args=["-c", "raise SystemExit(1)"])))
    res = ask()
    assert res.status_code == 502 and "tool 서버" in res.json["error"]
    assert "MCPError" in db.agent_logs.find_one()["error"]


@pytest.mark.parametrize("question", ["", None, "가" * 2001])
def test_bad_question_is_rejected(llm, question):
    assert ask(question).status_code == 400 and llm.sent == []


def test_works_with_the_real_server_process(llm, monkeypatch):
    monkeypatch.setattr(agent, "board_server", REAL_SERVER)
    pid = add_post()
    llm.replies = [use(("get_post", {"post_id": pid})), say("답")]
    assert ask().json["tools"][0]["ok"]
