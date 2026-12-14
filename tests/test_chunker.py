"""노트 → chunk 분할 규칙(D6) 확인. API를 부르지 않는다. 실행: python tests/test_chunker.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from rag.chunker import CHUNK_MAX_CHARS, build_chunks, split_long, split_sections


def note(body, comments=()):
    return {"title": "프로세스와 스레드", "category": "til", "tags": ["OS", "스레드"],
            "body": body, "comments": list(comments)}


def test_all():
    # 소제목 단위로 나뉘고, 소제목 앞 도입부도 한 조각
    assert split_sections("연사: 김연사\n\n## 첫째\n가\n## 둘째\n나") == ["연사: 김연사", "## 첫째\n가", "## 둘째\n나"]
    # 코드 블록 안의 ## 는 소제목이 아님
    assert len(split_sections("## A\n```\n## not heading\n```\n## B\nx")) == 2
    # 소제목이 없으면 통째로 한 조각
    assert split_sections("그냥 메모") == ["그냥 메모"]

    # 긴 조각은 문단 경계에서, 모든 조각이 한도 이하
    long = "\n\n".join(["가" * 300] * 5)
    parts = split_long(long)
    assert len(parts) > 1 and all(len(p) <= CHUNK_MAX_CHARS for p in parts)
    assert "".join(parts).replace("\n", "") == long.replace("\n", "")      # 내용이 빠지지 않음
    # 한도보다 긴 문단 하나는 글자 수로 자름
    assert all(len(p) <= CHUNK_MAX_CHARS for p in split_long("나" * 2000))

    chunks = build_chunks(note("## A\n내용", [{"id": 7, "author": "jungler01", "body": " 보충 "}]))
    assert [c["comment_id"] for c in chunks] == [None, 7]                  # 본문 chunk 다음 댓글 chunk
    assert [c["chunk_index"] for c in chunks] == [0, 1]
    assert all(c["text"].startswith("[TIL] 프로세스와 스레드 | 태그: OS, 스레드\n") for c in chunks)
    assert chunks[1]["text"].endswith("댓글 (jungler01): 보충")

    # 실제 시드 전체: 빈 chunk 없음, 내용 길이 한도 이하
    from scripts.seed import parse
    for f in sorted(Path(__file__).resolve().parent.parent.glob("data/seed/*.md")):
        meta, body, comments = parse(f.read_text(encoding="utf-8"))
        n = {"title": meta["title"], "category": meta["category"], "tags": meta["tags"].split(","),
             "body": body, "comments": []}
        for c in build_chunks(n):
            content = c["text"].split("\n", 1)[1]
            assert content.strip() and len(content) <= CHUNK_MAX_CHARS, f.name


if __name__ == "__main__":
    test_all()
    print("ok")
