"""노트 → chunk → 임베딩 → chunks 테이블 흐름 (D2, D3, D6). 임베딩 API는 가짜로 바꾼다.
실행: python tests/test_index.py"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn
from rag import embedding, index
from rag.chunker import build_chunks
from services.notes import create_comment, create_note, get_note


def fake_embed(texts):
    return np.arange(len(texts) * embedding.EMBED_DIM, dtype=np.float32).reshape(len(texts), -1)


def rows(conn, nid):
    return conn.execute("SELECT * FROM chunks WHERE note_id = ? ORDER BY chunk_index", (nid,)).fetchall()


def test_all():
    conn = get_conn(":memory:")
    n = create_note(conn, {"title": "t", "body": "## A\n가\n## B\n나", "author": "a",
                           "category": "til", "tags": ["OS"]}, index=False)
    assert rows(conn, n["id"]) == []                       # index=False면 API를 부르지 않음

    with patch.object(embedding, "embed_documents", side_effect=fake_embed):
        create_comment(conn, n["id"], {"author": "b", "body": "보충"})   # 저장 → 노트 전체 재임베딩
        saved = rows(conn, n["id"])
        expected = build_chunks(get_note(conn, n["id"]))
        assert [r["text"] for r in saved] == [c["text"] for c in expected]
        assert [r["comment_id"] is None for r in saved] == [True, True, False]
        assert all(r["model"] == embedding.MODEL_TAG for r in saved)
        vec = np.frombuffer(saved[1]["embedding"], dtype=np.float32)    # D3: BLOB ↔ numpy 왕복
        assert vec.shape == (embedding.EMBED_DIM,) and np.array_equal(vec, fake_embed(["x", "y"])[1])

        assert index.index_note(conn, n["id"]) == 3 and len(rows(conn, n["id"])) == 3   # 다시 해도 중복 없음

    # API 실패: 예외가 밖으로 안 나가고, 이전 chunk는 그대로, 로그에 한 줄 (D2)
    with tempfile.TemporaryDirectory() as tmp, \
         patch.object(embedding, "embed_documents", side_effect=RuntimeError("quota")), \
         patch.object(index, "LOG_PATH", Path(tmp) / "embedding.log"):
        create_comment(conn, n["id"], {"author": "c", "body": "실패해도 저장"})
        assert len(rows(conn, n["id"])) == 3
        assert "note=1 RuntimeError: quota" in (Path(tmp) / "embedding.log").read_text(encoding="utf-8")
    assert len(get_note(conn, n["id"])["comments"]) == 2   # 댓글 저장은 성공


if __name__ == "__main__":
    test_all()
    print("ok")
