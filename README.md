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

## 결정 사항

| 항목 | 결정 | 이유 |
|---|---|---|
| 화면 / 서버 | React(Vite) / Flask | 이미 아는 기술이라 RAG·MCP·Agent에 시간을 쓴다 |
| DB | MongoDB. 글과 벡터를 함께 저장 | 벡터 DB를 따로 두지 않는다 |
| 데이터 | 내 블로그 글 71개 | 답이 맞는지 직접 판단할 수 있다 |
| LLM 호출 | LangChain 없이 OpenAI SDK로 Gemini 호출 | 동작 과정을 직접 이해한다 |
| 채팅 모델 | `gemini-3.5-flash-lite` | 무료 구간이 있다 |
| AI 요약 | 3줄 이내, 저장하지 않음 | 단순하다. 대신 누를 때마다 한도를 쓴다 |
| Chunking | 소제목 → 문단 순, 최대 800자 | 문장과 코드가 중간에 끊기지 않는다 |
| 짧은 chunk / overlap | 다른 소제목과 합치지 않음 / overlap 없음 | 주제가 섞이거나 중복 저장되지 않는다 |
| Chunk 앞부분 | 글 제목 > 소제목 경로 + 태그 | chunk만 봐도 무엇에 대한 설명인지 안다 |
| 댓글 | 본문과 별도 chunk | 댓글이 달리면 그 chunk만 다시 만든다 |
| Embedding | `gemini-embedding-2`, 768차원 | 3072차원보다 저장과 계산량이 4분의 1이다 |
| Embedding 시점 | 저장할 때가 아니라 배치로 처리 | 글 저장이 AI 속도나 오류에 영향받지 않는다 |
| 반영 여부 | 대기 중인 글과 댓글만 화면에 표시 | AI 답변에 아직 안 쓰이는 글을 알 수 있다 |

구현 예정:

- 검색: 코사인 유사도와 top-k를 numpy로 직접 구현한다. 기준 점수(threshold)를 넘는 chunk가 없으면 근거가 부족하다고 답한다.
- MCP tool: `search_posts`, `get_post`, `detect_duplicate`, `suggest_tags`
- Agent: 질문 답변, 중복 확인, 글쓰기 보조, 댓글 요약

## Embedding 배치

서버를 켜면 1분마다 반영되지 않은 글과 댓글을 찾아 embedding하고 `chunks` 컬렉션에 저장한다. 한도(429)에 걸리면 10분 뒤에 다시 시도한다. 글마다 사용한 모델과 차원을 `embedding`에 기록하며, 현재 설정과 다르면 본문과 댓글을 모두 다시 만든다.

## API

| Method | Path | 역할 |
|---|---|---|
| GET | `/api/posts` | 목록 (본문·댓글 제외, 최신순) |
| GET | `/api/posts/<id>` | 상세 |
| POST | `/api/posts` | 글 작성 `{title, body, author, tags}` |
| POST | `/api/posts/<id>/comments` | 댓글 작성 `{author, body}` |
| POST | `/api/posts/<id>/summary` | 글과 댓글 AI 요약 |

목록과 상세의 `pending`은 AI 답변에 아직 반영되지 않은 부분이다(`body`, `comments`, 없으면 `null`).

오류는 `{"error": "이유"}` 형식으로 400 / 404 / 429 / 502 / 503을 돌려준다.

## 나중에 할 일

- Embedding 작업 큐 도입: 지금은 1분마다 글 전체의 상태를 확인해 대기 글을 찾는다. 글이 많아지거나, 바로 반영해야 하거나, 여러 프로세스가 나눠 처리해야 하면 글과 댓글을 저장할 때 작업을 큐에 넣는 방식으로 바꾼다. 큐에 넣지 못한 글을 찾기 위해 상태 확인은 남긴다.
- MongoDB Atlas로 전환: 지금은 로컬 MongoDB를 쓴다. Atlas 무료 클러스터(M0)를 만들고 `.env`의 `MONGO_URI`를 교체한다. `posts`와 `chunks`를 함께 옮겨 embedding을 다시 만들지 않게 하고, 옮긴 뒤 배치가 글을 확인하는 시간을 다시 잰다.
- 한 글에 몰린 검색 결과 나누기: top-k는 글이 아니라 chunk를 세므로 결과가 모두 한 글에서 나올 수 있다. 답이 한 글에 모여 있으면 괜찮지만, 여러 글을 비교하는 질문에서는 필요한 글이 빠질 수 있다. 테스트 질문으로 얼마나 몰리는지 잰 뒤, 필요하면 글마다 가져올 chunk 수를 제한한다.
