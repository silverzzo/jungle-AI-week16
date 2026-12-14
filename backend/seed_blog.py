"""블로그 글을 모아 posts에 넣는다. 다시 실행해도 댓글·태그·직접 쓴 글은 유지된다.

수집 결과는 data/blog_posts.json에 저장하고 다음부터는 그 파일을 쓴다.
블로그에서 다시 받으려면 그 파일을 지우고 실행한다(본문 이미지 주소는 만료되므로 이때 갱신된다).
"""
import json
import re
import time
from datetime import datetime
from pathlib import Path
from urllib.parse import quote
from urllib.request import Request, urlopen

from bs4 import BeautifulSoup
from markdownify import MarkdownConverter

from chunks import IMAGE
from db import db

BLOG = "https://skylarcoding.tistory.com"
AUTHOR = "skylarcoding"
CACHE = Path(__file__).parent / "data" / "blog_posts.json"
CATEGORIES = {  # 블로그 카테고리: 게시판 태그
    "CS/자료구조·알고리즘": "자료구조·알고리즘",
    "Back End/C": "C",
    "CS/CSAPP 컴퓨터 시스템": "CSAPP",
    "Front End/React": "React",
    "CS/OS 운영체제": "OS",
}


def fetch(path):
    time.sleep(0.5)  # 블로그 서버에 부담을 주지 않도록 간격을 둔다
    with urlopen(Request(BLOG + path, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as res:
        return res.read().decode("utf-8")


def post_numbers(category):
    numbers, page = [], 1
    while True:
        html = fetch(f"/category/{quote(category)}?page={page}")
        new = [n for n in re.findall(r'<h2><a [^>]*href="/(\d+)', html) if n not in numbers]
        if not new:
            return numbers
        numbers += new
        page += 1


def to_markdown(html):
    # 페이지 앞부분 마크업이 깨져 있어 전체를 파싱하면 본문을 잃는다. 본문부터 파싱한다.
    start = html.index('<div class="contents_style"')
    body = BeautifulSoup(html[start:], "html.parser").div
    for junk in body.select("script, style, .revenue_unit_wrap"):
        junk.decompose()
    for card in body.select('figure[data-ke-type="opengraph"]'):
        link, title = card.find("a", href=True), card.select_one(".og-title")
        if link is None:
            card.decompose()
            continue
        url, label = link["href"], title.get_text(strip=True) if title else ""
        link.clear()
        link.string = label or url
        card.replace_with(link)
    md = MarkdownConverter(
        heading_style="ATX",
        table_infer_header=True,
        code_language_callback=lambda pre: (pre.get("class") or [""])[0],
    ).convert_soup(body)
    return re.sub(r"\n{3,}", "\n\n", md.replace("\xa0", " ")).strip()


def collect():
    posts = []
    for category, tag in CATEGORIES.items():
        numbers = post_numbers(category)
        print(f"{category}: {len(numbers)}개")
        for n in numbers:
            soup_head = BeautifulSoup(html := fetch(f"/{n}"), "html.parser")
            meta = lambda prop: soup_head.find("meta", property=prop)["content"]
            posts.append({
                "source_url": f"{BLOG}/{n}",
                "title": meta("og:title"),
                "body": to_markdown(html),
                "tags": [tag],
                "created_at": meta("article:published_time"),
            })
    return posts


def save(posts):
    db.posts.create_index("source_url", unique=True, sparse=True)
    added = 0
    for p in posts:
        content = lambda post: (post["title"], IMAGE.sub("", post["body"]))
        old = db.posts.find_one({"source_url": p["source_url"]})
        changed = old is not None and content(old) != content(p)
        result = db.posts.update_one(
            {"source_url": p["source_url"]},
            {
                "$set": {
                    "title": p["title"],
                    "body": p["body"],
                    "author": AUTHOR,
                    "created_at": datetime.fromisoformat(p["created_at"]),
                    # 내용이 바뀐 글은 다시 embedding 대기로 돌린다
                    **({"body_embedded": False, "comments_embedded": 0} if changed else {}),
                },
                "$setOnInsert": {"tags": p["tags"], "comments": []},
            },
            upsert=True,
        )
        added += result.upserted_id is not None
    return added


if __name__ == "__main__":
    if CACHE.exists():
        posts = json.loads(CACHE.read_text(encoding="utf-8"))
        print(f"저장된 파일 사용: {CACHE}")
    else:
        posts = collect()
        CACHE.parent.mkdir(exist_ok=True)
        CACHE.write_text(json.dumps(posts, ensure_ascii=False, indent=1), encoding="utf-8")
    added = save(posts)
    print(f"새로 추가 {added}개, 갱신 {len(posts) - added}개, 전체 글 {db.posts.count_documents({})}개")
