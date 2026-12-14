"""실험: 블로그에 답이 있는 질문과 없는 질문의 점수를 비교한다.

질문 벡터는 data/question_vectors.json에 저장하므로 Gemini는 처음 보는 질문에만 호출한다.
"""
import json
from pathlib import Path

from db import db
from embed import EMBEDDING
from search import embed_question, top_chunks

CACHE = Path(__file__).parent / "data" / "question_vectors.json"
QUESTIONS = {  # 질문: 답이 있는 블로그 글 번호 (없으면 None)
    "스레드 스케줄링은 어떻게 동작해?": 468,
    "지역 변수와 동적 할당은 뭐가 달라?": 455,
    "useEffect와 useState는 어떻게 달라?": 375,
    "스택 카나리가 뭐야?": 451,
    "재귀 함수는 어떻게 구현해?": 396,
    "LLM에서 임베딩 개념이 뭐야?": None,
    "데드락이 생기는 조건은 뭐야?": None,
    "DB 트랜잭션이 왜 필요해?": None,
    "쿠버네티스에서 파드가 뭐야?": None,
    "김치찌개는 어떻게 끓여?": None,
}


def question_vector(question):
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    key = f"{EMBEDDING['model']}/{EMBEDDING['dim']}/{question}"
    if key not in cache:
        print("(Gemini embedding 1회 호출)")
        cache[key] = embed_question(question)
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return cache[key]


if __name__ == "__main__":
    posts = {p["_id"]: p for p in db.posts.find({}, {"title": 1, "source_url": 1})}
    first_scores = {True: [], False: []}
    for question, answer in QUESTIONS.items():
        found = top_chunks(question_vector(question))
        print(f"\nQ. {question}  (정답 글: {answer or '없음'})")
        for rank, chunk in enumerate(found, 1):
            post = posts[chunk["post_id"]]
            mark = "✅" if answer and post.get("source_url", "").endswith(f"/{answer}") else "  "
            print(f"  {rank}. {chunk['score']:.3f} {mark} {chunk['text'].splitlines()[0][:70]}")
        if found:
            first_scores[answer is not None].append(found[0]["score"])
    for has_answer, scores in first_scores.items():
        if scores:
            print(f"\n답이 {'있는' if has_answer else '없는'} 질문의 1등 점수: {min(scores):.3f} ~ {max(scores):.3f}")
