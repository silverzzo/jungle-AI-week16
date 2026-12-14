import os

os.environ["MONGO_DB"] = "jungle_board_test"  # db를 import하기 전에 테스트 DB로 바꾼다

from types import SimpleNamespace

import pytest
from bson import ObjectId
from openai import OpenAIError
from pymongo.errors import PyMongoError

import rag
from app import app
from db import client, db


BELOW = rag.MIN_SCORE - 0.001


@pytest.fixture
def fake(monkeypatch):
    """글 2개(A는 조각 2개)를 저장하고 Gemini를 가짜로 바꾼다. 실제 호출은 없다."""
    assert db.name == "jungle_board_test"
    client.drop_database(db.name)
    a, b = db.posts.insert_many([{"title": "글 A"}, {"title": "글 B"}]).inserted_ids

    class Fake:
        ids = (str(a), str(b))
        answer = "답"
        sent = []
        chunks = [{"post_id": a, "text": "A 첫 조각", "score": 0.8},
                  {"post_id": b, "text": "B 조각", "score": 0.75},
                  {"post_id": a, "text": "A 둘째 조각", "score": rag.MIN_SCORE}]

        def chat(self, messages):
            self.sent = messages
            return self.answer, SimpleNamespace(prompt_tokens=100, completion_tokens=20)

    f = Fake()
    monkeypatch.setattr(rag, "embed_question", lambda q: [1.0])
    monkeypatch.setattr(rag, "top_chunks", lambda v: f.chunks)
    monkeypatch.setattr(rag, "chat", f.chat)
    yield f
    client.drop_database(db.name)


def ask(question="질문?"):
    return app.test_client().post("/api/rag/ask", json={"question": question})


def test_sends_numbered_chunks_and_returns_only_cited_posts(fake):
    fake.answer = "B에 따르면 그렇다. [자료 2]"
    res = ask()
    assert res.status_code == 200
    assert res.json == {"answer": "B에 따르면 그렇다. [자료 2]", "cited": True,
                        "sources": [{"numbers": [2], "id": fake.ids[1], "title": "글 B", "score": 0.75}]}
    assert fake.sent[0] == {"role": "system", "content": rag.PROMPT}
    assert fake.sent[1]["content"] == (
        "자료:\n[자료 1]\nA 첫 조각\n\n[자료 2]\nB 조각\n\n[자료 3]\nA 둘째 조각\n\n질문: 질문?")


@pytest.mark.parametrize("answer, numbers, score", [
    ("그렇다. [자료 3] 또 그렇다. [자료 1]", [1, 3], 0.8),
    ("그렇다. [자료 3]", [3], rag.MIN_SCORE),  # 인용한 조각의 점수다
])
def test_chunks_of_one_post_share_a_source(fake, answer, numbers, score):
    fake.answer = answer
    res = ask().json
    assert res["answer"] == answer
    assert [(s["numbers"], s["id"], s["score"]) for s in res["sources"]] == [(numbers, fake.ids[0], score)]


@pytest.mark.parametrize("raw, shown", [("답 [자료 9].", "답 ."), ("근거가 부족합니다.", "근거가 부족합니다.")])
def test_without_valid_number_every_sent_post_is_returned(fake, raw, shown):
    fake.answer = raw
    fake.chunks.append({"post_id": ObjectId(), "text": "버려진 조각", "score": 0.6})
    res = ask().json
    assert (res["answer"], res["cited"]) == (shown, False)
    assert [(s["numbers"], s["id"]) for s in res["sources"]] == [([1, 3], fake.ids[0]), ([2], fake.ids[1])]


def test_chunks_below_threshold_are_not_sent(fake):
    fake.chunks = [fake.chunks[0], fake.chunks[1] | {"score": BELOW}]
    ask()
    assert "A 첫 조각" in fake.sent[1]["content"] and "B 조각" not in fake.sent[1]["content"]


@pytest.mark.parametrize("scores", [[], [BELOW]])
def test_no_evidence_does_not_call_chat(fake, scores):
    fake.chunks = [{"post_id": ObjectId(), "text": "무관", "score": s} for s in scores]
    res = ask()
    assert res.status_code == 200 and res.json == {"answer": rag.NOT_FOUND, "cited": False, "sources": []}
    assert fake.sent == []


@pytest.mark.parametrize("raw, fixed, cited", [
    ("답 [자료 1][자료 2]", "답 [자료 1][자료 2]", {1, 2}),
    ("답 [자료 1, 2] 끝", "답 [자료 1][자료 2] 끝", {1, 2}),
    ("답 [자료1, 자료 2]", "답 [자료 1][자료 2]", {1, 2}),
    ("없는 번호 [자료 3][자료 0]", "없는 번호", set()),
    ("섞임 [자료 2, 9]", "섞임 [자료 2]", {2}),
    ("코드 argv[1]은 그대로", "코드 argv[1]은 그대로", set()),
])
def test_citations_are_checked(raw, fixed, cited):
    assert rag.check_citations(raw, 2) == (fixed, cited)


@pytest.mark.parametrize("question", ["", "  ", None, "가" * 501])
def test_bad_question_is_rejected(fake, question):
    assert ask(question).status_code == 400
    assert fake.sent == []


@pytest.mark.parametrize("empty", [None, "", " "])
def test_empty_answer_is_an_error(fake, empty):
    fake.answer = empty
    assert ask().status_code == 502


def test_log_keeps_every_step(fake):
    fake.answer = "답 [자료 2][자료 9]"
    fake.chunks.append({"post_id": ObjectId(), "text": "버려진 조각", "score": 0.6})
    res = ask()
    log = db.rag_logs.find_one()
    assert log["question"] == "질문?" and log["raw_answer"] == "답 [자료 2][자료 9]"
    assert {key: log[key] for key in ("answer", "cited", "sources")} == res.json
    assert log["answer"] == "답 [자료 2]"
    assert [(c["text"], c["score"], c.get("number")) for c in log["chunks"]] == [
        ("A 첫 조각", 0.8, 1), ("B 조각", 0.75, 2), ("A 둘째 조각", rag.MIN_SCORE, 3), ("버려진 조각", 0.6, None)]
    assert log["tokens"] == {"input": 100, "output": 20}
    assert set(log["ms"]) == {"embed", "search", "chat"} and "error" not in log


def test_log_keeps_dropped_chunks_when_nothing_is_found(fake):
    fake.chunks = [{"post_id": ObjectId(), "text": "무관", "score": BELOW}]
    ask()
    log = db.rag_logs.find_one()
    assert [c["score"] for c in log["chunks"]] == [BELOW]
    assert log["answer"] == rag.NOT_FOUND and "raw_answer" not in log


def test_failed_question_is_logged_and_still_an_error(fake, monkeypatch):
    def fail(_):
        raise OpenAIError("한도 초과")
    monkeypatch.setattr(rag, "chat", fail)
    assert ask().status_code == 502
    log = db.rag_logs.find_one()
    assert log["error"] == "OpenAIError: 한도 초과" and len(log["chunks"]) == 3 and "chat" in log["ms"]


def test_answer_survives_a_failed_log(fake, monkeypatch):
    def fail(*_, **__):
        raise PyMongoError("저장 실패")
    monkeypatch.setattr("pymongo.collection.Collection.insert_one", fail)
    assert ask().json["answer"] == "답"
