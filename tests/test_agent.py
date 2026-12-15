"""Agent 루프 (D17, D21). LLM은 가짜(정해 둔 응답 순서)로 바꾸고 tool은 실제 함수를 임시 DB로 부른다. 실제 API 호출 없음.
실행: python tests/test_agent.py"""
import json
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from agent import runner
from db import get_conn
from mcp_tools import common
from services import notes as svc
from services.notes import ServiceError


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
        return self.replies.pop(0), "fake-model"


def tool_results(contents):
    """대화에 들어간 tool 결과(function_response)만 꺼낸다."""
    return [p.function_response.response for c in contents if getattr(c, "parts", None)
            for p in c.parts if p.function_response]


def run_with(conn, replies, message="요청", kind=None, classified=None):
    chat = FakeChat(replies)
    classify = lambda system, prompt, schema: ({"kind": classified}, "fake-model")
    with patch.object(runner.llm, "chat", chat), patch.object(runner.llm, "generate_json", classify):
        return runner.run(conn, message, kind), chat


def test_all():
    conn = get_conn(":memory:")
    note = svc.create_note(conn, {"title": "핀토스 세마포어", "body": "세마포어 정리", "author": "a",
                                  "category": "til", "tags": ["OS"]}, index=False)
    with tempfile.TemporaryDirectory() as tmp, patch.object(common, "LOG_PATH", Path(tmp) / "t.jsonl"):
        log = Path(tmp) / "t.jsonl"

        # 1. 범위 밖: 분류만 하고 루프 LLM은 부르지 않는다 (D21)
        result, chat = run_with(conn, [], message="오늘 날씨 어때?", classified="other")
        assert result["answer"] == runner.OUT_OF_SCOPE and chat.calls == []
        assert result["steps"] == [{"type": "classify", "result": "other"}] and result["model"] is None

        # 2. tool 한 번 → 결과를 대화에 넣고 → 최종 답. tool 로그 caller는 agent (D20)
        result, chat = run_with(conn, [reply(call("get_note", id=note["id"])), reply(text="요약 [노트 1]")],
                                classified="summary")
        assert result["kind"] == "summary" and result["answer"] == "요약 [노트 1]" and not result["stopped"]
        assert result["tools_used"] == [{"tool": "get_note", "ok": True, "error": None}]
        assert tool_results(chat.calls[1]["contents"])[0]["title"] == "핀토스 세마포어"
        assert "노트·댓글 요약" in chat.calls[0]["system"]   # 유형별 안내가 붙는다
        assert json.loads(log.read_text(encoding="utf-8").splitlines()[-1])["caller"] == "agent"

        # 3. 버튼(kind 지정)은 분류하지 않는다. 같은 tool + 같은 인자는 실행하지 않고 오류를 돌려준다 (D17-2)
        lines = len(log.read_text(encoding="utf-8").splitlines())
        result, chat = run_with(conn, [reply(call("get_note", id=999)), reply(call("get_note", id=999)),
                                       reply(text="없는 노트입니다")], kind="find", classified="other")
        assert [s["type"] for s in result["steps"]] == ["tool_call", "tool_call"]   # classify 단계 없음
        assert [s["repeated"] for s in result["steps"]] == [False, True]
        assert len(log.read_text(encoding="utf-8").splitlines()) == lines + 1   # 막힌 호출은 실행·로그 없음
        # 실패 이유는 코드가 모은다 (D17-1): NOT_FOUND와 반복 차단 둘 다
        assert [u["ok"] for u in result["tools_used"]] == [False, False]
        assert "없습니다" in result["tools_used"][0]["error"] and "이미 같은" in result["tools_used"][1]["error"]

        # 4. 한 응답에 tool 여러 개 (회사별 비교의 get_note 여러 개)
        result, chat = run_with(conn, [reply(call("get_note", id=note["id"]), call("search_notes", keywords=["세마포어"])),
                                       reply(text="비교")], kind="compare")
        assert [u["tool"] for u in result["tools_used"]] == ["get_note", "search_notes"]
        assert len(tool_results(chat.calls[1]["contents"])) == 2

        # 5. 최대 반복: 루프 8번 + tool 없는 마지막 답변 1번, stopped (D17-3·4)
        loop = [reply(call("search_notes", keywords=[f"단어{i}"])) for i in range(runner.MAX_STEPS)]
        result, chat = run_with(conn, loop + [reply(text="모은 결과로 답")], kind="find")
        assert len(chat.calls) == runner.MAX_STEPS + 1 and result["stopped"]
        assert [c["use_tools"] for c in chat.calls] == [True] * runner.MAX_STEPS + [False]
        assert chat.calls[-1]["system"].endswith(runner.STOP_NOTE) and result["answer"] == "모은 결과로 답"

        # 6. 빈 답변은 안내 문구로
        result, _ = run_with(conn, [reply(text=None)], kind="find")
        assert result["answer"] == runner.EMPTY_ANSWER

        # 7. 입력 검증: 빈 요청, 없는 유형 (D9 모양)
        for message, kind, field in [("  ", None, "message"), ("요청", "weekly", "kind")]:
            try:
                runner.run(conn, message, kind)
                raise AssertionError("검증 실패가 나야 함")
            except ServiceError as e:
                assert e.code == "VALIDATION_ERROR" and e.field == field

        # 8. 분류 결과가 목록에 없으면 노트 찾기로 (D21: 애매하면 ①)
        with patch.object(runner.llm, "generate_json", lambda s, p, sc: ({"kind": "weather"}, "m")):
            assert runner.classify("?") == "find"

    # 9. 선언은 MCP 서버의 tool 5개 그대로
    assert sorted(d.name for d in runner.declarations()) == sorted(runner.tools.TOOLS)


if __name__ == "__main__":
    test_all()
    print("ok")
