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

## 정글 막힘노트 -Day1-

정글 학습 중에 막힌 부분을 질문하고 댓글로 해결 방법을 공유하는 게시판입니다. HTML·CSS·JavaScript로 화면을 구성하고, JavaScript의 `fetch`로 Flask API를 호출합니다. Flask는 PyMongo로 MongoDB의 `jungle_board.posts` 컬렉션을 사용합니다. 댓글은 게시글 문서 안에 저장됩니다.

### 구현 범위

| 화면 | 현재 사용할 수 있는 기능 |
| --- | --- |
| 게시글 목록 `/` | 최신순 목록에서 제목, 작성자, 태그, 작성일을 확인하고 상세 화면으로 이동 |
| 게시글 상세 `/posts/<post_id>` | 제목, 본문, 작성자, 태그, 작성일, 댓글 확인 및 `gpt-6-luna` 본문 요약 |
| 게시글 작성 `/posts/new` | 제목과 본문을 입력해 저장하고, 새 글 상세 화면으로 이동 |
| 댓글 작성 | 상세 화면에서 댓글을 등록하고, 같은 화면에서 댓글 목록과 댓글 수 갱신 |

글과 댓글의 작성자는 선택 입력이며 빈칸이면 `익명`으로 표시됩니다. 게시글 태그도 선택 입력입니다. 제목·본문·댓글의 빈값과 글자 수를 검사하고, 태그는 최대 10개까지 저장합니다. RAG는 게시글 문서 변환, 청킹, 임베딩, 벡터 저장과 검색 확인을 지원합니다. 답변 생성, MCP와 Agent는 후속 단계입니다.

### 프로젝트 구조

```text
jungle-AI-week16/
├── app.py          Flask 웹 화면, API, CLI와 서버 시작 함수
├── rag/
│   ├── documents.py  게시글과 댓글을 검색용 문서로 변환
│   ├── chunks.py     토큰 수에 따라 문서를 청크로 분할
│   └── index.py      백그라운드 워커, 임베딩 저장과 검색
├── mcp_server/     MCP 도구 구현 예정
├── agent/          Agent 실행 로직 구현 예정
├── templates/      HTML 템플릿
├── static/         CSS와 JavaScript
├── seed_posts.json 초기 게시글
├── requirements.txt
└── start.ps1       Windows 실행 스크립트
```

### 로컬 실행

Windows PowerShell에서 저장소 루트로 이동합니다. 처음 설치할 때는 Python 가상환경을 만들고 의존성을 설치합니다.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

이후에는 저장소 루트에서 아래 명령으로 실행합니다. 서버가 시작되면 `app.py`의 `create_server_app()`이 `rag.index.RagIndex`의 워커를 함께 시작합니다.

```powershell
.\start.ps1
```

[start.ps1](start.ps1)은 `.venv`를 활성화하고 MongoDB 연결을 확인합니다. 기본 주소인 `127.0.0.1:27017`에 MongoDB가 응답하면 기존 인스턴스를 사용합니다. 직접 시작해야 할 때는 PATH에서 `mongod.exe`를 찾아 프로젝트의 `.mongo-data`에 데이터를 저장합니다. Flask가 실행되면 [http://127.0.0.1:5001/](http://127.0.0.1:5001/)에서 게시판을 열 수 있습니다. 포트가 사용 중이면 `.\start.ps1 -Port 5002`처럼 지정하고 브라우저 주소의 포트도 바꿉니다.

MongoDB가 이미 실행 중이고 가상환경이 활성화되어 있다면 다음 명령으로 서버와 워커를 직접 실행할 수도 있습니다.

```powershell
python -m flask --app 'app:create_server_app()' run --no-reload --host 127.0.0.1 --port 5001
```

아래의 데이터 등록과 RAG 확인 명령은 같은 가상환경에서 `--app app`을 사용합니다. 이 명령들은 추가 워커를 시작하지 않습니다.

### 본문 AI 요약 설정

**본문 AI 요약**을 누르면 Flask가 MongoDB에서 해당 글의 제목과 본문을 가져와 OpenAI Responses API의 `gpt-6-luna`에 전달합니다. 요약 결과는 게시글 아래에 표시됩니다. 호출에는 OpenAI API 잔액이 사용됩니다.

기존 가상환경에는 `python -m pip install -r requirements.txt`를 다시 실행해 OpenAI SDK를 설치합니다. [OpenAI API 키](https://platform.openai.com/api-keys)를 발급받은 뒤 PowerShell에서 아래 명령을 실행하고 키를 입력합니다. 입력하는 동안 키는 화면에 표시되지 않습니다.

```powershell
$env:OPENAI_API_KEY = [System.Net.NetworkCredential]::new(
    '', (Read-Host 'OpenAI API key' -AsSecureString)
).Password
.\start.ps1
```

Flask는 같은 PowerShell 창의 `OPENAI_API_KEY`를 사용합니다. 새 창에서 다시 실행할 때는 키를 다시 설정하세요. API 키는 서버 환경 변수에 보관하고 Git에 커밋하지 않습니다.

### 샘플 데이터 넣기

[seed_posts.json](seed_posts.json)에는 알고리즘 10개, 운영체제 8개, 네트워크 6개, 프로젝트 6개를 합쳐 학습 질문 30개가 있습니다. 일부 게시글에는 샘플 댓글이 포함되어 있습니다.

MongoDB가 실행 중이면 아래 명령으로 샘플을 넣을 수 있습니다. PowerShell 창 하나에서 작업하는 경우 `start.ps1`로 앱을 띄운 뒤 `Ctrl+C`로 Flask를 종료하세요. MongoDB는 백그라운드에서 계속 실행됩니다.

```powershell
.\.venv\Scripts\Activate.ps1
python -m flask --app app seed-posts
.\start.ps1
```

샘플이 비어 있는 DB에서 처음 실행하면 30개가 추가됩니다. 같은 명령을 다시 실행하면 0개가 추가되고 이미 저장된 30개가 표시됩니다.

### RAG 문서 변환과 벡터 검색

MongoDB가 실행 중일 때 가상환경을 활성화한 PowerShell에서 아래 명령을 실행합니다. 예시 ID는 위의 시드 데이터로 추가한 BFS 게시글입니다. 다른 글을 확인하려면 게시글 상세 주소의 ID를 사용하세요.

```powershell
python -m flask --app app rag-document 65b000000000000000000001
```

출력의 `text`에는 제목, 본문, 태그, 댓글이 순서대로 들어갑니다. 댓글은 작성 시각이 오래된 순으로 정렬되며 검색용 텍스트에는 작성자와 본문을 담습니다. 태그나 댓글이 없으면 해당 항목에 `없음`을 표시합니다. `metadata`에는 원본 게시글 ID와 태그가 들어갑니다. 이 명령은 MongoDB의 게시글을 읽어 결과를 출력하므로 OpenAI API 키 없이 실행할 수 있습니다. `--chunks`를 붙이면 청크 텍스트와 토큰 수도 표시됩니다. 처음 청킹할 때는 토크나이저 데이터 다운로드에 인터넷 연결이 필요할 수 있습니다.

```powershell
python -m flask --app app rag-document 65b000000000000000000001 --chunks
```

본문과 댓글은 별도로 묶습니다. 각 청크는 제목을 포함해 최대 512토큰이며, 문단이나 댓글 내부를 나눌 때는 약 50토큰을 겹칩니다. 댓글 없는 게시글의 `댓글: 없음`은 문서에만 표시됩니다.

`OPENAI_API_KEY`를 설정하고 `.\start.ps1`을 실행하면 Flask가 같은 프로세스에 백그라운드 워커 하나를 시작합니다. 워커는 기존 게시글과 새로 변경된 게시글을 처리하며, MongoDB에 작업과 현재 버전(`rag_index_state`), 청크와 벡터(`rag_chunks`)를 기록합니다. 변경된 청크만 `text-embedding-3-small`로 768차원 벡터를 생성합니다. 키가 없으면 작업은 대기합니다. 일시적인 오류는 10초 간격으로 최대 세 번 재시도합니다.

새 버전의 청크가 모두 저장되면 현재 버전을 교체하고, 바로 이전 버전 하나를 보관합니다. 검색은 현재 버전의 벡터만 코사인 유사도로 비교합니다. 태그는 검색 결과에 표시됩니다.

```powershell
python -m flask --app app rag-search "BFS에서 방문 표시를 언제 하나요?" --limit 5
```

검색 명령도 OpenAI API 키를 읽습니다. 서버가 실행 중인 동안에는 별도 PowerShell 창에서 같은 키와 MongoDB 설정을 적용하고 명령을 실행하세요. 첫 검색이 빈 배열이면 백그라운드 작업이 끝난 뒤 다시 확인하세요.

### 브라우저에서 테스트

| 확인 항목 | 해볼 일 | 기대 결과 |
| --- | --- | --- |
| 목록과 상세 조회 | 샘플을 넣은 뒤 목록에서 **BFS에서 방문 처리는 큐에 넣을 때 해야 하나요?**를 엽니다. | 목록에서 제목·작성자·태그·작성일이 보이고, 상세 화면에서 본문과 샘플 댓글 2개가 보입니다. |
| 새 글 작성 | **질문 쓰기**에서 제목에 `BFS 방문 처리 테스트`, 본문에 `큐에서 꺼낼 때 방문 처리해도 되나요?`, 태그에 `알고리즘, BFS`를 입력합니다. 작성자는 비우고 **게시글 등록**을 누릅니다. | 새 글 상세로 이동하며 작성자는 `익명`, 태그는 2개로 표시됩니다. 목록으로 돌아가면 새 글이 맨 위에 보입니다. |
| 댓글 등록과 저장 확인 | 새 글 상세에 `큐에 넣을 때 방문 표시를 해보세요.`를 댓글로 입력해 등록하고 새로고침합니다. | 댓글 수가 1 증가하고, 새로고침 후에도 글과 댓글이 유지됩니다. |
| 필수 입력 검증 | 새 글 제목이나 댓글 내용을 비우고 등록해 봅니다. 이어서 공백만 넣어 등록해 봅니다. | 빈 입력에는 브라우저가 입력을 요청하고, 공백만 넣으면 서버의 오류 안내가 표시됩니다. 글이나 댓글은 저장되지 않습니다. |
| 본문 AI 요약 | API 키를 설정하고 게시글 상세 화면에서 **본문 AI 요약**을 누릅니다. | 요청 중에는 버튼이 비활성화되고, 완료되면 본문 아래에 한국어 요약이 표시됩니다. |
| 없는 게시글 | [존재하지 않는 글의 상세 주소](http://127.0.0.1:5001/posts/invalid-id)를 엽니다. | 화면에 `게시글을 찾을 수 없습니다.`가 표시됩니다. |

### API에서 테스트

| 메서드 | 경로 | 성공 시 확인할 응답 |
| --- | --- | --- |
| GET | `/api/posts` | `200`과 최신순 게시글 목록 |
| GET | `/api/posts/<post_id>` | `200`과 게시글 본문 및 댓글 |
| POST | `/api/posts` | `201`과 새 게시글 ID |
| POST | `/api/posts/<post_id>/comments` | `201`과 갱신된 댓글 목록 |
| POST | `/api/posts/<post_id>/summary` | `200`과 `{"summary": "요약 내용"}` |

[목록 API](http://127.0.0.1:5001/api/posts)와 [샘플 글 상세 API](http://127.0.0.1:5001/api/posts/65b000000000000000000001)를 브라우저에서 열어 JSON 응답을 확인할 수 있습니다. 샘플 상세 API는 시드 데이터를 넣은 뒤 테스트합니다.

[잘못된 게시글 ID로 조회](http://127.0.0.1:5001/api/posts/invalid-id)하면 `404`와 오류 메시지가 반환됩니다. 글이나 댓글 작성 API에서 필수 입력이 빠지거나 입력값 형식이 잘못되면 `400`과 오류 메시지가 반환됩니다.
