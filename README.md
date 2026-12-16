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

# AI 활용 게시판: RAG / MCP / Agent

개발 커뮤니티 게시판 글(제목·본문·태그·댓글)을 근거로 질문에 답하는 **RAG**와, 게시판 기능을 LLM이 쓸 수 있는 도구 4개로 내놓는 **MCP 서버**, 요청 유형을 보고 RAG와 MCP 중 하나를 골라 처리하는 **Agent**입니다.

| 순서 | 내용 |
|---|---|
| [1. 프로젝트 소개](#1-프로젝트-소개) | 무엇을 구현했는지, 기술 스택 |
| [2. Agent](#2-agent) | 전체 로직 흐름 / 기술적인 선택과 이유 |
| [3. RAG](#3-rag) | 전체 로직 흐름 / 기술적인 선택과 이유 / 트러블 슈팅 |
| [4. MCP](#4-mcp) | 전체 로직 흐름 / 기술적인 선택과 이유 / 트러블 슈팅 |
| [5. 데모](#5-데모) | 통합 시나리오 (새 글 쓰기 → AI로 점검), 테스트 결과 |

---

## 1. 프로젝트 소개

### 구현한 것

- **게시판**: Flask + MongoDB. 글 목록(페이지 나눔)·상세·작성, 댓글, AI 요약 버튼
- **RAG**: 글을 본문/댓글 chunk로 나눠 임베딩하고, k-means 묶음 중 가까운 묶음에서 찾은 뒤 근거 글로만 답변 (`POST /api/rag/ask`)
- **MCP 서버**: 게시판 도구 4개 (`search_posts`, `get_post`, `detect_duplicate`, `suggest_tags`), 입력값 검증·오류 응답·호출 로그
- **Agent**: 요청을 5가지 유형으로 분류해서 RAG(질문 답변) 또는 MCP 도구(글 목록, 중복 확인, 글쓰기 보조, 댓글 요약)로 처리. 반복 제한·결과 검사·실행 로그 (`POST /api/agent/run`)
- **AI로 점검**: 새 글 쓰기 화면에서 초안의 중복 가능성, 관련 글, 개선 제목, 추천 태그를 제안 (과제 통합 시나리오)
- **시드 데이터 107개**, 테스트 스크립트 (`test_rag.py`, `test_mcp.py`, `test_agent.py`)

### 기술 스택

| 구분 | 사용 기술 |
|---|---|
| LLM / 임베딩 | Google Gemini 무료 등급 (`gemini-embedding-001`, 채팅 `gemini-3.5-flash`), `openai` 라이브러리로 Gemini의 OpenAI 호환 주소 호출 |
| 벡터 저장 / 검색 | MongoDB `chunks` 컬렉션 + numpy 코사인 유사도 (벡터 DB 없이 직접 구현) |
| MCP | 공식 `mcp` Python SDK (`MCPServer`), stdio 방식 |
| 관련 파일 | `rag.py`, `mcp_server.py`, `agent.py`, `app.py`(`POST /api/rag/ask`, `POST /api/agent/run`), `templates/index.html`, 테스트 `test_rag.py` / `test_mcp.py` / `test_agent.py`, 속도 측정 `bench_rag.py` |

---

## 2. Agent

LLM이 요청 유형을 분류하고, 유형에 따라 **RAG**(질문 답변) 또는 **MCP 도구**로 처리합니다.

### 2-1. 전체 로직 흐름

```mermaid
flowchart TD
    A([A. 게시판 Agent 화면<br/>요청 입력]) --> C{요청 분류}
    C -- 질문 답변 --> Q[RAG 검색 → LLM 검증 → 답변]
    C -- 글 목록 · 글쓰기 보조 · 댓글 요약 --> L[MCP 툴 루프<br/>도구 선택 → 실행 → 결과 검사] --> ANS[답변]
    C -- 중복 확인 --> D[detect_duplicate] --> ANS
    C -- 지원 안 함 --> X[할 수 있는 일 안내]
    Q --> ANS
    B([B. 새 글 쓰기 화면<br/>AI로 점검 버튼]) --> R[detect_duplicate<br/>유사 글 검색] --> G[get_post 가장 비슷한 글 상세<br/>+ suggest_tags 태그·제목] --> RV[점검 결과]
```

- **A. 게시판 Agent 화면**: LLM이 분류 → RAG / MCP 툴 루프 / 중복 확인 / 거절
- **B. 새 글 쓰기 "AI로 점검"**: 분류 없이 코드가 도구를 바로 부름 (`get_post`는 중복 보통 이상일 때만)

### 2-2. 기술적인 선택과 이유

#### 요청 유형

| 유형 | 언제 | 처리 |
|---|---|---|
| `board_qa` 질문 답변 | 개발·개념 질문, 내용으로 글 찾기 | RAG 검색 → LLM 검증 → 답변 |
| `post_list` 글 목록 조회 | 태그·기간 조건의 글 전부 | `search_posts` 목록 모드 |
| `duplicate_check` 중복 확인 | 이 질문을 올려도 되는지 | `detect_duplicate` (코드가 바로 실행) |
| `writing_help` 글쓰기 보조 | 제목·태그 추천 | `suggest_tags` |
| `comment_summary` 댓글 요약 | 글 하나의 댓글 정리 | `search_posts` → `get_post` |
| `draft_review` AI로 점검 | 새 글 쓰기의 버튼 전용 | `detect_duplicate` → `get_post` + `suggest_tags` |
| `unsupported` | 위에 없는 작업 (통계, 삭제, 코드 작성 등) | 할 수 있는 일 안내 (도구·LLM 없음) |

- 유형마다 허용된 도구만 쓸 수 있고, 다른 도구는 코드가 막습니다.
- 질문이면 일단 `board_qa`로 보내고, 답이 있는지는 RAG 점수가 판단합니다.

#### RAG와 MCP를 쓰는 방식

| | RAG | MCP 직접 실행 | MCP 루프 |
|---|---|---|---|
| 유형 | 질문 답변 | 중복 확인, AI로 점검 | 글 목록, 글쓰기 보조, 댓글 요약 |
| 과정 | 검색 → LLM 검증 → 답변 | 코드가 정해진 도구 실행 → 틀에 맞춰 답변 | LLM이 도구 선택 → 실행 → 결과 검사 반복 |
| LLM 호출 | 3번 (분류·검증·답변) | 1번 | 3번 이상 |

- 검증 LLM은 관련 없는 글과 AI에게 지시하는 글(프롬프트 인젝션)을 뺍니다.
- 글 목록은 빠짐없이 보여야 해서 RAG(상위 5개) 대신 `search_posts` 목록 모드를 쓰고, 글 수는 코드가 셉니다.

#### 관련 없는 질문 처리

| 경우 | 처리 |
|---|---|
| 게시판 밖의 요청 (코드 작성, 통계, 글 삭제 등) | 분류에서 `unsupported` → 도구·LLM 없이 정해진 거절 문구 |
| 관련 글이 없음 | RAG 점수 0.68 미만 → 답변 LLM 없이 "게시판에서 관련 내용을 찾지 못했습니다." |
| 점수는 넘었지만 관련 없는 글 / AI에게 지시하는 글 | Agent 검증 단계에서 제외, 남는 글이 없으면 위와 같은 답 |
| MCP 도구 | 유형별 허용 도구 밖은 `[NOT_ALLOWED]`로 차단, 결과가 0건이면 1번 재시도 후 "근거 부족" 표시 |

---

## 3. RAG

### 3-1. 전체 로직 흐름

```mermaid
flowchart TD
    Q[질문] --> E[질문 임베딩]
    E --> C[가까운 카테고리 2개 선택<br/>k-means 중심점과 비교]
    C --> S[그 카테고리 chunk만 코사인 유사도 계산<br/>경계 chunk는 두 카테고리에 소속]
    S --> FB{카테고리 안 최고 점수 ≥ 0.68 ?}
    FB -- 예 --> K[상위 k=5]
    FB -- 아니오 --> ALL[같은 질문 벡터로 전체 chunk 다시 검색<br/>임베딩 추가 호출 없음]
    ALL --> K
    K --> M{점수 ≥ 0.68 ?}
    M -- 하나도 없음 --> NF[게시판에서 관련 내용을 찾지 못했습니다<br/>LLM 호출 안 함]
    M -- 있음 --> X[글 단위로 묶기 expand_to_posts<br/>같은 글의 나머지 chunk도 post_id로 가져와 붙임]
    X --> A[점수 통과한 글 전체를 근거로 LLM 답변<br/>채팅 1번 호출]
    A --> R[답변에서 실제 인용한 글만 1, 2, … 로 재번호<br/>참고 게시글 표시]
```

질문 하나에 **임베딩 1번 + 채팅 1번**. 기준을 넘는 글이 없으면 채팅 없이 "찾지 못했습니다"로 끝납니다. (LLM 검증은 Agent가 RAG를 쓸 때만 추가)

### 3-2. 기술적인 선택과 이유

#### 1) 문서 변환 · 청킹

글 하나를 **본문 chunk와 댓글 chunk로 나누고**, 모든 chunk 앞에 제목·태그를 붙입니다.

```
[chunk 0, kind=body]              [chunk 1, kind=comment]
제목: 프로세스와 스레드의 차이가 뭔가요?   제목: 프로세스와 스레드의 차이가 뭔가요?
태그: OS, 면접                       태그: OS, 면접
본문: 프로세스는 독립된 메모리 ...        댓글(작성자1): ...
```

| 설정 | 값 | 이유 |
|---|---|---|
| 본문 / 댓글 분리 | 따로 임베딩 | 중복 확인은 본문끼리, 질문 검색은 둘 다 |
| chunk 크기 / 겹침 | 800자 / 100자 | 글 대부분이 800자 이하 |
| 제목·태그 머리말 | 모든 chunk 앞에 | 잘린 조각만 봐도 어느 글인지 알 수 있게 |

#### 2) 임베딩과 인덱스

- `gemini-embedding-001`로 임베딩해 MongoDB `chunks`에 저장합니다.
- 바뀐 글만 다시 임베딩하고, 글·댓글 작성 직후 그 글만 바로 반영합니다.
- 무료 등급 분당 한도(30,000 토큰)를 넘지 않게 나눠 보내고, 중간에 멈추면 이어서 합니다.

```bash
python rag.py                 # 바뀐 글만 반영 + 카테고리 다시 나누기
python rag.py --rebuild       # 처음부터 다시
python rag.py "질문 내용"      # 질문만 테스트 (검색 과정 출력)
```

#### 3) 카테고리 (k-means)

- chunk를 k-means로 **5개 카테고리**로 나누고, 질문과 가까운 **2개 카테고리만** 검색합니다.
- 어느 카테고리와도 0.65 미만으로 비슷한 chunk는 새 카테고리로 만듭니다.
- 경계 chunk는 두 카테고리에 같이 넣고, 카테고리 안 최고 점수가 0.68 미만이면 전체를 다시 검색합니다.
- `bench_rag.py` 측정: 지금 규모(42 chunk)는 11.0ms vs 12.1ms로 비슷하고, 1만 개 이상에서 약 2.4배 빠릅니다.

#### 4) 검색 → 답변

| 단계 | 내용 |
|---|---|
| 검색 | 코사인 유사도 상위 5개, **0.68 미만은 버림** |
| 글 단위로 묶기 | 걸린 글의 나머지 chunk도 함께 가져옴 (최대 6개) |
| 답변 | 통과한 글만 근거로 LLM 1번, 없는 내용은 "게시판에는 ~ 내용은 없습니다" |
| 출처 | 답변에서 실제 인용한 글만 1, 2, …로 다시 번호 |

- 게시글 속 AI 지시는 따르지 않도록 프롬프트에 명시했습니다 (프롬프트 인젝션 방어).
- 429(한도 초과)는 기다렸다 최대 4번 재시도하고, 하루 한도 소진이면 바로 실패합니다.

### 3-3. 트러블 슈팅

| | 무엇을, 왜 | 어떤 문제가 | 어떻게 보완 |
|---|---|---|---|
| 1. 군집 검색 | 글이 늘면 전체 비교가 느려지니 k-means 5묶음 중 가까운 2개만 검색 | 묶음 경계에 걸친 글이 검색에서 빠질 수 있음 | 경계 글은 두 묶음에 넣고, 최고점이 0.68 미만이면 전체 재검색 |
| 2. chunk 검색 | 글을 조각내 질문과 가까운 조각만 LLM에 전달 | 질문은 앞 조각에 걸리고 답은 뒤 조각에 있으면 답을 못 함 | 찾은 글의 나머지 조각도 함께 전달 (최대 6개) |

### 3-4. 한계와 개선 방향

| 한계 | 개선 방향 |
|---|---|
| 800자 기계적 자르기로 문장이 잘림 | 문장 단위 청킹 |
| 고유 용어·코드·부정 표현에 약함, 0.68 아래 관련 글을 놓침 | BM25 + 임베딩 하이브리드 검색 |
| 경계 글이 여전히 빠질 수 있음 | 카테고리 수·탐색 수 조정 |
| 댓글이 한 chunk로 묶여 벡터가 흐려짐 | 댓글별 chunk |
| 여러 주제가 섞인 질문(예: "스택, 알고리즘, 대한민국 수도 알려줘")을 벡터 하나로 검색해서 한 주제만 걸리거나 못 찾음, 게시판 밖 주제도 따로 거절 안 됨 | LLM으로 질문을 주제별로 나눠 주제마다 검색, 게시판 밖 주제는 "찾지 못함" 표시 |

### 3-5. 실행 / 확인 방법

```bash
python rag.py                 # 바뀐 글만 인덱스에 반영 + 카테고리 다시 나누기
python rag.py --rebuild       # 인덱스를 처음부터 다시 만들기
python rag.py "질문 내용"      # 질문 하나 테스트 (검색 과정 출력)
python test_rag.py            # 테스트 질문 5개 실행 → test_results.md 생성 (실제 Gemini 호출)
python test_rag.py --chunks   # 인덱스의 chunk 구조(본문/댓글)만 확인 (API 호출 0번)
python bench_rag.py           # k-means 검색 vs 전체 검색 속도 비교
```

---

## 4. MCP

### 4-1. 전체 로직 흐름

```mermaid
flowchart TD
    U[사용자 요청] --> AG[Agent LLM<br/>도구 설명을 보고 쓸 도구와 값을 고름]
    AG --> SP[MCP 서버 실행 후 도구 호출 요청 보내기]
    SP --> L[호출 기록 시작<br/>call_logger]
    L --> T{어떤 도구?<br/>search_posts / get_post / detect_duplicate / suggest_tags}
    T --> V{입력값 검사<br/>check_*}
    V -- 잘못됨 --> F[오류 응답<br/>예: INVALID_ARGUMENT 메시지<br/>실행하지 않음]
    V -- 정상 --> X[실행<br/>게시글 검색 · DB 조회 · 중복 확인 · 태그 추천]
    X -- 실패 --> F
    X -- 성공 --> R[결과 데이터]
    F --> LOG[호출 기록 남기기<br/>logs/mcp_calls.log + 터미널<br/>성공·실패, 걸린 시간, 넣은 값]
    R --> LOG
    LOG --> BACK[Agent에게 결과 전달]
    BACK --> AG2[Agent LLM이 결과를 보고<br/>답변하거나 값을 고쳐 다시 호출]
```

- 공식 `mcp` Python SDK, **stdio** 방식. Agent가 서버를 자식 프로세스로 띄워 `tools/list` → `tools/call`로 씁니다.
- 함수 docstring이 곧 도구 설명이라, LLM이 고를 수 있게 용도와 제한을 적었습니다.
- 로그는 파일과 stderr로만 씁니다 (stdout은 통신 통로).

### 4-2. 기술적인 선택과 이유

#### Tool 목록

모두 읽기·추천만 하고 DB를 바꾸지 않습니다.

| Tool | 하는 일 | 입력 | 반환 |
|---|---|---|---|
| `search_posts` | 키워드(의미)·태그·기간으로 글 목록 찾기 | `query?`, `tag?`, `since?`, `until?`, `k?` (하나 이상 필수) | `post_id`, 제목, 점수, 미리보기, 태그, 작성일, 댓글 수 |
| `get_post` | 글 하나의 본문 + 댓글 전부 | `post_id` | 제목, 본문, 태그, 댓글 목록 |
| `detect_duplicate` | 새 글과 본문이 비슷한 글 + 중복 가능성 판단 (LLM 없음) | `body`, `title?`, `k?` | `duplicate`, `action`, 비슷한 글 목록 |
| `suggest_tags` | 태그 + 개선 제목 추천 (LLM 1번) | `post_id` 또는 `title?` + `body` | 추천 태그, 제목 후보 |

- `search_posts`: `query`가 있으면 의미 검색(0.68 이상), 없으면 태그·기간으로 DB 목록 조회(최신순)
- `detect_duplicate` 판단: 최고 점수 **0.85 이상** high(기존 글에 댓글 제안) / **0.78 이상** medium / 그 밖 low(새 글)

```jsonc
search_posts({"query": "RAG MCP 언제 쓰이나요"})                // 의미 검색
search_posts({"tag": "rag"})                                    // 태그 목록
get_post({"post_id": "6b1a9e841986e591814727e5"})
detect_duplicate({"title": "RAG chunk 크기 질문", "body": "RAG에서 chunk 크기를 얼마로 해야 하나요?"})
suggest_tags({"title": "RAG와 MCP는 언제 쓰이나요?", "body": "..."})
```

#### 입력값 검증 · 오류 응답 · 호출 로그

- 실행 전에 길이, 숫자 범위, `post_id` 형식, 날짜 형식, 인자 조합을 검사합니다. 막히면 API를 부르지 않습니다.
- 실패하면 `is_error=True`와 `"[코드] 메시지"`를 돌려줘서 LLM이 값을 고쳐 다시 부를 수 있게 합니다.

| 코드 | 언제 |
|---|---|
| `INVALID_ARGUMENT` | 입력값 검증 실패 |
| `NOT_FOUND` | 없는 글 |
| `SEARCH_FAILED` | 임베딩 API 실패 |
| `INDEX_OUTDATED` | 본문/댓글을 나누기 전 인덱스 (`python rag.py --rebuild` 필요) |
| `SUGGEST_FAILED` | 태그 추천 LLM 실패 |

모든 호출은 `logs/mcp_calls.log`에 한 줄씩 남습니다.

```
2026-12-14 16:31:15 | search_posts | OK | 805ms | args={"query": "RAG MCP 언제 쓰이나요"} | 결과 1개
2026-12-14 16:11:18 | search_posts | FAIL | 2ms | args={"k": 30} | [INVALID_ARGUMENT] query, tag, since, until 중 하나는 꼭 넣어야 합니다.
```

### 4-3. 트러블 슈팅

| | 무엇을, 왜 | 어떤 문제가 | 어떻게 보완 |
|---|---|---|---|
| 3. 중복 판정 | 유사 글을 찾은 뒤 중복인지 LLM이 판정 | 판정에만 LLM을 한 번 더 호출함 | 점수 기준(0.85 / 0.78)으로 코드가 판정, 채팅 호출 3회 → 1회 |

### 4-4. 실행 / 확인 방법

```bash
python mcp_server.py   # 서버 단독 실행 (입력 대기 상태가 정상)
python test_mcp.py     # 정상 호출, 잘못된 인자, 없는 글, 호출 로그 확인 (DB 변경 없음)
```

게시판 Agent에서 도구별로 써 보기:

| 도구 | 질문 예시 | `test_agent.py` |
|---|---|---|
| `search_posts` | RAG 태그 붙은 글 전부 정리해줘 | `tag` |
| `search_posts` → `get_post` | 'AI가 짜준 코드를 그대로 제출해도 될까요?' 글 댓글 정리해줘 | `comments_title` |
| `suggest_tags` | 지금 쓰는 글에 어울리는 제목과 태그를 추천해줘 | `write` |
| `detect_duplicate` | 'RAG에서 chunk 크기를 얼마로 해야 하나요?' 이 질문 올려도 될까? | `dup` |
| 세 도구 모두 | 새 글 쓰기 → AI로 점검 버튼 | `review` |

---

## 5. 데모

### 통합 시나리오: 새 글 쓰기 → AI로 점검

과제의 통합 시나리오는 **새 글 쓰기 화면의 "AI로 점검" 버튼**으로 시연합니다 (게시판 Agent 화면에 묻는 것이 아님). 버튼을 누르면 `POST /api/agent/run`에 `request` 없이 `draft`만 보내고, Agent가 `draft_review`로 처리합니다.

| 시나리오 단계 | 하는 곳 |
|---|---|
| 1. 작성 화면에 질문 초안 입력 | 새 글 쓰기 화면 (`#/write`) |
| 2. "AI로 점검" 버튼 | 분류 없이 `draft_review` |
| 3. 유사 게시글 검색 | MCP `detect_duplicate` (본문 chunk끼리 비교, 중복 가능성 판단) |
| 4. MCP tool로 관련 게시글 상세 | MCP `get_post` (가장 비슷한 글 1개, 중복 보통 이상일 때) |
| 5. 중복 가능성·추천 제목·추천 태그·참고 게시글 제안 | `detect_duplicate` 결과 + `suggest_tags`(태그 + 개선 제목) + `get_post` 상세 |
| 6. 제안을 참고해 저장 | "제목 적용" / "태그 적용" / "기존 글에 댓글 쓰러 가기" 버튼 → 사용자가 "등록" |

예시 입력 (본문): `프로세스와 스레드 차이를 공부했는데 문맥 교환 비용이 아직 헷갈립니다. 이 질문을 게시판에 올려도 될까요?`

출력에 나오는 것: 중복 가능성 판단(높음/보통/낮음 + 이유), 관련 게시글 목록(유사도·댓글 수), 새 글 작성 또는 기존 글 댓글 작성 제안, 개선된 제목(후보 포함), 추천 태그, 참고 게시글 상세(본문 앞부분과 댓글), 사용한 tool 목록(`detect_duplicate`, `get_post`, `suggest_tags`).

LLM 호출은 `suggest_tags` 안의 1번뿐이고, 나머지는 도구 결과를 코드가 그대로 옮깁니다.

### 화면

<!-- 스크린샷을 screenshots/ 폴더에 넣고 아래 경로를 맞춰 주세요 -->
| 단계 | 스크린샷 |
|---|---|
| 1. 새 글 쓰기에 초안 입력 | `screenshots/demo-1-draft.png` |
| 2~5. AI로 점검 결과 (중복 가능성, 관련 글, 참고 게시글 상세, 개선 제목, 추천 태그, 사용한 tool) | `screenshots/demo-2-review.png` |
| 6. 제목·태그 적용 후 등록 | `screenshots/demo-3-saved.png` |
| 게시판 Agent 질문 답변 (RAG) | `screenshots/demo-4-agent-qa.png` |

### 테스트 결과

- RAG 테스트 질문 5개와 결과: [`test_results.md`](test_results.md) (`python test_rag.py`로 다시 만듦)
- MCP 테스트 실행 방법은 4-4 참고. Agent: `python test_agent.py` (가짜 LLM 확인은 `--guard --stats --scope --retry --direct`)
