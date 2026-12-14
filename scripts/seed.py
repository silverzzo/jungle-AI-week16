"""DB를 새로 만들고 data/seed/*.md 노트를 넣는다.

실행: python scripts/seed.py [--today 2026-12-17]
형식은 CLAUDE.md 8장, 날짜 규칙은 D5 (docs/design-decisions.md).
"""
import argparse
import re
import sys
from collections import Counter
from contextlib import closing
from datetime import date, datetime, time, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from db import DB_PATH, get_conn
from services.notes import KST, ServiceError, create_comment, create_note

SEED_DIR = ROOT / "data" / "seed"
WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
FIRST_TIME, GAP = time(21, 0), timedelta(minutes=30)   # D5: 같은 날 노트는 21:00, 21:30, ...
COMMENT_RE = re.compile(r"^@@ comment (\S+) \+(\d+)h[ \t]*$", re.M)


def resolve_date(spec, today):
    """'1 tue' → 지난주 화요일, '0 mon' → 이번 주 월요일, 'today' → today (D5)."""
    if spec == "today":
        return today
    weeks_ago, weekday = spec.split()
    monday = today - timedelta(days=today.weekday())
    return monday - timedelta(weeks=int(weeks_ago)) + timedelta(days=WEEKDAYS.index(weekday))


def parse(text):
    """머리말 dict, 본문, [(작성자, 시간 차, 댓글 본문)]."""
    _, header, rest = text.split("---\n", 2)
    meta = {}
    for line in header.splitlines():
        if line.strip():
            key, value = line.split(":", 1)   # 첫 ':'에서 나눔 (제목에 ':'가 있어도 됨)
            meta[key.strip()] = value.strip()
    parts = COMMENT_RE.split(rest)   # [본문, 작성자, 시간, 댓글, 작성자, 시간, 댓글, ...]
    comments = [(parts[i], int(parts[i + 1]), parts[i + 2].strip()) for i in range(1, len(parts), 3)]
    return meta, parts[0].strip(), comments


def iso(dt):
    return dt.isoformat(timespec="seconds")


def seed(db_path, today, now):
    db_path = Path(db_path)
    if db_path.exists():
        db_path.unlink()   # 매번 새로 만든다 (Windows에서 서버가 켜져 있으면 PermissionError)
    files = sorted(SEED_DIR.glob("*.md"))   # 파일 이름 순서 = 삽입 순서 = id 순서
    same_day = Counter()
    with closing(get_conn(db_path)) as conn:   # 파일이 없으니 get_conn이 테이블을 새로 만든다
        for f in files:
            meta, body, comments = parse(f.read_text(encoding="utf-8"))
            day = resolve_date(meta["created"], today)
            note_at = min(datetime.combine(day, FIRST_TIME) + GAP * same_day[day], now)  # 미래면 지금으로 당김
            same_day[day] += 1
            data = {
                "title": meta.get("title"),
                "body": body,
                "author": meta.get("author"),
                "category": meta.get("category"),
                "tags": meta.get("tags", "").split(","),   # 공백·빈 값 정리는 서비스가 (D1)
                "company": meta.get("company"),
                "event_date": resolve_date(meta["event"], today).isoformat() if "event" in meta else None,
            }
            try:   # 서비스 함수로 넣어서 API와 같은 검증·정규화를 거친다
                note = create_note(conn, data, created_at=iso(note_at), index=False)
                for author, hours, text in comments:
                    at = min(note_at + timedelta(hours=hours), now)   # 원글보다 앞서지 않음
                    create_comment(conn, note["id"], {"author": author, "body": text}, created_at=iso(at), index=False)
            except ServiceError as e:
                raise SystemExit(f"{f.name}: {e.code} {e.field} - {e.message}") from None
    return len(files)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--today", type=date.fromisoformat, help="기준일 YYYY-MM-DD (기본: 오늘)")
    args = parser.parse_args()
    now = datetime.now(KST).replace(tzinfo=None, microsecond=0)
    if args.today:
        now = datetime.combine(args.today, now.time())
    count = seed(DB_PATH, now.date(), now)
    print(f"{count}개 노트를 {DB_PATH.relative_to(ROOT)}에 넣었습니다 (기준 시각 {iso(now)})")
    print("임베딩은 따로: python scripts/build_index.py")


if __name__ == "__main__":
    main()
