"""스키마가 결정대로 막아 주는지 확인. 실행: python tests/test_db.py"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn, init_db

T = "2026-12-14T10:00:00"


def fresh():
    conn = get_conn(":memory:")
    init_db(conn)
    return conn


def add_note(conn, category="til", company_id=None):
    return conn.execute(
        "INSERT INTO notes (title, body, author, category, company_id, created_at, updated_at)"
        " VALUES ('t', 'b', 'a', ?, ?, ?, ?)",
        (category, company_id, T, T),
    ).lastrowid


def raises(conn, sql, params=()):
    try:
        conn.execute(sql, params)
    except sqlite3.IntegrityError:
        return True
    return False


def test_all():
    conn = fresh()
    note_id = add_note(conn)

    assert raises(conn, "INSERT INTO notes (title, body, author, category, created_at, updated_at)"
                        " VALUES ('t','b','a','diary',?,?)", (T, T)), "CHECK: 없는 카테고리"
    assert raises(conn, "INSERT INTO comments (note_id, author, body, created_at) VALUES (999,'a','b',?)",
                  (T,)), "FK: 없는 노트에 댓글"

    conn.execute("INSERT INTO tags (name) VALUES ('OS')")
    assert raises(conn, "INSERT INTO tags (name) VALUES ('os')"), "NOCASE: OS와 os는 같은 태그"

    conn.execute("INSERT INTO note_tags VALUES (?, 1)", (note_id,))
    assert raises(conn, "INSERT INTO note_tags VALUES (?, 1)", (note_id,)), "PK: 같은 태그 중복 연결"

    assert raises(conn, "INSERT INTO notes (title, body, author, category, created_at, updated_at)"
                        " VALUES ('t', NULL, 'a', 'til', ?, ?)", (T, T)), "NOT NULL: 본문"
    assert raises(conn, "INSERT INTO chunks (note_id, chunk_index, text, embedding, model, embedded_at)"
                        " VALUES (999, 0, 't', x'00', 'm', ?)", (T,)), "FK: 없는 노트의 chunk"
    conn.execute("INSERT INTO chunks (note_id, chunk_index, text, embedding, model, embedded_at)"
                 " VALUES (?, 0, 't', x'00', 'm', ?)", (note_id, T))   # 본문 chunk는 comment_id NULL
    init_db(conn)  # 두 번 불러도 안전 (IF NOT EXISTS)

    # get_conn이 테이블을 만든다: 같은 경로의 파일을 지우고 다시 연결해도 (seed.py 흐름)
    import tempfile
    from contextlib import closing
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "x.db"
        for _ in range(2):
            with closing(get_conn(path)) as c:
                assert c.execute("SELECT COUNT(*) FROM notes").fetchone()[0] == 0
            path.unlink()


if __name__ == "__main__":
    test_all()
    print("ok")
