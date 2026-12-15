# 정글 막힘노트

크래프톤 정글 16주차 팀 프로젝트입니다. 학습 중 막힌 문제와 해결 방법을 게시판에 공유하고, AI 도우미로 근거를 찾거나 Codex에서 원문을 조회할 수 있습니다.

[게시판](#게시판) · [RAG](#rag) · [MCP](#mcp)

## 게시판

| 화면 | 주요 기능 |
| --- | --- |
| [목록](http://127.0.0.1:5001/) · [새 글](http://127.0.0.1:5001/posts/new) | 최신 글 조회, 제목·본문·태그 등록 |
| 게시글 상세 | 본문 요약, 댓글 작성 및 조회 |
| [AI 도우미](http://127.0.0.1:5001/rag) | 게시판 질의응답, 참고 게시글과 검색 근거 확인 |

### 로컬 실행

Python과 MongoDB를 설치한 뒤 프로젝트 루트에서 PowerShell로 실행합니다. [시작 스크립트](start.ps1)는 실행 중인 MongoDB에 연결하거나 PATH의 `mongod.exe`를 실행합니다.

```powershell
# 최초 설치
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt

# AI 기능을 사용할 때만 설정 (API 비용 발생 가능)
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new(
    '', (Read-Host 'OpenAI API key' -AsSecureString)
).Password

.\start.ps1
```

서버 실행 후 [게시판](http://127.0.0.1:5001/)을 엽니다. [샘플 게시글 30개](seed_posts.json)는 다른 PowerShell 창에서 `.\.venv\Scripts\python.exe -m flask --app app seed-posts`로 등록할 수 있습니다.

> 팀원별 브랜치에서 작업하고 `main`에 직접 push하지 않습니다. API 키와 `.env`는 커밋하지 않습니다.

## RAG

| 단계 | 처리 방식 |
| --- | --- |
| 색인 | 게시글과 댓글을 제목 포함 최대 512토큰씩 나누고, 변경된 청크를 임베딩해 MongoDB에 저장 |
| 검색 | 키워드 검색(BM25)과 벡터 검색의 순위를 RRF로 합쳐 상위 5개 후보 선정 |
| 답변 | 코사인 유사도 0.45 이상 또는 키워드 2개 이상 일치(추출된 키워드가 1개면 1개 일치)한 후보에서 게시글당 최대 3개를 전달하고, 답변과 미확인 항목을 구분해 표시 |

### 질문 처리 방식별 실험

복합 질문의 세 항목(수도, 발표 장소, 총개발 비용)을 6가지 순서로 바꿔 가며 순서당 5회 반복했습니다. A·B·C 모두 같은 Flask 테스트 클라이언트와 API 경로에서 순차 실행했습니다. 발표 장소를 해바라기강의실로 답하고 출처를 표시하며 수도와 비용을 미확인으로 남기면 통과입니다.

| 방식 | 검색과 답변 | 시간만 측정한 실험 (평균 · 통과) | 단계별 계측 실험 (평균 · 통과) | 근거 없는 수도 표시 (단계별 계측) |
| --- | --- | ---: | ---: | ---: |
| A | 전체 질문 검색 후 통합 답변 | 1.69초 · 15/30 | 1.79초 · 16/30 | 10건 |
| **B** | **항목별 검색 후 통합 답변** | **3.65초 · 30/30** | **3.76초 · 30/30** | **0건** |
| C | 항목별 검색과 개별 답변 후 조합 | 4.63초 · 30/30 | 4.50초 · 30/30 | 0건 |

#### 단계별 평균 시간

| 방식 | 질문 분해 | 임베딩·검색 | 답변 생성 |
| --- | ---: | ---: | ---: |
| A | 생략 | 0.529초 · 1회 | 1.244초 · 1회 |
| B | 1.143초 · 1회 | 1.046초 · 3회 | 1.564초 · 1회 |
| C | 1.314초 · 1회 | 0.992초 · 3회 | 2.191초 · 2회 |

시간과 횟수는 요청 1건 기준입니다. 임베딩·검색은 질의 임베딩과 청크 검색을 함께 측정했습니다. 답변 생성에는 응답 파싱과 출처 검증이 포함되며, 전체 시간에는 Flask 처리와 결과 조합도 포함됩니다.

- **A와 B의 시간 차이**는 질문 분해가 가장 컸습니다. B와 C는 요청마다 세 항목을 순차적으로 검색했습니다. 검색 한 번은 B 0.349초, C 0.331초로 A의 0.529초보다 짧았지만, 세 번의 검색을 합치면 A의 약 2배였습니다.
- **B와 C의 시간 차이**는 답변 생성이 가장 컸습니다. C는 매 요청에서 두 번 생성해 생성 단계에 평균 0.627초를 더 썼습니다. B는 두 실험에서 C와 같은 통과율을 유지하며 더 빨랐습니다. 이 결과는 한 게시글의 복합 질문 실험에 한정됩니다.

#### 날짜만 입력한 별도 실험

날짜 정규화 ON에서 `12/14` 회의 안내는 A 9/10회, B 7/10회 성공했습니다. B는 3회에서 질문을 계산이나 의미 확인으로 바꿔 회의 공지를 찾지 못했습니다. 기본 설정은 모드 B와 날짜 정규화 ON입니다. [모드 설정](rag/qa.py) · [날짜 정규화 설정](rag/hybrid.py)

<details>
<summary>실제 게시판 화면 비교 · 모드 A/B와 날짜 정규화 전후</summary>

| A · 전체 질문 검색 | B · 항목별 검색 |
| --- | --- |
| [<img src="docs/images/board-A.png" alt="A · 전체 질문 검색" width="440">](docs/images/board-A.png) | [<img src="docs/images/board-B.png" alt="B · 항목별 검색 후 통합 답변" width="440">](docs/images/board-B.png) |

| 날짜 정규화 OFF · 검색에서 제외 | 날짜 정규화 ON · 모델에 전달했으나 답변 유보 |
| --- | --- |
| [<img src="docs/images/board-off.png" alt="OFF · 검색 단계에서 제외" width="440">](docs/images/board-off.png) | [<img src="docs/images/board-on.png" alt="ON · 모델에 전달" width="440">](docs/images/board-on.png) |

</details>

[설계와 실험 기록 전체 보기](docs/rag-experiments.md) · [초기 비교 그래프 · A는 로컬 HTTP, B/C는 Flask 테스트 클라이언트](docs/images/rag-performance.svg)

## MCP

Codex나 MCP Inspector에서 읽기 전용 도구 `get_post`를 호출하면 MCP 서버가 게시판 API(`GET /api/posts/<post_id>`)를 통해 원문을 조회합니다.

| 입력 | 설명 |
| --- | --- |
| `post_id` | 필수 · 게시글 상세 주소 마지막의 24자리 16진수 ID |
| `include_comments` | 선택 · 기본값은 `true`, 본문만 조회하려면 `false` |

[등록 및 실행 가이드](docs/mcp.md) · [조회 결과](docs/images/mcp-get-post-result.png) · [호출 로그](docs/images/mcp-get-post-log.png)
