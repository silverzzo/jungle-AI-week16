"""노트·댓글 데이터 로직. Flask 라우트, MCP tool, Agent가 함께 호출한다 (D8-2).

함수는 모두 conn을 받는다: 연결을 여는 쪽(라우트, 스크립트, 테스트)이 DB를 고르게 하기 위해서다.
"""
from datetime import date, datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))  # D5. zoneinfo는 Windows에서 tzdata 패키지가 필요해서 고정 오프셋 사용

CATEGORIES = {  # D11: 저장 키 → 화면 표시 이름
    "til": "TIL",
    "coffeechat": "커피챗",
    "lecture": "특강",
    "recruit": "채용설명회",
    "qna": "학습 Q&A",
}
COMPANY_CATEGORIES = {"lecture", "recruit"}                  # D12
EVENT_CATEGORIES = {"coffeechat", "lecture", "recruit"}      # D12, CLAUDE.md 8장
TITLE_MAX = 100   # D9
TAGS_MIN, TAGS_MAX = 1, 5   # D9


class ServiceError(Exception):
    """D9 오류 모양 {code, message, field}. 라우트는 HTTP 상태코드를 붙이고, MCP tool은 그대로 돌려준다."""

    def __init__(self, code, message, field=None):
        super().__init__(message)
        self.code, self.message, self.field = code, message, field

    def to_dict(self):
        return {"code": self.code, "message": self.message, "field": self.field}


def invalid(message, field=None):
    return ServiceError("VALIDATION_ERROR", message, field)


def now():
    return datetime.now(KST).replace(tzinfo=None).isoformat(timespec="seconds")  # D5: 시간대 표기 없음


# ---------- 입력 정리 ----------

def _required_text(data, field, label):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{label} 비어 있을 수 없습니다", field)
    return value.strip()


def normalize_name(raw):
    """D1 태그 규칙 (D12 회사도 같은 규칙): 앞뒤 공백 제거 → 맨 앞 '#' 제거 → 다시 공백 제거."""
    return raw.strip().removeprefix("#").strip()


def _clean_tags(raw):
    if not isinstance(raw, list) or not all(isinstance(t, str) for t in raw):
        raise invalid("tags는 문자열 배열이어야 합니다", "tags")
    tags, seen = [], set()
    for name in map(normalize_name, raw):
        if name and name.lower() not in seen:   # 빈 태그는 버리고, 대소문자 무시 중복 제거
            seen.add(name.lower())
            tags.append(name)
    if not TAGS_MIN <= len(tags) <= TAGS_MAX:
        raise invalid(f"태그는 {TAGS_MIN}~{TAGS_MAX}개여야 합니다", "tags")
    return tags


def _optional_text(data, field):
    value = data.get(field)
    if value is None:
        return None
    if not isinstance(value, str):
        raise invalid(f"{field}는 문자열이어야 합니다", field)
    return value.strip() or None


def validate_note(data):
    """요청 dict → 저장할 값 dict. 잘못된 값이면 ServiceError."""
    if not isinstance(data, dict):
        raise invalid("요청 본문은 JSON 객체여야 합니다")
    title = _required_text(data, "title", "제목은")
    if len(title) > TITLE_MAX:
        raise invalid(f"제목은 {TITLE_MAX}자 이하여야 합니다", "title")
    body = _required_text(data, "body", "본문은")      # 화면 입력 순서대로 검사: 첫 오류가 위쪽 칸을 가리키게
    author = _required_text(data, "author", "작성자는")
    category = data.get("category")
    if category not in CATEGORIES:
        raise invalid(f"category는 {', '.join(CATEGORIES)} 중 하나여야 합니다", "category")

    company = _optional_text(data, "company")
    if company:
        company = normalize_name(company) or None   # '#'만 있으면 회사 없음
    if company and category not in COMPANY_CATEGORIES:
        raise invalid("회사는 특강·채용설명회에만 넣을 수 있습니다", "company")

    event_date = _optional_text(data, "event_date")
    if event_date:
        if category not in EVENT_CATEGORIES:
            raise invalid("행사일은 커피챗·특강·채용설명회에만 넣을 수 있습니다", "event_date")
        try:
            date.fromisoformat(event_date)
        except ValueError:
            raise invalid("행사일은 YYYY-MM-DD 형식이어야 합니다", "event_date") from None
        if len(event_date) != 10:   # fromisoformat은 '20261203'도 받아서 형식을 한 가지로 고정
            raise invalid("행사일은 YYYY-MM-DD 형식이어야 합니다", "event_date")

    return {
        "title": title,
        "body": body,
        "author": author,
        "category": category,
        "tags": _clean_tags(data.get("tags")),
        "company": company,
        "event_date": event_date,
    }


# ---------- 이름 → id (태그, 회사) ----------

def _get_or_create(conn, table, name):
    """이미 있으면 기존 id 재사용 (NOCASE라 'os'로 넣어도 기존 'OS'를 찾음)."""
    conn.execute(f"INSERT OR IGNORE INTO {table} (name) VALUES (?)", (name,))
    return conn.execute(f"SELECT id FROM {table} WHERE name = ?", (name,)).fetchone()["id"]


# ---------- 조회 ----------

def _tags_by_note(conn, note_ids=None):
    sql = ("SELECT nt.note_id, t.name FROM note_tags nt JOIN tags t ON t.id = nt.tag_id")
    params = ()
    if note_ids is not None:
        sql += f" WHERE nt.note_id IN ({','.join('?' * len(note_ids))})"
        params = tuple(note_ids)
    tags = {}
    for row in conn.execute(sql + " ORDER BY nt.rowid", params):  # 저장한 순서대로
        tags.setdefault(row["note_id"], []).append(row["name"])
    return tags


def list_notes(conn):
    """D7: 목록 모양. Day 4 search_notes도 같은 모양을 쓴다."""
    rows = conn.execute(
        "SELECT id, title, author, category, created_at FROM notes ORDER BY created_at DESC, id DESC"
    ).fetchall()
    tags = _tags_by_note(conn)   # 노트마다 쿼리하지 않고 한 번에 모아 둠
    return [{**dict(r), "tags": tags.get(r["id"], [])} for r in rows]


def _comment_dict(row):
    return {"id": row["id"], "author": row["author"], "body": row["body"], "created_at": row["created_at"]}


def get_note(conn, note_id):
    row = conn.execute(
        "SELECT n.*, c.name AS company FROM notes n LEFT JOIN companies c ON c.id = n.company_id"
        " WHERE n.id = ?",
        (note_id,),
    ).fetchone()
    if row is None:
        raise ServiceError("NOT_FOUND", f"{note_id}번 노트가 없습니다")
    comments = conn.execute(
        "SELECT * FROM comments WHERE note_id = ? ORDER BY created_at, id", (note_id,)  # 오래된 순
    ).fetchall()
    return {
        "id": row["id"],
        "title": row["title"],
        "body": row["body"],
        "author": row["author"],
        "category": row["category"],
        "company": row["company"],
        "event_date": row["event_date"],
        "tags": _tags_by_note(conn, [note_id]).get(note_id, []),
        "comments": [_comment_dict(c) for c in comments],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


# ---------- 작성 ----------

def _index(conn, note_id):
    """D2: 저장 직후 즉시 임베딩. 실패해도 저장은 성공으로 두고 logs/에만 남긴다."""
    from rag.index import try_index_note   # 함수 안에서 import: rag가 이 모듈을 import하므로 순환을 피한다
    try_index_note(conn, note_id)



def create_note(conn, data, created_at=None, index=True):
    """created_at은 seed.py가 과거 시각을 넣을 때만 쓴다. API는 넘기지 않는다.
    index=False는 시드·서비스 테스트용: 임베딩 API를 부르지 않는다 (시드는 build_index.py로 따로)."""
    note = validate_note(data)
    ts = created_at or now()
    with conn:   # 노트·태그·연결을 한 트랜잭션으로: 중간에 실패하면 전부 되돌림
        company_id = _get_or_create(conn, "companies", note["company"]) if note["company"] else None
        note_id = conn.execute(
            "INSERT INTO notes (title, body, author, category, company_id, event_date, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (note["title"], note["body"], note["author"], note["category"],
             company_id, note["event_date"], ts, ts),
        ).lastrowid
        for name in note["tags"]:
            conn.execute("INSERT OR IGNORE INTO note_tags (note_id, tag_id) VALUES (?, ?)",
                         (note_id, _get_or_create(conn, "tags", name)))
    if index:
        _index(conn, note_id)
    return get_note(conn, note_id)


def create_comment(conn, note_id, data, created_at=None, index=True):
    if not isinstance(data, dict):
        raise invalid("요청 본문은 JSON 객체여야 합니다")
    author = _required_text(data, "author", "작성자는")
    body = _required_text(data, "body", "본문은")
    ts = created_at or now()
    with conn:
        if conn.execute("SELECT 1 FROM notes WHERE id = ?", (note_id,)).fetchone() is None:
            raise ServiceError("NOT_FOUND", f"{note_id}번 노트가 없습니다")
        comment_id = conn.execute(
            "INSERT INTO comments (note_id, author, body, created_at) VALUES (?, ?, ?, ?)",
            (note_id, author, body, ts),
        ).lastrowid
        # D2: 댓글도 "최근 활동". 시드처럼 과거 댓글을 넣을 때 더 최근 값을 덮지 않도록 MAX
        conn.execute("UPDATE notes SET updated_at = MAX(updated_at, ?) WHERE id = ?", (ts, note_id))
    if index:
        _index(conn, note_id)   # D6: 댓글도 RAG 문서라 노트 단위로 다시 임베딩
    row = conn.execute("SELECT * FROM comments WHERE id = ?", (comment_id,)).fetchone()
    return _comment_dict(row)
