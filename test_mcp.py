"""
MCP 서버 테스트 클라이언트 (Agent 없이 도구 요청/응답을 직접 확인)

실행:
  python test_mcp.py            # 정상 호출 + 검증 실패 케이스 (DB 를 바꾸지 않음)

확인하는 것 (과제 요구사항)
  1) tool 요청/응답:  도구 목록(tools/list)과 각 도구 호출(tools/call)의 입력과 결과를 출력
  2) 입력값 검증:     잘못된 인자를 일부러 넣어서 is_error=True + [INVALID_ARGUMENT] 가 오는지 ✅/❌
  3) 오류 응답:       없는 글 → [NOT_FOUND], 타입이 틀린 인자 → SDK 검증 오류,
                      post_id 와 title/body 를 같이 주거나 둘 다 안 주면 → [INVALID_ARGUMENT]
  4) 호출 로그:       마지막에 logs/mcp_calls.log 의 최근 기록을 보여줌 (서버가 쓴 로그)

이 스크립트가 하는 일 = 나중에 Agent 가 할 일과 똑같다:
  mcp_server.py 를 자식 프로세스로 실행 → tools/list → tools/call
Agent 는 "어떤 도구를 어떤 인자로 부를지"를 LLM 이 정한다는 것만 다르다.

무료 등급 호출량: search_posts(query 있음) 2번 = 임베딩 2번 (tag/기간만 쓰면 0번), suggest_tags 2번 = 채팅 2번,
detect_duplicate 3번 = 임베딩 3번 (LLM 채팅은 안 씀).
detect_duplicate 는 본문 chunk 만 비교하므로, 본문/댓글을 나누기 전 인덱스면 [INDEX_OUTDATED] 가 난다
→ python rag.py --rebuild 를 먼저 실행.
(검증 실패 케이스는 API 를 부르기 전에 막히므로 호출량을 쓰지 않는다)
"""
import asyncio
import json
import os
import sys

from mcp import Client, StdioServerParameters

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(HERE, "logs", "mcp_calls.log")

# "지금 이 파이썬(venv)으로 mcp_server.py 를 실행해라" 라는 설정
SERVER = StdioServerParameters(command=sys.executable, args=["mcp_server.py"], cwd=HERE)

# 일부러 잘못 부르는 케이스: (도구, 인자, 오류 메시지에 들어 있어야 할 글자)
BAD_ID = "0" * 24  # 형식은 맞지만 없는 글
INVALID_CASES = [
    ("search_posts", {"query": ""}, "INVALID_ARGUMENT"),                 # 빈 검색어
    ("search_posts", {"query": "   "}, "INVALID_ARGUMENT"),              # 공백만
    ("search_posts", {"query": "가" * 501}, "INVALID_ARGUMENT"),         # 너무 긴 검색어
    ("search_posts", {"query": "RAG", "k": 0}, "INVALID_ARGUMENT"),      # k 범위 밖
    ("search_posts", {"query": "RAG", "k": 100}, "INVALID_ARGUMENT"),
    ("search_posts", {"query": "RAG", "k": "abc"}, "k"),                 # 타입 오류 (SDK 가 먼저 막음)
    ("search_posts", {}, "INVALID_ARGUMENT"),                            # query/tag/since/until 모두 없음
    ("search_posts", {"tag": "   "}, "INVALID_ARGUMENT"),                # 공백 태그만 = 조건 없음
    ("search_posts", {"tag": "t" * 31}, "INVALID_ARGUMENT"),             # 너무 긴 태그
    ("search_posts", {"since": "2026/12/01"}, "INVALID_ARGUMENT"),       # 날짜 형식 오류
    ("search_posts", {"until": "2026-13-01"}, "INVALID_ARGUMENT"),       # 없는 날짜 (13월)
    ("search_posts", {"since": "어제"}, "INVALID_ARGUMENT"),               # 날짜가 아님
    ("search_posts", {"since": "2026-12-10", "until": "2026-12-01"}, "INVALID_ARGUMENT"),  # since > until
    ("search_posts", {"tag": "RAG", "since": 20261201}, "since"),        # 타입 오류 (SDK 가 먼저 막음)
    ("get_post", {"post_id": "abc"}, "INVALID_ARGUMENT"),                # id 형식 오류
    ("get_post", {"post_id": BAD_ID}, "NOT_FOUND"),                      # 없는 글
    ("suggest_tags", {}, "INVALID_ARGUMENT"),                            # post_id 도 본문도 없음
    ("suggest_tags", {"title": "제목만"}, "INVALID_ARGUMENT"),            # 본문 없이 제목만
    ("suggest_tags", {"post_id": BAD_ID, "body": "hi"}, "INVALID_ARGUMENT"),     # 둘 다 넣음
    ("suggest_tags", {"post_id": "xyz"}, "INVALID_ARGUMENT"),            # id 형식 오류
    ("suggest_tags", {"post_id": BAD_ID}, "NOT_FOUND"),                  # 없는 글
    ("suggest_tags", {"body": "가" * 5001}, "INVALID_ARGUMENT"),         # 너무 긴 본문
    ("suggest_tags", {"body": "hi", "title": "t" * 201}, "INVALID_ARGUMENT"),    # 너무 긴 제목
    ("suggest_tags", {"body": "hi", "max_tags": 0}, "INVALID_ARGUMENT"),         # 개수 범위 밖
    ("suggest_tags", {"body": "hi", "max_tags": 11}, "INVALID_ARGUMENT"),
    ("detect_duplicate", {}, "INVALID_ARGUMENT"),                        # 본문 없음
    ("detect_duplicate", {"title": "제목만"}, "INVALID_ARGUMENT"),        # 제목만
    ("detect_duplicate", {"body": "   "}, "INVALID_ARGUMENT"),           # 공백 본문
    ("detect_duplicate", {"body": "가" * 5001}, "INVALID_ARGUMENT"),     # 너무 긴 본문
    ("detect_duplicate", {"body": "hi", "title": "t" * 201}, "INVALID_ARGUMENT"),  # 너무 긴 제목
    ("detect_duplicate", {"body": "hi", "k": 0}, "INVALID_ARGUMENT"),    # k 범위 밖
    ("detect_duplicate", {"body": "hi", "k": 6}, "INVALID_ARGUMENT"),
    ("detect_duplicate", {"body": "hi", "k": "abc"}, "k"),               # 타입 오류 (SDK 가 먼저 막음)
    ("no_such_tool", {}, "no_such_tool"),                                # 없는 도구 이름
]


def result_data(result):
    """도구가 return 한 값을 꺼낸다. 두 군데에 담겨 온다.
     - structured_content: JSON 값 그대로 (list 를 돌려주는 도구는 {"result": [...]} 로 감싸서 옴)
     - content: 같은 내용을 JSON 문자열로 만든 텍스트 (dict 를 돌려주는 도구는 이것만 옴)
    Agent 에서는 content 텍스트를 그대로 LLM 에게 넘기면 된다."""
    data = result.structured_content
    if isinstance(data, dict) and set(data) == {"result"}:
        return data["result"]
    if data is None:
        return json.loads(result.content[0].text)
    return data


def show(title, result):
    """정상 호출 결과를 보기 좋게 출력한다."""
    print(f"\n=== {title} ===")
    if result.is_error:
        print("❌ 오류:", result.content[0].text)
        return None
    data = result_data(result)
    text = json.dumps(data, ensure_ascii=False, indent=2)
    print(text if len(text) < 1200 else text[:1200] + "\n…(생략)")
    return data


async def call(client, name, args):
    """도구 호출. 없는 도구처럼 프로토콜 수준 오류는 예외로 오므로 문자열로 바꿔 돌려준다."""
    try:
        r = await client.call_tool(name, args)
        return r.is_error, (r.content[0].text if r.content else "")
    except Exception as e:
        return True, str(e)


async def main():
    async with Client(SERVER) as client:
        # ---------- 1. 도구 목록: LLM 이 보게 될 정보 그대로 ----------
        tools = await client.list_tools()
        print("서버가 알려준 도구 목록:")
        for t in tools.tools:
            first_line = (t.description or "").strip().splitlines()[0]
            print(f"  - {t.name}{list(t.input_schema.get('properties', {}))}: {first_line}")

        # ---------- 2. 정상 호출 ----------
        hits = show("search_posts('에이전트가 같은 툴을 반복 호출해요', k=3)",
                    await client.call_tool("search_posts", {"query": "에이전트가 같은 툴을 반복 호출해요", "k": 3}))
        target = (hits or [{}])[0].get("post_id")

        # 태그 / 기간 필터: query 없이 쓰면 임베딩 호출 없이 DB 조회만 (최신순, score=null)
        tagged = show("search_posts(tag='RAG', k=3)  ← 태그만",
                      await client.call_tool("search_posts", {"tag": "RAG", "k": 3}))
        show("search_posts(since='2026-12-08', until='2026-12-09', k=3)  ← 기간만",
             await client.call_tool("search_posts", {"since": "2026-12-08", "until": "2026-12-09", "k": 3}))
        # 의미 검색 + 태그 필터: 결과 글이 모두 RAG 태그를 가졌는지 확인
        mixed = show("search_posts('RAG 검색 결과가 질문과 상관없는 글이 나와요', tag='rag', k=3)  ← 의미 검색 + 태그(대소문자 무시)",
                     await client.call_tool("search_posts", {"query": "RAG 검색 결과가 질문과 상관없는 글이 나와요",
                                                             "tag": "rag", "k": 3}))
        for label, rows in (("태그만", tagged), ("의미+태그", mixed)):
            if rows is not None:
                # 결과가 0개면 all() 이 그냥 True 가 되므로, 1개 이상인지도 같이 본다
                good = len(rows) > 0 and all("rag" in [t.lower() for t in r["tags"]] for r in rows)
                print(f"{'✅' if good else '❌'} {label}: 결과 {len(rows)}개 (1개 이상) 모두 RAG 태그를 가짐")
        if target:
            show(f"get_post('{target}')", await client.call_tool("get_post", {"post_id": target}))
            # 이미 있는 글 → post_id 로 추천 (현재 태그 current_tags 와 비교해 보기)
            show(f"suggest_tags(post_id='{target}', max_tags=3)",
                 await client.call_tool("suggest_tags", {"post_id": target, "max_tags": 3}))
        # 아직 안 올린 새 글 → title/body 로 추천 (is_new=True 면 DB 에 없던 새 태그)
        new_tags = show("suggest_tags(title/body 로 새 글)", await client.call_tool("suggest_tags", {
            "title": "MongoDB 벡터 검색이 느려요",
            "body": "게시글 임베딩을 MongoDB 에 저장하고 numpy 로 코사인 유사도를 계산하는데 글이 많아지니 검색이 3초 넘게 걸립니다. 인덱스를 써야 할까요?",
            "max_tags": 4}))
        if new_tags:  # 태그와 같은 LLM 호출 1번으로 개선 제목 후보(titles)도 받는다
            good = bool(new_tags["suggested"]) and bool(new_tags.get("titles"))
            print(f"{'✅' if good else '❌'} 태그 {len(new_tags['suggested'])}개 + 제목 후보 {len(new_tags.get('titles') or [])}개")

        # 중복 확인: 이미 있는 글을 거의 그대로 넣으면 high, 게시판과 상관없는 글이면 low (비슷한 글 0개도 정상)
        if target:
            post = await client.call_tool("get_post", {"post_id": target})
            post = result_data(post)
            dup = show("detect_duplicate(기존 글 제목/본문 그대로)  ← high 예상", await client.call_tool(
                "detect_duplicate", {"title": post["title"], "body": post["body"][:2000]}))
            if dup:
                good = dup["duplicate"] == "high" and dup["target_post_id"] == target
                print(f"{'✅' if good else '❌'} 같은 글 → high + 그 글에 댓글 제안 (점수 {dup['best_score']})")
        # 댓글이 가장 긴 글: 예전(본문+댓글 한 덩어리)에는 벡터가 댓글 쪽으로 쏠려 점수가 떨어졌던 경우.
        # 지금은 본문 chunk 끼리만 비교하므로 같은 질문(제목+본문)을 넣으면 high 가 나와야 한다
        listed = await client.call_tool("search_posts", {"since": "2000-01-01"})
        rows = result_data(listed) if not listed.is_error else []
        if rows:
            chatty = max(rows, key=lambda r: r["comment_count"])
            full = result_data(await client.call_tool("get_post", {"post_id": chatty["post_id"]}))
            dup2 = show(f"detect_duplicate(댓글 {chatty['comment_count']}개 달린 글의 제목/본문만)  ← high 예상",
                        await client.call_tool("detect_duplicate", {"title": full["title"], "body": full["body"][:2000]}))
            if dup2:
                good = dup2["duplicate"] == "high" and dup2["target_post_id"] == chatty["post_id"]
                print(f"{'✅' if good else '❌'} 댓글이 많아도 같은 질문 → high (점수 {dup2['best_score']})")
        unrelated = show("detect_duplicate(게시판과 상관없는 글)  ← low 예상", await client.call_tool(
            "detect_duplicate", {"title": "김치찌개 레시피", "body": "돼지고기와 묵은지로 김치찌개를 끓이는 방법을 알려주세요."}))
        if unrelated:
            good = unrelated["duplicate"] == "low" and unrelated["action"] == "new_post"
            print(f"{'✅' if good else '❌'} 상관없는 글 → low + 새 글 제안 (비슷한 글 {len(unrelated['similar'])}개)")

        # ---------- 3. 입력값 검증 / 오류 응답 ----------
        print("\n=== 입력값 검증 / 오류 응답 (일부러 잘못 부르기) ===")
        ok = 0
        for name, args, expect in INVALID_CASES:
            is_error, message = await call(client, name, args)
            passed = is_error and expect in message
            ok += passed
            shown_args = json.dumps(args, ensure_ascii=False)
            shown_args = shown_args if len(shown_args) < 60 else shown_args[:60] + "…"
            print(f"{'✅' if passed else '❌'} {name}({shown_args})\n     → {message[:150]}")
        print(f"\n검증 케이스 {ok}/{len(INVALID_CASES)} 통과")

    # ---------- 4. 호출 로그 ----------
    print(f"\n=== 호출 로그: {LOG_FILE} (최근 10줄) ===")
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, encoding="utf-8") as f:
            for line in f.readlines()[-10:]:
                print("  " + line.rstrip()[:200])
    else:
        print("  로그 파일이 없습니다.")


if __name__ == "__main__":
    asyncio.run(main())
