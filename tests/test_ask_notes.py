"""ask_notes (D20): rag.answer.ask를 감싸 D20 필드만 돌려주는지, 검증·Gemini 오류가 tool 오류 모양으로 오는지.
검색·LLM은 가짜로 바꾼다 (실제 API 호출 없음). 실행: python tests/test_ask_notes.py"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from google.genai import errors

from mcp_tools import common, tools
from rag import llm, search as search_mod


def hit(note_id, score):
    return {"chunk_id": note_id, "note_id": note_id, "comment_id": None, "title": f"노트{note_id}",
            "text": "t", "score": score}


def test_all():
    with tempfile.TemporaryDirectory() as tmp, patch.object(common, "LOG_PATH", Path(tmp) / "t.jsonl"):
        hits = [hit(39, 0.80), hit(33, 0.75)]
        reply = ({"answer": "비싸다 [노트 39]", "insufficient": False}, "gemini-3.8-flash")
        with patch.object(search_mod, "search", return_value=hits), patch.object(llm, "generate_json", return_value=reply):
            r = tools.call(None, "ask_notes", {"question": " 스레드 전환이 왜 싸? "}, "agent")
        assert r == {"answer": "비싸다 [노트 39]", "insufficient": False,
                     "sources": [{"id": 39, "title": "노트39"}], "model": "gemini-3.8-flash"}   # retrieved는 빠짐

        # 관련 노트가 없으면 LLM 없이 근거 부족, model은 None
        with patch.object(search_mod, "search", return_value=[hit(28, 0.60)]), \
             patch.object(llm, "generate_json") as gen:
            r = tools.call(None, "ask_notes", {"question": "김치찌개"}, "mcp")
        gen.assert_not_called()
        assert r["insufficient"] is True and r["sources"] == [] and r["model"] is None

        # 검증과 Gemini 오류는 D9 모양
        assert tools.call(None, "ask_notes", {"question": "  "}, "agent")["error"]["field"] == "question"
        assert tools.call(None, "ask_notes", {}, "agent")["error"]["code"] == "VALIDATION_ERROR"
        quota = errors.ClientError(429, {"error": {"code": 429, "message": "x", "status": "RESOURCE_EXHAUSTED"}})
        with patch.object(search_mod, "search", side_effect=quota):
            assert tools.call(None, "ask_notes", {"question": "q"}, "agent")["error"]["code"] == \
                "EXTERNAL_API_UNAVAILABLE"


if __name__ == "__main__":
    test_all()
    print("ok")
