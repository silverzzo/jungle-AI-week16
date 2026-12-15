import asyncio
import unittest
from unittest.mock import AsyncMock, patch

import httpx

from agent.service import run_agent
from rag.qa import merge_answers

POST_ID = "65b000000000000000000001"
POST = dict(id=POST_ID, title="검색 글", author="학생", tags=["BFS"], body="본문",
            created_at="2026-12-14", comments=[])
ROW = {key: POST[key] for key in ("title", "author", "tags", "created_at")}
ROW["post_id"] = POST_ID
SEARCH_PLAN = dict(intent="search", tags=["BFS"], detail_limit=0, include_comments=False)


class AgentTests(unittest.IsolatedAsyncioTestCase):
    async def run_board(self, transport, question="BFS 태그 글 찾아줘", plan=None):
        client = httpx.AsyncClient(base_url="http://board", transport=httpx.MockTransport(transport))
        with patch("agent.service.httpx.AsyncClient", return_value=client):
            if plan is None:
                return await run_agent(question, "http://board")
            with patch("agent.service.plan_request", AsyncMock(return_value=plan)):
                return await run_agent(question, "http://board")

    async def test_search_fetches_details_only_when_needed(self):
        for detail_limit in (0, 1):
            paths = []

            def respond(request):
                paths.append(request.url.path)
                if request.url.path == "/api/posts/search":
                    self.assertEqual(request.content, b'{"tags":["BFS"]}')
                    return httpx.Response(200, json=dict(posts=[ROW], count=1, message=""))
                return httpx.Response(200, json=POST)

            result = await self.run_board(respond, plan={**SEARCH_PLAN, "detail_limit": detail_limit})
            self.assertEqual(result["status"], "answered")
            self.assertEqual(paths, ["/api/posts/search"] + [f"/api/posts/{POST_ID}"] * detail_limit)
            if detail_limit:
                self.assertIsNone(result["details"][0]["comments"])

    async def test_retry_counts_toward_five_calls(self):
        paths = []

        def respond(request):
            paths.append(request.url.path)
            if len(paths) == 1:
                raise httpx.ReadTimeout("timed out")
            if len(paths) == 2:
                return httpx.Response(200, json=dict(posts=[ROW] * 4, count=4, message=""))
            return httpx.Response(200, json=POST)

        result = await self.run_board(respond, plan={**SEARCH_PLAN, "detail_limit": 4})
        self.assertEqual(len(paths), 5)
        self.assertEqual(result["code"], "CALL_LIMIT")
        self.assertEqual(len(result["details"]), 3)

    async def test_no_results_and_permanent_error(self):
        async def lookup(status):
            calls = []

            def respond(request):
                calls.append(request.url.path)
                return httpx.Response(status, json={})

            result = await self.run_board(respond, "/posts/" + POST_ID)
            self.assertEqual(calls, [f"/api/posts/{POST_ID}"])
            return result

        self.assertEqual((await lookup(404))["status"], "no_results")
        self.assertEqual((await lookup(403))["status"], "tool_error")

    async def test_rag_status_and_total_deadline(self):
        def no_evidence(request):
            self.assertEqual(request.url.path, "/api/agent/rag")
            return httpx.Response(200, json={
                "status": "insufficient_evidence", "answer_items": [], "unverified_items": ["비용"],
            })

        result = await self.run_board(no_evidence, "비용은 얼마야?", plan={"intent": "rag"})
        self.assertEqual(result["status"], "insufficient_evidence")

        async def slow_response(_request):
            await asyncio.sleep(60)

        with patch("agent.service.DEADLINE_SECONDS", 0.05):
            result = await self.run_board(slow_response, POST_ID)
        self.assertEqual(result["code"], "DEADLINE")

    async def test_invalid_search_filters_never_call_a_tool(self):
        result = await self.run_board(lambda _: self.fail("invalid request reached board"),
                                      plan={**SEARCH_PLAN, "recent_days": -1})
        self.assertEqual(result["code"], "INVALID_PERIOD")

    def test_rag_sources_stay_with_their_answers(self):
        source = dict(post_id=POST_ID, title="발표", url=f"/posts/{POST_ID}", chunks=[])
        result = merge_answers(
            ["장소", "비용"],
            [dict(status="answered", answer="강의실", sources=[source], unverified_items=[]),
             dict(status="insufficient_evidence")],
            [],
            item_sources=True,
        )
        self.assertEqual(result["answer_items"][0]["sources"][0]["post_id"], POST_ID)
        self.assertEqual(result["unverified_items"], ["비용"])
