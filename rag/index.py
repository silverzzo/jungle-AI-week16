"""노트 하나를 chunk로 나눠 임베딩하고 chunks 테이블에 저장한다 (D2, D3, D6)."""
from pathlib import Path

from rag import embedding
from rag.chunker import build_chunks
from services.notes import get_note, now

LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "embedding.log"


def index_note(conn, note_id):
    """노트 단위로 다시 만든다. 순서가 중요하다:
    1) API로 임베딩을 먼저 받고  2) 성공했을 때만 한 트랜잭션에서 이전 chunk를 지우고 새로 넣는다.
    그래서 API가 실패하면 DB는 건드리지 않아 이전 chunk가 그대로 남는다 (D2)."""
    chunks = build_chunks(get_note(conn, note_id))
    vectors = embedding.embed_documents([c["text"] for c in chunks])
    ts = now()
    with conn:
        conn.execute("DELETE FROM chunks WHERE note_id = ?", (note_id,))
        conn.executemany(
            "INSERT INTO chunks (note_id, comment_id, chunk_index, text, embedding, model, embedded_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            [(note_id, c["comment_id"], c["chunk_index"], c["text"], v.tobytes(), embedding.MODEL_TAG, ts)
             for c, v in zip(chunks, vectors)],
        )
    return len(chunks)


def log_failure(note_id, error):
    """D2: 실패는 응답에 드러내지 않고 한 줄만 남긴다 (시연 전에 build_index.py를 돌릴지 판단용)."""
    LOG_PATH.parent.mkdir(exist_ok=True)
    with LOG_PATH.open("a", encoding="utf-8") as f:
        f.write(f"{now()} note={note_id} {type(error).__name__}: {error}\n")


def try_index_note(conn, note_id):
    """저장 직후 호출용. 실패해도 예외를 밖으로 내보내지 않는다: 글 저장은 이미 성공했기 때문 (D2)."""
    try:
        return index_note(conn, note_id)
    except Exception as e:
        log_failure(note_id, e)
        return None
