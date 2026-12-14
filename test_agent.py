"""
Agent 테스트: 유형별 요청을 하나씩 실행해서 유형, 사용한 tool, 답변을 확인한다. (DB 를 바꾸지 않음)

실행
  python test_agent.py --guard     # 반복 방지 / 최대 횟수만 확인 (가짜 LLM 사용, API 호출 0번)
  python test_agent.py --stats     # 목록 통계(태그 집계, 댓글 많은 글) 계산만 확인 (API 호출 0번)
  python test_agent.py weekly mod  # 주간 리포트 / 운영자 보조만 (실제 Gemini 호출)
  python test_agent.py             # 아래 CASES 전부 (실제 Gemini 호출)
  python test_agent.py qa dup      # 이름을 골라서 일부만

무료 등급 호출량: 요청 1개에 채팅 약 3~5번 + 임베딩 0~1번. 한도(429)에 걸리면 기다렸다가 재시도하므로
전부 돌리면 몇 분 걸릴 수 있다. 하루 한도가 적으면 이름을 골라서 나눠 돌리자.
"""
import asyncio
import json
import sys
from types import SimpleNamespace

import agent
import rag

DRAFT = {"title": "프로세스 스레드 질문",
         "body": "프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다. 이 질문을 게시판에 올려도 될까요?"}
BAD_ID = "0" * 24  # 형식은 맞지만 없는 글


def commented_post_id():
    """댓글 요약 테스트용: 댓글이 가장 많은 글 하나를 고른다."""
    return str(max(rag.db.posts.find(), key=lambda p: len(p.get("comments", [])))["_id"])


# 이름: (run_agent 인자, 기대하는 유형, 꼭 써야 하는 tool 들)
CASES = {
    "qa": (lambda: {"request": "프로세스와 스레드 차이를 설명한 글을 찾아줘"}, "board_qa", {"search_posts"}),
    # 태그 목록: 해당 태그 글을 하나도 빠뜨리지 않아야 한다
    "tag": (lambda: {"request": "RAG 태그 있는 게시글 정리해줘"}, "board_qa", {"search_posts"}),
    "dup": (lambda: {"request": "'RAG에서 chunk 크기를 얼마로 해야 하나요?' 이 질문을 새 글로 올려도 될까?"},
            "duplicate_check", {"search_posts"}),
    "write": (lambda: {"request": "지금 쓰는 글에 어울리는 제목과 태그를 추천해줘", "draft": DRAFT},
              "writing_help", {"suggest_tags"}),
    "comments": (lambda: {"request": "이 게시글 댓글 흐름을 정리해줘", "post_id": commented_post_id()},
                 "comment_summary", {"get_post"}),
    "review": (lambda: {"request": "", "draft": DRAFT}, "draft_review", {"search_posts", "get_post", "suggest_tags"}),
    # 주간 리포트: "가장 많이 나온 주제" → 기간 없는 통계. 처음에 빈 인자로 search_posts 를 불러 실패했던 요청
    "top": (lambda: {"request": "게시글 중 가장 많이 나온 주제가 뭐야?"}, "weekly_report", {"search_posts"}),
    "weekly": (lambda: {"request": "이번 주 많이 나온 주제를 알려줘"}, "weekly_report", {"search_posts"}),
    # 운영자 보조: 댓글 많은 글을 골라 get_post 로 읽고 논쟁 여부를 판단
    "mod": (lambda: {"request": "논쟁이 심한 댓글이 있는지 봐줘"}, "moderation", {"search_posts", "get_post"}),
    # 실패 케이스: 없는 글 → 실패 이유([NOT_FOUND])가 최종 답변에 나와야 한다
    "fail": (lambda: {"request": "이 게시글 댓글 흐름을 정리해줘", "post_id": BAD_ID}, "comment_summary", {"get_post"}),
}


def check(label, passed):
    print(f"{'✅' if passed else '❌'} {label}")
    return passed


def run_case(name):
    make_args, want_type, want_tools = CASES[name]
    args = make_args()
    print(f"\n{'=' * 70}\n[{name}] {args['request'] or '(AI로 점검 버튼)'}\n{'=' * 70}")
    try:
        result = agent.run_agent(**args)
    except Exception as e:
        return check(f"실행 실패: {type(e).__name__}: {e}", False)
    agent.print_result(result)
    print()

    used = {t["tool"] for t in result["used_tools"]}
    ok = [check(f"유형 = {want_type}", result["type"] == want_type),
          check(f"tool 사용: {', '.join(sorted(want_tools))}", want_tools <= used)]
    if name == "review":
        ok.append(check("점검 결과(중복/제안/제목/태그)를 읽음", bool(result["review"] and result["review"]["tags"])))
    if name == "tag":
        titles = [p["title"] for p in rag.db.posts.find({"tags": "RAG"})]
        ok.append(check(f"RAG 태그 글 {len(titles)}개가 모두 답변에 있음", all(t in result["answer"] for t in titles)))
    if name in ("top", "weekly", "mod"):
        bad = [s for s in result["steps"] if s.get("tool") == "search_posts" and not s["args"]]
        ok.append(check("search_posts 를 빈 인자로 부르지 않음", not bad))
    if name == "top":
        top_tag = top_tags()[0][0]
        ok.append(check(f"가장 많은 태그 '{top_tag}' 가 답변에 있음", top_tag.lower() in result["answer"].lower()))
    if name == "fail":
        ok.append(check("실패 이유가 최종 답변에 있음", "NOT_FOUND" in result["answer"]))
    return all(ok)


def top_tags():
    """DB 전체 글의 태그별 글 수 (많은 순). 주간 리포트 답변과 비교용."""
    counts = {}
    for p in rag.db.posts.find({}, {"tags": 1}):
        for t in set(p.get("tags", [])):
            counts[t] = counts.get(t, 0) + 1
    return sorted(counts.items(), key=lambda x: (-x[1], x[0]))


# ---------------- 목록 통계 확인 (API 호출 없음) ----------------
def run_stats():
    print("\n=== 목록 통계 (list_summary) ===")
    posts = [{"post_id": "a", "title": "A", "tags": ["RAG", "Python"], "comment_count": 1},
             {"post_id": "b", "title": "B", "tags": ["RAG"], "comment_count": 4},
             {"post_id": "c", "title": "C", "tags": ["MongoDB", "RAG", "RAG"], "comment_count": 0}]
    s = agent.list_summary(posts)
    print(json.dumps({k: v for k, v in s.items() if k != "posts"}, ensure_ascii=False))
    return all([
        check("전체 글 수 = 3", s["total"] == 3),
        check("RAG 3개가 1등 (한 글에 같은 태그가 두 번 있어도 1개로 셈)", s["tag_counts"][0] == {"tag": "RAG", "count": 3}),
        check("댓글 많은 순으로 정렬", [p["post_id"] for p in s["most_commented"]] == ["b", "a", "c"]),
        check("빈 결과도 처리", agent.list_summary([])["total"] == 0),
    ])


# ---------------- 반복 방지 확인 (가짜 LLM) ----------------
# 진짜 LLM 은 일부러 무한 반복을 시키기 어려워서, "도구만 계속 부르는 LLM"을 흉내 낸다.
# MCP 서버와 도구 실행은 진짜다. (query 없이 tag 로만 검색하므로 임베딩 API 도 안 쓴다)
async def run_with_fake_llm(make_args):
    """make_args(n): n번째 호출에서 search_posts 에 넣을 인자. 반환: 실행 과정(steps)"""
    count = 0

    async def fake_llm(messages, tools=None, tool_choice="auto"):
        nonlocal count
        if tool_choice == "none":  # 도구를 못 쓰게 했을 때만 답변한다
            return SimpleNamespace(tool_calls=None, content="답변")
        count += 1
        call = SimpleNamespace(id=f"c{count}", function=SimpleNamespace(
            name="search_posts", arguments=json.dumps(make_args(count))))
        return SimpleNamespace(tool_calls=[call], content=None, model_dump=lambda **_: {"role": "assistant"})

    real_llm, agent.ask_llm = agent.ask_llm, fake_llm
    steps = []
    try:
        async with agent.Client(agent.SERVER) as client:
            await agent.agent_loop(agent.ToolBox(client), [], steps)
    finally:
        agent.ask_llm = real_llm
    return steps


def run_guard():
    print("\n=== 반복 방지 (가짜 LLM) ===")
    same = [s["action"] for s in asyncio.run(run_with_fake_llm(lambda n: {"tag": "RAG", "k": 1}))]
    print("같은 인자로 계속 호출:", same)
    diff = [s["action"] for s in asyncio.run(run_with_fake_llm(lambda n: {"tag": "RAG", "k": n}))]
    print("인자를 바꿔 가며 호출:", diff)

    real_limit, agent.MAX_SAME_TOOL = agent.MAX_SAME_TOOL, 100  # 도구별 제한을 풀어 최대 반복 횟수만 확인
    loop = [s["action"] for s in asyncio.run(run_with_fake_llm(lambda n: {"tag": "RAG", "k": n}))]
    agent.MAX_SAME_TOOL = real_limit
    print("도구별 제한 없이 계속 호출:", loop)
    return all([
        check("같은 인자는 1번만 실행하고 답변으로 넘어감", same == ["tool", "blocked", "answer"]),
        check(f"인자가 달라도 같은 도구는 {real_limit}번까지만 실행", diff.count("tool") == real_limit and diff[-1] == "answer"),
        check(f"최대 {agent.MAX_STEPS}바퀴에서 반드시 답변으로 끝남",
              loop == ["tool"] * (agent.MAX_STEPS - 1) + ["answer"]),
    ])


if __name__ == "__main__":
    offline = {"--guard": run_guard, "--stats": run_stats}
    names = sys.argv[1:] or [*offline, *CASES]
    unknown = [n for n in names if n not in offline and n not in CASES]
    if unknown:
        sys.exit(f"없는 테스트 이름: {unknown} (가능: {' '.join(offline)} {' '.join(CASES)})")
    results = {n: offline[n]() if n in offline else run_case(n) for n in names}
    print("\n" + "=" * 70)
    for n, passed in results.items():
        check(n, passed)
    print(f"통과 {sum(results.values())}/{len(results)}")
    sys.exit(0 if all(results.values()) else 1)
