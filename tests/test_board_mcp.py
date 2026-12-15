import json
import sys
import threading
import tempfile
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from mcp_server.api_client import BoardError
from mcp_server.posts import get_post

ID = "65b000000000000000000001"
POST = dict(id=ID, title="질문", author="학생", tags=[], body="본문",
            created_at="2026-12-14", comments=[
                dict(author="학생", body=str(i), created_at="2026-12-14")
                for i in range(25)
            ])


class PostTests(unittest.IsolatedAsyncioTestCase):
    async def test_comments(self):
        def reply(request):
            self.assertEqual(request.url.path, "/api/posts/" + ID)
            return httpx.Response(200, json=POST)

        async with httpx.AsyncClient(base_url="http://board", transport=httpx.MockTransport(reply)) as client:
            self.assertEqual((await get_post(client, ID))["comments"], POST["comments"])
            self.assertIsNone((await get_post(client, ID, False))["comments"])

    async def test_errors(self):
        for status, code in [(404, "POST_NOT_FOUND"), (503, "DATABASE_ERROR"),
                             (500, "API_ERROR"), (200, "INVALID_RESPONSE"),
                             (0, "API_TIMEOUT"), (-1, "API_CONNECTION_ERROR")]:
            def reply(request):
                if status == 0:
                    raise httpx.ReadTimeout("timeout")
                if status == -1:
                    raise httpx.ConnectError("offline")
                return httpx.Response(status, json={})

            async with httpx.AsyncClient(base_url="http://board", transport=httpx.MockTransport(reply)) as client:
                with self.assertRaises(BoardError) as raised:
                    await get_post(client, ID)
                self.assertEqual(raised.exception.code, code)


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/api/posts/duplicates":
            self.send_response(200)
            self.end_headers()
            self.wfile.write(json.dumps({"candidates": [], "count": 0}).encode())
            return
        ok = self.path == "/api/posts/search" and payload == {"tags": ["BFS"]}
        self.send_response(200 if ok else 502)
        self.end_headers()
        data = ({"posts": [], "count": 0, "message": "검색 결과가 없습니다."} if ok
                else {"code": "EMBEDDING_FAILED", "error": "임베딩 실패"})
        self.wfile.write(json.dumps(data).encode())


    def do_GET(self):
        self.send_response(200 if self.path == "/api/posts/" + ID else 404)
        self.end_headers()
        self.wfile.write(json.dumps(POST).encode())


class StdioTests(unittest.IsolatedAsyncioTestCase):
    async def test_session(self):
        with tempfile.TemporaryDirectory() as logs, HTTPServer(("127.0.0.1", 0), Handler) as http:
            thread = threading.Thread(target=http.serve_forever, args=(0.02,), daemon=True)
            thread.start()
            params = StdioServerParameters(
                command=sys.executable, args=["-m", "mcp_server.server"],
                cwd=str(Path(__file__).resolve().parents[1]),
                env={"BOARD_LOG_DIR": logs, "BOARD_API_URL": f"http://127.0.0.1:{http.server_port}"},
            )
            try:
                async with stdio_client(params) as pipes, ClientSession(*pipes) as session:
                    await session.initialize()
                    tools = (await session.list_tools()).tools
                    self.assertEqual([tool.name for tool in tools], ["get_post", "search_posts", "detect_duplicate"])
                    duplicate = await session.call_tool("detect_duplicate", {"title": "BFS", "body": "큐"})
                    self.assertFalse(duplicate.isError)
                    self.assertEqual(duplicate.structuredContent["candidates"], [])
                    empty = await session.call_tool("search_posts", {"tags": ["BFS"]})
                    self.assertFalse(empty.isError)
                    self.assertEqual(empty.structuredContent["count"], 0)
                    fail = await session.call_tool("search_posts", {"keyword": "secret-query"})
                    self.assertTrue(fail.isError)
                    self.assertEqual(fail.structuredContent["error"]["code"], "EMBEDDING_FAILED")
                    for args in [{}, {"post_id": ID, "include_comments": "false"}]:
                        self.assertTrue((await session.call_tool("get_post", args)).isError)
                    for value, code in [("x", "INVALID_POST_ID"), ("0"*24, "POST_NOT_FOUND")]:
                        res = await session.call_tool("get_post", {"post_id": value})
                        self.assertTrue(res.isError)
                        self.assertEqual(res.structuredContent["error"]["code"], code)
                        self.assertEqual(json.loads(res.content[0].text), res.structuredContent)
                    for args, expected in [({}, POST["comments"]), ({"include_comments": False}, None)]:
                        res = await session.call_tool("get_post", {"post_id": ID, **args})
                        self.assertFalse(res.isError)
                        self.assertEqual(res.structuredContent["comments"], expected)
                        self.assertEqual(res.structuredContent["post_id"], ID)
                    limited = await session.call_tool("get_post", {"post_id": ID, "comment_limit": 1})
                    self.assertFalse(limited.isError)
                    self.assertEqual(limited.structuredContent["comments"], POST["comments"][:1])
                    self.assertEqual(limited.structuredContent["comment_count"], len(POST["comments"]))
                    # Read before the stdio process exits to check live flushing.
                    trace = (Path(logs) / "mcp.log").read_text(encoding="utf-8")
                    for marker in ("tools/list completed", "tools/call", "SDK_ERROR",
                                   "INVALID_POST_ID", "HTTP status=404", "POST_NOT_FOUND",
                                   "HTTP GET /api/posts/" + ID, "HTTP status=200",
                                   "include_comments=False completed", "elapsed_ms="):
                        self.assertIn(marker, trace)
                    for private in ("질문", "학생", "본문", "secret-query"):
                        self.assertNotIn(private, trace)
            finally:
                http.shutdown()
                thread.join()
