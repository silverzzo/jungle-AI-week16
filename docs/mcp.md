# 게시글 조회 MCP

프로젝트 루트에서 PowerShell로 실행합니다. 기존 MongoDB와 Flask 게시판이 필요합니다.

~~~powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\start.ps1
~~~

서버를 실행한 상태에서 다른 터미널을 엽니다. Codex에 이미 등록했다면 등록 명령은 건너뜁니다.

~~~powershell
codex mcp add jungle-board --env "PYTHONPATH=$PWD" -- "$PWD\.venv\Scripts\python.exe" -m mcp_server.server
codex mcp get jungle-board
~~~

새 Codex 세션에서 “jungle-board의 get_post로 게시글 65b000000000000000000001을 댓글까지 조회해 줘”라고 요청합니다. 예시 ID는 seed_posts.json의 첫 글이며 현재 DB에 있는 ID로 교체할 수 있습니다.

## 계약

- server.py는 SDK 저수준 API와 stdio를 담당합니다. post_id는 필수 문자열이며 include_comments는 선택 불리언입니다.
- posts.py는 ID 검증과 필드 선택을 담당합니다. 댓글이 없으면 빈 배열, 포함을 거부하면 null입니다. 기존 API는 항상 댓글까지 전송하며 MCP가 반환할 때 제외합니다.
- api_client.py는 GET /api/posts/{post_id}와 POST /api/posts/search를 호출합니다. BOARD_API_URL 기본값은 http://127.0.0.1:5001, BOARD_API_TIMEOUT 미지정 시 상세 조회는 5초, 검색은 30초입니다. Codex에서 변경하려면 등록 시 --env 옵션으로 전달합니다.
- SDK 입력 검증 이후의 도구 오류는 isError=true와 함께 structuredContent 및 JSON 텍스트에 error.code와 error.message를 제공합니다. 404는 POST_NOT_FOUND, 503은 DATABASE_ERROR입니다.

## 검증

~~~powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
npx.cmd -y @modelcontextprotocol/inspector@2.19.0 --cli .venv\Scripts\python.exe -m mcp_server.server --method tools/list
npx.cmd -y @modelcontextprotocol/inspector@2.19.0 --cli .venv\Scripts\python.exe -m mcp_server.server --method tools/call --tool-name get_post --tool-arg post_id=65b000000000000000000001
~~~

자동 테스트는 임시 HTTP 서버와 실제 MCP 자식 프로세스를 사용합니다. Inspector는 실행 중인 게시판을 조회합니다. 잘못된 ID bad는 INVALID_POST_ID, 존재하지 않는 24자리 16진수 ID는 POST_NOT_FOUND를 반환합니다.

## Codex 호출 실시간 확인

프로젝트 루트에서 PowerShell을 열고 아래 명령을 실행합니다. 첫 실행이라 파일이 없으면 MCP 서버가 시작될 때까지 기다립니다.

```powershell
while (!(Test-Path .\logs\mcp.log)) { Start-Sleep -Milliseconds 500 }
Get-Content .\logs\mcp.log -Encoding UTF8 -Tail 10 -Wait
```

처음에는 최근 10줄이 표시됩니다. 새 기록만 보려면 파일이 만들어진 뒤 `-Tail 0`을 사용합니다. Ctrl+C로 로그 보기만 종료합니다.

Flask를 실행하고 새 Codex 세션에서 “jungle-board의 get_post로 65b000000000000000000001을 댓글 없이 조회해 줘”라고 요청합니다. 예시 ID는 현재 DB의 글 ID로 바꿀 수 있습니다.

- `tools/list`는 도구 목록 조회입니다. 실제 호출은 `client='codex-mcp-client'`와 `tools/call tool='get_post'`가 함께 찍힌 줄에서 확인합니다.
- 같은 `pid`와 `id`를 따라가면 HTTP 요청, 상태 코드, 실행 결과와 소요 시간(ms)을 확인할 수 있습니다. 입력 검증 단계에서 실패하면 HTTP 요청은 없습니다.
- 기본 파일은 프로젝트의 `logs/mcp.log`이며 `BOARD_LOG_DIR`로 디렉터리를 바꿀 수 있습니다. 파일을 열 수 없으면 표준 오류로 출력합니다.
- 글 ID와 댓글 포함 여부를 기록합니다. 본문, 작성자, 댓글 내용은 기록하지 않습니다. 로그는 Git에서 제외되며 자동 삭제되지 않습니다.

### 게시글 검색

`search_posts`는 `POST /api/posts/search`로 검색 조건을 전달합니다. 모든 입력은 선택 사항입니다.

| 입력 | 의미 |
| --- | --- |
| `keyword` | 제목·본문·댓글에서 검색할 문자열, 최대 500자 |
| `tags` | 하나 이상 일치하면 통과하는 태그 배열, 최대 10개 |
| `start_date`, `end_date` | 한국 시간 기준 YYYY-MM-DD, 양 끝 날짜 포함. 한쪽만 지정 가능 |
| `recent_days` | 요청 시점부터 최근 N일(1~36500). 날짜 범위와 동시 사용 불가 |

```json
{"keyword":"방문 처리","tags":["BFS","그래프"],"start_date":"2026-12-01","end_date":"2026-12-14"}
```

결과는 `posts`, 반환 건수 `count`, 한국어 안내 `message`입니다. 각 글은 `post_id`, `title`, `author`, `tags`, `created_at`만 제공합니다. 결과가 없으면 성공 응답으로 빈 배열을 반환합니다.

검색어가 없으면 임베딩 없이 최신순 조회가 가능합니다. Codex에 “jungle-board의 search_posts만 사용해서 검색어 없이 BFS 태그 글을 찾아줘”라고 요청하고 로그에서 `tools/call tool='search_posts'`, `HTTP POST /api/posts/search`, `HTTP status=200`, `completed`를 확인하세요.

```powershell
npx.cmd -y @modelcontextprotocol/inspector@2.19.0 --cli .venv\Scripts\python.exe -m mcp_server.server --method tools/call --tool-name search_posts --tool-arg start_date=2026-12-10 --tool-arg end_date=2026-12-10
```

검색어를 입력하면 Flask에 `OPENAI_API_KEY`가 필요합니다. `start.ps1`로 서버를 시작하면 별도 색인을 생성하므로 기존 RAG 외에 임베딩 비용이 발생합니다. 초기 색인 중에는 완료된 글만 검색되며, 글은 있지만 색인이 하나도 없으면 `INDEX_NOT_READY`를 반환합니다. 검색 요청에서 임베딩에 실패하면 재시도 없이 오류를 반환합니다.

### 상세 조회에서 댓글 수 제한

get_post의 선택 인자 comment_limit에 0~100을 지정하면 앞에서부터 지정한 수만큼 댓글을 반환합니다. 댓글이 잘리면 comment_count에 전체 댓글 수를 표시합니다. 생략하면 전체 댓글을 반환합니다. 이 제한은 MCP 응답에 적용되며 Flask 상세 API는 전체 댓글을 반환합니다.

RAG와 MCP 검색 색인은 모델, 차원, 임베딩 입력의 SHA-256이 같은 경우 MongoDB의 board_embedding_cache에서 벡터를 공유합니다. 기존 색인 벡터는 각 색인에서 계속 사용합니다. 캐시는 새 임베딩 생성 시 채워집니다.
