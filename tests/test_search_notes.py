"""search_notes (D5·D7·D12·D20): 기간 경계(날짜 단위, 행사일 우선), 키워드 OR + 맞은 수 정렬,
LIKE escape, 키워드 앞뒤 미리보기, 입력 검증. API 호출 없음. 실행: python tests/test_search_notes.py"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from db import get_conn
from mcp_tools import common, tools
from services import notes as svc

NOW = "2026-12-16T10:00:00"   # 수요일. 이번 주 12-14~20, 지난주 12-07~13, 최근 7일 12-10~16


def ids(result):
    return [n["id"] for n in result["notes"]]


def test_all():
    with tempfile.TemporaryDirectory() as tmp, patch.object(common, "LOG_PATH", Path(tmp) / "t.jsonl"):
        run_checks()


def run_checks():
    assert svc.period_range("this_week", NOW) == ("2026-12-14", "2026-12-21")
    assert svc.period_range("last_week", NOW) == ("2026-12-07", "2026-12-14")
    assert svc.period_range("last_7_days", NOW) == ("2026-12-10", "2026-12-17")   # 오늘 포함 7일

    conn = get_conn(":memory:")

    def note(title, body, category="til", tags=("t",), created="2026-12-01T21:00:00", **extra):
        data = {"title": title, "body": body, "author": "a", "category": category, "tags": list(tags), **extra}
        return svc.create_note(conn, data, created_at=created, index=False)["id"]

    n1 = note("핀토스 세마포어", "세마포어와 락을 정리했다", tags=["OS"], created="2026-12-15T21:00:00")
    n2 = note("OS 특강", "연사: 가명 (소속)\n" + "앞부분 " * 20 + "DeadLock 이야기" + " 뒷부분" * 20,
              category="lecture", created="2026-12-15T22:00:00", event_date="2026-12-09")   # 쓴 건 이번 주, 들은 건 지난주
    n3 = note("100% 정리_노트", "퍼센트 기호 테스트")
    n4 = note("질문", "본문", category="qna", tags=["핀토스"], created="2026-12-11T21:00:00")
    svc.create_comment(conn, n4, {"author": "b", "body": "세마포어로 답변합니다"}, created_at="2026-12-11T22:00:00",
                       index=False)
    n5 = note("새 TIL", "오늘은 세마포어만", created="2026-12-16T09:00:00")

    search = lambda **kw: svc.search_notes(conn, now_iso=NOW, **kw)

    # 1. 기간: 행사일이 있으면 행사일로 비교 (D12). n2는 이번 주에 썼지만 지난주 특강
    assert ids(search(period="this_week")) == [n5, n1]
    assert ids(search(period="last_week")) == [n2, n4]
    assert ids(search(period="last_7_days")) == [n5, n1, n4]   # n2 행사일 12-09는 7일 밖
    assert search(period="last_week")["period"] == \
        {"name": "last_week", "from": "2026-12-07", "to": "2026-12-13", "basis": svc.DATE_BASIS}

    # 2. 키워드 OR + 맞은 수 순: n1(제목·본문)·n4(태그·댓글)는 2개, n5는 1개라 더 최신이어도 아래
    r = search(keywords=["핀토스", "세마포어"])
    assert ids(r) == [n1, n4, n5] and [n["matched_count"] for n in r["notes"]] == [2, 2, 1]
    assert r["notes"][0]["preview"] == "세마포어와 락을 정리했다"          # 본문에서
    assert r["notes"][1]["preview"] == "세마포어로 답변합니다"             # 본문에 없으면 댓글에서
    assert search(keywords=["특강"])["notes"][0]["preview"] is None       # 제목에만 맞으면 미리보기 없음
    p = search(keywords=["deadlock"])["notes"][0]["preview"]                # 대소문자 무시
    assert p.startswith("…") and p.endswith("…") and "DeadLock" in p and len(p) <= 2 * svc.PREVIEW_CHARS + 20

    # 3. LIKE 와일드카드는 글자 그대로
    assert ids(search(keywords=["%"])) == [n3] and ids(search(keywords=["_"])) == [n3]

    # 4. 필터는 AND, 태그는 D1 정규화·대소문자 무시, 문자열 키워드 하나도 받음
    assert ids(search(tag=" #os ")) == [n1]
    assert ids(search(keywords="세마포어", category="qna")) == [n4]
    assert ids(search(keywords=["세마포어"], period="this_week")) == [n5, n1]

    # 5. 조건이 없으면 목록과 같은 최신순, 미리보기 없음. 20개 넘으면 total로만
    r = search()
    assert ids(r) == [n5, n2, n1, n4, n3] and r["total"] == 5 and "preview" not in r["notes"][0]
    assert r["notes"][1]["event_date"] == "2026-12-09"
    with patch.object(svc, "SEARCH_LIMIT", 2):
        r = search()
        assert len(r["notes"]) == 2 and r["total"] == 5

    # 6. 입력 검증 (tool을 거쳐도 D9 모양)
    for args, field in [({"keywords": 3}, "keywords"), ({"keywords": [f"k{i}" for i in range(11)]}, "keywords"),
                        ({"category": "blog"}, "category"), ({"tag": 3}, "tag"), ({"period": "yesterday"}, "period")]:
        assert tools.call(conn, "search_notes", args, "agent")["error"]["field"] == field, args
    assert "notes" in tools.call(conn, "search_notes", {"keywords": "핀토스", "category": ""}, "mcp")
    conn.close()


if __name__ == "__main__":
    test_all()
    print("ok")
