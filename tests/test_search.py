"""검색 함수: 코사인 순위, top-k, 다른 모델 벡터 제외. 임베딩 API는 가짜로 바꾼다.
실행: python tests/test_search.py"""
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn
from rag import embedding
from rag.search import cosine_scores, search
from services.notes import create_note

T = "2026-12-14T10:00:00"


def add_chunk(conn, note_id, vec, model=embedding.MODEL_TAG, text="t"):
    conn.execute("INSERT INTO chunks (note_id, chunk_index, text, embedding, model, embedded_at)"
                 " VALUES (?, 0, ?, ?, ?, ?)", (note_id, text, np.asarray(vec, dtype=np.float32).tobytes(), model, T))


def test_all():
    # 코사인: 같은 방향 1, 직각 0, 반대 -1, 길이는 상관없음, 0벡터는 0
    m = np.array([[2, 0], [0, 3], [-1, 0], [0, 0]], dtype=np.float32)
    assert np.allclose(cosine_scores(m, np.array([5, 0], dtype=np.float32)), [1, 0, -1, 0])

    conn = get_conn(":memory:")
    assert search(conn, "아무거나") == []                      # 인덱스가 비면 빈 목록 (API도 안 부름)

    nid = create_note(conn, {"title": "노트", "body": "b", "author": "a", "category": "til", "tags": ["x"]},
                      index=False)["id"]
    d = embedding.EMBED_DIM
    def unit(i):
        v = np.zeros(d); v[i] = 1; return v
    add_chunk(conn, nid, unit(0), text="정답")
    add_chunk(conn, nid, unit(0) + unit(1), text="반쯤")
    add_chunk(conn, nid, unit(1), text="무관")
    add_chunk(conn, nid, unit(0), model="other-model/768", text="다른 모델")   # 섞이면 안 됨

    with patch.object(embedding, "embed_query", return_value=unit(0).astype(np.float32)):
        hits = search(conn, "질문", k=2)
    assert [h["text"] for h in hits] == ["정답", "반쯤"]               # 점수 높은 순, k개만
    assert hits[0]["score"] == 1.0 and abs(hits[1]["score"] - 0.7071) < 1e-3
    assert hits[0]["note_id"] == nid and hits[0]["title"] == "노트" and hits[0]["comment_id"] is None

    with patch.object(embedding, "embed_query", return_value=unit(0).astype(np.float32)):
        assert "다른 모델" not in [h["text"] for h in search(conn, "질문", k=10)]


if __name__ == "__main__":
    test_all()
    print("ok")
