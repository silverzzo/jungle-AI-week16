"""게시판 검색 전용 색인. 게시글별로 모든 청크를 한 번에 교체한다."""
import hashlib
import logging
import math
import os
import re
import threading
from collections import defaultdict
from datetime import datetime, timedelta, timezone

from bson import BSON, ObjectId
from openai import APIError, OpenAI

from embedding_cache import cached_embeddings
from .ranking import (bm25_scores, condition_coverage, condition_features, explicit_dates,
                      inverse_document_frequency, keywords)
from .chunks import chunk_post_sections, token_count

KST = timezone(timedelta(hours=9))
MODEL = "text-embedding-3-small"
DIMENSIONS = 768
RRF_CONSTANT = 60
DUPLICATE_TITLE_WEIGHT = 0.40
DUPLICATE_BODY_WEIGHT = 0.60
DUPLICATE_MIN_SIMILARITY = 0.45
DUPLICATE_COMMENT_BONUS = 0.002
DUPLICATE_CANDIDATES_PER_CHANNEL = 10
DUPLICATE_CONDITION_BONUS = 0.16
SEARCH_INDEX_VERSION = 3
FIELDS = {"title": 1, "body": 1, "comments": 1, "tags": 1}
log = logging.getLogger(__name__)


class SearchError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.status = status


def parse_filters(data, now):
    if not isinstance(data, dict) or data.keys() - {"keyword", "tags", "start_date", "end_date", "recent_days"}:
        raise SearchError("INVALID_FILTER", "검색 조건을 JSON 객체로 확인해 주세요.")
    keyword = data.get("keyword", "")
    tags = data.get("tags", [])
    if not isinstance(keyword, str) or len(keyword) > 500:
        raise SearchError("INVALID_KEYWORD", "검색어는 500자 이내 문자열이어야 합니다.")
    if not isinstance(tags, list) or len(tags) > 10 or any(
        not isinstance(t, str) or not t.strip() or len(t) > 24 for t in tags
    ):
        raise SearchError("INVALID_TAGS", "태그는 각 1~24자, 최대 10개까지 입력하세요.")
    filters = {}
    if tags:
        filters["tags"] = {"$in": [t.strip() for t in tags]}
    dates = {}
    if "recent_days" in data:
        days = data["recent_days"]
        if type(days) is not int or not 1 <= days <= 36500 or {"start_date", "end_date"} & data.keys():
            raise SearchError("INVALID_PERIOD", "최근 일수는 날짜 범위 없이 1~36500 사이 정수로 입력하세요.")
        dates = {"$gte": now - timedelta(days=days), "$lte": now}
    else:
        try:
            for field, op in (("start_date", "$gte"), ("end_date", "$lt")):
                if field in data:
                    value = data[field]
                    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                        raise ValueError
                    day = datetime.fromisoformat(value).replace(tzinfo=KST)
                    dates[op] = day + timedelta(days=int(op == "$lt"))
            if len(dates) == 2 and dates["$gte"] >= dates["$lt"]:
                raise ValueError
        except (ValueError, OverflowError):
            raise SearchError("INVALID_PERIOD", "날짜 형식(YYYY-MM-DD)과 시작일·종료일 순서를 확인하세요.")
    if dates:
        filters["created_at"] = dates
    return keyword.strip(), filters


def embed(texts):
    if not os.getenv("OPENAI_API_KEY"):
        raise SearchError("EMBEDDING_UNAVAILABLE", "검색용 임베딩 API 키가 설정되지 않았습니다.", 503)
    try:
        with OpenAI(timeout=20, max_retries=0) as client:
            result = client.embeddings.create(model=MODEL, dimensions=DIMENSIONS, input=texts)
        rows = sorted(result.data, key=lambda r: r.index)
        if [r.index for r in rows] != list(range(len(texts))):
            raise ValueError
        vectors = []
        for row in rows:
            norm = math.hypot(*row.embedding)
            if len(row.embedding) != DIMENSIONS or not math.isfinite(norm) or not norm:
                raise ValueError
            vectors.append([v / norm for v in row.embedding])
        return vectors
    except (APIError, ValueError, TypeError) as exc:
        raise SearchError("EMBEDDING_FAILED", "검색용 임베딩 생성에 실패했습니다.", 502) from exc


def revision(post):
    return hashlib.sha256(BSON.encode({k: post.get(k) for k in FIELDS})).hexdigest()


def build_chunks(post, old, generate=None):
    body, comments, _ = chunk_post_sections(post)
    return build_text_chunks(body + comments, old, generate)


def build_text_chunks(texts, old, generate=None):
    generate = generate or embed
    cache = {c["text"]: c for c in old}
    missing = list(dict.fromkeys(t for t in texts if t not in cache))
    for i in range(0, len(missing), 32):
        batch = missing[i:i+32]
        for text, vector in zip(batch, generate(batch), strict=True):
            cache[text] = {"text": text, "terms": keywords(text, document=True), "vector": vector}
    return [cache[t] for t in texts]


def hybrid_scores(rows, query, vector, *, semantic_min=None):
    # 단위 벡터의 내적은 코사인 유사도와 같다. 키워드 OR 후보에 최종 기준을 적용한다.
    terms = set(keywords(query))
    lexical, matches = bm25_scores(terms, {k: c["terms"] for k, c in rows.items()})
    semantic = {k: math.fsum(a*b for a, b in zip(vector, c["vector"], strict=True))
                for k, c in rows.items()}
    semantic_channel = semantic if semantic_min is None else {
        key: score for key, score in semantic.items() if score >= semantic_min
    }
    scores = defaultdict(float)
    for channel in (lexical, semantic_channel):
        # 같은 점수에는 같은 순위를 부여해 작성일로 동점을 해소한다.
        rank, previous = 0, None
        for i, key in enumerate(sorted(channel, key=channel.get, reverse=True), 1):
            if channel[key] != previous:
                rank = i
                previous = channel[key]
            scores[key] += 1 / (RRF_CONSTANT + rank)
    return terms, matches, semantic, scores


def rank_posts(rows, query, vector):
    terms, matches, semantic, scores = hybrid_scores(rows, query, vector)
    post_matches = defaultdict(set)
    for key, matched in matches.items():
        post_matches[key[0]].update(matched)
    minimum_matches = min(2, len(terms))
    best = {}
    for key, score in scores.items():
        if semantic[key] >= 0.45 or (minimum_matches and len(post_matches[key[0]]) >= minimum_matches):
            pid = key[0]
            best[pid] = max(score, best.get(pid, 0))
    return best


def duplicate_excerpt(text, matches, limit=200):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        return ""
    terms = sorted(matches, key=len, reverse=True)
    for line in lines:
        folded = line.casefold()
        positions = [folded.find(term) for term in terms if term in folded]
        if positions:
            start = max(0, min(positions) - 45)
            return line[start:start + limit]
    return lines[0][:limit]


class PostSearch:
    def __init__(self, db):
        self.posts = db["posts"]
        self.index = db["search_posts_index"]
        self.embedding_cache = db["board_embedding_cache"]
        self.pending = threading.Event()
        self.worker = threading.Thread(target=self.run, name="post-search-index", daemon=True)

    def start(self):
        if not self.worker.is_alive():
            self.worker.start()

    def run(self):
        while True:
            self.pending.clear()
            if os.getenv("OPENAI_API_KEY"):
                try:
                    self.reconcile()
                except SearchError as exc:
                    log.warning("게시글 검색 색인 갱신 실패 (%s)", exc.code)
                except Exception:
                    log.exception("게시글 검색 색인 갱신 실패")
            self.pending.wait(15)

    def reconcile(self):
        known = {r["_id"]: (r["revision"], r.get("schema_version"))
                 for r in self.index.find({}, {"revision": 1, "schema_version": 1})}
        for post in self.posts.find({}, FIELDS):
            pid = post["_id"]
            rev = revision(post)
            if known.pop(pid, None) == (rev, SEARCH_INDEX_VERSION):
                continue
            old = self.index.find_one({"_id": pid}) or {}
            body, comments, plain_body = chunk_post_sections(post)
            cache = old.get("chunks", []) + old.get("duplicate_body", [])
            if old.get("duplicate_title"):
                cache.append(old["duplicate_title"])
            indexed = build_text_chunks(body + comments + plain_body + [post["title"]], cache, self.embed_chunks)
            search_count = len(body) + len(comments)
            current = self.posts.find_one({"_id": pid}, FIELDS)
            if current and revision(current) == rev:
                self.index.replace_one({"_id": pid}, {
                    "revision": rev,
                    "schema_version": SEARCH_INDEX_VERSION,
                    "chunks": indexed[:search_count],
                    "comment_start": len(body),
                    "duplicate_body": indexed[search_count:-1],
                    "duplicate_title": indexed[-1],
                }, upsert=True)
        if known:
            self.index.delete_many({"_id": {"$in": list(known)}})

    def embed_chunks(self, texts):
        vectors = cached_embeddings(self.embedding_cache, MODEL, DIMENSIONS, texts, embed)
        normalized = []
        for vector in vectors:
            norm = math.hypot(*vector)
            normalized.append([value / norm for value in vector])
        return normalized

    def search(self, data):
        keyword, filters = parse_filters(data, datetime.now(timezone.utc))
        fields = {"title": 1, "author": 1, "tags": 1, "created_at": 1}
        cursor = self.posts.find(filters, fields).sort([("created_at", -1), ("_id", -1)])
        if keyword:
            candidates = list(cursor)
            candidate_ids = [post["_id"] for post in candidates]
            rows = {(doc["_id"], i): chunk
                    for doc in self.index.find({"_id": {"$in": candidate_ids}})
                    for i, chunk in enumerate(doc["chunks"])} if candidate_ids else {}
            if candidate_ids and not rows and not self.index.find_one({}, {"_id": 1}):
                raise SearchError("INDEX_NOT_READY", "게시글 검색 색인을 준비 중입니다.", 503)
            scores = rank_posts(rows, keyword, embed([keyword])[0]) if rows else {}
            posts = sorted((p for p in candidates if p["_id"] in scores),
                           key=lambda p: -scores[p["_id"]])[:10]
        else:
            posts = list(cursor.limit(10))
        for post in posts:
            post["post_id"] = str(post.pop("_id"))
            post["created_at"] = post["created_at"].isoformat()
        return {"posts": posts, "count": len(posts),
                "message": "검색 결과입니다." if posts else "조건에 맞는 게시글이 없습니다."}

    def detect_duplicate(self, data):
        if not isinstance(data, dict) or data.keys() - {"title", "body", "exclude_post_id"}:
            raise SearchError("INVALID_DRAFT", "제목과 본문을 JSON 객체로 입력하세요.")
        parts = []
        for field, limit in (("title", 120), ("body", 10000)):
            value = data.get(field)
            if not isinstance(value, str) or not value.strip() or len(value) > limit:
                raise SearchError("INVALID_DRAFT", "제목은 120자, 본문은 10000자 이내로 입력하세요.")
            parts.append(value.strip())
        query = "\n".join(parts)
        if token_count(query) > 8192:
            raise SearchError("INVALID_DRAFT", "제목과 본문을 합쳐 8192토큰 이하로 입력하세요.")

        filters = {}
        if "exclude_post_id" in data:
            post_id = data["exclude_post_id"]
            if not isinstance(post_id, str) or not ObjectId.is_valid(post_id):
                raise SearchError("INVALID_POST_ID", "제외할 게시글 ID는 24자리 16진수여야 합니다.")
            filters["_id"] = {"$ne": ObjectId(post_id)}

        posts = {post["_id"]: post["title"] for post in self.posts.find(filters, {"title": 1})}
        documents = list(self.index.find({
            "_id": {"$in": list(posts)}, "schema_version": SEARCH_INDEX_VERSION,
        })) if posts else []
        if posts and not documents and not self.index.find_one({"schema_version": SEARCH_INDEX_VERSION}, {"_id": 1}):
            raise SearchError("INDEX_NOT_READY", "중복 탐지용 본문 색인을 준비 중입니다.", 503)
        draft_dates = explicit_dates(query)
        if draft_dates:
            compatible = []
            for doc in documents:
                candidate_dates = explicit_dates(posts[doc["_id"]])
                for chunk in doc["duplicate_body"]:
                    candidate_dates.update(explicit_dates(chunk["text"]))
                if not candidate_dates or any(
                    day == other_day
                    and (month is None or other_month is None or month == other_month)
                    and (not year or not other_year or year == other_year)
                    for year, month, day in draft_dates
                    for other_year, other_month, other_day in candidate_dates
                ):
                    compatible.append(doc)
            documents = compatible
        body_rows = {(doc["_id"], i): chunk for doc in documents
                     for i, chunk in enumerate(doc["duplicate_body"])}
        if not body_rows:
            return {"candidates": [], "count": 0}

        title_vector, body_vector = embed(parts)
        _, matches, semantic, scores = hybrid_scores(body_rows, parts[1], body_vector)

        best = {}
        for key, similarity in semantic.items():
            previous = best.get(key[0])
            if previous is None or (similarity, scores[key]) > (semantic[previous], scores[previous]):
                best[key[0]] = key

        def cosine(query, chunk):
            return max(-1.0, min(1.0, math.fsum(
                a*b for a, b in zip(query, chunk["vector"], strict=True)
            )))

        docs = {doc["_id"]: doc for doc in documents if doc["_id"] in best}
        query_features = condition_features(*(keywords(part) for part in parts))
        lexical_fields = {**{(pid, -1): doc["duplicate_title"]["terms"] for pid, doc in docs.items()},
                          **{key: chunk["terms"] for key, chunk in body_rows.items()}}
        lexical, _ = bm25_scores(query_features[0], lexical_fields)
        lexical_posts = {}
        for (pid, _), score in lexical.items():
            lexical_posts[pid] = max(score, lexical_posts.get(pid, 0.0))

        embeddings = {}
        for pid, doc in docs.items():
            title_similarity = cosine(title_vector, doc["duplicate_title"])
            body_similarity = max(-1.0, min(1.0, semantic[best[pid]]))
            embeddings[pid] = (title_similarity, body_similarity,
                               DUPLICATE_TITLE_WEIGHT * title_similarity + DUPLICATE_BODY_WEIGHT * body_similarity)
        vector_order = sorted(embeddings, key=lambda pid: (-embeddings[pid][2], str(pid)))
        lexical_order = sorted(lexical_posts, key=lambda pid: (-lexical_posts[pid], str(pid)))
        limit = DUPLICATE_CANDIDATES_PER_CHANNEL
        candidate_ids = set(vector_order[:limit]) | set(lexical_order[:limit])

        weights = dict.fromkeys(query_features[0], 1.0)
        weights.update(inverse_document_frequency(query_features[0], lexical_fields.values()))
        ranked = []
        for pid in candidate_ids:
            doc, key = docs[pid], best[pid]
            title_similarity, body_similarity, similarity = embeddings[pid]
            evidence = condition_features(doc["duplicate_title"]["terms"], body_rows[key]["terms"])
            rerank_score = similarity + DUPLICATE_CONDITION_BONUS * condition_coverage(query_features, evidence, weights)
            if rerank_score < DUPLICATE_MIN_SIMILARITY:
                continue
            comments = doc["chunks"][doc["comment_start"]:]
            comment_similarity = max((cosine(body_vector, chunk) for chunk in comments), default=0.0)
            bonus = DUPLICATE_COMMENT_BONUS * max(0.0, comment_similarity)
            ranked.append((-(rerank_score + bonus), -scores[key], str(pid), {
                "post_id": str(pid),
                "title": posts[pid],
                "similarity": similarity,
                "title_similarity": title_similarity,
                "body_similarity": body_similarity,
                "excerpt": duplicate_excerpt(body_rows[key]["text"], matches[key]),
            }))
        candidates = [entry[3] for entry in sorted(ranked, key=lambda entry: entry[:3])[:3]]
        return {"candidates": candidates, "count": len(candidates)}
