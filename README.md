# jungle-AI-week16

크래프톤 정글 16주차 AI 과제 팀 레포입니다.
각자 개인 브랜치에서 작업하며, `main`에는 공용 파일만 둡니다.

## 팀원별 브랜치

| 팀원 | 브랜치 | 주제 |
|---|---|---|
|  |  | |

## 규칙

- `main`에 직접 push하지 않습니다. 개인 브랜치에서 작업합니다.
- `.env`(API 키)는 절대 커밋하지 않습니다.

---

# AI 게시판 도우미 (sylee)

React(Vite) + Flask + MongoDB. 내 블로그 글 71개를 게시판 데이터로 쓴다.

## 실행 방법

Python 3.13, Node.js, MongoDB(로컬 또는 Atlas)가 필요하다.

```bash
cp .env.example .env                        # GEMINI_API_KEY 입력, Atlas를 쓰면 MONGO_URI 교체
python3 -m venv venv
venv/bin/pip install -r backend/requirements.txt
venv/bin/python backend/seed_blog.py        # 블로그 글 수집, 약 1분 30초
venv/bin/python backend/app.py              # 터미널 1: http://localhost:5001
npm --prefix frontend install
npm --prefix frontend run dev               # 터미널 2: http://localhost:5173
```

테스트: `cd backend && ../venv/bin/python -m pytest` (`jungle_board_test` DB를 만들고 지운다)

## API

| Method | Path | 역할 |
|---|---|---|
| GET | `/api/posts` | 목록 (본문·댓글 제외, 최신순) |
| GET | `/api/posts/<id>` | 상세 |
| POST | `/api/posts` | 글 작성 `{title, body, author, tags}` |
| POST | `/api/posts/<id>/comments` | 댓글 작성 `{author, body}` |
| POST | `/api/posts/<id>/summary` | 글과 댓글 AI 요약 |

오류는 `{"error": "이유"}` 형식으로 400 / 404 / 429 / 502 / 503을 돌려준다.
