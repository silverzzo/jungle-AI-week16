"""벡터 검색 (D3: SQLite + numpy로 직접). 질문과 모든 chunk의 코사인 유사도를 계산해 상위 k개를 돌려준다.

점수를 함께 돌려주는 이유: Day 3의 "근거 부족" 판단(임계값)과 답변의 출처 표시에 쓴다.
"""
import numpy as np

from rag import embedding

TOP_K = 5   # 기본값. Day 3에 답변 품질을 보며 정한다


def cosine_scores(matrix, vector):
    """행렬의 각 행과 벡터의 코사인 유사도. 1에 가까울수록 의미가 비슷하다.
    3072차원은 이미 길이가 1이지만, 768 등으로 줄이면 아니므로(001 모델) 항상 직접 나눠 준다."""
    norms = np.linalg.norm(matrix, axis=1) * np.linalg.norm(vector)
    return matrix @ vector / np.where(norms == 0, 1, norms)


def load_chunks(conn):
    """저장된 chunk 행과 벡터 행렬 (행 순서가 같다). chunk가 없으면 ([], None).
    지금 쓰는 모델(MODEL_TAG)로 만든 chunk만 읽는다: 다른 모델·차원 벡터는 비교 자체가 무의미하다.
    검색(search)과 중복 찾기(rag/duplicate.py)가 같이 쓴다."""
    rows = conn.execute(
        "SELECT c.id, c.note_id, c.comment_id, c.text, c.embedding, n.title"
        " FROM chunks c JOIN notes n ON n.id = c.note_id WHERE c.model = ?",
        (embedding.MODEL_TAG,),
    ).fetchall()
    if not rows:
        return [], None
    # shortcut: 호출마다 모든 chunk를 읽어 계산한다. 수백 개라 충분히 빠르고, 수만 개가 되면 메모리 캐시나 벡터 DB를 검토
    return rows, np.stack([np.frombuffer(r["embedding"], dtype=np.float32) for r in rows])


def search(conn, query, k=TOP_K):
    """질문 → [{chunk_id, note_id, comment_id, title, text, score}, ...] 점수 높은 순, 최대 k개."""
    rows, matrix = load_chunks(conn)
    if not rows:
        return []
    scores = cosine_scores(matrix, embedding.embed_query(query))
    top = np.argsort(-scores)[:k]
    return [{"chunk_id": rows[i]["id"], "note_id": rows[i]["note_id"], "comment_id": rows[i]["comment_id"],
             "title": rows[i]["title"], "text": rows[i]["text"], "score": round(float(scores[i]), 4)}
            for i in top]
