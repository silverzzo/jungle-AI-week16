"""AI 답변에 아직 반영되지 않은 글과 댓글을 찾아 벡터로 저장하는 배치."""
import threading
import time
import traceback

from openai import BadRequestError, OpenAIError, RateLimitError

from chunks import body_chunks, comment_chunks
from db import db
from llm import EMBED_DIM, EMBED_MODEL, embed

WAIT = 60
WAIT_AFTER_LIMIT = 600
REQUEST_SIZE = 100  # 한 요청에 보내는 조각 수
EMBEDDING = {"model": EMBED_MODEL, "dim": EMBED_DIM}  # 글마다 기록한다. 본문과 댓글은 항상 같은 모델을 쓴다


def pending(post):
    """아직 반영되지 않은 부분: "body", "comments", 없으면 None."""
    if not post.get("body_embedded") or post.get("embedding") != EMBEDDING:
        return "body"
    # 댓글은 추가만 되므로 개수로 비교한다. 수정·삭제 기능이 생기면 바꿔야 한다
    if post.get("comments_embedded", 0) != len(post["comments"]):
        return "comments"
    return None


def as_document(chunk):
    """gemini-embedding-2가 검색용 문서에 권장하는 형식."""
    title, _, text = chunk.partition("\n")
    return f"title: {title} | text: {text.strip()}"


def replace_chunks(post, kind, texts):
    vectors = []
    for i in range(0, len(texts), REQUEST_SIZE):
        vectors += embed([as_document(t) for t in texts[i:i + REQUEST_SIZE]])
    docs = [{"post_id": post["_id"], "kind": kind, "text": t, "vector": v}
            for t, v in zip(texts, vectors, strict=True)]
    new_ids = db.chunks.insert_many(docs).inserted_ids
    # 새 조각을 저장한 뒤에 옛 조각을 지워, 중간에 실패해도 검색할 조각이 남는다
    db.chunks.delete_many({"post_id": post["_id"], "kind": kind, "_id": {"$nin": new_ids}})


def embed_post(post):
    model_changed = post.get("embedding") != EMBEDDING
    if pending(post) == "body":
        replace_chunks(post, "body", body_chunks(post))
        same = {k: post[k] for k in ("_id", "title", "body", "tags")}  # 그사이 바뀐 글은 대기로 남긴다
        db.posts.update_one(same, {"$set": {"body_embedded": True}})
    count = len(post["comments"])
    if count and (model_changed or post.get("comments_embedded", 0) != count):
        replace_chunks(post, "comments", comment_chunks(post))
        db.posts.update_one({"_id": post["_id"]}, {"$set": {"comments_embedded": count}})
    if model_changed:  # 본문과 댓글을 모두 만든 뒤에 기록해, 중간에 실패하면 대기로 남는다
        db.posts.update_one({"_id": post["_id"]}, {"$set": {"embedding": EMBEDDING}})


def run_once():
    """대기 글을 모두 처리하고 다음 실행까지 기다릴 초를 돌려준다."""
    waiting = [p["_id"] for p in db.posts.find({}, {"body": 0}) if pending(p)]
    done = 0
    wait = WAIT
    for post_id in waiting:
        try:
            embed_post(db.posts.find_one({"_id": post_id}))
            done += 1
        except RateLimitError:
            wait = WAIT_AFTER_LIMIT
            break
        except BadRequestError as e:  # 이 글만의 문제일 수 있으니 다음 글로 넘어간다
            print(f"[embedding] {post_id} 실패: {e}", flush=True)
        except OpenAIError as e:
            print(f"[embedding] 중단: {e}", flush=True)
            break
    if waiting:
        print(f"[embedding] 대기 {len(waiting)}개 중 {done}개 반영, {wait}초 뒤 다시 확인", flush=True)
    return wait


def run_forever():
    while True:
        try:
            wait = run_once()
        except Exception:  # DB 오류 등으로 스레드가 조용히 죽지 않게 한다
            traceback.print_exc()
            wait = WAIT
        time.sleep(wait)


def start():
    threading.Thread(target=run_forever, daemon=True).start()
