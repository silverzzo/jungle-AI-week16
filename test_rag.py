"""
RAG 테스트: 질문 5개를 돌려서 카테고리 선택, 검색 결과(top-5), LLM 판정, 답변을 확인한다.

실행:  python test_rag.py
결과:  화면 출력 + test_results.md 파일 (README 에 붙여 넣기용)

각 질문에 "이 글이 근거로 쓰여야 정답"인 제목(expected)을 적어두고,
카테고리 → 점수 기준 → LLM 판정을 모두 통과해서 최종 근거(sources)에 들어갔는지 ✅/❌ 로 표시한다.
expected 가 빈 리스트인 질문은 "게시판에 없는 내용"이라 근거가 하나도 없어야 정답.
excluded 에 적은 글은 근거(sources)에 들어가면 안 된다.

무료 등급 호출량: 질문 하나당 임베딩 2번 + 채팅 최대 2번(판정, 답변).
"""
import time

import rag

TESTS = [
    {"question": "RAG에서 chunk 크기랑 overlap은 어떻게 정해?",
     "expected": ["RAG에서 chunk size는 어떻게 정하나요?"]},
    {"question": "따로 벡터 DB 안 쓰고 몽고DB로 임베딩 검색해도 돼?",
     "expected": ["벡터 DB 없이 MongoDB만으로 RAG가 가능한가요?"]},
    {"question": "에이전트가 같은 툴을 계속 반복해서 부르는데 어떻게 막아?",
     "expected": ["Agent가 같은 도구를 무한 반복 호출해요"]},
    {"question": "프로세스랑 스레드 차이 설명해줘",
     # 비슷한 글이 2개인데, 하나는 답(댓글)이 있고 하나는 질문만 있는 글
     # → 답이 있는 글만 근거로 쓰고, 답 없는 글은 LLM 판정에서 빠져야 정답
     "expected": ["프로세스와 스레드의 차이가 뭔가요?"],
     "excluded": ["스레드랑 프로세스는 정확히 뭐가 다른가요?"]},
    {"question": "쿠버네티스에 서비스 배포하는 방법 알려줘",  # 게시판에 없는 내용
     "expected": []},
]


def run():
    lines = ["# RAG 테스트 결과", "",
             f"- 임베딩: `{rag.EMBED_MODEL}` / 답변: `{rag.CHAT_MODEL}` / 기준 점수: {rag.MIN_SCORE}"
             f" / 카테고리 {rag.N_CLUSTERS}개 중 {rag.N_PROBE}개 검색", ""]
    passed = 0

    for n, t in enumerate(TESTS, 1):
        q, expected, excluded = t["question"], t["expected"], t.get("excluded", [])
        top5 = rag.search(q, k=5, min_score=0)    # 거르기 전 상위 5개 (고른 카테고리 안에서)
        result = rag.answer(q)                    # 카테고리 → 점수 기준 → LLM 판정 → 답변
        used = [s["title"] for s in result["sources"]]
        ok = all(e in used for e in expected) if expected else not used
        ok = ok and not any(x in used for x in excluded)  # 빠져야 할 글이 근거에 들어가면 실패
        passed += ok
        verdict = {c["title"]: c for c in result["checked"]}

        clusters = ", ".join(f"[{p['cluster_id']}] {p['score']:.3f}" for p in result["clusters"])
        lines += [f"## {n}. {q} {'✅' if ok else '❌'}", "",
                  f"기대한 글: {', '.join(expected) if expected else '(없음: 게시판에 없는 내용)'}", "",
                  *([f"빠져야 할 글: {', '.join(excluded)}", ""] if excluded else []),
                  f"고른 카테고리: {clusters}", "",
                  "| 순위 | 점수 | 제목 | 점수 기준 | LLM 판정 | 이유 |", "|---|---|---|---|---|---|"]
        for i, h in enumerate(top5, 1):
            by_score = "O" if h["score"] >= rag.MIN_SCORE else "버림"
            v = verdict.get(h["title"])
            judged = "-" if not v else ("통과" if v["passed"] else "제외")
            reason = v["reason"] if v else ""
            lines.append(f"| {i} | {h['score']:.3f} | {h['title']} | {by_score} | {judged} | {reason} |")
        lines += ["", "**답변**", "", result["answer"].strip(), ""]

        print(f"[{n}] {'PASS' if ok else 'FAIL'}  {q}")
        print(f"     카테고리: {clusters}")
        for c in result["checked"]:
            print(f"     {'통과' if c['passed'] else '제외'} {c['score']:.3f}  {c['title']}  - {c['reason']}")
        if n < len(TESTS):
            time.sleep(20)  # 무료 등급 분당 호출 제한에 걸리지 않게 질문 사이에 쉼

    lines.insert(3, f"**통과: {passed} / {len(TESTS)}**")
    lines.insert(4, "")
    with open("test_results.md", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"\n통과 {passed}/{len(TESTS)} → test_results.md 에 저장했습니다.")


if __name__ == "__main__":
    run()
