from flask import Flask, g, request
from werkzeug.exceptions import HTTPException

from routes.agent import bp as agent_bp
from routes.notes import bp as notes_bp
from routes.rag import bp as rag_bp
from services.notes import ServiceError

app = Flask(__name__, static_folder="static", static_url_path="")
app.register_blueprint(notes_bp)
app.register_blueprint(rag_bp)
app.register_blueprint(agent_bp)

STATUS = {"VALIDATION_ERROR": 400, "NOT_FOUND": 404,   # D9: code → HTTP 상태코드 (API에만 해당)
          "EXTERNAL_API_ERROR": 502, "EXTERNAL_API_UNAVAILABLE": 503}   # D19: Gemini 실패


def error(code, message, status, field=None):
    return {"error": {"code": code, "message": message, "field": field}}, status


@app.errorhandler(ServiceError)
def handle_service_error(e):
    return {"error": e.to_dict()}, STATUS.get(e.code, 500)


@app.errorhandler(HTTPException)
def handle_http_error(e):
    # 404·405만 /api/ 경로에서 D9 JSON으로. 화면 경로와 그 밖의 HTTP 오류는 Flask 기본 응답
    if request.path.startswith("/api/") and e.code in (404, 405):
        if e.code == 404:
            return error("NOT_FOUND", "요청한 리소스가 없습니다", 404)
        return error("METHOD_NOT_ALLOWED", f"{request.method} 메서드는 지원하지 않습니다", 405)
    return e


@app.errorhandler(Exception)
def handle_unexpected(e):
    app.logger.exception("처리하지 못한 오류")   # 원인은 서버 로그에만
    return error("INTERNAL_ERROR", "서버 오류가 발생했습니다", 500)   # D9: 내부 정보는 응답에 넣지 않음


@app.teardown_appcontext
def close_db(_exc):
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


@app.get("/")
def index_page():
    return app.send_static_file("index.html")


@app.get("/notes/<int:note_id>")
def note_page(note_id):
    return app.send_static_file("note.html")   # id는 note.js가 주소에서 읽는다


@app.get("/api/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    app.run(debug=True)
