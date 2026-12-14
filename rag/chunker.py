"""노트 → RAG chunk 변환 (D6). API를 부르지 않는 순수 함수라 따로 테스트할 수 있다.

흐름: 본문을 `##` 소제목 단위로 자르고 → 800자를 넘는 조각은 문단 경계에서 더 자르고 →
댓글은 하나씩 따로 chunk로 만들고 → 모든 chunk 앞에 `[카테고리] 제목 | 태그` 머리말을 붙인다.
"""
from services.notes import CATEGORIES

CHUNK_MAX_CHARS = 800   # D6: 검색 품질을 보며 조정하는 설정값. 머리말은 빼고 내용 길이만 센다


def header(note):
    """잘린 chunk만 보고도 어느 노트의 일부인지 알 수 있게 붙이는 머리말 (D6: 카테고리 + 제목 + 태그).
    카테고리가 없으면(아직 고르지 않은 초안, detect_duplicate) 그 부분만 뺀다. 저장된 노트는 카테고리가 항상 있다."""
    category = f"[{CATEGORIES[note['category']]}] " if note.get("category") else ""
    return f"{category}{note['title']} | 태그: {', '.join(note['tags'])}"


def split_sections(body):
    """`## ` 줄에서 나눈다. 코드 블록(```) 안의 `## `는 소제목이 아니므로 무시한다."""
    sections, current, in_code = [], [], False
    for line in body.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        if line.startswith("## ") and not in_code and current:
            sections.append("\n".join(current))
            current = []
        current.append(line)
    sections.append("\n".join(current))
    return [s.strip() for s in sections if s.strip()]


def split_long(text, limit=CHUNK_MAX_CHARS):
    """limit을 넘으면 빈 줄(문단) 경계에서 나눠, 한 조각이 limit 안에 들도록 문단을 차례로 채운다.
    문단 하나가 limit보다 길면 글자 수로 자른다."""
    if len(text) <= limit:
        return [text]
    # shortcut: 코드 블록 안의 빈 줄에서도 나뉠 수 있다. 시드에서 문제가 보이면 펜스 단위로 묶는다
    pieces, current = [], ""
    for para in text.split("\n\n"):
        while len(para) > limit:                      # 문단 하나가 너무 긴 경우
            if current:
                pieces.append(current)
                current = ""
            pieces.append(para[:limit])
            para = para[limit:]
        if current and len(current) + 2 + len(para) > limit:
            pieces.append(current)
            current = para
        else:
            current = f"{current}\n\n{para}" if current else para
    if current:
        pieces.append(current)
    return pieces


def build_chunks(note):
    """get_note()가 돌려준 노트 하나를 chunk 목록으로 바꾼다.
    반환: [{"comment_id": None 또는 댓글 id, "chunk_index": 0.., "text": 머리말 + 내용}, ...]
    """
    head = header(note)
    items = [(None, piece) for section in split_sections(note["body"]) for piece in split_long(section)]
    for c in note["comments"]:                         # D6: 댓글은 본문과 섞지 않고 각자 chunk
        for piece in split_long(f"댓글 ({c['author']}): {c['body'].strip()}"):
            items.append((c["id"], piece))
    return [{"comment_id": cid, "chunk_index": i, "text": f"{head}\n{piece}"}
            for i, (cid, piece) in enumerate(items)]
