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

정글러들이 부트캠프 중 남긴 메모(TIL, 커피챗, 특강, 채용설명회, 학습 Q&A)를 올리고 댓글로 보충하는 게시판입니다. 이후 단계에서 RAG·MCP·Agent를 붙여 **AI가 필요한 노트를 찾아 주는 것**을 목표로 합니다. 게시판 API 4개, 화면 4개, 시드 데이터 46개(Day 1), 노트 → chunk 분할·Gemini 임베딩·벡터 검색(Day 2), 게시판 기반 질의응답 `/api/rag/ask`(Day 3), MCP tool 5개와 MCP 서버(Day 4, Claude Code 연결 확인), 요청 유형을 나눠 tool을 골라 쓰는 Agent와 통합 시나리오(Day 5)까지 구현되어 있습니다.

| 영역 | 사용 기술 |
|---|---|
| 백엔드 | Python, Flask |
| DB | SQLite (Python 내장 `sqlite3`, 파일 `data/board.db`) |
| 프론트 | HTML + CSS + JavaScript(`fetch`). Flask가 `static/`을 서빙하며 빌드 단계는 없습니다 |
| LLM·임베딩 | Google Gemini (`google-genai` SDK). 임베딩 `gemini-embedding-001` 3072차원, 채팅 모델 `gemini-3.5-flash-lite` (한도·과부하 시 `gemini-3.6-flash`). 선택 이유는 아래 RAG 질의응답 참고 |
| 벡터 검색 | SQLite `chunks` 테이블 + numpy 코사인 유사도 (벡터 DB·LangChain 없음) |
| MCP | 공식 Python SDK `mcp` 2.x (`MCPServer`, 옛 FastMCP), stdio |
| 마크다운 렌더링 | [markdown-it](https://github.com/markdown-it/markdown-it) 15.0.3 (CDN, `html: false`) |

### 구현 범위

| 화면 | 주소 | 현재 사용할 수 있는 기능 |
|---|---|---|
| 노트 목록 | `/` | 최신순 목록에서 제목, 카테고리, 작성자, 작성일, 태그 확인. 카테고리 탭으로 거르기, 10개씩 페이지 이동 |
| 노트 상세 | `/notes/<id>` | 마크다운으로 렌더링된 본문, 카테고리·회사·행사일·태그, 댓글 목록(오래된 순)과 댓글 작성, **AI 요약** |
| 노트 작성 | `/write.html` | 제목·카테고리·작성자·태그·본문 입력, 본문 실시간 미리보기. 특강·채용설명회는 회사 칸, 커피챗·특강·채용설명회는 행사일 칸이 나타남. **AI로 점검**(중복 확인, 새 노트 vs 댓글 제안, 제목·태그 추천) |
| AI 도우미 | `/assistant.html` | 질문하면 Agent가 유형을 나누고 tool을 골라 답변. 참고한 노트, 사용한 tool, 실행 과정 |
| RAG 질의응답 (개발용) | `/rag.html` | Day 3 화면. 노트를 근거로 한 답변, 근거 부족 표시, 검색된 chunk와 점수 |

- 카테고리는 5개입니다: TIL(`til`), 커피챗(`coffeechat`), 특강(`lecture`), 채용설명회(`recruit`), 학습 Q&A(`qna`).
- 로그인은 없고 작성자는 자유 입력입니다. 작성자는 필수입니다.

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
| AI 질의응답 | [RAG 질의응답](http://127.0.0.1:5000/rag.html)에서 `커피챗에서 이력서 관련 조언 뭐였지?`를 질문합니다. (`build_index.py`와 `.env`의 키 필요) | 답변 문장 끝에 `[노트 N]` 링크가 붙고, 아래에 인용된 노트만 표시됩니다. |
| 근거 부족 | `김치찌개 맛있게 끓이는 법`을 질문합니다. | LLM을 부르지 않고 바로 **근거 부족**이 표시됩니다. 펼쳐 보면 1위 점수가 0.70 미만입니다. |
| Agent | [AI 도우미](http://127.0.0.1:5000/assistant.html)에서 `채용설명회 회사들 기술 스택 비교해줘`를 보냅니다. | 버튼에 `처리 중… N초`가 보이고, 회사별 비교 답변, 참고한 노트, `search_notes`·`get_note` 목록이 나옵니다. **실행 과정 펼치기**에 분류 결과와 인자가 보입니다. |
| AI 요약 | [OS 특강 노트](http://127.0.0.1:5000/notes/39)에서 **AI 요약**을 누릅니다. | 본문·댓글 요약과 `get_note · 코드 실행 · 성공`이 표시됩니다. |
| AI로 점검 | 작성 화면에 제목 `프로세스와 스레드`, 카테고리 TIL, 문맥 교환이 헷갈린다는 본문을 넣고 **AI로 점검**을 누릅니다. | 중복 가능성 `거의 같음`, 관련 노트 32번 등, 새 노트 vs 댓글 제안, 제목 후보·추천 태그(누르면 입력 칸에 채워짐), 사용한 tool이 나옵니다. |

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

### RAG 질의응답 (Day 3)

AI 도우미 화면에서 질문하면 `POST /api/rag/ask`가 게시판 노트만 근거로 답하고, 답변에 쓴 노트의 ID·제목을 함께 돌려줍니다. 근거가 없으면 지어내지 않고 "근거 부족"이라고 답합니다.

```
질문
↓
① 검색 (rag/search.py): 질문과 비슷한 노트 조각 5개 + 점수
↓
② 1위 점수가 0.70 이상인가?
 ├─ 아니오 → "근거 부족" (LLM 호출 없음)
 └─ 예
    ↓
③ 답변 생성 (rag/llm.py): 조각 5개 + 질문 → Gemini → {answer, insufficient}
 ↓
④ 답변 속 [노트 N] 중 실제로 검색된 노트만 참고 노트로
```

**근거 부족은 두 단계로 판단합니다** (`rag/answer.py`)

1. **점수 임계값**: 1위 chunk의 코사인 점수가 0.70(설정값)보다 낮으면 게시판에 관련 노트가 없다고 보고 LLM을 부르지 않습니다. 호출 비용이 없고 기준이 일정합니다.
2. **LLM 판단**: 점수는 넘었지만 질문이 요구하는 정보가 근거에 없으면 LLM이 `insufficient: true`로 답합니다. 예: OS 노트는 검색되지만 "문맥 교환이 정확히 몇 마이크로초?"처럼 수치가 노트에 없는 질문.

**인용과 참고 게시글**

- 프롬프트에서 근거마다 `[노트 N]` 번호를 붙이고, 답변 문장 끝에 같은 형식으로 출처를 달게 합니다.
- 화면의 "참고한 노트"는 검색된 노트 전부가 아니라 **답변에 실제로 인용된 노트만** 보여 줍니다. 검색되지 않은 번호는 LLM이 지어낸 것이므로 버립니다.
- LLM이 `[노트 32, 노트 33]`처럼 묶어 쓰는 경우가 실제로 있어, 서버가 `[노트 32][노트 33]`으로 풀어서 처리합니다.
- 답변 속 `[노트 N]`은 상세 화면 링크가 되고, 검색된 chunk 전체와 점수는 "검색된 chunk와 점수"를 펼쳐 볼 수 있습니다 (임계값 조정용).
- 근거로 넣는 노트 내용 안에 지시문이 있어도 따르지 말라고 프롬프트에 적었습니다 (노트는 누구나 쓸 수 있으므로).

**Gemini 오류 처리**

| 상황 | 동작 |
|---|---|
| `gemini-3.5-flash-lite`가 429(한도)·503(과부하) | 같은 요청을 `gemini-3.6-flash`로 한 번 더 보냅니다. 응답의 `model`에 실제로 답한 모델이 적힙니다. |
| 대체 모델도 실패, 또는 네트워크 연결 실패 | `503 EXTERNAL_API_UNAVAILABLE` (잠시 뒤 다시 하면 될 수 있음) |
| 키 오류 등 다시 해도 같은 오류 | `502 EXTERNAL_API_ERROR` |

Gemini의 한도 초과를 429로 그대로 넘기지 않는 이유: 429는 "요청한 쪽이 너무 자주 보냈다"는 뜻인데, 한도를 넘긴 건 사용자가 아니라 서버의 Gemini 사용량이기 때문입니다. 이 `code`는 Day 5 Agent가 재시도 여부를 정할 때 씁니다.

**임계값 측정** (`scripts/eval_search.py`)

관련 질문, 게시판에 없는 질문, 짧은 한 단어 질문을 섞은 질문 세트로 1위 점수를 표로 뽑습니다. LLM은 부르지 않고 질문마다 임베딩만 1번 합니다. 같은 세트를 768차원 비교와 chunk 크기 조정에도 씁니다.

```powershell
python scripts/eval_search.py > eval.md
```

- 고유명사 질문 10개 중 9개에서 정답 노트가 상위 5개 안에 들어, 키워드 검색을 섞는 하이브리드 검색은 보류했습니다.
- **임계값 0.70은 아직 확정 전입니다.** "PCID"(정답이 1위인데 0.698로 근거 부족 판정)와 "커밋"(게시판에 없는 단어, 0.692)의 차이가 0.006뿐이라, 한 단어 질문을 늘려 다시 잰 뒤 정합니다.
- **채팅 모델은 `gemini-3.8-flash`에서 `gemini-3.5-flash-lite`로 바꿨습니다** (2026-12-15). 한도·과부하(429·503) 때는 `gemini-3.6-flash`로 넘깁니다 (`rag/llm.py`의 `CHAT_MODEL`, `FALLBACK_MODEL`). 바꾼 이유는 세 가지입니다.
  - **품질은 같거나 나음:** 같은 질문 31개를 같은 검색 결과로 두 모델에 보냈을 때, 근거 부족 판단은 flash-lite 31/31, 3.8 28/28(나머지 3개는 한도 초과로 못 잼)로 판단이 갈린 질문이 없었습니다. 인용은 flash-lite 17/18, 3.8 16/17입니다.
  - **무료 한도:** 3.8·3.6은 무료 등급에서 **하루 20번**입니다. 측정과 개발 중에 하루 한도를 넘겼고, Day 5 Agent는 한 번 실행에 LLM을 3~5번 부르므로 3.8로는 하루 4~6번밖에 돌릴 수 없습니다. 같은 무료 등급에서 `gemini-3.5-flash-lite`·`gemini-3.1-flash-lite`는 하루 500번(분당 15번)입니다.
  - **응답 시간:** 중앙값이 3.8은 66초(최대 272초), flash-lite는 1.2초(최대 5초)입니다.
  - 대체 모델은 3.6으로 둡니다. flash-lite도 503이 날 때가 있고, 3.6은 같은 질문 세트에서 23/23을 맞혔습니다 (중앙값 9초).
- `gemini-3.5-flash-lite`로 질문 세트 31개를 돌려 봤습니다 (대체 모델 끔, 2026-12-14). LLM까지 간 16개가 모두 1~4초에 실패 없이 답했고, 관련 질문 15개 중 14개가 정답 노트를 인용했으며 (나머지 1개도 다른 관련 노트를 인용), "정확히 몇 마이크로초?"는 3.8과 같이 근거 부족으로 판단했습니다. (이후 2026-12-15에 3.8과 같은 조건으로 비교, 위 결과)
- Day 5 Agent에 필요한 tool 호출(function calling)도 `gemini-3.5-flash-lite`에서 확인했습니다 (가짜 tool 결과로 테스트). 요청에 맞는 tool과 인자를 골랐고 (`enum` 값만 사용, `id`는 정수로), `detect_duplicate` 결과의 id로 `get_note`를 부른 뒤 최종 답을 쓰는 여러 단계 흐름도 동작했습니다. 다만 유사도 0.97을 "97% 유사"처럼 퍼센트로 설명해, 점수의 뜻을 tool 결과에 함께 적어야 합니다.

### MCP tool (Day 4)

게시판 데이터를 다루는 tool 5개를 만들고, 같은 tool을 **두 입구**로 씁니다.

```
외부 MCP 클라이언트 (Claude Code 등)          Day 5 Agent (Flask 안)
        │ stdio, MCP 프로토콜                         │ 파이썬 함수 호출
        ▼                                            │
mcp_tools/server.py (MCPServer)                      │
        │ caller="mcp"                          caller="agent"
        └──────────────► tools.call() ◄──────────────┘
                              │  입력 검증 · D9 오류 모양 · 호출 로그 (mcp_tools/common.py)
                              ▼
                  services/notes.py · rag/
```

- Agent가 MCP 클라이언트를 거치지 않는 이유: Agent와 tool이 같은 프로세스·같은 프로젝트에 있어 함수로 부르면 충분합니다. MCP는 **내 코드를 import할 수 없는 외부 앱**이 tool을 쓰게 하는 규격이라, 서버는 그 입구로만 둡니다 (D18).
- 어느 입구로 불러도 `tools.call()`을 지나가므로 검증·오류·로그가 같습니다.

**tool 목록** (`mcp_tools/tools.py`, 모두 조회·제안만 하고 게시판에 쓰지 않음)

| tool | 하는 일 | LLM |
|---|---|---|
| `search_notes` | 키워드(여러 개, 하나라도 맞으면 찾고 많이 맞은 순)·카테고리·태그·기간(`this_week`/`last_week`/`last_7_days`)으로 노트 목록 (최대 20개, 키워드 앞뒤 미리보기) | 안 씀 |
| `get_note` | 노트 상세 (본문, 댓글, 태그, 카테고리, 회사, 행사일) | 안 씀 |
| `detect_duplicate` | 초안과 비슷한 기존 노트 최대 3개, `거의 같음`(0.95↑)·`비슷한 주제`(0.88↑) 표시와 겹치는 부분 | 임베딩만 |
| `polish_draft` | 초안의 구조·표현 정리, 제목 후보 3개, 추천 태그(기존 태그 우선), 더 적어 볼 내용 제안 | 씀 |
| `ask_notes` | 노트를 근거로 질문에 답하기 (`/api/rag/ask`와 같은 흐름) | 씀 |

- **키워드 검색과 의미 검색을 나눴습니다.** `search_notes`는 글자 그대로(`LIKE`) 찾아 짧은 단어·고유명사(`palloc` 등)를 정확히 잡고, 뜻으로 찾는 질문은 `ask_notes`가 맡습니다. 동의어는 tool 설명에 "함께 넣으라"고 적어 LLM이 `["데드락", "deadlock", "교착"]`처럼 보완합니다.
- **중복 판정은 tool이 일정한 기준으로 합니다.** 초안을 저장된 노트와 같은 방식(문서 임베딩, 소제목 단위)으로 비교하면 복사본 0.99, 같은 주제 0.93, 무관한 글 0.82로 갈렸습니다. 질문 방식으로 비교하면 복사본(0.815)이 짧은 질문(0.864)보다 낮게 나와 쓸 수 없었습니다. 기준값은 초안 4개로 잡은 임시값입니다.
- **id는 뜻이 분명하면 바꿔 줍니다.** `12`, `"12"`, `12.0`은 12로 받고, `True`, `"12abc"`, `12.5`, 0 이하는 `VALIDATION_ERROR`입니다 (D4). MCP SDK가 `True`를 1로 바꾸는 것을 확인해, 서버는 값을 바꾸지 않고 tool 함수에 넘겨 검사를 한 곳에서만 합니다.

**호출 로그** (`logs/tool_calls.jsonl`, 한 줄에 JSON 하나)

```json
{"ts": "2026-12-14T21:46:41", "caller": "mcp", "tool": "get_note", "args": {"id": 39}, "ok": true, "error": null, "ms": 0}
```

- 실패하면 `error`에 D9 오류(`code`, `message`, `field`)가, 예상 못 한 오류면 `exception`에 원인이 남습니다 (응답에는 넣지 않음).
- 초안 본문처럼 긴 인자는 100자까지만 남깁니다 (`…(전체 N자)`).
- `caller`로 Agent 호출과 외부 클라이언트 호출을 구분합니다.

**MCP 서버 실행과 연결 확인**

서버는 클라이언트가 직접 띄웁니다. Claude Code에는 프로젝트 폴더에서 이렇게 등록합니다.

```powershell
claude mcp add jungle-notes -- D:\path\to\jungle-AI-week16\venv\Scripts\python.exe D:\path\to\jungle-AI-week16\mcp_tools\server.py
```

- `/mcp`에서 `jungle-notes`가 `✔ connected · 5 tools`로 보입니다.
- "jungle-notes로 39번 노트 제목 알려 줘"라고 하면 Claude Code가 `get_note`를 부르고, 위 로그처럼 `caller: "mcp"` 줄이 남습니다 (2026-12-14 확인).
- `ask_notes`, `polish_draft`, `detect_duplicate`는 `.env`의 `GEMINI_API_KEY`가 필요합니다.

### Agent (Day 5)

요청 하나를 받아 **유형을 나누고 → LLM이 tool을 골라 부르고 → tool 결과만으로 답하는** 루프입니다. 프레임워크 없이 Gemini function calling으로 직접 구현했습니다 (`agent/runner.py`).

```
POST /api/agent/run
  │
  ├─ 버튼 요청 ("AI로 점검" → 중복·병합 확인, "AI 요약" → 노트·댓글 요약)
  │     유형은 코드가 정하고, 첫 tool도 코드가 실행 (detect_duplicate / get_note)
  ├─ 자유 질문 (AI 도우미)
  │     분류 LLM 호출 1번 → 유형 결정. 범위 밖이면 LLM 없이 바로 안내 문구
  ▼
루프 (최대 8번): LLM이 tool을 고름 → tools.call(caller="agent") → 결과를 다시 LLM에
  │   같은 tool + 같은 인자는 실행하지 않고 "이미 부른 호출" 오류를 돌려줌
  ▼
글로 답하면 끝. 8번 안에 못 끝내면 tool 없이 한 번 더 불러 모은 결과로 답하고 "중단됨" 표시
```

**요청 유형** (D21)

| 유형 | 예시 | 주로 쓰는 tool |
|---|---|---|
| 노트 찾기 | "커피챗에서 이력서 관련 조언 뭐였지?" | `ask_notes`, 목록·조건이면 `search_notes` |
| 중복·병합 확인 (통합 시나리오) | "프로세스와 스레드 TIL 새로 써도 될까?", "AI로 점검" 버튼 | `detect_duplicate` → `get_note` → `polish_draft` |
| 노트·댓글 요약 | "39번 특강 메모랑 댓글 정리해줘", "AI 요약" 버튼 | `get_note` |
| 회사별 비교 | "채용설명회 회사들 기술 스택 비교해줘" | `search_notes(category=recruit)` → `get_note` 여러 번 |
| 기타 | "오늘 날씨 어때?" | tool 없이 범위 밖 안내 |

- 애매한 질문은 "노트 찾기"로 보냅니다. 게시판 질문을 범위 밖으로 잘못 막는 것보다 한 번 찾아보는 편이 낫기 때문입니다.
- 버튼은 무엇을 원하는지 이미 분명하므로 분류 호출을 하지 않습니다.

**실패 처리와 반복 제한** (D17)

| 규칙 | 내용 | 이유 |
|---|---|---|
| 실패 후 행동 | 코드는 재시도하지 않고, tool 오류(`code`·`message`)를 LLM에 그대로 돌려줘 다음 행동을 LLM이 정함 | `EXTERNAL_API_UNAVAILABLE`이면 다른 tool로 돌아가고, `VALIDATION_ERROR`면 인자를 고치는 식으로 상황마다 다름 |
| 무한 반복 방지 | 같은 tool + 같은 인자만 막음 | 인자가 다르면(다른 노트 번호, 다른 키워드) 정상적인 탐색 |
| 최대 반복 | 루프의 LLM 호출 8번. 분류·마지막 답변 호출은 세지 않음 | 회사 5곳 비교(검색 1 + 상세 5)가 여유 있게 들어감 |
| 실패 이유 표시 | 코드가 실행 기록에서 `ok: false`를 모아 응답의 `tools_used`에 넣음 | LLM이 실패를 빠뜨리거나 꾸며도 화면에는 실제 실패 이유가 남음 |

**통합 시나리오: 작성 화면 "AI로 점검"** (D22)

초안(제목·본문·카테고리)을 보내면 6개 항목이 나옵니다. **6개 중 5개는 코드가 tool 결과에서 그대로 만들고, LLM은 "새 노트 vs 댓글로 덧붙이기" 제안만 씁니다.** 실제 실행에서 `polish_draft`가 실패했을 때 LLM이 제목·태그를 지어낸 것을 보고 이렇게 나눴습니다.

| 항목 | 만드는 곳 |
|---|---|
| 중복 가능성 (`거의 같음` / `비슷한 주제` / `없음`) | `detect_duplicate` 결과 (코드가 첫 tool로 실행) |
| 관련 노트 목록 (점수, 링크) | `detect_duplicate` 결과 |
| 새 노트 작성 vs 기존 노트에 댓글로 덧붙이기 | LLM (`get_note`로 관련 노트 본문을 읽고 판단) |
| 개선 제목 후보 3개 (누르면 제목 칸에) | `polish_draft` 결과 |
| 추천 태그 (누르면 태그 칸에, 새 태그 표시) | `polish_draft` 결과 |
| 사용한 tool 목록 (코드 실행 / LLM 선택, 성공 / 실패 이유) | 실행 기록 |

- LLM이 `polish_draft`를 부르지 않고 끝내면 코드가 마지막에 한 번 실행합니다 (안전망, `by: "code"`).
- tool이 실패한 항목은 `실패: 이유`, 실행하지 않은 항목은 `확인 안 함`으로 구분해 보여 줍니다.

**실행 로그** (`logs/agent_runs.jsonl`, 요청 하나에 한 줄)

```json
{"ts": "2026-12-16T00:50:18", "error": null, "stopped": false, "model": "gemini-3.5-flash-lite",
 "kind": "compare", "message": "채용설명회 회사들 기술 스택 비교해줘",
 "tools_used": [{"tool": "search_notes", "by": "llm", "ok": true, "error": null}, ...],
 "steps": [{"type": "classify", "result": "compare"}, {"type": "tool_call", "tool": "search_notes", "args": {"category": "recruit"}, ...}, ...],
 "ms": 33358}
```

- tool 하나하나의 호출은 Day 4의 `logs/tool_calls.jsonl`에도 `caller: "agent"`로 남습니다.
- 실패한 실행도 `error`에 D9 오류를 담아 한 줄 남깁니다.

**화면**

| 화면 | 보내는 요청 | 보이는 것 |
|---|---|---|
| AI 도우미 `/assistant.html` | `{"message": "..."}` | 답변(`[노트 N]` 링크), 요청 유형, 답변 모델, 참고한 노트, 사용한 tool, 펼치면 실행 과정 |
| 작성 화면 "AI로 점검" | `{"kind": "duplicate", "draft": {title, body, category}}` | 위 6개 항목. 저장은 하지 않음 |
| 상세 화면 "AI 요약" | `{"kind": "summary", "note_id": 39}` | 본문·댓글 요약, 사용한 tool |

- Agent는 몇십 초 걸릴 수 있어 버튼에 `처리 중… N초`를 표시합니다.
- Day 3의 RAG 질의응답 화면은 `/rag.html`로 옮겼습니다 (메뉴에는 없음, 검색 점수 확인용).

**확인한 것** (실제 Gemini, 2026-12-15~16)

| 요청 | 결과 |
|---|---|
| "AI 요약" 39번 | `get_note`(코드) 1번, 본문·댓글 요약, 약 10~20초 |
| "채용설명회 회사들 기술 스택 비교해줘" | 회사 비교로 분류, `search_notes` + `get_note` 5번, 참고 노트 5개, 약 33초 |
| "커피챗에서 이력서 관련 조언 뭐였지?" | `ask_notes` 1번, 약 12초 |
| "오늘 날씨 어때?" | 기타로 분류, tool 없이 범위 밖 안내, 약 3초 |
| 통합 시나리오 초안 | `detect_duplicate`(코드) → `get_note` 32번(LLM) → `polish_draft`(LLM, 안전망 작동 안 함), 약 15초. `거의 같음` 32번(0.973), 관련 노트 39·46, 32번에 댓글로 덧붙이기 제안, 제목 후보 3개, 추천 태그 `OS, 프로세스, 스레드, 문맥교환` (모두 기존 태그) |
| 같은 초안, Gemini 과부하 때 | `polish_draft`가 503으로 실패해 제목·태그 칸에 `실패: …`가 표시되고, 나머지 항목은 그대로 나옴 |

- tool 선택 정확도: Agent 프롬프트 없이 첫 tool만 본 측정에서 24개 요청 × 3번 = 65/72. 틀린 경우(통합 시나리오에서 `search_notes`, "커피챗 이력서 조언"에서 `search_notes`)는 유형별 안내 문구와 버튼 경로의 코드 첫 실행으로 보완했습니다.

### API

과제의 "필수 API 예시"에서 리소스 이름만 `posts` → `notes`로 바꿨습니다. 화면·DB·코드가 모두 "노트"라는 이름을 쓰기 때문입니다.

| 메서드 | 경로 | 과제 예시 경로 | 성공 응답 |
|---|---|---|---|
| GET | `/api/notes` | `/api/posts` | `200`, `{"notes": [{id, title, author, category, tags, created_at}, ...]}` 최신순 |
| GET | `/api/notes/<id>` | `/api/posts/<id>` | `200`, 노트 상세 (아래) |
| POST | `/api/notes` | `/api/posts` | `201`, 저장된 노트 상세 |
| POST | `/api/notes/<id>/comments` | `/api/posts/<id>/comments` | `201`, 작성된 댓글 `{id, author, body, created_at}` |
| POST | `/api/rag/ask` | 같음 | `200`, `{answer, insufficient, sources: [{id, title}], retrieved: [{note_id, title, score, comment_id}], model}`. 질문이 비면 `400` (`field: question`) |
| POST | `/api/agent/run` | 같음 | `200`, `{kind, answer, stopped, tools_used, steps, model, sources}`, 점검 요청은 `check` 추가 (아래) |

Agent 요청은 화면마다 한 가지 모양만 받습니다. 다른 모양의 칸이 섞이면 `400`입니다.

```json
{"message": "커피챗에서 이력서 관련 조언 뭐였지?"}
{"kind": "duplicate", "draft": {"title": "프로세스와 스레드", "body": "## 오늘 배운 것\n...", "category": "til"}}
{"kind": "summary", "note_id": 39}
```

- `tools_used`: `[{tool, by: "code"|"llm", ok, error}]`. `steps`는 분류 결과와 tool 인자까지 담은 실행 기록입니다.
- `sources`: 답변에 `[노트 N]`으로 인용됐고 실제로 tool 결과에 있었던 노트만 `[{id, title}]`.
- `check` (점검 요청만): `{duplicate: {status, level, notes}, polish: {status, titles, tags, new_tags}}`. `status`는 `ok` / `failed`(+`error`) / `not_run`.
- 없는 `note_id`는 LLM을 부르기 전에 `404`입니다.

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
| 근거 부족 = 점수 임계값 + LLM 판단 | 무관한 질문은 비용 없이 일정한 기준으로 막고, 관련 노트는 있지만 필요한 정보가 없는 경우는 LLM이 판단합니다. |
| LLM에 chunk 5개를 그대로 | Q&A는 질문(본문)과 답(댓글)을 함께 봐야 해서 노트당 1개로 줄이지 않습니다. |
| 참고 게시글은 인용된 노트만 | 검색만 되고 답변에 안 쓴 노트를 "참고했다"고 표시하지 않습니다. |
| LLM 답변은 JSON `{answer, insufficient}` | 근거 부족 여부를 문장 해석 없이 필드로 확실히 받습니다. |
| Agent는 tool을 함수로, 외부 앱은 MCP 서버로 | 같은 프로세스 안에서는 함수 호출이면 충분하고, MCP는 내 코드를 import할 수 없는 외부 클라이언트용 입구입니다. 두 입구 모두 같은 `tools.call()`을 지납니다. |
| 게시판에 쓰는 tool 없음 | tool은 조회와 제안만 하고, 저장은 작성자가 직접 합니다. LLM의 잘못된 판단이 게시판 데이터를 바꾸지 않습니다. |
| 키워드 검색(`search_notes`)과 의미 검색(`ask_notes`) 분리 | 임베딩이 약한 짧은 단어·고유명사는 글자 검색으로, 표현이 다른 질문은 임베딩으로 찾습니다. |
| 중복 판정은 점수 구간으로 | LLM이 같은 점수를 매번 다르게 해석하지 않도록 tool이 일정한 기준으로 표시합니다. |
| Agent는 tool을 항상 거침 | 노트 내용은 tool 결과로만 LLM에 들어가, 답변의 근거가 실행 기록에 모두 남습니다. |
| 버튼 요청은 유형과 첫 tool을 코드가 정함 | 원하는 일이 분명한 요청에서 LLM이 tool을 잘못 고를 여지를 없애고 호출 한 번을 아낍니다. 이후 판단은 LLM에 맡깁니다. |
| 통합 시나리오 6항목 중 5개는 코드가 만듦 | tool이 실패해도 LLM이 제목·태그를 지어내지 못하고, 화면에 실패 이유가 그대로 보입니다. |
| 같은 tool + 같은 인자만 반복 금지, 최대 8번 | 인자가 다른 반복은 정상 탐색이라 막지 않고, 끝이 없는 경우만 횟수로 끊습니다. |
| LLM 호출 30초 제한, 넘으면 대체 모델 | 실제로 한 호출이 585초 멈춘 일이 있어, 화면이 끝없이 기다리지 않게 했습니다. |
| 오류 code로 재시도 가능 여부 구분 | `EXTERNAL_API_UNAVAILABLE`(다시 해 볼 만함)과 `EXTERNAL_API_ERROR`(다시 해도 같음)를 Agent가 구분합니다. |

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
python tests/test_rag.py       # 임계값 차단, 인용 추출, Gemini 오류 → 502/503, 대체 모델, /api/rag/ask
python tests/test_tools.py     # tool 공통: id 변환, 잘못된 호출, 오류 모양, JSON Lines 로그
python tests/test_search_notes.py  # 기간 경계, 키워드 OR·정렬, 미리보기, 입력 검증
python tests/test_duplicate.py # 노트별 최고 점수, 점수 구간 표시, 3개 제한, 입력 검증, Gemini 오류
python tests/test_polish.py    # 기존 태그 이름으로 맞추기, 새 태그 표시, 5개 제한, 입력 검증, Gemini 오류
python tests/test_ask_notes.py # RAG 결과에서 정한 필드만, 검증·Gemini 오류가 tool 오류 모양으로
python tests/test_mcp_server.py  # 실제 MCP 클라이언트(메모리 연결)로 tool 목록·스키마·호출·오류·로그
python tests/test_agent.py    # 분류, tool 루프, 같은 호출 차단, 최대 반복, 버튼 경로, 안전망, check, sources, 실행 로그, 요청 검증
```

테스트는 실제 Gemini API를 부르지 않습니다. 시드·서비스 테스트는 `index=False`로 임베딩을 끄고, 라우트·인덱스·검색·RAG 테스트는 임베딩·LLM 함수만 가짜로 바꿉니다. 그래서 API 키 없이도 돌아갑니다.

각각 `ok`가 출력되면 통과입니다. `test_routes.py`는 500 응답을 확인하려고 일부러 오류를 내므로 `RuntimeError` traceback이 출력되는데, 마지막 줄이 `ok`면 정상입니다.

### 폴더 구조

```
app.py               Flask 진입점, 오류 응답 변환, 화면 라우트
db.py                SQLite 연결과 스키마
routes/notes.py      API: 요청 파싱 → 서비스 호출 → JSON 응답
services/notes.py    검증·정규화·저장 로직 (라우트·MCP·Agent 공용)
scripts/seed.py      DB를 새로 만들고 시드 노트 삽입 (임베딩 없이)
data/seed/           시드 노트 46개 (.md)
static/              화면 4개 + rag.html, css/style.css, js/ (agent.js는 Agent 결과 그리기 공용)
rag/chunker.py       노트 → chunk 분할
rag/embedding.py     Gemini 임베딩 호출 (SDK는 여기서만)
rag/index.py         노트 단위 임베딩·저장, 실패 로그
rag/search.py        코사인 유사도 top-k 검색
rag/llm.py           Gemini 채팅 호출 (JSON 출력, 대체 모델)
rag/answer.py        RAG 질의응답 흐름 (임계값, 프롬프트, 인용, 오류 변환)
routes/rag.py        POST /api/rag/ask
scripts/eval_search.py  임계값 측정용 질문 세트
scripts/build_index.py  전체(또는 일부) 노트 다시 임베딩
rag/duplicate.py     초안과 비슷한 노트 찾기 (문서 임베딩, 점수 구간)
mcp_tools/common.py  tool 공통: 입력 검증, 오류 모양, JSON Lines 호출 로그
mcp_tools/tools.py   tool 5개와 등록표, call() 입구
mcp_tools/polish.py  polish_draft의 LLM 호출
mcp_tools/server.py  MCP 서버 (외부 클라이언트용, stdio)
agent/runner.py      Agent: 요청 검증, 분류, tool 루프, 반복 제한, 결과·check 만들기, 실행 로그
routes/agent.py      POST /api/agent/run
logs/                임베딩 실패 로그, tool 호출 로그, Agent 실행 로그 (커밋 안 함)
tests/               자동 점검 스크립트
```

### 다음 단계

- 안전망 비율 측정: 점검 요청에서 LLM이 스스로 `polish_draft`를 부른 비율
- Agent 프롬프트를 넣은 상태로 tool 선택 정확도 재측정
- 근거 부족 임계값 0.70 확정 (한 단어 질문), "이번 주쯤" 같은 애매한 기간 처리
