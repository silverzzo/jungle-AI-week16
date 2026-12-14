# jungle-AI-week16

크래프톤 정글 16주차 AI 과제 팀 레포입니다.
각자 개인 브랜치에서 작업하며, `main`에는 공용 파일만 둡니다.

## 팀원별 브랜치

| 팀원 | 브랜치 | 주제 |
|---|---|---|
| 조 은 | `eun` | [가제] 정글 공유 노트 게시판 |

## 규칙

- `main`에 직접 push하지 않습니다. 개인 브랜치에서 작업합니다.
- `.env`(API 키)는 절대 커밋하지 않습니다.

---

## 정글 공유 노트 게시판

정글러들이 부트캠프 중 남긴 메모(TIL, 커피챗, 특강, 채용설명회, 학습 Q&A)를 올리고 댓글로 보충하는 게시판입니다. 이후 단계에서 RAG·MCP·Agent를 붙여 **AI가 필요한 노트를 찾아 주는 것**을 목표로 합니다. 지금은 Day 2까지 구현되어 있습니다: 게시판 API 4개, 화면 4개, 시드 데이터 46개(Day 1), 노트 → chunk 분할·Gemini 임베딩·벡터 검색 함수(Day 2).

| 영역 | 사용 기술 |
|---|---|
| 백엔드 | Python, Flask |
| DB | SQLite (Python 내장 `sqlite3`, 파일 `data/board.db`) |
| 프론트 | HTML + CSS + JavaScript(`fetch`). Flask가 `static/`을 서빙하며 빌드 단계는 없습니다 |
| LLM·임베딩 | Google Gemini (`google-genai` SDK). 임베딩 `gemini-embedding-001` 3072차원, 채팅 모델 `gemini-3.8-flash`(Day 3부터) |
| 벡터 검색 | SQLite `chunks` 테이블 + numpy 코사인 유사도 (벡터 DB·LangChain 없음) |
| 마크다운 렌더링 | [markdown-it](https://github.com/markdown-it/markdown-it) 15.0.3 (CDN, `html: false`) |

### 구현 범위

| 화면 | 주소 | 현재 사용할 수 있는 기능 |
|---|---|---|
| 노트 목록 | `/` | 최신순 목록에서 제목, 카테고리, 작성자, 작성일, 태그 확인. 카테고리 탭으로 거르기, 10개씩 페이지 이동 |
| 노트 상세 | `/notes/<id>` | 마크다운으로 렌더링된 본문, 카테고리·회사·행사일·태그, 댓글 목록(오래된 순)과 댓글 작성 |
| 노트 작성 | `/write.html` | 제목·카테고리·작성자·태그·본문 입력, 본문 실시간 미리보기. 특강·채용설명회는 회사 칸, 커피챗·특강·채용설명회는 행사일 칸이 나타남 |
| AI 도우미 | `/assistant.html` | 질문 입력, 답변, 참고 노트 영역 (레이아웃만) |

- 카테고리는 5개입니다: TIL(`til`), 커피챗(`coffeechat`), 특강(`lecture`), 채용설명회(`recruit`), 학습 Q&A(`qna`).
- 로그인은 없고 작성자는 자유 입력입니다. 작성자는 필수입니다.
- 상세 화면의 **AI 요약**, 작성 화면의 **AI로 점검**, AI 도우미의 **질문하기** 버튼은 자리만 있고 비활성 상태입니다 (Day 2~5에 연결).

### 로컬 실행

Windows PowerShell에서 저장소 루트로 이동합니다. 처음 한 번은 가상환경을 만들고 의존성을 설치합니다.

```powershell
python -m venv venv
.\venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

Gemini API 키를 `.env`에 넣습니다 ([Google AI Studio](https://aistudio.google.com/)에서 무료로 발급). `.env`는 커밋하지 않습니다.

```powershell
Copy-Item .env.example .env   # 그다음 .env의 GEMINI_API_KEY= 뒤에 키를 적습니다
```

시드 데이터를 넣고 서버를 실행합니다.

```powershell
python scripts/seed.py
python scripts/build_index.py
python app.py
```

`seed.py`는 임베딩 없이 DB만 채우고, `build_index.py`가 모든 노트를 chunk로 나눠 임베딩합니다 (노트당 API 1번, 46번). 키가 없어도 게시판 자체는 동작하며, 이때 글을 저장하면 임베딩만 실패하고 `logs/embedding.log`에 기록됩니다.

[http://127.0.0.1:5000/](http://127.0.0.1:5000/)에서 게시판을 열 수 있습니다. `seed.py`를 건너뛰어도 서버는 빈 게시판으로 동작합니다 (테이블은 처음 DB에 연결할 때 자동으로 만들어집니다).

> 상세·작성 화면의 마크다운 렌더링은 CDN에서 라이브러리를 불러오므로 인터넷 연결이 필요합니다. 연결이 없으면 본문이 원문 텍스트 그대로 표시됩니다.

### 샘플 데이터

`data/seed/`에 노트마다 마크다운 파일 하나씩, 46개가 있습니다.

| 카테고리 | 개수 | 내용 |
|---|---|---|
| TIL | 24 | 알고리즘, C·포인터, OS(가상메모리, 스레드, 동기화), 핀토스, 웹서버, RAG·MCP 개념 |
| 특강 | 10 | 재귀, C·도커, 운영체제 1·2, 네트워크·웹 아키텍처, 딥러닝과 LLM, 커리어 특강 |
| 채용설명회 | 5 | 회사 5곳의 기술 스택·채용 프로세스·인재상 |
| 학습 Q&A | 4 | 질문과 답변 댓글 |
| 커피챗 | 3 | 코치님 조언 |

- 댓글 23개가 함께 들어갑니다.
- TIL은 실제 학습 기록입니다. 커피챗·특강·채용설명회는 실제 메모를 가공한 것으로, 사람 이름과 회사명은 모두 가명입니다.
- 나중 기능을 시연하려고 일부러 겹치게 만든 노트가 있습니다: "프로세스 vs 스레드·문맥 교환" TIL 2개와 OS 특강·Q&A(중복 탐지), 같은 조언을 다른 표현으로 쓴 커피챗·채용설명회 노트(의미 검색), 회사 5곳의 채용설명회(회사별 비교), `##` 소제목이 많은 긴 노트(chunk 분할).

**날짜는 실행할 때마다 다시 계산됩니다.** 파일에는 `created: 1 tue`(지난주 화요일)처럼 상대 날짜가 적혀 있어서, 언제 실행해도 이번 주·지난주 노트가 같은 비율로 유지됩니다. 같은 날 노트는 21:00부터 30분 간격으로 시각이 붙고, 계산한 시각이 실행 시각보다 뒤이면 실행 시각으로 당겨집니다.

```powershell
python scripts/seed.py --today 2026-12-17   # 기준일을 바꿔서 넣기
```

`seed.py`는 DB 파일을 지우고 새로 만듭니다. Windows에서는 Flask 서버가 켜져 있으면 파일을 지울 수 없으므로 서버를 먼저 끄고 실행하세요.

### 브라우저에서 테스트

`seed.py`를 실행한 뒤 확인합니다.

| 확인 항목 | 해볼 일 | 기대 결과 |
|---|---|---|
| 목록 | [목록](http://127.0.0.1:5000/)을 엽니다. | 최신 노트 10개와 `1 / 5` 페이지가 보입니다. **다음**을 누르면 `2 / 5`로 넘어갑니다. |
| 카테고리 필터 | **채용설명회** 탭을 누릅니다. | 회사 5곳의 채용설명회 메모 5개만 보이고 페이지는 `1 / 1`입니다. |
| 상세와 마크다운 | [OS 특강 노트](http://127.0.0.1:5000/notes/39)를 엽니다. | 소제목·목록이 렌더링된 본문, `특강 · 파도랩스 · 행사일`, 태그 4개, 댓글 2개가 보입니다. |
| 댓글 작성 | 같은 화면에서 작성자와 댓글을 입력하고 **댓글 작성**을 누른 뒤 새로고침합니다. | 댓글이 맨 아래에 붙고 댓글 수가 3이 되며, 새로고침 후에도 유지됩니다. |
| 댓글 검증 | 작성자를 공백만 넣고 등록합니다. | 작성자 칸 아래에 서버의 오류 메시지가 표시되고 저장되지 않습니다. |
| 노트 작성 | [작성 화면](http://127.0.0.1:5000/write.html)에서 카테고리 **채용설명회**를 고릅니다. | 회사·행사일 칸이 나타납니다. TIL로 바꾸면 다시 사라집니다. |
| 미리보기 | 본문에 `## 소제목`과 `- **굵게**`를 입력합니다. | 오른쪽 미리보기에 바로 렌더링됩니다. |
| 저장 | 제목, 카테고리, 작성자, 태그 `#OS, os, 스레드`, 본문을 넣고 **저장**합니다. | 새 노트 상세(`/notes/47`)로 이동하고 태그는 `OS`, `스레드` 2개로 정리됩니다. 목록 맨 위에 새 노트가 보입니다. |
| 입력 검증 | 태그를 비우고 저장합니다. | 태그 칸 아래에 `태그는 1~5개여야 합니다`가 표시되고 커서가 태그 칸으로 갑니다. |
| HTML이 실행되지 않음 | 본문에 `<img src=x onerror=alert(1)>`을 넣고 미리보기를 봅니다. | 경고창 없이 글자 그대로 표시됩니다. |
| 없는 노트 | [없는 노트](http://127.0.0.1:5000/notes/9999)를 엽니다. | `9999번 노트가 없습니다`가 표시됩니다. |

작성·댓글 테스트로 생긴 데이터는 `python scripts/seed.py`를 다시 실행하면 지워집니다.

### RAG 인덱스 (Day 2)

노트를 검색 가능한 조각(chunk)으로 나누고, 조각마다 Gemini 임베딩 벡터를 만들어 `chunks` 테이블에 저장합니다. 질문이 들어오면 질문도 벡터로 바꿔 모든 chunk와 코사인 유사도를 계산하고, 점수가 높은 순으로 돌려줍니다. 이 검색 결과를 Day 3 `/api/rag/ask`가 LLM 답변의 근거로 씁니다.

```
노트 저장 ──┐
           ├──> build_index.py
댓글 작성 ──┘             |
                         └> rag/index.py index_note()
                             ├ rag/chunker.py   본문·댓글 → chunk 목록
                             ├ rag/embedding.py chunk 목록 → 벡터 (Gemini, 노트당 요청 1번)
                             └ chunks 테이블에 노트 단위로 교체 저장
질문 ──> rag/search.py search() ── 질문 임베딩 → 코사인 유사도 → 상위 k개 (점수 포함)
```

**chunk 나누는 규칙** (`rag/chunker.py`)

- 본문은 `##` 소제목 단위로 나눕니다. 코드 블록 안의 `##`는 소제목으로 보지 않습니다.
- 한 조각이 800자를 넘으면 빈 줄(문단) 경계에서 더 나눕니다.
- 댓글은 본문과 섞지 않고 댓글 하나가 따로 chunk가 됩니다. 그래서 답변 출처를 "N번 노트의 댓글"까지 가리킬 수 있습니다 (학습 Q&A는 답이 댓글에 있습니다).
- 모든 chunk 앞에 `[카테고리] 제목 | 태그: ...` 머리말을 붙입니다. 잘린 조각만 봐도 어느 노트인지 알 수 있고, 제목·태그도 검색에 반영됩니다.

시드 46개를 인덱싱하면 chunk 268개(이 중 댓글 chunk 23개)가 만들어집니다.

**저장 시 즉시 임베딩과 실패 처리**

- 노트를 저장하거나 댓글을 달면 그 노트를 바로 다시 임베딩합니다. 방금 쓴 글도 검색에 나옵니다.
- 임베딩 API가 실패해도 글 저장은 성공으로 응답하고, 실패는 `logs/embedding.log`에만 한 줄 남깁니다.
- 임베딩을 먼저 받은 뒤 성공했을 때만 한 트랜잭션에서 그 노트의 이전 chunk를 지우고 새로 넣습니다. 실패하면 이전 chunk가 그대로 남습니다 (새 글은 복구 전까지 검색에 나오지 않습니다).
- 복구는 `build_index.py`로 합니다. 노트 번호를 주면 그 노트만 다시 합니다. 무료 사용량 한도(429)나 서버 일시 오류(503)는 30초 쉬고 최대 3번 다시 시도합니다.

```powershell
python scripts/build_index.py          # 전체
python scripts/build_index.py 13 20    # 실패한 노트만
```

**검색** (`rag/search.py`)

- 문서는 `RETRIEVAL_DOCUMENT`, 질문은 `RETRIEVAL_QUERY`로 임베딩해 질문↔문서 매칭을 맞춥니다.
- `search(conn, query, k=5)`는 `[{chunk_id, note_id, comment_id, title, text, score}, ...]`를 점수 높은 순으로 돌려줍니다. 점수는 Day 3의 "근거 부족" 판단에 씁니다. k 기본값과 임계값은 Day 3에 정합니다.
- `chunks.model`에 `gemini-embedding-001/3072`처럼 모델과 차원을 적고, 검색할 때 지금 모델의 chunk만 비교합니다. 다른 모델의 벡터를 섞으면 차원이 같아도 점수가 의미 없기 때문입니다. 모델을 바꾸면 `build_index.py`를 한 번 돌리면 됩니다.

### API

과제의 "필수 API 예시"에서 리소스 이름만 `posts` → `notes`로 바꿨습니다. 화면·DB·코드가 모두 "노트"라는 이름을 쓰기 때문입니다.

| 메서드 | 경로 | 과제 예시 경로 | 성공 응답 |
|---|---|---|---|
| GET | `/api/notes` | `/api/posts` | `200`, `{"notes": [{id, title, author, category, tags, created_at}, ...]}` 최신순 |
| GET | `/api/notes/<id>` | `/api/posts/<id>` | `200`, 노트 상세 (아래) |
| POST | `/api/notes` | `/api/posts` | `201`, 저장된 노트 상세 |
| POST | `/api/notes/<id>/comments` | `/api/posts/<id>/comments` | `201`, 작성된 댓글 `{id, author, body, created_at}` |
| POST | `/api/rag/ask` | 같음 | Day 3 예정 |
| POST | `/api/agent/run` | 같음 | Day 5 예정 |

노트 상세 응답:

```json
{
  "id": 39,
  "title": "[OS 특강] 프로세스·스레드와 문맥 교환이 비싼 이유",
  "body": "연사: ...\n\n## 프로세스와 스레드의 차이\n...",
  "author": "jungler04",
  "category": "lecture",
  "company": "파도랩스",
  "event_date": "2026-12-01",
  "tags": ["OS", "프로세스", "스레드", "문맥교환"],
  "comments": [{"id": 17, "author": "jungler02", "body": "...", "created_at": "2026-12-04T02:00:00"}, ...],
  "created_at": "2026-12-03T21:00:00",
  "updated_at": "2026-12-05T03:00:00"
}
```

노트 작성 요청:

```json
{
  "title": "프로세스와 스레드",
  "body": "## 소제목\n내용",
  "author": "jungler00",
  "category": "til",
  "tags": ["OS", "스레드"],
  "company": null,
  "event_date": null
}
```

**입력 규칙**

- `title`·`body`·`author` 필수. 앞뒤 공백을 잘라 저장하고, 공백뿐이면 빈 값으로 봅니다. 제목은 최대 100자, 본문은 길이 제한이 없습니다.
- `tags`는 문자열 배열, 1~5개. 앞뒤 공백과 맨 앞 `#`을 지우고, 대소문자를 무시해 중복을 합칩니다 (`#OS`, `os` → `OS` 하나). 이미 있는 태그면 처음 저장된 표기를 씁니다.
- `company`는 특강·채용설명회에서만, `event_date`(`YYYY-MM-DD`)는 커피챗·특강·채용설명회에서만 받습니다. 둘 다 선택입니다.
- 댓글은 `author`·`body` 필수. 댓글이 달리면 노트의 `updated_at`이 갱신됩니다.

**오류 응답**

모든 API 오류는 같은 모양입니다. `field`는 잘못된 입력칸 이름이고, 작성 화면은 이 값으로 해당 칸 아래에 메시지를 띄웁니다.

```json
{"error": {"code": "VALIDATION_ERROR", "message": "태그는 1~5개여야 합니다", "field": "tags"}}
```

| 상황 | 상태코드 | `code` |
|---|---|---|
| 빈 값, 길이 초과, 태그 개수, 잘못된 카테고리, 카테고리에 맞지 않는 회사·행사일, JSON 아님 | 400 | `VALIDATION_ERROR` |
| 없는 노트, 숫자가 아닌 id (`/api/notes/abc`) | 404 | `NOT_FOUND` |
| 지원하지 않는 메서드 (`DELETE /api/notes/1`) | 405 | `METHOD_NOT_ALLOWED` |
| 서버 내부 오류 (원인은 서버 로그에만 남기고 응답에는 넣지 않음) | 500 | `INTERNAL_ERROR` |

같은 `code`·`message`·`field` 모양을 Day 4 MCP tool 오류에도 그대로 씁니다. Agent는 `code`로 재시도할지 판단하고, `message`를 최종 답변의 실패 이유로 씁니다.

### 데이터 모델

```
notes ──< comments
  │
  ├──< note_tags >── tags        (태그는 별도 테이블, 이름은 대소문자 무시 UNIQUE)
  └──> companies                 (특강·채용설명회만, 선택)
```

| 테이블 | 주요 컬럼 |
|---|---|
| `notes` | `id`(자동 증가), `title`, `body`(마크다운), `author`, `category`(CHECK 5개), `company_id`, `event_date`, `created_at`, `updated_at` |
| `comments` | `id`, `note_id`(FK), `author`, `body`, `created_at` |
| `tags` / `note_tags` | 태그 이름 / 노트-태그 연결 (`PRIMARY KEY(note_id, tag_id)`로 중복 연결 방지) |
| `companies` | 회사 이름 (태그와 같은 정규화) |
| `chunks` | `note_id`(FK), `comment_id`(NULL이면 본문), `chunk_index`, `text`(머리말 포함, 실제로 임베딩한 글), `embedding`(float32 BLOB), `model`, `embedded_at` |

- 날짜는 한국 시간 ISO 문자열, 초 단위입니다 (`2026-12-03T21:00:00`). 행사일은 날짜만 저장합니다.
- 외래키 검사를 켜고(`PRAGMA foreign_keys = ON`), 필수 컬럼에는 `NOT NULL`을 걸어 서비스 검증을 거치지 않는 코드도 잘못된 값을 넣지 못하게 했습니다.

### 주요 설계 결정

| 결정 | 이유 |
|---|---|
| 라우트와 서비스 분리 (`routes/` → `services/`) | 검증·저장 로직을 서비스 함수 한 곳에 두고, Flask 라우트와 이후 MCP tool·Agent가 같은 함수를 호출합니다. |
| 정수 자동 증가 id | LLM이 답변에 id를 적고 그 id로 다시 상세 조회하는 일이 Day 3~5 내내 있으므로 짧은 정수가 출처 정확도에 유리합니다. |
| 태그를 별도 테이블로 | 같은 태그가 한 곳에만 저장되어 중복이 생기지 않고, 태그 검색·집계를 SQL로 할 수 있습니다. |
| 목록 응답에 `category` 포함 | 화면 필터에 필요하고, Day 4 검색 tool이 같은 모양을 쓰면 Agent가 추가 조회 없이 노트 종류를 알 수 있습니다. |
| 오류에 `code`·`field` 포함 | `code`는 Agent의 오류 종류 판단, `message`는 실패 이유 반영, `field`는 작성 화면의 입력칸 표시에 씁니다. |
| 본문은 마크다운 | `##` 소제목 단위로 RAG chunk를 나눌 수 있고, LLM 답변 렌더링에도 같은 코드를 씁니다. |
| 테이블 생성은 DB 연결 함수(`get_conn`)에서 | import만으로 DB 파일이 생기는 부작용이 없고, Flask 없이 연결하는 seed·MCP·Agent도 테이블이 보장됩니다. |
| 시드 날짜는 상대 날짜 | 발표 날짜와 상관없이 "이번 주", "지난주" 노트가 의도한 만큼 잡힙니다. |
| LLM은 Gemini | API 비용을 줄이고 무료 사용량 안에서 빠르게 만들기 위해서입니다. 임베딩도 같은 키로 씁니다. |
| 프레임워크 없이 공급자 SDK만 | chunking·검색·Agent 루프를 직접 구현해 각 단계가 어떻게 동작하는지 코드로 설명할 수 있습니다. |
| 벡터 DB 대신 SQLite + numpy | 벡터가 수백 개라 FAISS 같은 최적화가 필요 없고, 카테고리·기간·태그 필터는 이미 SQLite에 있는 데이터라 SQL로 거르는 게 단순합니다. |
| `##` 소제목 단위 chunk | 한 chunk가 한 주제를 온전히 담아 검색 점수가 흐려지지 않고, 소제목도 검색 단서가 됩니다. |
| 저장 즉시 임베딩, 실패는 로그만 | 방금 쓴 글도 바로 근거로 쓰이고, 임베딩 장애가 글 저장을 막지 않습니다. |

### 자동 점검

외부 테스트 라이브러리 없이 `python`으로 바로 실행합니다. 모두 임시 DB를 쓰므로 `data/board.db`는 바뀌지 않습니다.

```powershell
python tests/test_db.py        # 스키마: CHECK, 외래키, 태그 대소문자, 중복 연결, NOT NULL
python tests/test_services.py  # 검증·정규화·작성·댓글·정렬
python tests/test_routes.py    # API 4개와 400/404/405/500 응답
python tests/test_seed.py      # 상대 날짜 계산, 미래 시각 당기기, 46개 삽입
python tests/test_chunker.py   # 소제목·문단 분할, 코드 블록, 댓글 chunk, 머리말
python tests/test_index.py     # 저장 시 임베딩, 실패 시 이전 chunk 유지, 실패 로그
python tests/test_search.py    # 코사인 순위, top-k, 다른 모델 벡터 제외
```

테스트는 실제 Gemini API를 부르지 않습니다. 시드·서비스 테스트는 `index=False`로 임베딩을 끄고, 라우트·인덱스·검색 테스트는 임베딩 함수만 가짜로 바꿉니다. 그래서 API 키 없이도 돌아갑니다.

각각 `ok`가 출력되면 통과입니다. `test_routes.py`는 500 응답을 확인하려고 일부러 오류를 내므로 `RuntimeError` traceback이 출력되는데, 마지막 줄이 `ok`면 정상입니다.

### 폴더 구조

```
app.py               Flask 진입점, 오류 응답 변환, 화면 라우트
db.py                SQLite 연결과 스키마
routes/notes.py      API: 요청 파싱 → 서비스 호출 → JSON 응답
services/notes.py    검증·정규화·저장 로직 (라우트·MCP·Agent 공용)
scripts/seed.py      DB를 새로 만들고 시드 노트 삽입 (임베딩 없이)
data/seed/           시드 노트 46개 (.md)
static/              화면 4개, css/style.css, js/
rag/chunker.py       노트 → chunk 분할
rag/embedding.py     Gemini 임베딩 호출 (SDK는 여기서만)
rag/index.py         노트 단위 임베딩·저장, 실패 로그
rag/search.py        코사인 유사도 top-k 검색
scripts/build_index.py  전체(또는 일부) 노트 다시 임베딩
logs/                임베딩 실패 로그 (커밋 안 함)
tests/               자동 점검 스크립트 7개
```

### 다음 단계

| Day | 할 일 |
|---|---|
| 3 | `/api/rag/ask` 질의응답, AI 도우미 화면 연결, 참고 노트 ID·제목 표시 |
| 4 | MCP tool 3개 이상 (노트 검색, 상세 조회 등) |
| 5 | Agent, 통합 시나리오, AI 요약·점검 버튼 연결 |
