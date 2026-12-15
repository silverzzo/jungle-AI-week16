"""Agent (D17, D21, D22). LLM은 가짜(정해 둔 응답 순서)로 바꾸고 tool은 실제 함수를 임시 DB로 부른다.
임베딩·LLM을 쓰는 tool 내부(중복 탐지, 초안 다듬기)도 가짜로 바꾼다. 실제 API 호출 없음. 실행: python tests/test_agent.py"""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import runner
from app import app
from db import get_conn
from mcp_tools import common, tools
from services import notes as svc
from services.notes import ServiceError

DRAFT = {"title": "문맥 교환", "body": "스레드 전환이 왜 싼지 정리", "category": "til"}
POLISHED = {"titles": ["제목1", "제목2", "제목3"], "body": "다듬은 본문", "tags": ["OS"], "new_tags": [],
            "suggestions": [], "changes": [], "model": "m"}


def call(name, **args):
    return SimpleNamespace(name=name, args=args)


def reply(*calls, text=None):
    """Gemini 응답 흉내: tool 호출 목록이 있으면 호출, 없으면 text가 최종 답."""
    return SimpleNamespace(function_calls=list(calls) or None, text=text,
                           candidates=[SimpleNamespace(content=f"model turn {[c.name for c in calls]}")])


class FakeChat:
    """정해 둔 응답을 차례로 돌려주고, 받은 대화와 use_tools를 기록한다."""
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, contents, system, declarations, use_tools=True):
        self.calls.append({"contents": list(contents), "system": system, "use_tools": use_tools})
        item = self.replies.pop(0)
        if isinstance(item, Exception):
            raise item
        return item, "fake-model"


def tool_results(contents):
    """대화에 들어간 tool 결과(function_response)만 꺼낸다."""
    return [p.function_response.response for c in contents if getattr(c, "parts", None)
            for p in c.parts if p.function_response]


def first_message(chat):
    return chat.calls[0]["contents"][0].parts[0].text


def run_with(conn, replies, classified=None, **kwargs):
    chat = FakeChat(replies)
    classify = lambda system, prompt, schema: ({"kind": classified}, "fake-model")
    with patch.object(runner.llm, "chat", chat), patch.object(runner.llm, "generate_json", classify):
        return runner.run(conn, **kwargs), chat


def expect_error(fn, code, field):
    try:
        fn()
    except ServiceError as e:
        assert (e.code, e.field) == (code, field), (e.code, e.field)
        return
    raise AssertionError(f"{code} 오류가 나야 함")


def test_all():
    conn = get_conn(":memory:")
    note = svc.create_note(conn, {"title": "핀토스 세마포어", "body": "세마포어 정리", "author": "a",
                                  "category": "til", "tags": ["OS"]}, index=False)
    similar = [{"id": note["id"], "title": note["title"], "score": 0.9412, "level": "비슷한 주제",
                "comment_id": None, "matched_text": "세마포어"}]
    with tempfile.TemporaryDirectory() as tmp, patch.object(common, "LOG_PATH", Path(tmp) / "t.jsonl"), \
            patch.object(runner, "LOG_PATH", Path(tmp) / "runs.jsonl"), \
            patch.object(tools.duplicate, "find_similar", lambda *a: similar), \
            patch.object(tools.polish, "polish", lambda *a: POLISHED):
        log, runs = Path(tmp) / "t.jsonl", Path(tmp) / "runs.jsonl"

        # 1. 범위 밖: 분류만 하고 루프 LLM은 부르지 않는다 (D21)
        result, chat = run_with(conn, [], classified="other", message="오늘 날씨 어때?")
        assert result["answer"] == runner.OUT_OF_SCOPE and chat.calls == []
        assert result["steps"] == [{"type": "classify", "result": "other"}] and result["model"] is None

        # 2. tool 한 번 → 결과를 대화에 넣고 → 최종 답. tool 로그 caller는 agent (D20)
        result, chat = run_with(conn, [reply(call("get_note", id=note["id"])), reply(text="요약 [노트 1]")],
                                classified="summary", message="1번 요약")
        assert result["kind"] == "summary" and result["answer"] == "요약 [노트 1]" and not result["stopped"]
        assert result["tools_used"] == [{"tool": "get_note", "by": "llm", "ok": True, "error": None}]
        assert tool_results(chat.calls[1]["contents"])[0]["title"] == "핀토스 세마포어"
        assert "노트·댓글 요약" in chat.calls[0]["system"]   # 유형별 안내가 붙는다
        assert json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["caller"] == "agent"
        assert "check" not in result

        # 3. 같은 tool + 같은 인자는 실행하지 않고 오류를 돌려준다 (D17-2). 실패 이유는 코드가 모은다 (D17-1)
        lines = len(log.read_text(encoding="utf-8").splitlines())
        result, chat = run_with(conn, [reply(call("get_note", id=999)), reply(call("get_note", id=999)),
                                       reply(text="없는 노트입니다")], kind="find", message="999번")
        assert [s["repeated"] for s in result["steps"]] == [False, True]   # kind를 주면 classify 단계 없음
        assert len(log.read_text(encoding="utf-8").splitlines()) == lines + 1   # 막힌 호출은 실행·로그 없음
        assert [u["ok"] for u in result["tools_used"]] == [False, False]
        assert "없습니다" in result["tools_used"][0]["error"] and "이미 같은" in result["tools_used"][1]["error"]

        # 4. 한 응답에 tool 여러 개 + sources (D22 넓게: 이번 tool 결과에 나온 노트만, 지어낸 번호는 버림)
        result, chat = run_with(conn, [reply(call("search_notes", keywords=["세마포어"]), call("get_note", id=note["id"])),
                                       reply(text="비교 [노트 1, 노트 99]")], kind="compare", message="비교")
        assert [u["tool"] for u in result["tools_used"]] == ["search_notes", "get_note"]
        assert len(tool_results(chat.calls[1]["contents"])) == 2
        assert result["answer"] == "비교 [노트 1][노트 99]"   # 묶음 인용은 RAG와 같이 풀어 둔다
        assert result["sources"] == [{"id": note["id"], "title": "핀토스 세마포어"}]

        # 5. 최대 반복: 루프 8번 + tool 없는 마지막 답변 1번, stopped (D17-3·4)
        loop = [reply(call("search_notes", keywords=[f"단어{i}"])) for i in range(runner.MAX_STEPS)]
        result, chat = run_with(conn, loop + [reply(text="모은 결과로 답")], kind="find", message="찾아줘")
        assert len(chat.calls) == runner.MAX_STEPS + 1 and result["stopped"]
        assert [c["use_tools"] for c in chat.calls] == [True] * runner.MAX_STEPS + [False]
        assert chat.calls[-1]["system"].endswith(runner.STOP_NOTE) and result["answer"] == "모은 결과로 답"

        # 6. 빈 답변은 안내 문구로
        result, _ = run_with(conn, [reply(text=None)], kind="find", message="?")
        assert result["answer"] == runner.EMPTY_ANSWER

        # 7. "AI 요약" 버튼: get_note를 코드가 먼저 실행해 결과를 요청에 붙인다. 분류 없음 (D22-C)
        result, chat = run_with(conn, [reply(text="요약")], note_id=str(note["id"]))
        assert result["kind"] == "summary" and result["steps"][0]["by"] == "code"
        assert result["steps"][0]["args"] == {"id": note["id"]} and "핀토스 세마포어" in first_message(chat)
        result, chat = run_with(conn, [reply(call("get_note", id=note["id"])), reply(text="요약")], note_id=note["id"])
        assert result["steps"][1]["repeated"]   # 코드가 이미 실행한 호출도 같은 호출로 막힌다
        expect_error(lambda: run_with(conn, [], note_id=999), "NOT_FOUND", None)   # LLM을 부르기 전에 404

        # 8. "AI로 점검" 버튼: detect_duplicate를 원본 초안으로 코드가 실행, LLM이 polish_draft를 부르면 안전망은 안 돎
        result, chat = run_with(conn, [reply(call("get_note", id=note["id"]),
                                             call("polish_draft", body=DRAFT["body"], title=DRAFT["title"])),
                                       reply(text="[노트 1]에 댓글로 덧붙이세요")], draft=DRAFT)
        assert [(s["tool"], s["by"]) for s in result["steps"]] == [("detect_duplicate", "code"), ("get_note", "llm"),
                                                                    ("polish_draft", "llm")]
        assert result["steps"][0]["args"] == {"body": DRAFT["body"], "title": DRAFT["title"], "category": "til"}
        assert DRAFT["body"] in first_message(chat) and "비슷한 주제" in first_message(chat)
        assert result["check"] == {
            "duplicate": {"status": "ok", "level": "비슷한 주제",
                          "notes": [{"id": note["id"], "title": "핀토스 세마포어", "score": 0.941, "level": "비슷한 주제"}]},
            "polish": {"status": "ok", "titles": POLISHED["titles"], "tags": ["OS"], "new_tags": []}}

        # 9. 안전망: LLM이 polish_draft를 안 부르면 코드가 원본으로 한 번 (D22-C)
        result, _ = run_with(conn, [reply(text="새 노트로 쓰세요")], draft=DRAFT)
        assert [(s["tool"], s["by"]) for s in result["steps"]] == [("detect_duplicate", "code"), ("polish_draft", "code")]
        assert result["check"]["polish"]["status"] == "ok"

        # 10. 자유 질문의 ②: 실행 안 한 항목은 not_run, 실패한 항목은 failed + 이유 (D22 "확인 안 함"과 구분)
        result, _ = run_with(conn, [reply(text="모르겠어요")], kind="duplicate", message="새로 써도 될까?")
        assert result["check"] == {"duplicate": {"status": "not_run"}, "polish": {"status": "not_run"}}
        with patch.object(tools.polish, "polish", lambda *a: (_ for _ in ()).throw(ServiceError("EXTERNAL_API_UNAVAILABLE", "잠시 뒤"))):
            result, _ = run_with(conn, [reply(text="제안")], draft=DRAFT)
        assert result["check"]["polish"] == {"status": "failed", "error": "EXTERNAL_API_UNAVAILABLE: 잠시 뒤"}

        # 11. 실행 로그: 실행 한 번 = 한 줄, 실패한 실행도 error와 함께 (D22)
        before = len(runs.read_text(encoding="utf-8").splitlines())
        unavailable = ServiceError("EXTERNAL_API_UNAVAILABLE", "잠시 뒤")
        expect_error(lambda: run_with(conn, [reply(call("get_note", id=note["id"])), unavailable], kind="find",
                                      message="x" * 300), "EXTERNAL_API_UNAVAILABLE", None)
        entries = [json.loads(line) for line in runs.read_text(encoding="utf-8").splitlines()]
        assert len(entries) == before + 1
        failed = entries[-1]
        assert failed["error"]["code"] == "EXTERNAL_API_UNAVAILABLE" and failed["kind"] == "find"
        assert failed["steps"][0]["tool"] == "get_note" and failed["message"].endswith("(전체 300자)")
        assert entries[-2]["error"] is None and entries[-2]["kind"] == "duplicate" and "ms" in entries[-2]

        # 12. 분류 결과가 목록에 없으면 노트 찾기로 (D21: 애매하면 ①)
        with patch.object(runner.llm, "generate_json", lambda s, p, sc: ({"kind": "weather"}, "m")):
            assert runner.classify("?") == "find"

        # 13. 요청 검증 (D22 엄격): kind에 맞지 않는 칸은 400, 필드 이름은 D9 field로
        for body, field in [(None, None), ({"message": " "}, "message"), ({"kind": "find", "message": "q"}, "kind"),
                            ({"message": "q", "draft": DRAFT}, "draft"), ({"kind": "summary", "note_id": 1, "draft": DRAFT}, "draft"),
                            ({"kind": "summary"}, "note_id"), ({"kind": "summary", "note_id": True}, "note_id"),
                            ({"kind": "duplicate", "draft": "본문"}, "draft"), ({"kind": "duplicate", "draft": {"body": ""}}, "body"),
                            ({"kind": "duplicate", "draft": {**DRAFT, "category": "diary"}}, "category"),
                            ({"kind": "duplicate", "draft": DRAFT, "message": "q"}, "message")]:
            expect_error(lambda: runner.run_request(conn, body), "VALIDATION_ERROR", field)

        # 14. API: 경로·상태코드 (실제 처리는 위에서 확인한 run_request)
        app.config["DB_PATH"] = Path(tmp) / "api.db"
        client = app.test_client()
        response = client.post("/api/agent/run", json={"kind": "summary", "note_id": 1})
        assert response.status_code == 404 and response.json["error"]["code"] == "NOT_FOUND"
        response = client.post("/api/agent/run", json={"kind": "weekly"})
        assert response.status_code == 400 and response.json["error"]["field"] == "kind"
        with patch.object(runner.llm, "generate_json", lambda s, p, sc: ({"kind": "other"}, "m")):
            response = client.post("/api/agent/run", json={"message": "날씨"})
        assert response.status_code == 200 and response.json["answer"] == runner.OUT_OF_SCOPE

    # 15. 선언은 MCP 서버의 tool 5개 그대로
    assert sorted(d.name for d in runner.declarations()) == sorted(tools.TOOLS)


if __name__ == "__main__":
    test_all()
    print("ok")
