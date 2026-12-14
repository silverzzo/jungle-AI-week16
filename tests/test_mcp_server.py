"""MCP 서버 (D20-1): 실제 MCP 클라이언트(메모리 연결)로 tool 목록·스키마·호출·오류·로그를 확인한다.
LLM·임베딩을 쓰지 않는 get_note, search_notes만 부른다 (실제 API 호출 없음). 실행: python tests/test_mcp_server.py"""
import asyncio
import json
import sys
import tempfile
from pathlib import Path
from typing import get_args
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from mcp.client import Client

from db import get_conn
from mcp_tools import common, server, tools
from services import notes as svc


def test_all():
    # tool 힌트의 Literal이 서비스의 실제 값과 같은지 (스키마가 틀린 값을 안내하지 않게)
    assert set(get_args(tools.Category)) == set(svc.CATEGORIES) and get_args(tools.Period) == svc.PERIODS

    with tempfile.TemporaryDirectory() as tmp:
        db_path = Path(tmp) / "t.db"
        conn = get_conn(db_path)
        svc.create_note(conn, {"title": "핀토스 세마포어", "body": "세마포어 정리", "author": "a", "category": "til",
                               "tags": ["OS"]}, index=False)
        conn.close()
        log = Path(tmp) / "t.jsonl"
        with patch.object(server, "get_conn", lambda: get_conn(db_path)), patch.object(common, "LOG_PATH", log):
            asyncio.run(check(server.build_server()))
        lines = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
        assert lines and all(line["caller"] == "mcp" for line in lines)   # MCP 연결 확인의 근거 (D20)


async def check(mcp_server):
    async with Client(mcp_server) as client:
        listed = {t.name: t for t in (await client.list_tools()).tools}
        assert set(listed) == set(tools.TOOLS)
        assert listed["get_note"].input_schema["properties"]["id"]["type"] == "integer"
        assert "conn" not in listed["get_note"].input_schema["properties"]
        period = listed["search_notes"].input_schema["properties"]["period"]["anyOf"][0]
        assert period["enum"] == list(svc.PERIODS)
        assert "동의어" in listed["search_notes"].description   # docstring이 tool 설명으로

        async def call(name, args):
            r = await client.call_tool(name, args)
            return r.is_error, json.loads(r.content[0].text.removeprefix(f"Error executing tool {name}: "))

        # D4: "12"는 받고 True는 거절. SDK가 값을 바꾸지 않아 Agent 경로와 결과가 같다
        assert await call("get_note", {"id": "1"}) == (False, (await call("get_note", {"id": 1}))[1])
        error, body = await call("get_note", {"id": True})
        assert error and body["error"] == {"code": "VALIDATION_ERROR", "message": "노트 id는 1 이상의 정수여야 합니다",
                                           "field": "id"}
        error, body = await call("get_note", {"id": 999})
        assert error and body["error"]["code"] == "NOT_FOUND"
        error, body = await call("search_notes", {"keywords": ["세마포어"], "period": "yesterday"})
        assert error and body["error"]["field"] == "period"
        error, body = await call("search_notes", {"keywords": ["세마포어"]})
        assert not error and body["notes"][0]["title"] == "핀토스 세마포어"


if __name__ == "__main__":
    test_all()
    print("ok")
