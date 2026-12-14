"""
MCP 서버 테스트 클라이언트 (Agent 없이 도구 요청/응답을 직접 확인)

실행:
  python test_mcp.py            # 정상 호출 + 검증 실패 케이스 (DB 를 바꾸지 않음)
  python test_mcp.py --write    # add_comment 정상 호출까지 (실제 DB 첫 글에 댓글이 하나 달림!)

확인하는 것 (과제 요구사항)
  1) tool 요청/응답:  도구 목록(tools/list)과 각 도구 호출(tools/call)의 입력과 결과를 출력
  2) 입력값 검증:     잘못된 인자를 일부러 넣어서 is_error=True + [INVALID_ARGUMENT] 가 오는지 ✅/❌
  3) 오류 응답:       없는 글 → [NOT_FOUND], 타입이 틀린 인자 → SDK 검증 오류
  4) 호출 로그:       마지막에 logs/mcp_calls.log 의 최근 기록을 보여줌 (서버가 쓴 로그)

이 스크립트가 하는 일 = 나중에 Agent 가 할 일과 똑같다:
  mcp_server.py 를 자식 프로세스로 실행 → tools/list → tools/call
Agent 는 "어떤 도구를 어떤 인자로 부를지"를 LLM 이 정한다는 것만 다르다.

무료 등급 호출량: search_posts 1번 = 임베딩 1번, --write 면 재임베딩 1번 더.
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
    ("search_posts", {}, "query"),                                       # 필수 인자 없음 (SDK)
    ("get_post", {"post_id": "abc"}, "INVALID_ARGUMENT"),                # id 형식 오류
    ("get_post", {"post_id": BAD_ID}, "NOT_FOUND"),                      # 없는 글
    ("list_posts", {"limit": 0}, "INVALID_ARGUMENT"),
    ("list_posts", {"limit": 51}, "INVALID_ARGUMENT"),
    ("list_posts", {"tag": "t" * 31}, "INVALID_ARGUMENT"),               # 너무 긴 태그
    ("add_comment", {"post_id": BAD_ID, "body": ""}, "INVALID_ARGUMENT"),        # 빈 댓글
    ("add_comment", {"post_id": BAD_ID, "body": "가" * 1001}, "INVALID_ARGUMENT"),
    ("add_comment", {"post_id": BAD_ID, "body": "hi", "author": "a" * 31}, "INVALID_ARGUMENT"),
    ("add_comment", {"post_id": "xyz", "body": "hi"}, "INVALID_ARGUMENT"),
    ("add_comment", {"post_id": BAD_ID, "body": "hi"}, "NOT_FOUND"),     # 없는 글에 댓글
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


async def main(write):
    async with Client(SERVER) as client:
        # ---------- 1. 도구 목록: LLM 이 보게 될 정보 그대로 ----------
        tools = await client.list_tools()
        print("서버가 알려준 도구 목록:")
        for t in tools.tools:
            first_line = (t.description or "").strip().splitlines()[0]
            print(f"  - {t.name}{list(t.input_schema.get('properties', {}))}: {first_line}")

        # ---------- 2. 정상 호출 ----------
        posts = show("list_posts(limit=3)", await client.call_tool("list_posts", {"limit": 3}))
        hits = show("search_posts('에이전트가 같은 툴을 반복 호출해요', k=3)",
                    await client.call_tool("search_posts", {"query": "에이전트가 같은 툴을 반복 호출해요", "k": 3}))
        target = (hits or posts or [{}])[0].get("post_id")
        if target:
            show(f"get_post('{target}')", await client.call_tool("get_post", {"post_id": target}))
        if write and target:
            show("add_comment", await client.call_tool(
                "add_comment", {"post_id": target, "body": "MCP 테스트 댓글입니다.", "author": "test_mcp"}))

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
        if not write:
            print("(add_comment 정상 호출은 건너뜀. 테스트하려면: python test_mcp.py --write)")

    # ---------- 4. 호출 로그 ----------
    print(f"\n=== 호출 로그: {LOG_FILE} (최근 10줄) ===")
    if os.path.exists(LOG_FILE):
        with open(LOG_FILE, encoding="utf-8") as f:
            for line in f.readlines()[-10:]:
                print("  " + line.rstrip()[:200])
    else:
        print("  로그 파일이 없습니다.")


if __name__ == "__main__":
    asyncio.run(main("--write" in sys.argv))
