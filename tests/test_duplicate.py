"""detect_duplicate (D20): 노트별 최고 점수, 기준 구간 표시, 3개 제한, 입력 검증, Gemini 오류 변환.
임베딩은 가짜 3차원 벡터로 바꾼다 (실제 API 호출 없음). 실행: python tests/test_duplicate.py"""
import math
import sys
import tempfile
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from google.genai import errors

from db import get_conn
from mcp_tools import common, tools
from rag import duplicate, embedding
from services import notes as svc


def unit(cos):
    """[1, 0, 0]과의 코사인 유사도가 cos인 벡터"""
    return [cos, math.sqrt(1 - cos * cos), 0.0]


def test_all():
    with tempfile.TemporaryDirectory() as tmp, patch.object(common, "LOG_PATH", Path(tmp) / "t.jsonl"):
        run_checks()   # tool 호출 로그는 임시 폴더에 (실제 logs/를 건드리지 않음)


def run_checks():
    conn = get_conn(":memory:")
    for i in range(1, 6):
        svc.create_note(conn, {"title": f"노트{i}", "body": "b", "author": "a", "category": "til", "tags": ["t"]},
                        index=False)
    comment = svc.create_comment(conn, 3, {"author": "a", "body": "c"}, index=False)

    # 빈 인덱스: 임베딩을 부르지 않고 빈 결과
    with patch.object(embedding, "embed_documents") as embed:
        assert duplicate.find_similar(conn, "t", "b") == []
    embed.assert_not_called()

    def chunk(note_id, vector, text, comment_id=None):
        conn.execute("INSERT INTO chunks (note_id, comment_id, chunk_index, text, embedding, model, embedded_at)"
                     " VALUES (?, ?, 0, ?, ?, ?, ?)",
                     (note_id, comment_id, f"[TIL] 노트{note_id} | 태그: t\n{text}",
                      np.array(vector, dtype=np.float32).tobytes(), embedding.MODEL_TAG, datetime.now().isoformat()))
    chunk(1, unit(1.0), "같은 내용 " + "가" * 300)       # 거의 같음, matched_text는 200자로 잘림
    chunk(2, unit(0.5), "낮은 chunk")                     # 같은 노트의 낮은 chunk는 무시 (노트별 최고 점수)
    chunk(2, unit(0.90), "비슷한 본문")
    chunk(3, unit(0.89), "댓글 (a): c", comment["id"])    # 댓글과 겹침
    chunk(4, unit(0.885), "4번째라 잘림")                 # 기준은 넘지만 3개 제한
    chunk(5, unit(0.80), "기준 미만")                     # 0.88 미만은 결과에서 뺌

    draft = "## 첫 소제목\n내용\n\n## 둘째 소제목\n내용"
    fake = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, 1.0]], dtype=np.float32)   # 소제목 2개 → 벡터 2개
    with patch.object(embedding, "embed_documents", return_value=fake) as embed:
        r = tools.call(conn, "detect_duplicate", {"title": " 초안 ", "body": draft, "category": "til"}, "agent")
    texts = embed.call_args.args[0]
    assert len(texts) == 2 and texts[0].startswith("[TIL] 초안 | 태그: ")   # 저장과 같은 chunker·머리말, 요청 한 번
    assert [n["id"] for n in r["notes"]] == [1, 2, 3]
    assert [n["level"] for n in r["notes"]] == ["거의 같음", "비슷한 주제", "비슷한 주제"]
    assert r["notes"][0]["matched_text"].startswith("같은 내용") and r["notes"][0]["matched_text"].endswith("…")
    assert len(r["notes"][0]["matched_text"]) == duplicate.MATCH_CHARS + 1
    assert r["notes"][1]["matched_text"] == "비슷한 본문" and r["notes"][1]["comment_id"] is None
    assert r["notes"][2]["comment_id"] == comment["id"]
    assert r["criteria"] == {"거의 같음": 0.95, "비슷한 주제": 0.88}

    # 카테고리가 없으면 머리말에서 그 부분만 빠진다
    with patch.object(embedding, "embed_documents", return_value=fake[:1]) as embed:
        tools.call(conn, "detect_duplicate", {"title": "초안", "body": "짧은 초안"}, "mcp")
    assert embed.call_args.args[0] == ["초안 | 태그: \n짧은 초안"]

    # 입력 검증과 Gemini 오류
    for args, field in [({"body": "  "}, "body"), ({"body": 3}, "body"), ({"body": "b", "title": 3}, "title"),
                        ({"body": "b", "category": "blog"}, "category")]:
        assert tools.call(conn, "detect_duplicate", args, "agent")["error"]["field"] == field, args
    busy = errors.ServerError(503, {"error": {"code": 503, "message": "x", "status": "UNAVAILABLE"}})
    with patch.object(embedding, "embed_documents", side_effect=busy):
        assert tools.call(conn, "detect_duplicate", {"body": "b"}, "agent")["error"]["code"] == \
            "EXTERNAL_API_UNAVAILABLE"
    conn.close()


if __name__ == "__main__":
    test_all()
    print("ok")
