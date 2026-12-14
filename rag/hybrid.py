"""현재 청크를 벡터 검색과 BM25로 순위를 매겨 답변 근거를 고릅니다."""

import math
import re
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from functools import lru_cache

from kiwipiepy import Kiwi

from .index import cosine_scores, embed_text

CANDIDATES_PER_SEARCH = 10
MAX_EVIDENCE = 5
MAX_PER_POST = 3
RRF_CONSTANT = 60
MIN_COSINE = 0.45
DATE_NORMALIZATION = True  # False이면 기존 Kiwi 품사 필터만 사용
KEYWORD_TAGS = frozenset({"NNG", "NNP", "NNB", "NR", "SL", "SN", "VV", "VA"})


@lru_cache(maxsize=1)
def analyzer():
    return Kiwi(num_workers=1)


# 숫자열의 일부나 v1.2.3 같은 버전 표기를 날짜로 잘라 내지 않는다.
DATE_PATTERN = re.compile(
    r"(?<![a-zA-Z0-9_])(?<!\d[./-])"
    r"(?:(?:(\d{4})년[ \t]*)?(\d{1,2})월[ \t]*(\d{1,2})일"
    r"|(?:(\d{4})([./-]))?(\d{1,2})(?(5)\5|[./-])(\d{1,2}))"
    r"(?![a-zA-Z0-9_]|[./-]\d)"
)


def keywords(text, *, document=False):
    return _keywords(text, DATE_NORMALIZATION, document)


@lru_cache(maxsize=512)
def _keywords(text, normalize_dates, document):
    normalized = unicodedata.normalize("NFKC", text)
    dates = []

    def extract(match):
        year, month, day, iso_year, _, iso_month, iso_day = match.groups()
        year = year or iso_year
        try:
            value = date(int(year or 2000), int(month or iso_month), int(day or iso_day))
        except ValueError:
            return match.group()
        short = f"{value.month}월{value.day}일"
        if year:
            dates.append(f"{year}년{short}")
        if not year or document:
            dates.append(short)
        return " "

    if normalize_dates:
        normalized = DATE_PATTERN.sub(extract, normalized)
    return tuple(dates) + tuple(
        token.form.casefold()
        for token in analyzer().tokenize(normalized)
        if token.tag.split("-", 1)[0] in KEYWORD_TAGS
    )


def bm25_scores(question_terms, chunk_terms):
    term_counts = {chunk_id: Counter(terms) for chunk_id, terms in chunk_terms.items()}
    matches = {chunk_id: sorted(question_terms & counts.keys()) for chunk_id, counts in term_counts.items()}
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
        matched = matches[chunk_id]
        if matched:
            length_factor = k1 * (1 - b + b * len(chunk_terms[chunk_id]) / average_length)
            scores[chunk_id] = math.fsum(
                inverse_frequency[term] * counts[term] * (k1 + 1) / (counts[term] + length_factor)
                for term in matched
            )
    return scores, matches


def retrieve_evidence(index, question, client, *, candidates=None):
    rows = index.active_chunks()
    if not rows:
        return []

    chunks = {row["_id"]: row for row in rows}
    query_vector = embed_text(client, question)
    semantic = cosine_scores(rows, query_vector)
    query_terms = set(keywords(question))
    lexical, matched_terms = bm25_scores(
        query_terms, {chunk_id: keywords(row["text"], document=True) for chunk_id, row in chunks.items()},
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
    for rank, chunk_id in enumerate(ranked[:MAX_EVIDENCE], 1):
        row = chunks[chunk_id]
        post_id = row["post_id"]
        matched = matched_terms[chunk_id]
        score = max(-1.0, min(1.0, semantic[chunk_id]))
        reason = None
        if score < MIN_COSINE and not (min_keyword_matches and len(matched) >= min_keyword_matches):
            keyword_reason = (
                f"키워드 {min_keyword_matches}개 미만 일치" if min_keyword_matches
                else "질문에서 추출된 키워드 없음"
            )
            reason = f"유사도 {MIN_COSINE} 미만 · {keyword_reason}"
        elif per_post[post_id] >= MAX_PER_POST:
            reason = f"게시글당 최대 {MAX_PER_POST}개 청크 제한"
        if candidates is not None:
            candidates.append({
                "rank": rank,
                "title": row["text"].split("\n", 1)[0].removeprefix("제목: "),
                "chunk_index": row["chunk_index"],
                "cosine_similarity": score,
                "matched_keywords": matched,
                "selected": reason is None,
                "reason": reason,
            })
        if reason is None:
            evidence.append({**row, "cosine_similarity": score, "matched_keywords": matched})
            per_post[post_id] += 1
    return evidence
