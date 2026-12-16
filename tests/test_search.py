import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import patch, MagicMock

from app import app
from post_search.service import PostSearch, embed, SearchError, build_chunks, parse_filters, rank_posts
from post_search.ranking import keywords


class SearchTests(unittest.TestCase):
    def test_korean_dates(self):
        self.assertEqual(keywords("12월 10일"), keywords("12/10"))
        self.assertIn("bfs", keywords("BFS에서"))

    def test_filters(self):
        now = datetime(2026, 12, 15, tzinfo=timezone.utc)
        _, f = parse_filters({"tags": ["A", "B"], "end_date": "2026-12-14"}, now)
        self.assertEqual(f["tags"], {"$in": ["A", "B"]})
        self.assertEqual(f["created_at"]["$lt"], now - timedelta(hours=9))
        _, f = parse_filters({"recent_days": 2}, now)
        self.assertEqual(f["created_at"]["$gte"], now - timedelta(days=2))

    def test_bad_filters(self):
        for data in [{"recent_days": True}, {"start_date": "2026-02-30"},
                     {"recent_days": 1, "end_date": "2026-01-01"},
                     {"start_date": "2026-01-02", "end_date": "2026-01-01"},
                     {"tags": [{"$ne": "x"}]}, {"limit": 40}]:
            res = app.test_client().post("/api/posts/search", json=data)
            self.assertEqual(res.status_code, 400)

    @patch("post_search.service.embed")
    def test_chunks_and_incremental_update(self, embed):
        embed.side_effect = lambda texts: [[1., 0.] for _ in texts]
        post = dict(title="BFS", body="queue", comments=[{"body": "visit"}])
        old = build_chunks(post, [])
        self.assertEqual(len(old), 2)
        self.assertTrue(all(c["text"].startswith("BFS") for c in old))
        post["comments"][0]["body"] = "updated"
        build_chunks(post, old)
        self.assertEqual(len(embed.call_args.args[0]), 1)

    def test_threshold_and_post_deduplication(self):
        rows = {
            (1, 0): dict(terms=["jwt"], vector=[0., 1.]),
            (2, 0): dict(terms=["jwt", "token"], vector=[0., 1.]),
            (2, 1): dict(terms=[], vector=[1., 0.]),
            (3, 0): dict(terms=[], vector=[0.45, 0.893]),
            (4, 0): dict(terms=[], vector=[0.44, 0.898]),
        }
        self.assertEqual(set(rank_posts(rows, "jwt token", [1., 0.])), {2, 3})
        self.assertIn(1, rank_posts(rows, "jwt", [1., 0.]))
        rows[(1, 1)] = dict(terms=["token"], vector=[0., 1.])
        self.assertIn(1, rank_posts(rows, "jwt token", [1., 0.]))

    @patch("post_search.service.embed", side_effect=SearchError("EMBEDDING_FAILED", "실패", 502))
    def test_failure_without_retry(self, embed):
        from app import post_search
        with patch.object(post_search, "posts") as posts, patch.object(post_search, "index") as index:
            posts.find.return_value.sort.return_value = [{"_id": 1}]
            index.find.return_value = [{"_id": 1, "chunks": [{}]}]
            res = app.test_client().post("/api/posts/search", json={"keyword": "BFS"})
        self.assertEqual(res.status_code, 502)
        self.assertEqual(res.json["code"], "EMBEDDING_FAILED")
        embed.assert_called_once()

    @patch.dict("os.environ", OPENAI_API_KEY="test")
    @patch("post_search.service.OpenAI")
    def test_embedding_batch(self, factory):
        api = factory.return_value.__enter__.return_value.embeddings.create
        api.return_value.data = [
            SimpleNamespace(index=1, embedding=[0., 3.] + [0.] * 766),
            SimpleNamespace(index=0, embedding=[2.] + [0.] * 767),
        ]
        self.assertEqual([v[:2] for v in embed(["A", "B"])], [[1., 0.], [0., 1.]])
        self.assertEqual(factory.call_args.kwargs["max_retries"], 0)
        self.assertEqual(api.call_args.kwargs["dimensions"], 768)
        self.assertEqual(api.call_args.kwargs["model"], "text-embedding-3-small")

    @patch("post_search.service.embed", return_value=[[1., 0.]])
    def test_tie_latest_and_cap(self, _):
        search = PostSearch({"posts": MagicMock(), "search_posts_index": MagicMock(), "board_embedding_cache": MagicMock()})
        chunk = {"terms": ["bfs"], "vector": [1., 0.]}
        search.index.find.return_value = [{"_id": i, "chunks": [chunk, chunk]} for i in range(12)]
        cursor = search.posts.find.return_value
        cursor.sort.return_value = [
            {"_id": i, "created_at": datetime(2026, 12, i+1, tzinfo=timezone.utc)}
            for i in reversed(range(12))
        ]
        result = search.search({"keyword": "BFS"})
        cursor.sort.assert_called_once_with([("created_at", -1), ("_id", -1)])
        self.assertEqual([p["post_id"] for p in result["posts"]], [str(i) for i in range(11, 1, -1)])


    def test_exact_embedding_cache(self):
        from embedding_cache import cached_embeddings

        class Cache(dict):
            def find(self, query):
                return [self[key] for key in query["_id"]["$in"] if key in self]

            def update_one(self, query, update, *, upsert):
                key = query["_id"]
                self.setdefault(key, {"_id": key, **update["$setOnInsert"]})

        cache = Cache()
        generate = MagicMock(return_value=[[1., 0.]])
        self.assertEqual(cached_embeddings(cache, "model", 2, ["same", "same"], generate),
                         [[1., 0.], [1., 0.]])
        self.assertEqual(cached_embeddings(cache, "model", 2, ["same"], generate), [[1., 0.]])
        generate.assert_called_once_with(["same"])
        cached_embeddings(cache, "other-model", 2, ["same"], generate)
        self.assertEqual(generate.call_count, 2)


    @patch("post_search.service.embed", return_value=[[1., 0.], [1., 0.]])
    def test_duplicate_candidates(self, mock_embed):
        from bson import ObjectId
        posts, index = MagicMock(), MagicMock()
        search = PostSearch({"posts": posts, "search_posts_index": index, "board_embedding_cache": MagicMock()})
        good, weak, unrelated = [ObjectId() for _ in range(3)]
        posts.find.return_value = [{"_id": key, "title": str(key)} for key in (good, weak, unrelated)]
        matching = dict(text="제목\\nBFS 방문 큐", terms=["bfs"], vector=[1., 0.])
        index.find.return_value = [
            {"_id": good, "duplicate_title": matching, "duplicate_body": [matching, matching], "chunks": [], "comment_start": 0},
            {"_id": weak, "duplicate_title": matching, "duplicate_body": [dict(matching, vector=[-0.1, 0.995])],
             "chunks": [matching], "comment_start": 0},
            {"_id": unrelated, "duplicate_title": dict(matching, vector=[0., 1.]), "duplicate_body": [dict(matching, terms=["other"], vector=[0., 1.])],
             "chunks": [], "comment_start": 0},
        ]
        result = search.detect_duplicate({"title": "BFS", "body": "BFS 방문"})
        self.assertEqual(result["count"], 1)
        self.assertEqual(result["candidates"][0]["post_id"], str(good))
        self.assertEqual(result["candidates"][0]["similarity"], 1.)
        self.assertIn("BFS", result["candidates"][0]["excerpt"])
        index.find.return_value[0]["duplicate_body"] = [dict(matching, vector=[0.5, 0.8660254])]
        self.assertAlmostEqual(search.detect_duplicate({"title": "BFS", "body": "BFS 방문"})
                               ["candidates"][0]["similarity"], 0.7)
        self.assertEqual(mock_embed.call_count, 2)
        mock_embed.assert_called_with(["BFS", "BFS 방문"])

    @patch("post_search.service.token_count", return_value=20)
    @patch("post_search.service.embed", return_value=[[1., 0.], [1., 0.]])
    def test_duplicate_excludes_meeting_on_different_date(self, _embed, _token_count):
        from bson import ObjectId
        posts, index = MagicMock(), MagicMock()
        search = PostSearch({"posts": posts, "search_posts_index": index, "board_embedding_cache": MagicMock()})
        wrong_day, same_day = ObjectId(), ObjectId()
        posts.find.return_value = [
            {"_id": wrong_day, "title": "정글 16주차 12/14 회의 공지"},
            {"_id": same_day, "title": "12월 16일 회의 공지"},
        ]
        index.find.return_value = []
        for post in posts.find.return_value:
            matching = dict(text="회의 장소를 안내합니다.", terms=["회의", "장소"], vector=[1., 0.])
            index.find.return_value.append({
                "_id": post["_id"], "duplicate_title": matching, "duplicate_body": [matching],
                "chunks": [], "comment_start": 0,
            })
        draft = {"title": "회의 장소", "body": "12/16 회의 장소는 6회의실입니다."}
        result = search.detect_duplicate(draft)
        self.assertEqual([row["post_id"] for row in result["candidates"]], [str(same_day)])
        index.find.return_value.pop()
        self.assertEqual(search.detect_duplicate(draft), {"count": 0, "candidates": []})
        draft["body"] = "12일 회의실은 4회의실입니다."
        self.assertEqual(search.detect_duplicate(draft), {"count": 0, "candidates": []})
        draft["body"] = "14일 회의실은 7회의실입니다."
        self.assertEqual(search.detect_duplicate(draft)["candidates"][0]["post_id"], str(wrong_day))

    def test_duplicate_invalid_draft(self):
        response = app.test_client().post("/api/posts/duplicates", json={"title": "BFS"})
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json["code"], "INVALID_DRAFT")

    def test_duplicate_condition_coverage_rewards_local_phrases(self):
        from post_search.ranking import condition_coverage, condition_features
        query = condition_features(("bfs", "넣", "방문", "처리"))
        weights = {"bfs": 1., "넣": 3., "방문": 1., "처리": 1.}
        matching = condition_features(("bfs",), ("넣", "방문", "처리"))
        scattered = condition_features(("bfs", "넣"), ("처리", "방문"))
        self.assertGreater(condition_coverage(query, matching, weights),
                           condition_coverage(query, scattered, weights))
