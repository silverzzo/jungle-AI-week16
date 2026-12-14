"""임계값·top-k 측정용 질문 세트 (D19). 검색 점수만 재고 LLM은 부르지 않는다 (질문마다 임베딩 1번).
같은 세트를 768차원 비교, chunk 크기 조정에도 다시 쓴다. 실행: python scripts/eval_search.py > 결과.md"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn
from rag.answer import SCORE_THRESHOLD, TOP_K
from rag.embedding import MODEL_TAG
from rag.search import search

# (질문, 종류, 정답 노트 id). 종류: 관련 / 없음 / 경계(관련 노트는 있지만 필요한 정보가 없음)
QUESTIONS = [
    ("스레드 전환이 프로세스 전환보다 왜 싸?", "관련", {32, 33, 39}),
    ("커피챗에서 이력서 관련 조언 뭐였지?", "관련", {8}),
    ("free 후에 포인터를 NULL로 바꾸면 double free가 막혀?", "관련", {17, 11}),
    ("핀토스 알람 클락은 어떻게 구현했어?", "관련", {19}),
    ("우선순위 기부(priority donation)가 뭐야?", "관련", {23, 20}),
    ("RAG에서 chunk 크기는 어떻게 정해?", "관련", {42, 41}),
    ("MCP 실행 흐름 정리한 노트 있어?", "관련", {43}),
    ("채용설명회 회사들이 백엔드 직군에 요구한 기술 스택은?", "관련", {27, 31, 34, 38, 45}),
    ("위상 정렬 어떻게 구현해?", "관련", {5}),
    ("페이지 교체 알고리즘 설명한 특강 메모 있어?", "관련", {26}),
    ("AI로 만든 프로젝트를 면접에서 어떻게 설명해야 해?", "관련", {44}),
    ("성과를 숫자로 보여 주라는 조언 어디서 들었지?", "관련", {34, 31, 45, 30, 7}),
    ("TLB", "관련", {22, 32, 33, 39, 46}),
    ("세마포어", "관련", {18, 20, 23, 26, 46}),
    ("이력서", "관련", {8, 30, 31, 34, 36}),
    ("소켓", "관련", {28, 29, 46}),
    ("PCID", "관련", {39, 32}),
    ("데드락", "관련", {18}),
    ("파이썬 웹 크롤링 라이브러리 추천해 줘", "없음", set()),
    ("리액트 네이티브로 앱 스토어에 배포하는 법", "없음", set()),
    ("오늘 서울 날씨 어때?", "없음", set()),
    ("김치찌개 맛있게 끓이는 법", "없음", set()),
    ("GraphQL 스키마 설계 방법", "없음", set()),
    ("레드블랙 트리 회전은 어떻게 해?", "없음", set()),
    ("커밋", "없음", set()),
    ("GraphQL", "없음", set()),
    ("해시", "없음", set()),
    ("B-tree", "없음", set()),
    ("스레드 문맥 교환에 정확히 몇 마이크로초 걸려?", "경계", {32, 33, 39}),
    ("쿠버네티스 파드 스케줄링 원리", "경계", {34}),
    ("스프링 부트 JPA N+1 문제 해결법", "경계", {31}),
]


def main():
    conn = get_conn()
    print(f"모델 `{MODEL_TAG}`, top-{TOP_K} chunk, 현재 임계값 {SCORE_THRESHOLD}\n")
    print("| # | 종류 | 질문 | 1위 점수 | 1위 노트 | 정답 순위 | 0.70 판정 |")
    print("|---|---|---|---|---|---|---|")
    for i, (q, kind, expected) in enumerate(QUESTIONS, 1):
        hits = search(conn, q, TOP_K)
        top = hits[0]
        notes = list(dict.fromkeys(h["note_id"] for h in hits))   # chunk 순서대로, 중복 노트 제거
        rank = next((r for r, n in enumerate(notes, 1) if n in expected), None)
        found = "-" if not expected else (f"{rank}위" if rank else "**못 찾음**")
        verdict = "통과" if top["score"] >= SCORE_THRESHOLD else "근거 부족"
        print(f"| {i} | {kind} | {q} | {top['score']:.3f} | {top['note_id']} | {found} | {verdict} |")


if __name__ == "__main__":
    main()
