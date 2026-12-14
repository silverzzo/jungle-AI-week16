"""MCP tool 공통 처리와 get_note (D4·D20): id 변환, 오류 모양, JSON Lines 호출 로그.
실행: python tests/test_tools.py"""
import json
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn
from mcp_tools import common, tools
from services import notes as svc
from services.notes import ServiceError


def rejects(value):
    try:
        common.to_note_id(value)
    except ServiceError as e:
        return e.code == "VALIDATION_ERROR" and e.field == "id"
    return False


def test_all():
    # 1. D4: 뜻이 분명한 값만 바꾸고 나머지는 거절
    for value in [12, "12", " 12 ", 12.0]:
        assert common.to_note_id(value) == 12, value
    for value in [True, False, "12abc", "", "١٢", 12.5, 0, -3, "0", None, [12], float("nan"), 2**63]:
        assert rejects(value), value

    # 2. clip: 긴 문자열만 자르고 짧은 값·중첩 값은 그대로
    long = "가" * 150
    assert common.clip({"id": 12, "tags": ["OS"], "body": long}) == \
        {"id": 12, "tags": ["OS"], "body": "가" * 100 + "…(전체 150자)"}

    conn = get_conn(":memory:")
    note = svc.create_note(conn, {"title": "스레드", "body": "본문", "author": "jungler00",
                                  "category": "til", "tags": ["OS"]}, index=False)
    with tempfile.TemporaryDirectory() as tmp, patch.object(common, "LOG_PATH", Path(tmp) / "t.jsonl"):
        # 3. get_note: 문자열 id도 같은 결과, 없는 노트는 NOT_FOUND, 잘못된 id는 VALIDATION_ERROR
        r = tools.call(conn, "get_note", {"id": str(note["id"])}, "agent")
        assert r["id"] == note["id"] and r["title"] == "스레드" and r["comments"] == []
        assert tools.call(conn, "get_note", {"id": 999}, "mcp")["error"]["code"] == "NOT_FOUND"
        assert tools.call(conn, "get_note", {"id": True}, "agent")["error"] == \
            {"code": "VALIDATION_ERROR", "message": "노트 id는 1 이상의 정수여야 합니다", "field": "id"}

        # 4. LLM이 만들 수 있는 잘못된 호출: 인자 이름 틀림, 인자 빠짐, 객체 아님, 없는 tool
        for name, args in [("get_note", {"note_id": 1}), ("get_note", {}), ("get_note", [1]), ("delete_note", {"id": 1})]:
            assert tools.call(conn, name, args, "agent")["error"]["code"] == "VALIDATION_ERROR", (name, args)

        # 5. 예상 못 한 예외는 INTERNAL_ERROR로 감싸고, 원인은 로그에만
        with patch.dict(tools.TOOLS, {"boom": lambda conn: 1 / 0}):
            assert tools.call(conn, "boom", {}, "mcp")["error"]["code"] == "INTERNAL_ERROR"

        # 6. 호출마다 JSON 한 줄: caller·tool·args·ok·error·ms. 긴 인자는 잘려서 남는다
        with patch.dict(tools.TOOLS, {"echo": lambda conn, text: {"len": len(text)}}):
            assert tools.call(conn, "echo", {"text": long}, "mcp") == {"len": 150}
        lines = [json.loads(line) for line in common.LOG_PATH.read_text(encoding="utf-8").splitlines()]
        assert len(lines) == 9
        first, boom, echo = lines[0], lines[-2], lines[-1]
        assert first["caller"] == "agent" and first["tool"] == "get_note" and first["ok"] is True
        assert first["args"] == {"id": str(note["id"])} and first["error"] is None and isinstance(first["ms"], int)
        assert lines[1]["caller"] == "mcp" and lines[1]["error"]["code"] == "NOT_FOUND"
        assert boom["exception"].startswith("ZeroDivisionError")
        assert "exception" not in lines[1]                     # 예상한 오류에는 내부 원인 칸이 없음
        assert echo["args"]["text"].endswith("…(전체 150자)")
    conn.close()


if __name__ == "__main__":
    test_all()
    print("ok")
