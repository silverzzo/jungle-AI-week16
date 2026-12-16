"""질문과 의미가 가까운 글 조각을 찾는다."""
import numpy as np

from db import db
from embed import EMBEDDING
from llm import embed

TOP_K = 5


def embed_question(question):
    # gemini-embedding-2가 검색 질문에 권장하는 형식. 글 조각의 형식은 embed.as_document에 있다
    return embed([f"task: search result | query: {question}"])[0]


def top_chunks(question_vector, k=TOP_K):
    return rank_chunks([question_vector])[:k]


def rank_chunks(vectors):
    """저장된 조각 전부를 점수가 높은 순서로: [{post_id, kind, text, score}]
    점수는 vectors 중 가장 가까운 것과의 유사도다."""
    # 다른 모델로 만든 벡터는 차원이 같아도 비교할 수 없다
    same_model = {f"embedding.{key}": value for key, value in EMBEDDING.items()}
    post_ids = db.posts.distinct("_id", same_model)
    # shortcut: 질문마다 조각을 전부 읽는다. 조각이 수만 개가 되면 벡터 인덱스로 바꾼다
    chunks = list(db.chunks.find({"post_id": {"$in": post_ids}}))
    if not chunks:
        return []
    # 이 모델의 벡터는 길이가 1이라 곱해서 더한 값이 코사인 유사도다
    scores = (np.array([c["vector"] for c in chunks]) @ np.array(vectors).T).max(axis=1)
    return [{"post_id": chunks[i]["post_id"], "kind": chunks[i]["kind"],
             "text": chunks[i]["text"], "score": float(scores[i])} for i in np.argsort(-scores)]
