"""초안과 비슷한 기존 노트 찾기 (D20 detect_duplicate).

흐름: 초안을 저장할 때와 같은 chunker로 나눔(D6) → 문서 방식(RETRIEVAL_DOCUMENT)으로 한 번에 임베딩
→ 저장된 모든 chunk와 코사인 유사도 → 노트별 최고 점수 → 기준 이상인 노트 3개에 "거의 같음"/"비슷한 주제" 표시.

검색(rag/search.py)과 달리 질문 방식으로 임베딩하지 않는 이유: 질문 방식은 "답이 될 문서"를 찾는 용도라
본문을 그대로 복사한 초안(0.815)이 짧은 질문(0.864)보다 낮게 나왔다. 문서끼리 비교해야 복사본이 0.99로 올라온다 (D20 측정).
"""
from rag import embedding
from rag.chunker import build_chunks
from rag.search import cosine_scores, load_chunks

SAME_SCORE = 0.95      # D20: 이 이상이면 "거의 같음". 초안 4개로 잡은 임시값, 초안 세트로 확정
SIMILAR_SCORE = 0.88   # D20: 이 이상이면 "비슷한 주제". 이보다 낮으면 결과에서 뺀다 (게시판에 없는 주제도 0.82까지 나옴)
TOP_N = 3              # D20: 돌려줄 노트 수
MATCH_CHARS = 200      # matched_text 최대 길이


def level(score):
    if score >= SAME_SCORE:
        return "거의 같음"
    return "비슷한 주제" if score >= SIMILAR_SCORE else None


def find_similar(conn, title, body, category=None, n=TOP_N):
    """초안 → [{id, title, score, level, comment_id, matched_text}, ...] 점수 높은 순, 최대 n개.
    comment_id가 있으면 그 노트의 댓글과 겹친 것이다. matched_text는 겹친 기존 chunk(머리말 제외)의 앞부분."""
    rows, matrix = load_chunks(conn)
    if not rows:
        return []
    draft = {"title": title, "body": body, "category": category, "tags": [], "comments": []}
    pieces = build_chunks(draft)
    vectors = embedding.embed_documents([p["text"] for p in pieces])   # 소제목 수만큼, 요청은 한 번

    best = {}   # note_id → (점수, 저장된 chunk 행)
    for vector in vectors:
        for row, score in zip(rows, cosine_scores(matrix, vector)):
            if score > best.get(row["note_id"], (-1.0, None))[0]:
                best[row["note_id"]] = (float(score), row)

    results = []
    for note_id, (score, row) in sorted(best.items(), key=lambda item: -item[1][0]):
        if level(score) is None or len(results) == n:
            break
        text = row["text"].split("\n", 1)[-1]   # 첫 줄은 머리말(카테고리·제목·태그)이라 뺀다
        if len(text) > MATCH_CHARS:
            text = text[:MATCH_CHARS] + "…"
        results.append({"id": note_id, "title": row["title"], "score": round(score, 4), "level": level(score),
                        "comment_id": row["comment_id"], "matched_text": text})
    return results
