"""SQLite 연결과 스키마. 결정 근거는 docs/design-decisions.md (D1~D6, D11, D12)."""
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).parent / "data" / "board.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS companies (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE          -- D12: 태그와 같은 정규화
);

CREATE TABLE IF NOT EXISTS notes (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,     -- D4
    title      TEXT NOT NULL,
    body       TEXT NOT NULL,
    author     TEXT NOT NULL,                         -- D9: 필수
    category   TEXT NOT NULL
        CHECK (category IN ('til', 'coffeechat', 'lecture', 'recruit', 'qna')),  -- D11
    company_id INTEGER REFERENCES companies(id),      -- D12: recruit·lecture만, 선택
    event_date TEXT,                                  -- D12: 'YYYY-MM-DD'
    created_at TEXT NOT NULL,                         -- D5: KST ISO, 초 단위
    updated_at TEXT NOT NULL                          -- D2: 댓글 작성 시에도 갱신
);

CREATE TABLE IF NOT EXISTS comments (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    note_id    INTEGER NOT NULL REFERENCES notes(id),
    author     TEXT NOT NULL,
    body       TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS tags (
    id   INTEGER PRIMARY KEY,
    name TEXT NOT NULL UNIQUE COLLATE NOCASE          -- D1: 'OS'와 'os'는 같은 태그
);

CREATE TABLE IF NOT EXISTS note_tags (
    note_id INTEGER NOT NULL REFERENCES notes(id),
    tag_id  INTEGER NOT NULL REFERENCES tags(id),
    PRIMARY KEY (note_id, tag_id)                     -- D1: 한 노트에 같은 태그 중복 금지
);

-- Day 2 RAG (D3, D6). 기존 테이블은 그대로 두고 새로 추가만 한다.
CREATE TABLE IF NOT EXISTS chunks (
    id          INTEGER PRIMARY KEY,
    note_id     INTEGER NOT NULL REFERENCES notes(id),
    comment_id  INTEGER REFERENCES comments(id),     -- D6: NULL이면 본문 chunk, 값이 있으면 그 댓글
    chunk_index INTEGER NOT NULL,                     -- 노트 안 순서
    text        TEXT NOT NULL,                        -- 머리말 포함, 실제로 임베딩한 텍스트
    embedding   BLOB NOT NULL,                        -- D3: float32 바이트 (np.frombuffer로 복원)
    model       TEXT NOT NULL,                        -- 예: 'gemini-embedding-001/3072'. 다른 모델 벡터와 섞지 않기 위해
    embedded_at TEXT NOT NULL                         -- D2: 나중에 updated_at과 비교(증분 인덱싱) 대비
);
"""


_initialized = set()   # 이 프로세스에서 테이블을 확인한 경로


def get_conn(path=DB_PATH):
    """연결을 열고, 테이블이 없으면 만든다. Flask·seed.py·MCP·Agent 누가 연결해도 테이블이 보장된다 (D8-2)."""
    key = str(path)
    # 처음 보는 경로이거나, 파일이 지워졌거나(seed.py), 메모리 DB(연결마다 새 DB)면 스키마를 만든다
    needs_init = key == ":memory:" or key not in _initialized or not Path(path).exists()
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row            # row["title"]처럼 이름으로 꺼내기
    conn.execute("PRAGMA foreign_keys = ON")  # D12: SQLite는 연결마다 켜야 함 (기본 꺼짐)
    if needs_init:
        init_db(conn)
        _initialized.add(key)
    return conn


def init_db(conn):
    conn.executescript(SCHEMA)
    conn.commit()
