"""
k-means 카테고리 검색 vs 전체 검색 속도 비교

실행:  python bench_rag.py            (기본: 질문마다 20번씩 반복)
       python bench_rag.py 50         (반복 횟수 지정)

무엇을 재나
  1부) 지금 DB(MongoDB chunks)로 실제 검색 함수 search_by_vector 를 두 방식으로 호출
       - k-means 사용 : n_probe=N_PROBE (가까운 카테고리 몇 개 안에서만 검색, 점수 낮으면 전체 검색)
       - k-means 안 씀: n_probe=0       (pick_clusters 가 빈 목록 → 바로 전체 chunk 검색)
       공정하게 비교하려고 질문 임베딩(API 호출)은 맨 처음 한 번만 하고,
       두 방식에 "같은 질문 벡터"를 넣어서 검색 시간만 잰다. 임베딩 시간은 따로 보여준다.
  2부) chunk 수가 많아지면 어떻게 되는지: DB 없이 numpy 만으로 가짜 벡터 N개를 만들어
       "전체 N개 비교" vs "카테고리 고르고 그 안만 비교" 시간을 잰다 (API 호출 없음)

API 호출: 질문 수만큼 임베딩만 (채팅 호출 없음)
"""
import statistics
import sys
import time

import numpy as np

import rag
from test_rag import TESTS

QUESTIONS = [t["question"] for t in TESTS] + [
    "새벽마다 잠을 설치는 이유가 뭐였어?",
    "학습 순서를 위상 정렬로 정하는 방법",
    "도커 컨테이너가 바로 꺼져요",
]


def ms(sec):
    return sec * 1000


def time_search(qvec, n_probe, repeat):
    """같은 질문 벡터로 search_by_vector 를 repeat 번 돌려서 (중간값 ms, 마지막 결과) 반환.
    평균 대신 중간값: 가끔 튀는 값(다른 프로그램, GC 등)에 덜 흔들린다."""
    times = []
    for _ in range(repeat):
        start = time.perf_counter()
        result = rag.search_by_vector(qvec, n_probe=n_probe)
        times.append(time.perf_counter() - start)
    return ms(statistics.median(times)), result


def part1(repeat):
    print(f"[1부] 실제 DB 검색 비교  (질문 {len(QUESTIONS)}개 × {repeat}번 반복, 중간값)")
    total_chunks = rag.db.chunks.count_documents({})
    n_clusters = rag.db.clusters.count_documents({})
    print(f"  chunk {total_chunks}개 / 카테고리 {n_clusters}개 중 {rag.N_PROBE}개 검색"
          f" / 전체 검색 전환 기준 {rag.FALLBACK_SCORE}\n")

    # 1) 질문 임베딩 (API) - 질문 하나씩 따로 재서 검색 시간과 비교
    vecs, embed_times = [], []
    for q in QUESTIONS:
        start = time.perf_counter()
        vecs.append(rag.embed([q])[0])
        embed_times.append(ms(time.perf_counter() - start))

    # 2) 워밍업: 첫 호출은 DB 연결 등으로 느리니 결과에서 뺀다
    rag.search_by_vector(vecs[0], n_probe=rag.N_PROBE)
    rag.search_by_vector(vecs[0], n_probe=0)

    print(f"  {'질문':<34} {'임베딩':>8} {'k-means':>9} {'전체':>8}  {'k-means 때 비교한 chunk':<22} 1등 같음")
    rows = []
    for q, v, e in zip(QUESTIONS, vecs, embed_times):
        # 순서 때문에 한쪽이 유리하지 않게 두 방식을 번갈아 잰다
        t_km, (hits_km, _, info) = time_search(v, rag.N_PROBE, repeat)
        t_all, (hits_all, _, _) = time_search(v, 0, repeat)
        if info["fallback"]:
            scanned = f"{info['probe_chunks']} → 전체 {info['total_chunks']} (전환)"
        else:
            scanned = f"{info['probe_chunks']}"
        top_km = hits_km[0]["post_id"] if hits_km else None
        top_all = hits_all[0]["post_id"] if hits_all else None
        same = "O" if top_km == top_all else "X"
        rows.append((e, t_km, t_all, info["fallback"]))
        print(f"  {q[:32]:<34} {e:7.0f}ms {t_km:7.2f}ms {t_all:6.2f}ms  {scanned:<22} {same}")

    e_avg = statistics.mean(r[0] for r in rows)
    km_avg = statistics.mean(r[1] for r in rows)
    all_avg = statistics.mean(r[2] for r in rows)
    fb = sum(r[3] for r in rows)
    print(f"\n  평균: 임베딩 {e_avg:.0f}ms / 검색 k-means {km_avg:.2f}ms vs 전체 {all_avg:.2f}ms"
          f"  (전체 검색으로 전환된 질문 {fb}개)")
    print(f"  → 검색 시간 차이 {all_avg - km_avg:+.2f}ms, 임베딩 시간의 약"
          f" {abs(all_avg - km_avg) / max(e_avg, 1e-9) * 100:.2f}% 수준\n")
    return len(vecs[0])


def part2(dim):
    """DB 없이 numpy 로 chunk 수(N)만 늘려 보는 실험. 카테고리 5개 중 2개만 본다고 가정.
    가짜 벡터라 검색 '결과'는 의미 없고, 비교 횟수에 따른 '시간'만 본다."""
    k, n_probe, repeat = rag.N_CLUSTERS, rag.N_PROBE, 20
    print(f"[2부] chunk 수를 늘리면?  (numpy 만, 벡터 {dim}차원, 카테고리 {k}개 중 {n_probe}개, 중간값)")
    print(f"  {'chunk 수':>9} {'전체 검색':>11} {'k-means 검색':>13} {'빨라진 배수':>10}")
    rng = np.random.default_rng(0)
    for n in [42, 1_000, 10_000, 50_000]:
        x = rng.standard_normal((n, dim), dtype=np.float32)
        x /= np.linalg.norm(x, axis=1, keepdims=True)   # 미리 정규화 (DB 에 저장해 둔 것처럼)
        labels = rng.integers(k, size=n)                 # chunk 마다 카테고리 번호 (실험용으로 무작위)
        centers = rng.standard_normal((k, dim), dtype=np.float32)
        groups = [x[labels == j] for j in range(k)]      # 카테고리별로 미리 나눠 둔 행렬
        q = rng.standard_normal(dim, dtype=np.float32)
        q /= np.linalg.norm(q)

        def full():
            return np.argsort(x @ q)[::-1][:5]

        def probe():
            picked = np.argsort(centers @ q)[::-1][:n_probe]        # 1) 가까운 카테고리 고르기
            scores = np.concatenate([groups[j] @ q for j in picked])  # 2) 그 카테고리 chunk 만 비교
            return np.argsort(scores)[::-1][:5]                       # 3) 점수 높은 순 상위 5개

        t = {}
        for name, f in [("full", full), ("probe", probe)]:
            f()
            ts = []
            for _ in range(repeat):
                s = time.perf_counter()
                f()
                ts.append(time.perf_counter() - s)
            t[name] = ms(statistics.median(ts))
        print(f"  {n:>9,} {t['full']:>9.3f}ms {t['probe']:>11.3f}ms {t['full'] / t['probe']:>9.1f}x")
        del x, groups
    print("  (카테고리 2/5 만 보면 이론상 최대 약 2.5배. 카테고리를 더 잘게 나눌수록 배수가 커진다)")


if __name__ == "__main__":
    repeat = int(sys.argv[1]) if len(sys.argv) > 1 else 20
    dim = part1(repeat)
    part2(dim)
