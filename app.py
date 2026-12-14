from flask import Flask, jsonify, request, render_template
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime
from openai import RateLimitError
import rag  # RAG 모듈 (rag.py)
import mcp_client  # MCP 클라이언트 (mcp_client.py → mcp_server.py 실행)

app = Flask(__name__)
app.json.ensure_ascii = False
app.json.sort_keys = False  # JSON 키 순서를 그대로 유지 (MCP 도구의 인자 순서 query, k 등이 바뀌지 않게)
db = MongoClient("mongodb://localhost:27017")["board"]


def to_json(p):
    p["id"] = str(p.pop("_id"))
    return p


def error(message, status):
    return jsonify({"error": message}), status


def reindex(post_id):
    # 글/댓글이 바뀌면 그 글만 다시 임베딩해서 AI 검색에 바로 반영
    # (API 키가 없거나 호출이 실패해도 글쓰기 자체는 성공하도록 오류는 출력만 함)
    try:
        rag.index_post(post_id)
    except Exception as e:
        print(f"[RAG] 인덱스 갱신 실패 ({post_id}): {e}")


@app.get("/")
def index():
    # templates/index.html 화면을 보여줌
    return render_template("index.html")


@app.get("/api/posts")
def list_posts():
    posts = db.posts.find({}, {"body": 0}).sort("created_at", -1)
    return jsonify([to_json(p) for p in posts])


@app.get("/api/posts/<id>")
def get_post(id):
    # 1) 잘못된 id 형식이면 404
    if not ObjectId.is_valid(id):
        return error("post not found", 404)
    p = db.posts.find_one({"_id": ObjectId(id)})
    if not p:
        return error("post not found", 404)
    return jsonify(to_json(p))


@app.post("/api/posts")
def create_post():
    # 2) 입력 검증: JSON이 아니거나 title/body가 비어 있으면 400
    d = request.get_json(silent=True) or {}
    title = str(d.get("title", "")).strip()
    body = str(d.get("body", "")).strip()
    if not title or not body:
        return error("title and body are required", 400)

    doc = {"title": title, "body": body, "author": d.get("author") or "anonymous",
           "tags": d.get("tags", []), "comments": [], "created_at": datetime.now().isoformat()}
    post_id = str(db.posts.insert_one(doc).inserted_id)
    reindex(post_id)
    return {"id": post_id}, 201


@app.post("/api/posts/<id>/comments")
def add_comment(id):
    if not ObjectId.is_valid(id):
        return error("post not found", 404)

    d = request.get_json(silent=True) or {}
    body = str(d.get("body", "")).strip()
    if not body:
        return error("body is required", 400)

    c = {"author": d.get("author") or "anonymous", "body": body, "created_at": datetime.now().isoformat()}
    result = db.posts.update_one({"_id": ObjectId(id)}, {"$push": {"comments": c}})
    # 3) 없는 글에 댓글을 달면 404
    if result.matched_count == 0:
        return error("post not found", 404)
    reindex(id)
    return c, 201


@app.post("/api/ask")
def ask():
    # AI 도우미: 질문을 받아 게시글 기반으로 답변 {answer, sources}
    d = request.get_json(silent=True) or {}
    question = str(d.get("question", "")).strip()
    if not question:
        return error("question is required", 400)
    try:
        return jsonify(rag.answer(question))
    except RateLimitError:  # 재시도까지 다 실패한 요청 한도 초과
        return error("요청 한도 초과: 잠시 후 다시 시도하세요", 429)
    except Exception as e:  # API 키 없음, 네트워크 오류 등
        return error(f"AI 답변 생성 실패: {e}", 500)


# ---------------- MCP 도구 테스트 ----------------
# 페이지에서 MCP 서버를 직접 써 보는 API. DB 를 직접 읽지 않고 mcp_client 가
# mcp_server.py 를 실행해서 tools/list, tools/call 로 요청한다. (= Agent 가 하게 될 일)

@app.get("/api/mcp/tools")
def mcp_tools():
    # 서버가 알려주는 도구 목록 (이름, 설명, 인자 형식)
    try:
        return jsonify(mcp_client.list_tools())
    except Exception as e:  # mcp 패키지 없음, 서버 실행 실패 등
        return error(f"MCP 서버에 연결하지 못했습니다: {e}", 500)


@app.post("/api/mcp/call")
def mcp_call():
    # {name, arguments} 로 도구 하나를 호출. 인자 검증은 일부러 여기서 하지 않고
    # MCP 서버의 검증/오류 응답을 그대로 보여준다 (잘못된 값도 그대로 전달).
    d = request.get_json(silent=True) or {}
    name = str(d.get("name", "")).strip()
    arguments = d.get("arguments") or {}
    if not name or not isinstance(arguments, dict):
        return error("name 과 arguments(객체)가 필요합니다", 400)
    result = mcp_client.call_tool(name, arguments)
    result["logs"] = mcp_client.recent_logs(5)  # 방금 남은 호출 로그도 같이
    return jsonify(result)


@app.get("/api/mcp/logs")
def mcp_logs():
    return jsonify(mcp_client.recent_logs(15))


if __name__ == "__main__":
    app.run(debug=True)
