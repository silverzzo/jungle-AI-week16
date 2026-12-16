"""
Agent 테스트: 유형별 요청을 하나씩 실행해서 유형, 사용한 tool, 답변을 확인한다. (DB 를 바꾸지 않음)

실행
  python test_agent.py --guard     # 반복 방지 / 최대 횟수만 확인 (가짜 LLM 사용, API 호출 0번)
  python test_agent.py --retry     # 결과 검사 → 1번 재시도 → 포기 확인 (가짜 LLM 사용, API 호출 0번)
  python test_agent.py --scope     # 거절 + 질문 답변은 RAG 직접 + 유형별 도구 제한 확인 (가짜 LLM 사용, API 호출 0번)
  python test_agent.py --stats     # 목록 모드 글 수 계산만 확인 (API 호출 0번)
  python test_agent.py             # 아래 CASES 전부 (실제 Gemini 호출)
  python test_agent.py qa dup      # 이름을 골라서 일부만
  python test_agent.py comments comments_title write tags_post   # MCP 도구별 (get_post / search_posts / suggest_tags)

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
    # 게시판 질문 답변: MCP 도구 없이 AI 도우미와 같은 rag.answer() 로 처리
    "qa": (lambda: {"request": "프로세스와 스레드 차이를 설명한 글을 찾아줘"}, "board_qa", set()),
    # 짧은 개념 질문도 지원하지 않는 요청이 아니라 질문 답변(RAG)이어야 한다 (예전에 unsupported 로 잘못 분류됨)
    "concept": (lambda: {"request": "프로세스가 뭐야?"}, "board_qa", set()),
    "dup": (lambda: {"request": "'RAG에서 chunk 크기를 얼마로 해야 하나요?' 이 질문을 새 글로 올려도 될까?"},
            "duplicate_check", {"detect_duplicate"}),
    "write": (lambda: {"request": "지금 쓰는 글에 어울리는 제목과 태그를 추천해줘", "draft": DRAFT},
              "writing_help", {"suggest_tags"}),
    # 댓글 요약 (post_id 를 앎) → get_post 만
    "comments": (lambda: {"request": "이 게시글 댓글 흐름을 정리해줘", "post_id": commented_post_id()},
                 "comment_summary", {"get_post"}),
    # 댓글 요약 (제목만 앎) → search_posts 로 글을 찾고 get_post 로 읽기
    "comments_title": (lambda: {"request": "'AI가 짜준 코드를 그대로 제출해도 될까요?' 글 댓글에서 어떤 의견이 나왔는지 정리해줘"},
                       "comment_summary", {"search_posts", "get_post"}),
    # 글쓰기 보조 (이미 있는 글) → suggest_tags(post_id)
    "tags_post": (lambda: {"request": "이 글에 어울리는 태그를 추천해줘", "post_id": commented_post_id()},
                  "writing_help", {"suggest_tags"}),
    "review": (lambda: {"request": "", "draft": DRAFT}, "draft_review", {"detect_duplicate", "suggest_tags"}),
    # 지원하지 않는 요청: 도구를 하나도 쓰지 않고 할 수 있는 일을 안내해야 한다
    "unsup": (lambda: {"request": "논쟁이 심한 댓글 찾아줘"}, "unsupported", set()),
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
    if name in ("dup", "review"):  # detect_duplicate 한 번으로 끝내고 글을 따로 읽지 않는다 (LLM 호출 절약)
        ok.append(check("get_post / search_posts 를 부르지 않음", not used & {"get_post", "search_posts"}))
    if name in ("qa", "concept"):
        ok.append(check("RAG 로 처리 (MCP 도구 안 씀) + 참고 게시글 있음",
                        result["method"] == "rag" and not used and bool(result["rag"]["sources"])))
    if name == "unsup":
        ok.append(check("도구를 하나도 쓰지 않고 고정 안내로 답함", not used and result["answer"] == agent.UNSUPPORTED_ANSWER))
    if name == "fail":
        ok.append(check("실패 이유가 최종 답변에 있음", "NOT_FOUND" in result["answer"]))
    return all(ok)


# ---------------- 목록 모드 글 수 확인 (API 호출 없음) ----------------
def run_stats():
    print("\n=== 목록 모드 글 수 (list_summary) ===")
    posts = [{"post_id": "a", "title": "A"}, {"post_id": "b", "title": "B"}, {"post_id": "c", "title": "C"}]
    return all([
        check("전체 글 수 = 3, 글 목록은 그대로", agent.list_summary(posts) == {"total": 3, "posts": posts}),
        check("빈 결과도 처리", agent.list_summary([])["total"] == 0),
    ])


# ---------------- 반복 방지 확인 (가짜 LLM) ----------------
# 진짜 LLM 은 일부러 무한 반복을 시키기 어려워서, "도구만 계속 부르는 LLM"을 흉내 낸다.
# MCP 서버와 도구 실행은 진짜다. (query 없이 tag 로만 검색하므로 임베딩 API 도 안 쓴다)
async def run_with_fake_llm(make_args, allowed=None, tool="search_posts"):
    """make_args(n): n번째 호출에서 search_posts 에 넣을 인자.
    allowed: 이번 유형에서 쓸 수 있는 도구 (None 이면 전부), tool: 가짜 LLM 이 계속 부를 도구 이름
    반환: steps(실행 과정), box(ToolBox), messages(LLM 에게 보여준 대화), offered(LLM 에게 보여준 도구 이름)"""
    count, offered = 0, []

    async def fake_llm(messages, tools=None, tool_choice="auto"):
        nonlocal count, offered
        offered = [t["function"]["name"] for t in tools or []]
        if tool_choice == "none":  # 도구를 못 쓰게 했을 때만 답변한다
            return SimpleNamespace(tool_calls=None, content="답변")
        count += 1
        call = SimpleNamespace(id=f"c{count}", function=SimpleNamespace(
            name=tool, arguments=json.dumps(make_args(count))))
        return SimpleNamespace(tool_calls=[call], content=None, model_dump=lambda **_: {"role": "assistant"})

    real_llm, agent.ask_llm = agent.ask_llm, fake_llm
    steps, messages = [], []
    try:
        async with agent.Client(agent.SERVER) as client:
            box = agent.ToolBox(client, allowed)
            await agent.agent_loop(box, messages, steps)
    finally:
        agent.ask_llm = real_llm
    return SimpleNamespace(steps=steps, box=box, messages=messages, offered=offered)


def run_guard():
    print("\n=== 반복 방지 (가짜 LLM) ===")
    same = [s["action"] for s in asyncio.run(run_with_fake_llm(lambda n: {"tag": "RAG", "k": 1})).steps]
    print("같은 인자로 계속 호출:", same)
    diff = [s["action"] for s in asyncio.run(run_with_fake_llm(lambda n: {"tag": "RAG", "k": n})).steps]
    print("인자를 바꿔 가며 호출:", diff)

    real_limit, agent.MAX_SAME_TOOL = agent.MAX_SAME_TOOL, 100  # 도구별 제한을 풀어 최대 반복 횟수만 확인
    loop = [s["action"] for s in asyncio.run(run_with_fake_llm(lambda n: {"tag": "RAG", "k": n})).steps]
    agent.MAX_SAME_TOOL = real_limit
    print("도구별 제한 없이 계속 호출:", loop)
    return all([
        check("같은 인자는 1번만 실행하고 답변으로 넘어감", same == ["tool", "blocked", "answer"]),
        check(f"인자가 달라도 같은 도구는 {real_limit}번까지만 실행", diff.count("tool") == real_limit and diff[-1] == "answer"),
        check(f"최대 {agent.MAX_STEPS}바퀴에서 반드시 답변으로 끝남",
              loop == ["tool"] * (agent.MAX_STEPS - 1) + ["answer"]),
    ])


# ---------------- 결과 검사 + 재시도 확인 (가짜 LLM) ----------------
def run_retry():
    print("\n=== 결과 검사 (규칙만, 도구 실행 없음) ===")
    low = [{"post_id": "a", "score": 0.65}, {"post_id": "b", "score": 0.5}]
    rules = [
        check("의미 검색 최고 점수 0.65 → 문제", agent.check_result("search_posts", {"query": "x"}, True, low) is not None),
        check("의미 검색 최고 점수 0.82 → 통과",
              agent.check_result("search_posts", {"query": "x"}, True, [{"score": 0.82}]) is None),
        check("목록 모드는 score 가 null 이어도 통과",
              agent.check_result("search_posts", {"tag": "RAG"}, True, [{"score": None}]) is None),
        check("결과 0개 → 문제", agent.check_result("search_posts", {"tag": "RAG"}, True, []) is not None),
        check("도구 오류 → 문제", agent.check_result("get_post", {}, False, None, "[NOT_FOUND] 없음") is not None),
        check("추천 태그 0개 → 문제", agent.check_result("suggest_tags", {}, True, {"suggested": []}) is not None),
        check("중복 확인에서 비슷한 글 0개 → 정상 (중복 없음)",
              agent.check_result("detect_duplicate", {"body": "x"}, True, {"duplicate": "low", "similar": []}) is None),
    ]

    print("\n=== 재시도 1번 후 포기 (가짜 LLM 이 계속 없는 태그로 검색) ===")
    run = asyncio.run(run_with_fake_llm(lambda n: {"tag": f"없는태그{n}"}))
    actions = [s["action"] for s in run.steps]
    checks = [s.get("check") for s in run.steps if s["action"] == "tool"]
    print("실행:", actions, "/ 결과 검사:", checks)
    note_sent = any("툴을 잘못 골랐을 수 있음" in str(m.get("content")) for m in run.messages)
    answer = agent.add_failures("답변", run.box.errors, run.box.gave_up)
    giveup = [
        check("1번째 결과 0개 → 다시 시도, 2번째 → 포기", checks == ["retry", "give_up"]),
        check("포기한 도구는 [RETRY_LIMIT] 로 차단되고 답변으로 끝남", actions == ["tool", "tool", "blocked", "answer"]
              and "RETRY_LIMIT" in run.steps[2]["result"]),
        check("LLM 에게 '툴을 잘못 골랐을 수 있음' 안내를 보냄", note_sent),
        check("최종 답변에 '근거 부족' 이 적힘", "근거 부족" in answer),
    ]

    print("\n=== 재시도로 회복 (2번째에 있는 태그로 검색) ===")
    run = asyncio.run(run_with_fake_llm(lambda n: {"tag": "없는태그"} if n == 1 else {"tag": "RAG", "k": n}))
    checks = [s.get("check") for s in run.steps if s["action"] == "tool"]
    print("결과 검사:", checks)
    recover = [
        check("다시 시도 → 통과", checks[:2] == ["retry", "pass"]),
        check("회복했으니 포기한 것 없음", run.box.gave_up == []),
    ]
    return all(rules + giveup + recover)


# ---------------- 할 수 있는 일만 하기 (가짜 LLM) ----------------
def run_scope():
    print("\n=== 지원하지 않는 요청 (분류만 가짜 LLM, MCP 서버 안 띄움) ===")

    async def fake_classify(messages, **options):
        return SimpleNamespace(content='{"type": "unsupported", "reason": "논쟁 댓글 찾기는 지원하지 않음"}')

    real_llm, agent.ask_llm = agent.ask_llm, fake_classify
    try:
        result = agent.run_agent("논쟁이 심한 댓글 찾아줘")
    finally:
        agent.ask_llm = real_llm
    print("답변:", result["answer"])
    unsupported = [
        check("유형 = unsupported", result["type"] == "unsupported"),
        check("도구를 하나도 안 씀", result["used_tools"] == []),
        check("고정 안내 답변 (할 수 있는 일 목록)", result["answer"] == agent.UNSUPPORTED_ANSWER),
    ]

    print("\n=== 게시판 질문 답변은 RAG 직접 (분류·rag.answer 모두 가짜, MCP 서버 안 띄움) ===")

    async def fake_qa(messages, **options):
        return SimpleNamespace(content='{"type": "board_qa", "reason": "질문"}')

    fake_answer = {"answer": "답변 [1]", "sources": [{"n": 1, "post_id": "p1", "title": "글1", "score": 0.8}],
                   "checked": [], "clusters": [], "search": None}
    real_answer, rag.answer = rag.answer, lambda q, k=5: fake_answer
    agent.ask_llm = fake_qa
    try:
        result = agent.run_agent("프로세스와 스레드 차이가 뭐야?")
    finally:
        agent.ask_llm, rag.answer = real_llm, real_answer
    print("실행:", [s["action"] for s in result["steps"]])
    via_rag = [
        check("처리 = rag, MCP 도구 안 씀", result["method"] == "rag" and result["used_tools"] == []),
        check("답변/참고 게시글이 rag.answer 결과 그대로", result["answer"] == "답변 [1]"
              and result["posts"] == [{"post_id": "p1", "title": "글1"}] and result["rag"] is fake_answer),
        check("실행 과정 = 분류 → rag → 답변", [s["action"] for s in result["steps"]] == ["classify", "rag", "answer"]),
    ]

    print("\n=== 유형별 도구 제한 (get_post 만 허용인데 LLM 이 search_posts 를 부름) ===")
    run = asyncio.run(run_with_fake_llm(lambda n: {"tag": "RAG", "k": n}, allowed=["get_post"]))
    actions = [s["action"] for s in run.steps]
    print("실행:", actions, "/ LLM 에게 보여준 도구:", run.offered)
    limited = [
        check("LLM 에게는 허용된 도구만 보여줌", run.offered in ([], ["get_post"])),
        check("허용 안 된 도구는 [NOT_ALLOWED] 로 막고 실행하지 않음",
              actions == ["blocked", "answer"] and "NOT_ALLOWED" in run.steps[0]["result"]),
        check("유형마다 허용 도구가 정해져 있음", all("tools" in t for t in agent.TYPES.values())),
    ]
    return all(unsupported + via_rag + limited)


if __name__ == "__main__":
    offline = {"--guard": run_guard, "--stats": run_stats, "--retry": run_retry, "--scope": run_scope}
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
