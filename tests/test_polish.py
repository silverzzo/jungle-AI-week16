"""polish_draft (D20): 프롬프트에 기존 태그·초안, 태그 정리(기존 이름으로 맞춤, 새 태그 표시, 5개 제한),
입력 검증, Gemini 오류 변환. LLM은 가짜로 바꾼다 (실제 API 호출 없음). 실행: python tests/test_polish.py"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from google.genai import errors

from db import get_conn
from mcp_tools import common, polish, tools
from rag import llm
from services import notes as svc


def test_all():
    with tempfile.TemporaryDirectory() as tmp, patch.object(common, "LOG_PATH", Path(tmp) / "t.jsonl"):
        run_checks()


def run_checks():
    # 1. 태그 정리: 대소문자·띄어쓰기만 다르면 기존 이름, #·공백 제거, 중복 제거, 새 태그는 서버가 판단, 5개까지
    existing = ["OS", "문맥교환", "스레드"]
    tags, new = polish.clean_tags(["os", " #문맥 교환", "OS", "TLB", "", "스레드", "PCID", "커널"], existing)
    assert tags == ["OS", "문맥교환", "TLB", "스레드", "PCID"] and new == ["TLB", "PCID"]   # '커널'은 6번째라 빠짐

    conn = get_conn(":memory:")
    for tag_list in (["OS", "스레드"], ["OS"]):
        svc.create_note(conn, {"title": "t", "body": "b", "author": "a", "category": "til", "tags": tag_list},
                        index=False)
    assert polish.existing_tags(conn) == ["OS", "스레드"]   # 많이 쓰인 순

    reply = {"titles": [" 문맥 교환 비용 정리 ", "", "프로세스와 스레드", "스레드 전환", "넷째"],
             "body": "## 문맥 교환\n- 정리된 본문", "tags": ["os", "문맥 교환"],
             "suggestions": ["실제 측정 수치를 더 적어 보면 좋겠다"], "changes": ["소제목 추가"]}
    with patch.object(llm, "generate_json", return_value=(reply, "gemini-3.8-flash")) as gen:
        r = tools.call(conn, "polish_draft", {"title": " 초안 ", "body": " 문맥 교환이 헷갈린다 ", "category": "til"},
                       "agent")
    system, prompt, schema = gen.call_args.args
    assert "OS, 스레드" in prompt and "카테고리: TIL" in prompt and "제목: 초안\n\n문맥 교환이 헷갈린다" in prompt
    assert "더하지 않는다" in system and schema is polish.SCHEMA
    assert r["titles"] == ["문맥 교환 비용 정리", "프로세스와 스레드", "스레드 전환"]   # 빈 후보 빼고 3개
    assert r["tags"] == ["OS", "문맥 교환"] and r["new_tags"] == ["문맥 교환"]
    assert r["suggestions"] and r["model"] == "gemini-3.8-flash" and r["body"].startswith("## 문맥 교환")

    # LLM이 빈 본문을 주면 원문을 지킨다
    with patch.object(llm, "generate_json", return_value=({**reply, "body": "  "}, "m")):
        assert tools.call(conn, "polish_draft", {"body": "원문"}, "mcp")["body"] == "원문"

    # 2. 입력 검증 (detect_duplicate와 같은 규칙)과 Gemini 오류
    for args, field in [({"body": ""}, "body"), ({"body": "b", "title": 1}, "title"),
                        ({"body": "b", "category": "blog"}, "category")]:
        assert tools.call(conn, "polish_draft", args, "agent")["error"]["field"] == field, args
    busy = errors.ServerError(503, {"error": {"code": 503, "message": "x", "status": "UNAVAILABLE"}})
    with patch.object(llm, "generate_json", side_effect=busy):
        assert tools.call(conn, "polish_draft", {"body": "b"}, "agent")["error"]["code"] == "EXTERNAL_API_UNAVAILABLE"
    conn.close()


if __name__ == "__main__":
    test_all()
    print("ok")
