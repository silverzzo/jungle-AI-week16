"""API 4개와 D9 에러 응답 확인. 실행: python tests/test_routes.py (임시 DB를 쓰므로 data/board.db는 건드리지 않음)"""
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import app
from services import notes as svc


def test_all():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "test.db"
        app.config["DB_PATH"] = path
        c = app.test_client()

        r = c.post("/api/notes", json={"title": "t", "body": "b", "author": "a", "category": "til", "tags": ["OS"]})
        assert r.status_code == 201 and r.json["comments"] == [], r.json   # D10: 노트 전체
        nid = r.json["id"]

        r = c.post(f"/api/notes/{nid}/comments", json={"author": "a", "body": "댓글"})
        assert r.status_code == 201 and set(r.json) == {"id", "author", "body", "created_at"}

        assert c.get("/api/notes").json["notes"][0]["id"] == nid
        assert c.get(f"/api/notes/{nid}").json["comments"][0]["body"] == "댓글"

        def err(r):
            return r.status_code, r.json["error"]["code"], r.json["error"]["field"]

        assert err(c.post("/api/notes", json={"title": ""})) == (400, "VALIDATION_ERROR", "title")
        assert err(c.post("/api/notes", data="{broken", content_type="application/json")) == (400, "VALIDATION_ERROR", None)
        assert err(c.get("/api/notes/999")) == (404, "NOT_FOUND", None)
        assert err(c.get("/api/notes/abc")) == (404, "NOT_FOUND", None)
        assert err(c.post("/api/notes/999/comments", json={"author": "a", "body": "b"})) == (404, "NOT_FOUND", None)
        assert err(c.delete(f"/api/notes/{nid}")) == (405, "METHOD_NOT_ALLOWED", None)
        assert not c.get("/nope.html").is_json          # 화면 경로는 Flask 기본 404

        # 500: 서비스 함수를 예외를 던지는 가짜로 바꿔치기 (pytest monkeypatch와 같은 방식, 표준 라이브러리)
        with patch.object(svc, "list_notes", side_effect=RuntimeError("secret db path")):
            r = c.get("/api/notes")
        assert err(r) == (500, "INTERNAL_ERROR", None)
        assert "secret" not in r.get_data(as_text=True)   # D9: 내부 정보는 응답에 넣지 않음


if __name__ == "__main__":
    test_all()
    print("ok")
