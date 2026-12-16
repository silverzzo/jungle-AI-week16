import asyncio
import json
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
    async def test_agent_writing_recommends_from_labeled_draft(self):
        body = "BFS 방문 순서가 궁금합니다. " * 40
        writing = {"title": "BFS 방문 순서 질문", "tags": ["BFS"]}
        with patch("agent.service.recommend_writing", AsyncMock(return_value=writing)) as recommend:
            result = await self.run_board(lambda _: self.fail("writing should not search the board"),
                                          f"제목과 태그 추천해줘\n본문: {body}")
        recommend.assert_awaited_once_with(title="", body=body.strip())
        self.assertEqual(result["writing"], writing)

    async def test_draft_check_recommends_only_when_no_duplicates(self):
        draft = {"title": "", "body": "BFS 방문 순서가 궁금합니다."}
        candidate = dict(post_id=POST_ID, title="BFS", similarity=0.8, title_similarity=0.7,
                         body_similarity=0.9, excerpt="BFS 방문 순서")
        writing = {"title": "BFS 방문 순서 질문", "tags": ["BFS"]}
        for candidates in ([candidate], []):
            paths = []

            def respond(request):
                paths.append(request.url.path)
                self.assertEqual(json.loads(request.content), {"title": draft["body"], "body": draft["body"]})
                return httpx.Response(200, json={"count": len(candidates), "candidates": candidates})

            client = httpx.AsyncClient(base_url="http://board", transport=httpx.MockTransport(respond))
            with (patch("agent.service.httpx.AsyncClient", return_value=client),
                  patch("agent.service.recommend_writing", AsyncMock(return_value=writing)) as recommend):
                result = await run_agent("", "http://board", draft=draft)
            self.assertEqual(paths, ["/api/posts/duplicates"])
            if candidates:
                self.assertEqual(result["duplicate_candidates"], candidates)
                recommend.assert_not_awaited()
            else:
                self.assertEqual(result["writing"], writing)
                recommend.assert_awaited_once_with(**draft)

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

    async def test_comment_summary_searches_then_sends_all_comments(self):
        comments = [dict(author="학생", body=str(index), created_at="2026-12-14") for index in range(101)]
        paths = []

        def respond(request):
            paths.append(request.url.path)
            if request.url.path == "/api/posts/search":
                return httpx.Response(200, json=dict(posts=[ROW], count=1, message=""))
            return httpx.Response(200, json={**POST, "comments": comments})

        question = "검색 글의 댓글 흐름을 정리해줘"
        with patch("agent.service.summarize_comments", AsyncMock(return_value="논의 흐름")) as summarize:
            result = await self.run_board(respond, question, plan={
                "intent": "comment_summary", "keyword": "검색 글",
            })
        self.assertEqual(paths, ["/api/posts/search", f"/api/posts/{POST_ID}"])
        self.assertEqual(summarize.await_args.args[1]["comments"], comments)
        self.assertEqual(result["comment_summary"]["comment_count"], 101)

    async def test_comment_summary_requires_a_target_and_skips_model_for_empty_post(self):
        plan = {"intent": "comment_summary"}
        result = await self.run_board(lambda _: self.fail("no target"), "이 게시글 댓글 흐름을 정리해줘", plan=plan)
        self.assertEqual(result["code"], "POST_REQUIRED")

        with patch("agent.service.summarize_comments", AsyncMock()) as summarize:
            result = await self.run_board(lambda _: httpx.Response(200, json=POST),
                                          f"/posts/{POST_ID} 댓글 흐름을 정리해줘", plan=plan)
        summarize.assert_not_awaited()
        self.assertEqual(result["comment_summary"]["comment_count"], 0)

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

    async def test_labeled_duplicate_draft_reaches_only_the_duplicate_tool(self):
        body = "BFS에서 언제 방문 처리하나요?\n" + "본문 " * 200
        candidate = dict(post_id=POST_ID, title="BFS 방문 처리", similarity=0.83,
                         title_similarity=0.8, body_similarity=0.85, excerpt="큐에 넣을 때 방문 처리합니다.")
        requests = []

        def respond(request):
            requests.append(request.url.path)
            self.assertEqual(json.loads(request.content), {"title": "방문 처리", "body": body.strip()})
            return httpx.Response(200, json={"count": 1, "candidates": [candidate]})

        result = await self.run_board(respond, f"중복되는 글이 있는지 확인해줘.\n\n제목: 방문 처리\n본문: {body}")
        self.assertEqual(requests, ["/api/posts/duplicates"])
        self.assertEqual(result, {"status": "answered", "duplicate_candidates": [candidate]})

    async def test_duplicate_no_results_and_missing_draft(self):
        title, body = "BFS 방문 처리", "언제 방문을 표시하나요?"
        plan = dict(intent="duplicate", draft_title=title, draft_body=body)
        result = await self.run_board(
            lambda _: httpx.Response(200, json={"count": 0, "candidates": []}),
            f"'{title}'라는 글을 올리고 싶어. 내용은 '{body}' 중복이 있을까?",
            plan=plan,
        )
        self.assertEqual(result["status"], "no_results")
        result = await self.run_board(
            lambda _: self.fail("incomplete draft reached a tool"),
            f"'{title}'라는 글을 올려도 될까?",
            plan={**plan, "draft_body": None},
        )
        self.assertEqual(result["status"], "invalid_input")
        self.assertEqual(result["code"], "DRAFT_REQUIRED")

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
