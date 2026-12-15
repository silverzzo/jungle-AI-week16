"""RAG 질의응답 흐름 (D19): 임계값 차단, 인용 추출, Gemini 오류 변환, /api/rag/ask.
검색·LLM은 가짜로 바꾼다 (실제 API 호출 없음). 실행: python tests/test_rag.py"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import httpx2
from google.genai import errors

from app import app
from rag import answer, llm, search as search_mod
from services.notes import ServiceError


def hit(note_id, score, comment_id=None):
    return {"chunk_id": note_id * 10, "note_id": note_id, "comment_id": comment_id,
            "title": f"노트{note_id}", "text": f"[TIL] 노트{note_id} | 태그: x\n내용", "score": score}


def code_of(fn, *args):
    try:
        fn(*args)
    except ServiceError as e:
        return e.code, e.field
    return None


def test_all():
    hits = [hit(39, 0.80), hit(33, 0.79, comment_id=5), hit(33, 0.75), hit(12, 0.71)]

    # 1. 1위 점수가 임계값 미만이면 LLM을 부르지 않는다
    with patch.object(search_mod, "search", return_value=[hit(28, 0.64)]), \
         patch.object(llm, "generate_json") as gen:
        r = answer.ask(None, "파이썬 크롤링?")
    gen.assert_not_called()
    assert r["insufficient"] and r["sources"] == [] and r["retrieved"][0]["score"] == 0.64 and r["model"] is None
    with patch.object(search_mod, "search", return_value=[]):
        assert answer.ask(None, "아무거나")["insufficient"]              # 인덱스가 비어도 근거 부족

    # 2. 넘으면 LLM 호출. 인용은 등장 순서, 중복 없음, 검색 안 된 번호(99)는 버림
    reply = {"answer": "비싸다 [노트 33]. 이유 [노트 39], 다시 [노트 33], 없는 [노트 99]", "insufficient": False}
    with patch.object(search_mod, "search", return_value=hits), \
         patch.object(llm, "generate_json", return_value=(reply, "m")) as gen:
        r = answer.ask(None, "  스레드 전환 비용?  ")
    prompt = gen.call_args.args[1]
    assert "[노트 33] (댓글)" in prompt and prompt.endswith("질문: 스레드 전환 비용?")   # 근거·질문이 프롬프트에
    assert r["sources"] == [{"id": 33, "title": "노트33"}, {"id": 39, "title": "노트39"}]
    assert len(r["retrieved"]) == 4 and r["insufficient"] is False and r["model"] == "m"

    # 묶어 쓴 인용도 풀어서 모두 잡는다 (실제 Gemini 응답에서 나온 형식)
    assert answer.split_grouped("이유 [노트 32, 노트 33, 39].") == "이유 [노트 32][노트 33][노트 39]."
    with patch.object(search_mod, "search", return_value=hits), \
         patch.object(llm, "generate_json", return_value=({"answer": "x [노트 39, 노트 12]", "insufficient": False}, "m")):
        r = answer.ask(None, "q")
    assert [s["id"] for s in r["sources"]] == [39, 12] and r["answer"] == "x [노트 39][노트 12]"

    # LLM이 근거 부족이라고 하면 그대로 전달
    with patch.object(search_mod, "search", return_value=hits), \
         patch.object(llm, "generate_json", return_value=({"answer": "수치가 없습니다", "insufficient": True}, "m")):
        assert answer.ask(None, "전환 비용이 몇 마이크로초?")["insufficient"] is True

    # 3. 입력 검증
    assert code_of(answer.ask, None, "   ") == ("VALIDATION_ERROR", "question")
    assert code_of(answer.ask, None, None) == ("VALIDATION_ERROR", "question")

    # 4. Gemini 오류 → 429·503은 UNAVAILABLE, 그 외는 ERROR (질문 임베딩·LLM 모두)
    def api_error(code):
        cls = errors.ClientError if code < 500 else errors.ServerError
        return cls(code, {"error": {"code": code, "message": "x", "status": "X"}})
    for code, expected in [(429, "EXTERNAL_API_UNAVAILABLE"), (503, "EXTERNAL_API_UNAVAILABLE"),
                           (400, "EXTERNAL_API_ERROR"), (500, "EXTERNAL_API_ERROR")]:
        with patch.object(search_mod, "search", side_effect=api_error(code)):
            assert code_of(answer.ask, None, "q") == (expected, None), code
        with patch.object(search_mod, "search", return_value=hits), \
             patch.object(llm, "generate_json", side_effect=api_error(code)):
            assert code_of(answer.ask, None, "q") == (expected, None), code
    # 응답 자체가 없는 경우(연결 실패·시간 초과)도 다시 하면 될 수 있으므로 UNAVAILABLE
    for exc in [httpx2.ConnectError("down"), httpx2.ReadTimeout("slow")]:
        with patch.object(search_mod, "search", side_effect=exc):
            assert code_of(answer.ask, None, "q") == ("EXTERNAL_API_UNAVAILABLE", None), exc
        with patch.object(search_mod, "search", return_value=hits), \
             patch.object(llm, "generate_json", side_effect=exc):
            assert code_of(answer.ask, None, "q") == ("EXTERNAL_API_UNAVAILABLE", None), exc

    # 5. API: 응답 모양, 400, 503·502 상태코드
    with tempfile.TemporaryDirectory() as tmp:
        app.config["DB_PATH"] = Path(tmp) / "t.db"
        c = app.test_client()
        with patch.object(search_mod, "search", return_value=hits), \
             patch.object(llm, "generate_json", return_value=(reply, "m")):
            r = c.post("/api/rag/ask", json={"question": "q"})
        assert r.status_code == 200 and set(r.json) == {"answer", "insufficient", "sources", "retrieved", "model"}
        r = c.post("/api/rag/ask", json={"question": ""})
        assert r.status_code == 400 and r.json["error"]["field"] == "question"
        assert c.post("/api/rag/ask", data="x", content_type="text/plain").status_code == 400
        for code, status in [(429, 503), (403, 502)]:
            with patch.object(search_mod, "search", side_effect=api_error(code)):
                r = c.post("/api/rag/ask", json={"question": "q"})
            assert r.status_code == status and r.json["error"]["code"].startswith("EXTERNAL_API_")

    # 6. 대체 모델: 기본 모델이 429·503이면 대체 모델로 한 번 더, 그 외 오류나 측정 모드(FALLBACK_MODEL=None)면 넘기지 않음
    def fake(fail):
        calls = []
        def gen(model, *args):
            calls.append(model)
            if model in fail:
                raise fail[model]
            return {"answer": model}
        return gen, calls
    for primary_error, expected in [(api_error(503), [llm.CHAT_MODEL, llm.FALLBACK_MODEL]),
                                    (api_error(429), [llm.CHAT_MODEL, llm.FALLBACK_MODEL])]:
        gen, calls = fake({llm.CHAT_MODEL: primary_error})
        with patch.object(llm, "_generate", gen):
            assert llm.generate_json("s", "p", {}) == ({"answer": llm.FALLBACK_MODEL}, llm.FALLBACK_MODEL)
        assert calls == expected
    gen, calls = fake({})
    with patch.object(llm, "_generate", gen):
        assert llm.generate_json("s", "p", {})[1] == llm.CHAT_MODEL and calls == [llm.CHAT_MODEL]
    for fail, fallback_model in [({llm.CHAT_MODEL: api_error(400)}, llm.FALLBACK_MODEL),          # 영구 오류는 넘기지 않음
                                 ({llm.CHAT_MODEL: api_error(503)}, None),                        # 측정 모드
                                 ({llm.CHAT_MODEL: api_error(503), llm.FALLBACK_MODEL: api_error(503)}, llm.FALLBACK_MODEL)]:
        gen, calls = fake(fail)
        with patch.object(llm, "_generate", gen), patch.object(llm, "FALLBACK_MODEL", fallback_model):
            try:
                llm.generate_json("s", "p", {})
                raise AssertionError("오류가 올라와야 함")
            except errors.APIError:
                pass
    # 시간 초과(30초)도 대체 모델로 한 번 더, 둘 다 넘으면 503 (2026-12-16)
    timeout = httpx2.ReadTimeout("timed out")
    gen, calls = fake({llm.CHAT_MODEL: timeout})
    with patch.object(llm, "_generate", gen):
        assert llm.generate_json("s", "p", {})[1] == llm.FALLBACK_MODEL and calls == [llm.CHAT_MODEL, llm.FALLBACK_MODEL]
    with patch.object(search_mod, "search", return_value=hits), \
         patch.object(llm, "_generate", fake({llm.CHAT_MODEL: timeout, llm.FALLBACK_MODEL: timeout})[0]):
        assert code_of(answer.ask, None, "q") == ("EXTERNAL_API_UNAVAILABLE", None)
    assert llm.TIMEOUT_MS == 30_000
    # 둘 다 실패하면 API는 503
    with patch.object(search_mod, "search", return_value=hits), \
         patch.object(llm, "_generate", fake({llm.CHAT_MODEL: api_error(503), llm.FALLBACK_MODEL: api_error(503)})[0]):
        assert code_of(answer.ask, None, "q") == ("EXTERNAL_API_UNAVAILABLE", None)


if __name__ == "__main__":
    test_all()
    print("ok")
