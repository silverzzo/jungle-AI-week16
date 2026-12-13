"""seed.py의 날짜 계산과 미래 시각 당기기 확인. 실행: python tests/test_seed.py"""
import sys
import tempfile
from contextlib import closing
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn
from scripts.seed import parse, resolve_date, seed


def test_all():
    sun, mon = date(2026, 12, 13), date(2026, 12, 14)
    assert resolve_date("0 mon", sun) == date(2026, 12, 7)
    assert resolve_date("1 tue", sun) == date(2026, 12, 1)
    assert resolve_date("0 mon", mon) == mon
    assert resolve_date("today", sun) == sun

    meta, body, comments = parse("---\ntitle: a: b\ntags: x, y\n---\n## 본문\n\n@@ comment u1 +3h\n댓글1\n\n@@ comment u2 +26h\n댓글2\n")
    assert meta["title"] == "a: b" and body == "## 본문"
    assert comments == [("u1", 3, "댓글1"), ("u2", 26, "댓글2")]

    # 월요일 21:10에 돌리면 '0 mon' 노트(21:00, 21:30, 22:00)와 그 댓글이 미래가 된다 → 지금으로 당김
    now = datetime(2026, 12, 14, 21, 10)
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "seed.db"
        assert seed(path, mon, now) == 46
        with closing(get_conn(path)) as conn:
            assert conn.execute("SELECT MAX(created_at) FROM notes").fetchone()[0] <= now.isoformat()
            assert conn.execute("SELECT MAX(created_at) FROM comments").fetchone()[0] <= now.isoformat()
            bad = conn.execute("SELECT COUNT(*) FROM comments c JOIN notes n ON n.id = c.note_id"
                               " WHERE c.created_at < n.created_at").fetchone()[0]
            assert bad == 0, "댓글이 원글보다 앞섬"
            ids = [r[0] for r in conn.execute("SELECT id FROM notes ORDER BY created_at, id")]
            assert ids == sorted(ids), "id 순서 = 작성 순서"


if __name__ == "__main__":
    test_all()
    print("ok")
