import re

MAX_LEN = 800  # 조각 본문의 최대 글자 수. 앞에 붙는 제목과 태그는 세지 않는다
IMAGE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
HEADING = re.compile(r"(#{1,6})\s+(.+)")


def body_chunks(post):
    """본문을 소제목과 문단 단위로 나눈 조각 목록."""
    chunks = []
    for path, blocks in sections(IMAGE.sub("", post["body"])):
        chunks += [with_header(post, path, text) for text in pack(blocks, "\n\n")]
    return chunks or [with_header(post, [], "")]  # 이미지만 있는 글도 제목으로는 찾게 한다


def comment_chunks(post):
    """댓글을 본문과 섞지 않고 따로 모은 조각 목록."""
    lines = [f"- {c['author']}: {c['body']}" for c in post["comments"]]
    return [with_header(post, ["댓글"], text) for text in pack(lines, "\n")]


def with_header(post, path, text):
    header = " > ".join([post["title"], *path])
    if post["tags"]:
        header += f"\n태그: {', '.join(post['tags'])}"
    return f"{header}\n\n{text}".strip()


def sections(markdown):
    """(상위 소제목까지의 경로, 문단 목록)을 순서대로 돌려준다."""
    result = [([], [])]
    parents = []  # (단계, 소제목)
    paragraph = []
    in_code = False

    def end_paragraph():
        if paragraph:
            result[-1][1].append("\n".join(paragraph))
            paragraph.clear()

    for line in markdown.split("\n"):
        is_fence = line.lstrip().startswith("```")
        heading = None if in_code or is_fence else HEADING.match(line)  # 코드 안의 #은 주석이다
        if heading:
            end_paragraph()
            level = len(heading[1])
            parents = [p for p in parents if p[0] < level] + [(level, heading[2].strip())]
            result.append(([name for _, name in parents], []))
        elif is_fence and not in_code:
            end_paragraph()
            paragraph.append(line)
        elif line.strip() or in_code:
            paragraph.append(line)
            if is_fence:
                end_paragraph()
        else:
            end_paragraph()
        in_code ^= is_fence
    end_paragraph()
    return result


def pack(blocks, sep):
    """MAX_LEN을 넘지 않을 때까지 이어 붙인다. 혼자 넘는 문단은 자르지 않는다."""
    packed = []
    for block in blocks:
        if packed and len(packed[-1]) + len(sep) + len(block) <= MAX_LEN:
            packed[-1] += sep + block
        else:
            packed.append(block)
    return packed
