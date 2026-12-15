"""문단과 댓글을 임베딩 모델의 토큰 한도에 맞게 나눕니다."""

import re
from functools import lru_cache

import tiktoken

MAX_CHUNK_TOKENS = 512
OVERLAP_TOKENS = 50
SENTENCE_END = re.compile(r"""[.!?。！？]+["'”’)\]]*(?=\s|$)""")


@lru_cache(maxsize=1)
def tokenizer():
    return tiktoken.get_encoding("cl100k_base")


def token_count(text):
    return len(tokenizer().encode_ordinary(text))


def fitting_end(prefix, text, start):
    """문자를 온전히 보존하는 토큰 한도 내의 끝 위치를 찾습니다."""
    low, high = start, len(text)
    while low < high:
        middle = (low + high + 1) // 2
        if token_count(prefix + text[start:middle]) <= MAX_CHUNK_TOKENS:
            low = middle
        else:
            high = middle - 1
    return low


def split_long_unit(prefix, text, with_overlap):
    boundaries = [match.end() for match in SENTENCE_END.finditer(text)]
    start = 0
    overlap = ""
    while start < len(text):
        carry = prefix + overlap
        if token_count(carry + text[start:]) <= MAX_CHUNK_TOKENS:
            yield carry + text[start:]
            return

        end = fitting_end(carry, text, start)
        if end == start and overlap:
            overlap = ""
            continue
        if end == start:
            raise ValueError("게시글 제목과 본문을 청크 길이 내에 담을 수 없습니다.")

        sentence_end = max((boundary for boundary in boundaries if start < boundary <= end), default=end)
        piece = text[start:sentence_end]
        yield carry + piece
        start = sentence_end
        # 앞 조각의 끝에서 온전한 유니코드 문자로 구성된 최대 50토큰을 유지합니다.
        if with_overlap:
            tokens = tokenizer().encode_ordinary(piece)
            overlap = tokenizer().decode(tokens[-OVERLAP_TOKENS:], errors="ignore")


def pack_section(prefix, units, separator):
    current = ""
    for text, with_overlap in units:
        candidate = current + separator + text if current else text
        if token_count(prefix + candidate) <= MAX_CHUNK_TOKENS:
            current = candidate
            continue
        if current:
            yield prefix + current
        if token_count(prefix + text) <= MAX_CHUNK_TOKENS:
            current = text
        else:
            yield from split_long_unit(prefix, text, with_overlap)
            current = ""
    if current:
        yield prefix + current


def chunk_post_sections(post):
    """본문과 댓글을 별도로 묶고 모든 청크에 원본 제목을 붙입니다."""
    title, body = post["title"], post["body"]
    comments = [c["body"] for c in post.get("comments", [])]
    paragraphs = re.split(r"\n[ \t]*\n+", body)
    body_units = [(paragraph, True) for paragraph in paragraphs if paragraph.strip()]

    body_chunks = list(pack_section(f"{title}\n", body_units, "\n\n"))
    comments = list(pack_section(f"{title}\n", ((comment, True) for comment in comments), "\n"))
    plain_body = list(pack_section("", body_units, "\n\n"))
    return body_chunks, comments, plain_body


def chunk_post(post):
    body, comments, _ = chunk_post_sections(post)
    return body + comments
