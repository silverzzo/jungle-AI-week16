from flask import Flask, jsonify, request, render_template
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime
import contextlib
import sys
import time
from openai import APIStatusError, RateLimitError
import agent  # Agent (agent.py): MCP 도구를 골라 쓰며 요청을 처리
import rag  # RAG 모듈 (rag.py)

app = Flask(__name__)
app.json.ensure_ascii = False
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


def int_arg(name, default, lo, hi):
    # 쿼리 파라미터를 정수로 읽음 (없으면 default, 숫자가 아니거나 범위 밖이면 None)
    raw = request.args.get(name)
    if raw is None or raw == "":
        return default
    try:
        v = int(raw)
    except ValueError:
        return None
    return v if lo <= v <= hi else None


@app.get("/api/posts")
def list_posts():
    # 페이지네이션: ?page=1&size=10 (page ≥ 1, 1 ≤ size ≤ 50)
    page = int_arg("page", 1, 1, 10**9)
    size = int_arg("size", 10, 1, 50)
    if page is None or size is None:
        return error("page must be an integer ≥ 1 and size an integer between 1 and 50", 400)

    total = db.posts.count_documents({})
    total_pages = max(1, -(-total // size))  # 올림 나눗셈 (글이 0개여도 1페이지)
    posts = (db.posts.find({}, {"body": 0}).sort("created_at", -1)
             .skip((page - 1) * size).limit(size))
    return jsonify({"posts": [to_json(p) for p in posts], "page": page, "size": size,
                    "total": total, "total_pages": total_pages})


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


@app.post("/api/rag/ask")
def ask():
    # RAG 질문 답변 API: 질문을 받아 게시글 기반으로 답변 {answer, sources}. 화면은 Agent 가 같은 rag.answer() 를 쓴다
    d = request.get_json(silent=True) or {}
    question = str(d.get("question", "")).strip()
    if not question:
        return error("question is required", 400)
    try:
        start = time.perf_counter()
        result = rag.answer(question)
        # 터미널(stderr)에 검색 과정 출력: 카테고리, 후보 판정, 답변, 걸린 시간
        try:  # 출력이 실패해도(예: 터미널 인코딩) 답변은 그대로 보낸다
            rag.print_trace(question, result, (time.perf_counter() - start) * 1000)
        except Exception as e:
            print(f"[RAG] 검색 과정 출력 실패: {e}", file=sys.stderr)
        return jsonify(result)
    except RateLimitError:  # 재시도까지 다 실패한 요청 한도 초과
        return error("요청 한도 초과: 잠시 후 다시 시도하세요", 429)
    except Exception as e:  # API 키 없음, 네트워크 오류 등
        return error(f"AI 답변 생성 실패: {e}", 500)


@app.post("/api/posts/<id>/summary")
def summarize(id):
    # 상세 화면의 "AI 요약" 버튼: 글(제목+본문+댓글)을 3~5줄로 요약 {summary, comment_count}
    try:
        result = rag.summarize_post(id)
    except RateLimitError:  # 재시도까지 다 실패한 요청 한도 초과
        return error("요청 한도 초과: 잠시 후 다시 시도하세요", 429)
    except Exception as e:  # API 키 없음, 네트워크 오류 등
        return error(f"AI 요약 실패: {e}", 500)
    # 잘못된 id 형식이거나 없는 글이면 404
    if result is None:
        return error("post not found", 404)
    return jsonify(result)


@app.post("/api/agent/run")
def agent_run():
    # 게시판 Agent: {request, draft?, post_id?} → {type, answer, used_tools, steps, errors, posts, review}
    # request 없이 draft(작성 중인 글)만 보내면 글쓰기 화면의 "AI로 점검"으로 동작한다
    d = request.get_json(silent=True) or {}
    text = str(d.get("request") or "").strip()
    if len(text) > 1000:
        return error("요청은 1000자 이하로 써 주세요.", 400)

    draft = d.get("draft")
    if draft is not None:
        if not isinstance(draft, dict) or not str(draft.get("body") or "").strip():
            return error("draft 에는 본문(body)이 있어야 합니다.", 400)
        draft = {"title": str(draft.get("title") or "").strip(), "body": str(draft["body"]).strip()}
        if len(draft["title"]) > 200 or len(draft["body"]) > 5000:  # MCP 도구의 입력 제한과 같은 값
            return error("제목은 200자, 본문은 5000자까지만 점검할 수 있습니다.", 400)
    if not text and not draft:
        return error("요청을 입력해 주세요.", 400)

    post_id = d.get("post_id")
    if post_id is not None and not ObjectId.is_valid(str(post_id)):
        return error("post_id 형식이 올바르지 않습니다.", 400)

    try:
        result = agent.run_agent(text, draft, str(post_id) if post_id else None)
        try:
            with contextlib.redirect_stdout(sys.stderr):
                agent.print_result(result)
            sys.stderr.flush()
        except Exception as e:
            print(f"[Agent] 실행 과정 출력 실패: {e}", file=sys.stderr)
        return jsonify(result)
    except RateLimitError as e:  # 재시도까지 다 실패했거나, 하루 한도를 다 쓴 경우
        if rag.is_daily_limit(e):
            return error("오늘 쓸 수 있는 AI 무료 호출을 다 썼습니다. 내일 다시 시도하거나 .env 의 GEMINI_CHAT_MODEL 을 바꿔 주세요.", 429)
        return error("AI 요청 한도를 넘었습니다. 잠시 후 다시 시도해 주세요.", 429)
    except APIStatusError as e:  # 503 등 AI 서버 쪽 오류
        return error(f"AI 서버가 응답하지 못했습니다 ({e.status_code}). 잠시 후 다시 시도해 주세요.", 503)
    except Exception as e:  # API 키 없음, MCP 서버 실행 실패 등
        return error(f"Agent 실행 실패: {e}", 500)


if __name__ == "__main__":
    app.run(debug=True)
