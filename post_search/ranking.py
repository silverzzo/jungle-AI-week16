"""게시글 검색용 형태소 분석, 날짜 정규화 및 BM25."""
import math
import re
import unicodedata
from collections import Counter
from datetime import date
from functools import lru_cache

from kiwipiepy import Kiwi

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
EVENT_DAY_PATTERN = re.compile(
    r"(?<![\w./-])([1-9]|[12]\d|3[01])일(?:에)?(?=[ \t]+(?:회의|미팅|모임|발표|행사))"
)


def keywords(text, *, document=False):
    return _keywords(text, DATE_NORMALIZATION, document)


def parse_date_match(match):
    year, month, day, iso_year, _, iso_month, iso_day = match.groups()
    year = year or iso_year
    try:
        return year, date(int(year or 2000), int(month or iso_month), int(day or iso_day))
    except ValueError:
        return None


def explicit_dates(text):
    text = unicodedata.normalize("NFKC", text)
    dates = set()

    def extract(match):
        parsed = parse_date_match(match)
        if parsed:
            year, value = parsed
            dates.add((year, value.month, value.day))
        return " "

    remaining = DATE_PATTERN.sub(extract, text)
    dates.update((None, None, int(match[1])) for match in EVENT_DAY_PATTERN.finditer(remaining))
    return dates


@lru_cache(maxsize=512)
def _keywords(text, normalize_dates, document):
    normalized = unicodedata.normalize("NFKC", text)
    dates = []

    def extract(match):
        parsed = parse_date_match(match)
        if parsed is None:
            return match.group()
        year, value = parsed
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

    inverse_frequency = inverse_document_frequency(question_terms, chunk_terms.values())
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

def inverse_document_frequency(query_terms, documents):
    documents = [set(terms) for terms in documents]
    counts = Counter(term for terms in documents for term in query_terms & terms)
    return {
        term: math.log1p((len(documents) - count + 0.5) / (count + 0.5))
        for term, count in counts.items()
    }


def condition_features(*fields):
    """Adjacent content terms stay inside one title or body chunk."""
    terms, pairs = set(), set()
    for field in fields:
        terms.update(field)
        pairs.update(zip(field, field[1:]))
    return terms, pairs


def condition_coverage(query, candidate, weights):
    terms, pairs = query
    found_terms, found_pairs = candidate
    term_total = math.fsum(weights[t] for t in terms)
    if not term_total:
        return 0.0
    term_score = math.fsum(weights[t] for t in terms & found_terms) / term_total
    pair_total = math.fsum(min(weights[a], weights[b]) for a, b in pairs)
    if not pair_total:
        return term_score
    pair_score = math.fsum(min(weights[a], weights[b]) for a, b in pairs & found_pairs) / pair_total
    return 0.5 * term_score + 0.5 * pair_score
