import os

os.environ["MONGO_DB"] = "jungle_board_test"  # db를 import하기 전에 테스트 DB로 바꾼다

import pytest
from openai import APIConnectionError, BadRequestError, RateLimitError

import embed as batch
from db import client, db
from seed_blog import save


def error(kind):
    return kind.__new__(kind)  # 생성자에 필요한 HTTP 객체 없이 종류만 흉내 낸다


@pytest.fixture
def sent(monkeypatch):
    assert db.name == "jungle_board_test"
    client.drop_database(db.name)
    sent = []
    monkeypatch.setattr(batch, "embed", lambda texts: (sent.extend(texts), [[1.0]] * len(texts))[1])
    yield sent
    client.drop_database(db.name)


def add(title="글", comments=0, **extra):
    post = {"title": title, "body": "본문", "tags": ["C"],
            "comments": [{"author": "a", "body": f"댓글{i}"} for i in range(comments)]} | extra
    return db.posts.insert_one(post).inserted_id


def state(pid):
    return batch.pending(db.posts.find_one({"_id": pid}))


def texts(pid, kind):
    return [c["text"] for c in db.chunks.find({"post_id": pid, "kind": kind})]


def test_embeds_body_and_comments_once(sent):
    pid = add(comments=1)
    assert state(pid) == "body"
    assert batch.run_once() == 60
    assert state(pid) is None
    assert sent == ["title: 글 | text: 태그: C\n\n본문", "title: 글 > 댓글 | text: 태그: C\n\n- a: 댓글0"]
    batch.run_once()
    assert len(sent) == 2


def test_new_comment_only_replaces_comment_chunk(sent):
    pid = add(comments=1)
    batch.run_once()
    db.posts.update_one({"_id": pid}, {"$push": {"comments": {"author": "b", "body": "추가"}}})
    assert state(pid) == "comments"
    batch.run_once()
    assert len(sent) == 3 and state(pid) is None
    assert texts(pid, "comments") == ["글 > 댓글\n태그: C\n\n- a: 댓글0\n- b: 추가"]
    assert len(texts(pid, "body")) == 1


def test_change_during_batch_stays_pending(sent, monkeypatch):
    pid = add(comments=1)

    def slow_embed(chunks):
        db.posts.update_one({"_id": pid}, {"$push": {"comments": {"author": "b", "body": "도중"}}})
        return [[1.0]] * len(chunks)

    monkeypatch.setattr(batch, "embed", slow_embed)
    batch.run_once()
    assert state(pid) == "comments"

    def edit(chunks):
        db.posts.update_one({"_id": pid}, {"$set": {"body": "바뀐 본문"}})
        return [[1.0]] * len(chunks)

    db.posts.update_one({"_id": pid}, {"$set": {"body_embedded": False}})
    monkeypatch.setattr(batch, "embed", edit)
    batch.run_once()
    assert state(pid) == "body"


@pytest.mark.parametrize("changed", [{"model": "다른 모델"}, {"dim": 1536}])
def test_model_change_remakes_body_and_comments(sent, monkeypatch, changed):
    pid, plain = add(comments=1), add("댓글 없는 글")
    batch.run_once()
    old = db.posts.find_one({"_id": pid})["embedding"]
    assert old == {"model": "gemini-embedding-2", "dim": 768}
    new = old | changed
    monkeypatch.setattr(batch, "EMBEDDING", new)
    assert state(pid) == state(plain) == "body"

    def limited_at_comments(chunks):
        if "댓글 |" in chunks[0]:
            raise error(RateLimitError)
        return [[1.0]] * len(chunks)

    fake = batch.embed
    monkeypatch.setattr(batch, "embed", limited_at_comments)
    batch.run_once()
    assert db.posts.find_one({"_id": pid})["embedding"] == old and state(pid) == "body"

    monkeypatch.setattr(batch, "embed", fake)
    sent.clear()
    batch.run_once()
    assert len(sent) == 3 and state(pid) is state(plain) is None
    assert db.posts.find_one({"_id": pid})["embedding"] == new
    assert len(texts(pid, "body")) == len(texts(pid, "comments")) == 1


def test_limit_stops_batch_and_keeps_old_chunks(sent, monkeypatch):
    first, second = add("하나"), add("둘")
    batch.run_once()
    db.posts.update_many({}, {"$set": {"body_embedded": False}})
    calls = []

    def limited(chunks):
        calls.append(chunks)
        raise error(RateLimitError)

    monkeypatch.setattr(batch, "embed", limited)
    assert batch.run_once() == 600
    assert len(calls) == 1
    assert state(first) == state(second) == "body"
    assert len(texts(first, "body")) == 1


def test_bad_post_does_not_block_others_but_outage_stops(sent, monkeypatch):
    bad, good = add("나쁜 글"), add("좋은 글")

    def picky(chunks):
        if "나쁜" in chunks[0]:
            raise error(BadRequestError)
        return [[1.0]] * len(chunks)

    monkeypatch.setattr(BadRequestError, "__str__", lambda e: "400")
    monkeypatch.setattr(batch, "embed", picky)
    assert batch.run_once() == 60
    assert (state(bad), state(good)) == ("body", None)

    calls = []

    def down(chunks):
        calls.append(chunks)
        raise error(APIConnectionError)

    add("셋째")
    monkeypatch.setattr(APIConnectionError, "__str__", lambda e: "연결 실패")
    monkeypatch.setattr(batch, "embed", down)
    assert batch.run_once() == 60
    assert len(calls) == 1


def test_reseed_marks_only_changed_posts(sent):
    seed = {"source_url": "u/1", "title": "t", "body": "본문 ![](https://x/1.png)", "tags": ["C"],
            "created_at": "2026-09-17T11:43:18+09:00"}
    save([seed])
    pid = db.posts.find_one()["_id"]
    db.posts.update_one({"_id": pid}, {"$push": {"comments": {"author": "a", "body": "b"}}})
    batch.run_once()
    save([seed | {"body": "본문 ![](https://x/2.png)"}])  # 이미지 주소는 벡터에 들어가지 않는다
    assert state(pid) is None
    save([seed | {"title": "새 제목"}])
    batch.run_once()
    assert texts(pid, "body")[0].startswith("새 제목") and texts(pid, "comments")[0].startswith("새 제목")
