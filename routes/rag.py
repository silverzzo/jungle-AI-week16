"""RAG 질의응답 API (D19). 로직은 rag/answer.py에 있고, 여기는 요청 파싱과 응답만 한다."""
from flask import Blueprint, request

from rag import answer
from routes.notes import db
from services.notes import invalid

bp = Blueprint("rag", __name__, url_prefix="/api/rag")


@bp.post("/ask")
def ask():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise invalid("요청 본문은 JSON 객체여야 합니다")
    return answer.ask(db(), data.get("question"))
