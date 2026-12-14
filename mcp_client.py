"""
웹 페이지용 MCP 클라이언트 (app.py 가 사용)

페이지의 "MCP 도구 테스트" 화면은 DB 를 직접 읽지 않는다.
test_mcp.py 와 똑같이 진짜 MCP 클라이언트가 되어 mcp_server.py 를 실행하고 JSON-RPC 로 대화한다.

  브라우저 ──HTTP──▶ Flask(app.py) ──▶ 이 파일(MCP 클라이언트)
                                        │ 1) python mcp_server.py 를 자식 프로세스로 실행
                                        │ 2) initialize
                                        │ 3) tools/list 또는 tools/call   (stdin/stdout)
                                        ▼
                                     mcp_server.py → MongoDB / rag.py

요청마다 서버를 새로 띄우고 끝나면 닫는다. (1~2초 더 걸리지만 구조가 가장 단순하고,
서버 코드를 고쳐도 Flask 를 다시 켤 필요가 없다)

Flask 의 함수는 동기(def)이고 MCP SDK 는 비동기(async)라서 asyncio.run() 으로 한 번 감싸서 부른다.
"""
import asyncio
import os
import sys
import time

from mcp import Client, StdioServerParameters

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(HERE, "logs", "mcp_calls.log")

# "지금 이 파이썬(venv)으로 mcp_server.py 를 실행해라" (test_mcp.py 와 같은 설정)
SERVER = StdioServerParameters(command=sys.executable, args=["mcp_server.py"], cwd=HERE)


def dump(obj):
    """MCP SDK 의 결과 객체 → 실제로 오간 JSON 모양(dict). (camelCase 키, 빈 값 생략)"""
    return obj.model_dump(mode="json", by_alias=True, exclude_none=True)


async def _list_tools():
    async with Client(SERVER) as client:
        result = await client.list_tools()
    return dump(result)


async def _call_tool(name, arguments):
    async with Client(SERVER) as client:
        return dump(await client.call_tool(name, arguments))


def list_tools():
    """tools/list 요청. → {request, response, ms}"""
    start = time.perf_counter()
    response = asyncio.run(_list_tools())
    return {
        "request": {"jsonrpc": "2.0", "method": "tools/list", "params": {}},
        "response": response,  # {"tools": [{name, description, inputSchema, ...}]}
        "ms": round((time.perf_counter() - start) * 1000),
    }


def call_tool(name, arguments):
    """tools/call 요청. → {request, response, is_error, ms}

    - 도구 오류(입력값 검증 실패, 없는 글 등): 서버가 isError=true 결과를 보낸다 → response 에 그대로
    - 프로토콜 오류(없는 도구 이름 등): SDK 가 예외를 던진다 → response 에 error 로 담는다
    """
    request = {"jsonrpc": "2.0", "method": "tools/call",
               "params": {"name": name, "arguments": arguments}}
    start = time.perf_counter()
    try:
        response = asyncio.run(_call_tool(name, arguments))
        is_error = bool(response.get("isError"))
    except Exception as e:
        response = {"error": str(e)}
        is_error = True
    return {"request": request, "response": response, "is_error": is_error,
            "ms": round((time.perf_counter() - start) * 1000)}


def recent_logs(n=15):
    """mcp_server.py 가 남긴 호출 로그(logs/mcp_calls.log) 마지막 n 줄."""
    if not os.path.exists(LOG_FILE):
        return []
    with open(LOG_FILE, encoding="utf-8") as f:
        return [line.rstrip() for line in f.readlines()[-n:]]
