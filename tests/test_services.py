"""services/notes.py가 D1·D9·D10·D12 결정대로 동작하는지 확인. 실행: python tests/test_services.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn
from functools import partial

from services import notes as svc
from services.notes import ServiceError, get_note, list_notes

# 서비스 규칙만 확인하므로 임베딩 API는 끈다 (저장→임베딩 흐름은 test_index.py, test_routes.py)
create_note = partial(svc.create_note, index=False)
create_comment = partial(svc.create_comment, index=False)


def fresh():
    return get_conn(":memory:")   # 메모리 DB도 get_conn이 테이블을 만든다


def note(**over):
    data = {"title": " 제목 ", "body": "본문", "author": "jungler00", "category": "til", "tags": ["OS"]}
    return {**data, **over}


def error_of(fn, *args):
    try:
        fn(*args)
    except ServiceError as e:
        return e.code, e.field
    return None


def test_all():
    conn = fresh()

    # 작성 → 상세와 같은 모양, 공백 정리, 태그 정규화 (D1)
    n = create_note(conn, note(tags=[" #OS", "os", "#", "스레드"]), created_at="2026-12-01T09:00:00")
    assert n["title"] == "제목"
    assert n["tags"] == ["OS", "스레드"], n["tags"]
    assert n["comments"] == [] and n["company"] is None and n["updated_at"] == n["created_at"]

    # 기존 태그 재사용: 'os'로 넣어도 'OS' 하나만 존재
    create_note(conn, note(tags=["os"]))
    assert conn.execute("SELECT COUNT(*) FROM tags WHERE name = 'OS'").fetchone()[0] == 1

    # 회사·행사일 (D12)
    r = create_note(conn, note(category="recruit", company=" #구름페이 ", event_date="2026-12-03"))
    assert (r["company"], r["event_date"]) == ("구름페이", "2026-12-03")
    assert create_note(conn, note(category="recruit"))["company"] is None   # 채용설명회도 회사 선택

    # 검증 실패 (D9)
    assert error_of(create_note, conn, note(title="   ")) == ("VALIDATION_ERROR", "title")
    assert error_of(create_note, conn, note(title="가" * 101)) == ("VALIDATION_ERROR", "title")
    assert error_of(create_note, conn, note(author="")) == ("VALIDATION_ERROR", "author")
    assert error_of(create_note, conn, note(tags=["#"])) == ("VALIDATION_ERROR", "tags")
    assert error_of(create_note, conn, note(tags=list("abcdef"))) == ("VALIDATION_ERROR", "tags")
    assert error_of(create_note, conn, note(tags="OS")) == ("VALIDATION_ERROR", "tags")
    assert error_of(create_note, conn, note(category="diary")) == ("VALIDATION_ERROR", "category")
    assert error_of(create_note, conn, note(company="파도랩스")) == ("VALIDATION_ERROR", "company")
    assert error_of(create_note, conn, note(event_date="2026-12-03")) == ("VALIDATION_ERROR", "event_date")
    assert error_of(create_note, conn, note(category="lecture", event_date="20261203")) == ("VALIDATION_ERROR", "event_date")
    assert error_of(create_note, conn, "not a dict") == ("VALIDATION_ERROR", None)
    assert error_of(get_note, conn, 999) == ("NOT_FOUND", None)

    # 실패한 작성은 아무것도 남기지 않음
    before = conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
    error_of(create_note, conn, note(tags=list("abcdef")))
    assert conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == before

    # 댓글: 오래된 순, updated_at 갱신 (D2), 하나만 반환 (D10)
    c2 = create_comment(conn, n["id"], {"author": "b", "body": "둘째"}, created_at="2026-12-02T10:00:00")
    create_comment(conn, n["id"], {"author": "a", "body": "첫째"}, created_at="2026-12-01T12:00:00")
    assert set(c2) == {"id", "author", "body", "created_at"}
    d = get_note(conn, n["id"])
    assert [c["body"] for c in d["comments"]] == ["첫째", "둘째"]
    assert d["updated_at"] == "2026-12-02T10:00:00"     # 과거 댓글이 최신 값을 덮지 않음
    assert error_of(create_comment, conn, 999, {"author": "a", "body": "b"}) == ("NOT_FOUND", None)
    assert error_of(create_comment, conn, n["id"], {"author": " ", "body": "b"}) == ("VALIDATION_ERROR", "author")

    # 목록 (D7): 최신 순, 목록 모양
    rows = list_notes(conn)
    assert set(rows[0]) == {"id", "title", "author", "category", "tags", "created_at"}
    assert rows[-1]["id"] == n["id"]   # 가장 오래된 노트가 마지막


if __name__ == "__main__":
    test_all()
    print("ok")
