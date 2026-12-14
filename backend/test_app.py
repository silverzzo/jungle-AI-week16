import os

os.environ["MONGO_DB"] = "jungle_board_test"  # db를 import하기 전에 테스트 DB로 바꾼다

import pytest
from openai import OpenAIError, RateLimitError

import app as app_module
from app import app
from db import client, db
from embed import EMBEDDING
from seed_blog import save, to_markdown

POST = {"title": "제목", "body": "본문", "author": "나", "tags": ["C", "C", " OS "]}


@pytest.fixture
def api():
    assert db.name == "jungle_board_test"
    client.drop_database(db.name)
    yield app.test_client()
    client.drop_database(db.name)


def test_create_then_read(api):
    made = api.post("/api/posts", json=POST)
    assert made.status_code == 201
    assert made.json["tags"] == ["C", "OS"]
    got = api.get(f"/api/posts/{made.json['id']}").json
    assert (got["title"], got["body"], got["comments"]) == ("제목", "본문", [])


def test_list_is_newest_first_without_body(api):
    api.post("/api/posts", json=POST | {"title": "먼저"})
    api.post("/api/posts", json=POST | {"title": "나중"})
    posts = api.get("/api/posts").json
    assert [p["title"] for p in posts] == ["나중", "먼저"]
    assert "body" not in posts[0]


def test_comment_is_appended(api):
    pid = api.post("/api/posts", json=POST).json["id"]
    for body in ("하나", "둘"):
        res = api.post(f"/api/posts/{pid}/comments", json={"author": "a", "body": body})
        assert res.status_code == 201
    assert [c["body"] for c in api.get(f"/api/posts/{pid}").json["comments"]] == ["하나", "둘"]


@pytest.mark.parametrize("bad", [
    {"title": "  "}, {"body": None}, {"author": 3}, {"title": "a" * 201},
    {"tags": "C"}, {"tags": [1]}, {"tags": [str(i) for i in range(11)]},
])
def test_bad_post_is_rejected_and_not_saved(api, bad):
    res = api.post("/api/posts", json=POST | bad)
    assert res.status_code == 400 and res.json["error"]
    assert db.posts.count_documents({}) == 0


def test_bad_json_and_ids(api):
    missing = "0" * 24
    assert api.post("/api/posts", data="x").status_code == 400
    assert api.get("/api/posts/abc").status_code == 400
    assert api.get(f"/api/posts/{missing}").status_code == 404
    comment = {"author": "a", "body": "b"}
    assert api.post(f"/api/posts/{missing}/comments", json=comment).status_code == 404


def test_pending_is_shown_in_list_and_detail(api):
    made = api.post("/api/posts", json=POST).json
    url = f"/api/posts/{made['id']}"
    seen = lambda: (api.get("/api/posts").json[0]["pending"], api.get(url).json["pending"])
    assert made["pending"] == "body" and seen() == ("body", "body")
    db.posts.update_one({}, {"$set": {"body_embedded": True, "embedding": EMBEDDING}})
    assert seen() == (None, None)
    api.post(f"{url}/comments", json={"author": "a", "body": "b"})
    assert seen() == ("comments", "comments")
    assert "comments" not in api.get("/api/posts").json[0]
    assert "embedding" not in api.get(url).json


def test_summary_sends_post_and_comments_without_image_urls(api, monkeypatch):
    sent = []
    monkeypatch.setattr(app_module, "chat", lambda m: (sent.extend(m), ("요약", None))[1])
    pid = api.post("/api/posts", json=POST | {"body": "앞 ![](https://x/i.png) 뒤"}).json["id"]
    api.post(f"/api/posts/{pid}/comments", json={"author": "a", "body": "댓글 의견"})
    res = api.post(f"/api/posts/{pid}/summary")
    assert (res.status_code, res.json) == (200, {"summary": "요약"})
    assert [m["role"] for m in sent] == ["system", "user"]
    user = sent[1]["content"]
    assert all(s in user for s in ("제목", "앞", "뒤", "댓글 의견")) and "https://x" not in user


def test_summary_failures_return_a_reason(api, monkeypatch):
    pid = api.post("/api/posts", json=POST).json["id"]
    limit = RateLimitError.__new__(RateLimitError)  # 생성자에 필요한 HTTP 응답 객체 없이 종류만 흉내 낸다

    def fail(error):
        def chat(_):
            raise error
        return chat

    for fake, status in [
        (fail(limit), 429), (fail(OpenAIError("down")), 502), (lambda _: (None, None), 502),
    ]:
        monkeypatch.setattr(app_module, "chat", fake)
        res = api.post(f"/api/posts/{pid}/summary")
        assert res.status_code == status and res.json["error"]
    assert api.post(f"/api/posts/{'0' * 24}/summary").status_code == 404


def test_seed_again_keeps_comments_tags_and_my_posts(api):
    seed = [{"source_url": "u/1", "title": "t", "body": "옛 본문", "tags": ["C"],
             "created_at": "2026-09-17T11:43:18+09:00"}]
    api.post("/api/posts", json=POST)
    assert save(seed) == 1
    pid = str(db.posts.find_one({"source_url": "u/1"})["_id"])
    api.post(f"/api/posts/{pid}/comments", json={"author": "a", "body": "댓글"})
    db.posts.update_one({"source_url": "u/1"}, {"$set": {"tags": ["C", "재귀"]}})

    seed[0]["body"] = "새 본문"
    assert save(seed) == 0
    post = api.get(f"/api/posts/{pid}").json
    assert (post["body"], post["tags"], len(post["comments"])) == ("새 본문", ["C", "재귀"], 1)
    assert db.posts.count_documents({}) == 2


def test_markdown_keeps_code_table_image_and_drops_ads():
    md = to_markdown(
        '<a <b><div class="contents_style"><h2>제목</h2>'
        '<pre class="cpp"><code>int a;\n\tint b;</code></pre>'
        '<table><tr><td>가</td><td>나</td></tr><tr><td>1</td><td>2</td></tr></table>'
        '<p><img src="https://x/i.png" alt=""></p>'
        '<div class="revenue_unit_wrap">반응형</div></div><p>본문 밖</p>'
    )
    assert "## 제목" in md
    assert "```cpp\nint a;\n\tint b;\n```" in md
    assert "| 가 | 나 |\n| --- | --- |\n| 1 | 2 |" in md
    assert "https://x/i.png" in md
    assert "반응형" not in md and "본문 밖" not in md
