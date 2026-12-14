import os

os.environ["MONGO_DB"] = "jungle_board_test"  # db를 import하기 전에 테스트 DB로 바꾼다

import pytest

import search
from db import client, db
from embed import EMBEDDING


@pytest.fixture(autouse=True)
def clean_db():
    assert db.name == "jungle_board_test"
    client.drop_database(db.name)
    yield
    client.drop_database(db.name)


def add(vectors, embedding=EMBEDDING):
    pid = db.posts.insert_one({"embedding": embedding}).inserted_id
    db.chunks.insert_many({"post_id": pid, "kind": "body", "text": t, "vector": v} for t, v in vectors.items())
    return pid


def test_returns_k_closest_in_order():
    a = add({"반대": [-1.0, 0.0], "같음": [1.0, 0.0]})
    b = add({"비슷": [0.8, 0.6], "무관": [0.0, 1.0]})
    found = search.top_chunks([1.0, 0.0], k=3)
    assert [(c["post_id"], c["text"]) for c in found] == [(a, "같음"), (b, "비슷"), (b, "무관")]
    assert [c["score"] for c in found] == pytest.approx([1.0, 0.8, 0.0])


def test_same_post_can_fill_every_place():
    add({str(i): [1.0, 0.0] for i in range(6)})
    add({"다른 글": [0.0, 1.0]})
    found = search.top_chunks([1.0, 0.0])
    assert len(found) == 5 and "다른 글" not in [c["text"] for c in found]


def test_ignores_other_models_and_empty_db():
    assert search.top_chunks([1.0, 0.0]) == []
    add({"옛 모델": [1.0, 0.0]}, EMBEDDING | {"model": "old"})
    add({"옛 차원": [1.0, 0.0, 0.0]}, EMBEDDING | {"dim": 3})
    add({"지금": [0.0, 1.0]})
    assert [c["text"] for c in search.top_chunks([1.0, 0.0])] == ["지금"]


def test_question_uses_search_format(monkeypatch):
    monkeypatch.setattr(search, "embed", lambda texts: [texts])
    assert search.embed_question("스택이 뭐야?") == ["task: search result | query: 스택이 뭐야?"]
