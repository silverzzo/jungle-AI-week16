"""Agent API (D22). 로직·검증은 agent/runner.py에 있고, 여기는 요청 본문을 넘기고 응답만 한다."""
from flask import Blueprint, request

from agent import runner
from routes.notes import db

bp = Blueprint("agent", __name__, url_prefix="/api/agent")


@bp.post("/run")
def run():
    return runner.run_request(db(), request.get_json(silent=True))
