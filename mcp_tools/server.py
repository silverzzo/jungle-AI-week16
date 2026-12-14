"""MCP 서버 (D20-1: 공식 SDK `mcp`, stdio). 외부 클라이언트(Claude Code, Codex 등)가 tool을 쓰는 입구다.

Agent는 이 서버를 거치지 않고 tools.call()을 직접 부른다 (D18-2). 서버도 같은 tools.call()을 caller="mcp"로 부르므로
검증·오류 모양·호출 로그가 Agent 경로와 같다.

실행 (클라이언트가 대신 띄운다): venv/Scripts/python.exe mcp_tools/server.py
mcp 2.x에서는 FastMCP의 이름이 MCPServer로 바뀌었다 (from mcp.server.mcpserver import MCPServer).
"""
import inspect
import json
import sys
from contextlib import closing
from pathlib import Path
from typing import Annotated, Any

from pydantic import TypeAdapter, WithJsonSchema

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # 클라이언트가 이 파일만 실행해도 프로젝트를 import
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from db import get_conn
from mcp_tools import tools


def loose(annotation):
    """스키마는 타입 힌트대로 보여 주고, 값은 바꾸지 않고 그대로 넘긴다.
    그냥 `id: int`로 등록하면 SDK(pydantic)가 True를 1로 바꾸고 12.5에 자체 오류를 낸다 (직접 확인).
    D4는 True를 거절하고 오류를 D9 모양으로 주기로 했으므로, 검사는 tool 함수 안에서만 한다."""
    return Annotated[Any, WithJsonSchema(TypeAdapter(annotation).json_schema())]


def as_mcp_tool(name, fn):
    """tool 함수(conn, 인자...) → MCP용 함수(인자...). conn은 호출마다 열고 닫는다."""
    def handler(**kwargs):
        with closing(get_conn()) as conn:
            result = tools.call(conn, name, kwargs, "mcp")
        if "error" in result:
            # isError=true와 함께 D9 JSON을 돌려준다. 클라이언트 LLM이 code·field를 보고 인자를 고칠 수 있다
            raise ToolError(json.dumps(result, ensure_ascii=False))
        return result

    sig = inspect.signature(fn)
    params = list(sig.parameters.values())[1:]   # 첫 인자 conn은 서버가 넣는다
    handler.__signature__ = sig.replace(parameters=[p.replace(annotation=loose(p.annotation)) for p in params])
    handler.__name__, handler.__doc__ = name, fn.__doc__
    return handler


def build_server():
    server = MCPServer("jungle-notes", instructions="정글 공유 노트 게시판의 노트를 찾고, 초안을 점검·정리하는 도구. 게시판에 글을 쓰지는 않는다.")
    for name, fn in tools.TOOLS.items():
        server.add_tool(as_mcp_tool(name, fn), name=name)
    return server


if __name__ == "__main__":
    build_server().run("stdio")
