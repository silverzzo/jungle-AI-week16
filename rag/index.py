"""MongoDB 작업 관리, 임베딩 생성, 게시글 벡터 조회."""

import hashlib
import json
import logging
import math
import os
from datetime import datetime, timedelta, timezone
from threading import Event, RLock, Thread

from bson import ObjectId
from openai import APIConnectionError, APIError, OpenAI
from pymongo import ReturnDocument
from pymongo.errors import PyMongoError

from embedding_cache import cached_embeddings
from .chunks import chunk_post, token_count
from .documents import build_rag_document

MODEL = "text-embedding-3-small"
DIMENSIONS = 768
MAX_QUERY_TOKENS = 8192
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 10
RECONCILE_SECONDS = 15
POST_FIELDS = {"title": 1, "body": 1, "tags": 1, "comments": 1}
logger = logging.getLogger(__name__)


class InvalidEmbedding(ValueError):
    """API가 비교에 사용할 수 없는 벡터를 반환했습니다."""


def openai_client():
    return OpenAI(timeout=20.0, max_retries=0)


def embed_text(client, text):
    response = client.embeddings.create(
        model=MODEL, dimensions=DIMENSIONS, encoding_format="float", input=text,
    )
    if not response.data:
        raise InvalidEmbedding("임베딩 응답에 벡터가 없습니다.")
    vector = response.data[0].embedding
    if len(vector) != DIMENSIONS or not all(map(math.isfinite, vector)) or not math.hypot(*vector):
        raise InvalidEmbedding("임베딩 응답의 벡터 형식이 올바르지 않습니다.")
    return vector


def cosine_scores(rows, query_vector):
    query_norm = math.hypot(*query_vector)
    scores = {}
    for row in rows:
        vector = row["embedding"]
        dot_product = math.fsum(a * b for a, b in zip(query_vector, vector, strict=True))
        scores[row["_id"]] = dot_product / (query_norm * math.hypot(*vector))
    return scores


def retryable(error):
    if isinstance(error, APIConnectionError):
        return True
    status = getattr(error, "status_code", 0) or 0
    return (
        status in (408, 409, 429) or status >= 500
    ) and getattr(error, "code", None) != "insufficient_quota"


def now():
    return datetime.now(timezone.utc)


def document_revision(post):
    document = build_rag_document(post)
    encoded = json.dumps(document, ensure_ascii=False, sort_keys=True).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


class RagIndex:
    def __init__(self, database):
        self.posts = database["posts"]
        self.embedding_cache = database["board_embedding_cache"]
        self.states = database["rag_index_state"]
        self.chunks = database["rag_chunks"]
        self.lock = RLock()
        self.thread = None
        self.stop = Event()

    def enqueue(self, post, revision):
        """같은 글에는 최신 개정의 작업만 남깁니다."""
        pending = {
            "requested_revision": revision,
            "build_version": ObjectId(),
            "status": "pending",
            "retries": 0,
            "ready_at": now(),
        }
        self.states.update_one({"_id": post["_id"]}, {"$setOnInsert": pending}, upsert=True)
        self.states.update_one(
            {"_id": post["_id"], "requested_revision": {"$ne": revision}},
            {"$set": pending, "$unset": {"run_token": "", "last_error": ""}},
        )

    def notify_saved(self, post_id):
        """게시글 저장이 성공하면 등록 실패는 다음 동기화에서 복구합니다."""
        try:
            post = self.posts.find_one({"_id": post_id}, POST_FIELDS)
            if post is not None:
                self.enqueue(post, document_revision(post))
        except PyMongoError as error:
            logger.warning("RAG 작업 등록 실패 (%s)", type(error).__name__)

    def reconcile(self):
        with self.lock:
            revisions = {
                state["_id"]: state["requested_revision"]
                for state in self.states.find({}, {"requested_revision": 1})
            }
            for post in self.posts.find({}, POST_FIELDS):
                revision = document_revision(post)
                if revision != revisions.get(post["_id"]):
                    self.enqueue(post, revision)

    def initialize(self):
        self.chunks.create_index(
            [("post_id", 1), ("version", 1), ("chunk_index", 1)], unique=True,
        )
        self.states.create_index([("status", 1), ("ready_at", 1)])
        self.states.update_many(
            {"status": "running"},
            {"$set": {"status": "pending", "ready_at": now()}, "$unset": {"run_token": ""}},
        )
        for state in self.states.find({}, {"active_version": 1, "previous_version": 1, "build_version": 1}):
            self.chunks.delete_many({
                "post_id": state["_id"],
                "version": {"$nin": [
                    state.get("active_version"), state.get("previous_version"), state.get("build_version"),
                ]},
            })

    def start(self):
        with self.lock:
            if self.thread is None:
                self.thread = Thread(target=self.run, name="rag-index", daemon=True)
                self.thread.start()

    def run(self):
        initialized = False
        next_reconcile = now()
        while not self.stop.is_set():
            try:
                if not initialized:
                    self.initialize()
                    initialized = True
                    next_reconcile = now()
                if now() >= next_reconcile:
                    self.reconcile()
                    next_reconcile = now() + timedelta(seconds=RECONCILE_SECONDS)
                if os.environ.get("OPENAI_API_KEY") and self.process_next():
                    continue
            except (PyMongoError, OSError) as error:
                logger.warning("RAG 워커 작업을 다시 시도합니다 (%s)", type(error).__name__)
                initialized = False
            self.stop.wait(1)

    @staticmethod
    def job_filter(job):
        return {"_id": job["_id"], "status": "running", "run_token": job["run_token"]}

    def process_next(self, client=None):
        job = self.states.find_one_and_update(
            {"status": "pending", "ready_at": {"$lte": now()}},
            {"$set": {"status": "running", "run_token": ObjectId()}},
            sort=[("ready_at", 1), ("_id", 1)],
            return_document=ReturnDocument.AFTER,
        )
        if job is None:
            return False
        try:
            self.build(job, client)
        except (APIError, ValueError) as error:
            self.fail(job, error)
        return True

    def build(self, job, client):
        post_id, version = job["_id"], job["build_version"]
        with self.lock:
            post = self.posts.find_one({"_id": post_id}, POST_FIELDS)
            if post is None:
                self.states.delete_one(self.job_filter(job))
                self.chunks.delete_many({"post_id": post_id})
                return
            revision = document_revision(post)
            if revision != job["requested_revision"]:
                self.enqueue(post, revision)
                self.chunks.delete_many({"post_id": post_id, "version": version})
                return

        reusable_versions = [version]
        if job.get("active_version") is not None:
            reusable_versions.append(job["active_version"])
        cached = {
            row["text"]: row["embedding"]
            for row in self.chunks.find(
                {"post_id": post_id, "version": {"$in": reusable_versions}}, {"text": 1, "embedding": 1},
            )
        }
        tags = list(post.get("tags") or [])
        for index, text in enumerate(chunk_post(post)):
            if not self.states.find_one(self.job_filter(job), {"_id": 1}):
                self.chunks.delete_many({"post_id": post_id, "version": version})
                return
            if text not in cached:
                if client is None:
                    client = openai_client()
                cached[text] = cached_embeddings(
                    self.embedding_cache, MODEL, DIMENSIONS, [text],
                    lambda texts: [embed_text(client, value) for value in texts],
                )[0]
            identity = {"post_id": post_id, "version": version, "chunk_index": index}
            self.chunks.update_one(identity, {"$set": {
                "text": text, "embedding": cached[text], "tags": tags,
            }}, upsert=True)
        self.publish(job)

    def publish(self, job):
        post_id, version = job["_id"], job["build_version"]
        previous = job.get("active_version")
        with self.lock:
            post = self.posts.find_one({"_id": post_id}, POST_FIELDS)
            revision = document_revision(post) if post is not None else None
            if revision != job["requested_revision"]:
                if post is not None:
                    self.enqueue(post, revision)
                else:
                    self.states.delete_one(self.job_filter(job))
                self.chunks.delete_many({"post_id": post_id, "version": version})
                return

            result = self.states.update_one(
                self.job_filter(job),
                {
                    "$set": {"status": "ready", "active_version": version, "previous_version": previous},
                    "$unset": {"build_version": "", "run_token": "", "last_error": ""},
                },
            )
            if result.modified_count:
                self.chunks.delete_many({"post_id": post_id, "version": {"$nin": [version, previous]}})
            else:
                self.chunks.delete_many({"post_id": post_id, "version": version})

    def fail(self, job, error):
        if retryable(error) and job["retries"] < MAX_RETRIES:
            updates = {
                "status": "pending",
                "retries": job["retries"] + 1,
                "ready_at": now() + timedelta(seconds=RETRY_DELAY_SECONDS),
            }
        else:
            updates = {"status": "failed"}

        self.states.update_one(
            self.job_filter(job),
            {"$set": {**updates, "last_error": type(error).__name__}, "$unset": {"run_token": ""}},
        )
        logger.warning("RAG 임베딩 작업 %s (%s)", updates["status"], type(error).__name__)

    def post_titles(self, post_ids):
        return {
            post["_id"]: post["title"]
            for post in self.posts.find({"_id": {"$in": list(post_ids)}}, {"title": 1})
        }

    def active_chunks(self):
        """게시글마다 발행된 버전의 청크를 같은 시점에 읽습니다."""
        with self.lock:
            versions = {
                state["_id"]: state["active_version"]
                for state in self.states.find({"active_version": {"$exists": True}}, {"active_version": 1})
            }
            posts = self.posts.find({"_id": {"$in": list(versions)}}, {"_id": 1})
            return [
                row
                for post in posts
                for row in self.chunks.find({"post_id": post["_id"], "version": versions[post["_id"]]})
            ]

    def search(self, query, limit, client=None):
        if not query.strip() or token_count(query) > MAX_QUERY_TOKENS:
            raise ValueError("검색 질문은 비어 있지 않아야 하며 8,192토큰 이하여야 합니다.")
        rows = self.active_chunks()
        if not rows:
            return []

        query_vector = embed_text(client if client is not None else openai_client(), query)
        scores = cosine_scores(rows, query_vector)
        titles = self.post_titles({row["post_id"] for row in rows})
        matches = []
        for row in rows:
            post_id = row["post_id"]
            if post_id not in titles:
                continue
            matches.append({
                "post_id": str(post_id),
                "title": titles[post_id],
                "url": f"/posts/{post_id}",
                "chunk_index": row["chunk_index"],
                "text": row["text"],
                "tags": row["tags"],
                "score": scores[row["_id"]],
            })
        matches.sort(key=lambda item: (-item["score"], item["post_id"], item["chunk_index"]))
        return matches[:limit]
