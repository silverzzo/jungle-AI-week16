"""게시판 API: 요청 파싱 → 서비스 호출 → JSON 응답 (D8-2). 검증·저장 로직은 services/notes.py에 있다."""
from flask import Blueprint, current_app, g, request

from db import DB_PATH, get_conn
from services import notes as svc

bp = Blueprint("notes", __name__, url_prefix="/api/notes")


def db():
    """요청 하나에 연결 하나. 요청이 끝나면 app.py의 teardown이 닫는다."""
    if "db" not in g:
        g.db = get_conn(current_app.config.get("DB_PATH", DB_PATH))
    return g.db


@bp.get("")
def list_notes():
    return {"notes": svc.list_notes(db())}            # D7: 객체로 감싼다


@bp.get("/<int:note_id>")                              # 숫자가 아니면 매칭 안 됨 → 404 (D9)
def get_note(note_id):
    return svc.get_note(db(), note_id)


@bp.post("")
def create_note():
    # silent=True: JSON이 깨져도 예외 대신 None → 서비스가 VALIDATION_ERROR로 거절 (D9)
    return svc.create_note(db(), request.get_json(silent=True)), 201     # D10


@bp.post("/<int:note_id>/comments")
def create_comment(note_id):
    return svc.create_comment(db(), note_id, request.get_json(silent=True)), 201   # D10
