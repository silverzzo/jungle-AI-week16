from datetime import datetime, timezone

from bson import ObjectId
from flask import Flask, jsonify, request
from pymongo import DESCENDING
from pymongo.errors import PyMongoError
from werkzeug.exceptions import HTTPException

from db import db

app = Flask(__name__)
app.json.ensure_ascii = False


class BadInput(Exception):
    pass


@app.errorhandler(BadInput)
def bad_input(e):
    return jsonify(error=str(e)), 400


@app.errorhandler(HTTPException)
def http_error(e):
    return jsonify(error=e.description), e.code


@app.errorhandler(PyMongoError)
def db_error(e):
    app.logger.exception("DB 오류")
    return jsonify(error="DB에 연결할 수 없거나 요청을 처리하지 못했습니다."), 503


def json_body():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        raise BadInput("JSON 객체를 보내야 합니다.")
    return data


def text(data, field, max_len):
    value = data.get(field)
    if not isinstance(value, str) or not value.strip():
        raise BadInput(f"{field}은(는) 비어 있을 수 없습니다.")
    if len(value) > max_len:
        raise BadInput(f"{field}은(는) {max_len}자 이하여야 합니다.")
    return value.strip()


def tag_list(data):
    tags = data.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
        raise BadInput("tags는 문자열 배열이어야 합니다.")
    tags = list(dict.fromkeys(t.strip() for t in tags if t.strip()))
    if len(tags) > 10 or any(len(t) > 30 for t in tags):
        raise BadInput("태그는 10개 이하, 각 30자 이하여야 합니다.")
    return tags


def post_id(raw):
    if not ObjectId.is_valid(raw):
        raise BadInput("게시글 ID 형식이 올바르지 않습니다.")
    return ObjectId(raw)


def to_json(post):
    post["id"] = str(post.pop("_id"))
    post["created_at"] = post["created_at"].isoformat()
    for c in post.get("comments", []):
        c["created_at"] = c["created_at"].isoformat()
    return post


@app.get("/api/posts")
def list_posts():
    posts = db.posts.find({}, {"body": 0, "comments": 0}).sort("created_at", DESCENDING)
    return jsonify([to_json(p) for p in posts])


@app.get("/api/posts/<pid>")
def get_post(pid):
    post = db.posts.find_one({"_id": post_id(pid)})
    if post is None:
        return jsonify(error="게시글을 찾을 수 없습니다."), 404
    return jsonify(to_json(post))


@app.post("/api/posts")
def create_post():
    data = json_body()
    post = {
        "title": text(data, "title", 200),
        "body": text(data, "body", 50_000),
        "author": text(data, "author", 50),
        "tags": tag_list(data),
        "comments": [],
        "created_at": datetime.now(timezone.utc),
    }
    db.posts.insert_one(post)  # insert_one이 post에 _id를 채운다
    return jsonify(to_json(post)), 201


@app.post("/api/posts/<pid>/comments")
def create_comment(pid):
    data = json_body()
    comment = {
        "author": text(data, "author", 50),
        "body": text(data, "body", 2_000),
        "created_at": datetime.now(timezone.utc),
    }
    result = db.posts.update_one({"_id": post_id(pid)}, {"$push": {"comments": comment}})
    if result.matched_count == 0:
        return jsonify(error="게시글을 찾을 수 없습니다."), 404
    return jsonify(comment | {"created_at": comment["created_at"].isoformat()}), 201


if __name__ == "__main__":
    app.run(port=5001, debug=True)  # 5000은 macOS AirPlay가 사용
