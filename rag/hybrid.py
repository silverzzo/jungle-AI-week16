"""현재 청크를 벡터 검색과 BM25로 순위를 매겨 답변 근거를 고릅니다."""

import math
import unicodedata
from collections import Counter, defaultdict
from functools import lru_cache

from kiwipiepy import Kiwi

from .index import cosine_scores, embed_text

CANDIDATES_PER_SEARCH = 10
MAX_EVIDENCE = 5
MAX_PER_POST = 2
RRF_CONSTANT = 60
MIN_COSINE = 0.45
KEYWORD_TAGS = frozenset({"NNG", "NNP", "NNB", "NR", "SL", "SN", "VV", "VA"})


@lru_cache(maxsize=1)
def analyzer():
    return Kiwi(num_workers=1)


@lru_cache(maxsize=512)
def keywords(text):
    normalized = unicodedata.normalize("NFKC", text)
    return tuple(
        token.form.casefold()
        for token in analyzer().tokenize(normalized)
        if token.tag.split("-", 1)[0] in KEYWORD_TAGS
    )


def bm25_scores(question_terms, chunk_terms):
    term_counts = {chunk_id: Counter(terms) for chunk_id, terms in chunk_terms.items()}
    matches = {chunk_id: len(question_terms & counts.keys()) for chunk_id, counts in term_counts.items()}
    average_length = sum(map(len, chunk_terms.values())) / len(chunk_terms) if chunk_terms else 0.0
    if not question_terms or not average_length:
        return {}, matches

    document_counts = Counter(term for counts in term_counts.values() for term in question_terms & counts.keys())
    inverse_frequency = {
        term: math.log1p((len(chunk_terms) - count + 0.5) / (count + 0.5))
        for term, count in document_counts.items()
    }
    k1, b = 1.2, 0.75
    scores = {}
    for chunk_id, counts in term_counts.items():
        matched = question_terms & counts.keys()
        if matched:
            length_factor = k1 * (1 - b + b * len(chunk_terms[chunk_id]) / average_length)
            scores[chunk_id] = math.fsum(
                inverse_frequency[term] * counts[term] * (k1 + 1) / (counts[term] + length_factor)
                for term in sorted(matched)
            )
    return scores, matches


def retrieve_evidence(index, question, client):
    rows = index.active_chunks()
    if not rows:
        return []

    chunks = {row["_id"]: row for row in rows}
    query_vector = embed_text(client, question)
    semantic = cosine_scores(rows, query_vector)
    query_terms = set(keywords(question))
    lexical, matched_terms = bm25_scores(
        query_terms, {chunk_id: keywords(row["text"]) for chunk_id, row in chunks.items()},
    )

    def stable_order(chunk_id):
        row = chunks[chunk_id]
        return str(row["post_id"]), row["chunk_index"]

    combined = defaultdict(float)
    for scores in (semantic, lexical):
        ranked = sorted(scores, key=lambda chunk_id: (-scores[chunk_id], *stable_order(chunk_id)))
        for rank, chunk_id in enumerate(ranked[:CANDIDATES_PER_SEARCH], start=1):
            combined[chunk_id] += 1 / (RRF_CONSTANT + rank)

    ranked = sorted(combined, key=lambda chunk_id: (-combined[chunk_id], *stable_order(chunk_id)))
    evidence = []
    per_post = Counter()
    min_keyword_matches = min(2, len(query_terms))
    for chunk_id in ranked[:MAX_EVIDENCE]:
        matches_keywords = min_keyword_matches > 0 and matched_terms[chunk_id] >= min_keyword_matches
        if semantic[chunk_id] < MIN_COSINE and not matches_keywords:
            continue
        row = chunks[chunk_id]
        post_id = row["post_id"]
        if per_post[post_id] < MAX_PER_POST:
            evidence.append(row)
            per_post[post_id] += 1
    return evidence
