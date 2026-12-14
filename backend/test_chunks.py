from chunks import MAX_LEN, body_chunks, comment_chunks


def post(body="", comments=()):
    return {"title": "글", "tags": ["C"], "body": body,
            "comments": [{"author": a, "body": b} for a, b in comments]}


def test_header_keeps_parent_headings():
    chunks = body_chunks(post("도입\n\n## 힙\n\n### 단점\n\n누수\n\n## 스택\n\n빠름"))
    assert chunks == [
        "글\n태그: C\n\n도입",
        "글 > 힙 > 단점\n태그: C\n\n누수",
        "글 > 스택\n태그: C\n\n빠름",
    ]


def test_hash_in_code_is_not_a_heading():
    code = "```\n# 주석\n\nx = 1\n```"
    assert body_chunks(post(f"## 예제\n\n{code}")) == [f"글 > 예제\n태그: C\n\n{code}"]


def test_splits_between_paragraphs_up_to_max_len():
    half = (MAX_LEN - 2) // 2
    a, b, c = "a" * half, "b" * half, "c" * half
    assert body_chunks(post(f"{a}\n\n{b}\n\n{c}")) == [
        f"글\n태그: C\n\n{a}\n\n{b}", f"글\n태그: C\n\n{c}"]


def test_long_code_stays_whole():
    code = "```\n" + "x = 1\n\n" * 300 + "```"
    assert body_chunks(post(f"앞\n\n{code}\n\n뒤")) == [
        "글\n태그: C\n\n앞", f"글\n태그: C\n\n{code}", "글\n태그: C\n\n뒤"]


def test_images_are_removed():
    assert body_chunks(post("앞 ![](https://x/i.png)뒤")) == ["글\n태그: C\n\n앞 뒤"]
    assert body_chunks(post("![](https://x/i.png)")) == ["글\n태그: C"]


def test_comments_are_separate():
    p = post("본문", [("민수", "바뀌나요?"), ("지은", "네")])
    assert comment_chunks(p) == ["글 > 댓글\n태그: C\n\n- 민수: 바뀌나요?\n- 지은: 네"]
    assert body_chunks(p) == ["글\n태그: C\n\n본문"]
    assert comment_chunks(post("본문")) == []
