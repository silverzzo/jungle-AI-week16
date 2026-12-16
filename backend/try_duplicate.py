"""실험: detect_duplicate에서 작성 중인 글을 벡터 1개로 비교할지, 조각마다 비교할지 정한다.

A    제목 + 본문 앞 2,000자를 벡터 1개로 만들어 저장된 조각과 비교. 글 점수 = 가장 높은 조각 점수
B최고 작성 중인 글을 조각으로 나눠 비교. 글 점수 = 조각별 점수 중 최고
B평균 같은 조각 비교. 글 점수 = 작성 중인 글의 조각마다 그 글에서 받은 최고 점수의 평균

python try_duplicate.py        Gemini에 보낼 개수만 센다 (호출 없음)
python try_duplicate.py --run  실제로 embedding하고 결과를 출력한다
벡터는 data/duplicate_vectors.json에 저장하므로 다시 실행하면 처음 보는 글만 호출한다.
"""
import json
import sys
from pathlib import Path

import numpy as np

from chunks import IMAGE, body_chunks
from db import db
from duplicate_examples import EXAMPLES, FULL, NONE, PARTIAL
from embed import EMBEDDING, as_document
from llm import embed

CACHE = Path(__file__).parent / "data" / "duplicate_vectors.json"
HEAD = 2000  # 방법 A가 보는 본문 글자 수
TOP = 3


def texts_of(example):
    """(A에 보낼 문서, B에 보낼 문서들)"""
    post = example | {"tags": []}  # 작성 중인 글에는 아직 태그가 없다고 본다
    whole = as_document(f"{post['title']}\n{IMAGE.sub('', post['body'])[:HEAD]}")
    return whole, [as_document(c) for c in body_chunks(post)]


def vectors(texts, cache, run):
    key = lambda t: f"{EMBEDDING['model']}/{EMBEDDING['dim']}/{t}"
    missing = [t for t in dict.fromkeys(texts) if key(t) not in cache]
    if missing and run:
        for t, v in zip(missing, embed(missing), strict=True):  # 글 하나의 문서를 한 요청으로 보낸다
            cache[key(t)] = v
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    return len(missing), [cache.get(key(t)) for t in texts]


def post_scores(draft, stored, owners, pids):
    """draft (d, dim)와 저장된 조각 stored (n, dim)를 비교한다.
    owners[i]는 조각 i가 속한 글의 위치(pids 기준). → {post_id: 작성 글 조각마다 그 글에서 받은 최고 점수 (d,)}"""
    scores = np.array(draft) @ stored.T  # 벡터 길이가 1이라 곱이 코사인 유사도다
    return {pid: scores[:, owners == i].max(axis=1) for i, pid in enumerate(pids)}


def rank(score_of):
    return sorted(score_of.items(), key=lambda kv: -kv[1])


if __name__ == "__main__":
    run = "--run" in sys.argv
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}

    jobs = [texts_of(e) for e in EXAMPLES]
    missing = [vectors([a, *b], cache, run=False)[0] for a, b in jobs]
    print(f"Gemini에 보낼 문서 {sum(missing)}개, 요청 {sum(n > 0 for n in missing)}회")
    if not run:
        print("실제로 실행하려면 --run을 붙인다")
        sys.exit()

    same_model = {f"embedding.{k}": v for k, v in EMBEDDING.items()}
    posts = {p["_id"]: p for p in db.posts.find(same_model, {"title": 1, "source_url": 1})}
    chunks = list(db.chunks.find({"post_id": {"$in": list(posts)}}, {"post_id": 1, "vector": 1}))
    stored = np.array([c["vector"] for c in chunks])
    pids = list(dict.fromkeys(c["post_id"] for c in chunks))
    owners = np.array([pids.index(c["post_id"]) for c in chunks])
    number = {pid: int(p.get("source_url", "/0").rsplit("/", 1)[-1] or 0) for pid, p in posts.items()}

    results = {m: [] for m in ("A", "B최고", "B평균")}
    for example, (whole, parts) in zip(EXAMPLES, jobs):
        _, vecs = vectors([whole, *parts], cache, run=True)
        a = post_scores([vecs[0]], stored, owners, pids)
        b = post_scores(vecs[1:], stored, owners, pids)
        methods = {"A": {p: s[0] for p, s in a.items()},
                   "B최고": {p: s.max() for p, s in b.items()},
                   "B평균": {p: s.mean() for p, s in b.items()}}
        print(f"\n[{example['kind']}] {example['title']}  (정답: {example['answer'] or '없음'})")
        for name, score_of in methods.items():
            ranked = rank(score_of)
            place = next((i for i, (p, _) in enumerate(ranked, 1) if number[p] == example["answer"]), None)
            top = "  ".join(f"{number[p]}:{s:.3f}" for p, s in ranked[:TOP])
            print(f"  {name:4} 정답 순위 {place or '-':>2}  상위 {top}")
            results[name].append((example, place, ranked[0][1], score_of))

    print("\n=== 요약 ===")
    for name, rows in results.items():
        full = [place == 1 for e, place, *_ in rows if e["kind"] == FULL]
        part = [place is not None and place <= TOP for e, place, *_ in rows if e["kind"] == PARTIAL]
        dup = [s[next(p for p in s if number[p] == e["answer"])] for e, _, _, s in rows if e["kind"] != NONE]
        none = [top for e, _, top, _ in rows if e["kind"] == NONE]
        print(f"{name:4} 전체 중복 1등 {sum(full)}/{len(full)}  부분 중복 상위 {TOP} {sum(part)}/{len(part)}"
              f"  정답 글 점수 {min(dup):.3f}~{max(dup):.3f}  중복 아님 1등 점수 {min(none):.3f}~{max(none):.3f}")
