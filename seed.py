from pymongo import MongoClient

db = MongoClient("mongodb://localhost:27017")["board"]


def c(author, body, created_at):
    return {"author": author, "body": body, "created_at": created_at}


posts = [
    # ---------- RAG / 임베딩 (이번 주 자주 나온 주제) ----------
    {"title": "RAG에서 chunk size는 어떻게 정하나요?",
     "body": "문서를 나눌 때 chunk size와 overlap 기준이 궁금합니다.",
     "author": "student01", "tags": ["RAG", "embedding"],
     "comments": [c("student02", "overlap을 두면 맥락 보존에 도움이 됩니다.", "2026-12-07T10:00:00")],
     "created_at": "2026-12-07T09:30:00"},
    {"title": "임베딩 모델은 뭘 써야 하나요?",
     "body": "한국어 게시글을 검색하려고 하는데 다국어 임베딩 모델과 한국어 특화 모델 중 뭐가 나을까요? 차원 수가 크면 무조건 좋은 건지도 궁금합니다.",
     "author": "student05", "tags": ["RAG", "embedding", "LLM"],
     "comments": [c("student11", "직접 테스트 질문 몇 개로 top-5 정확도를 비교해 보는 게 제일 확실해요.", "2026-12-07T15:20:00"),
                  c("student03", "차원이 크면 저장 공간과 검색 비용도 커져서 무조건 좋진 않아요.", "2026-12-07T16:02:00")],
     "created_at": "2026-12-07T14:10:00"},
    {"title": "벡터 DB 없이 MongoDB만으로 RAG가 가능한가요?",
     "body": "게시판 데이터가 이미 MongoDB에 있는데, 따로 벡터 DB를 띄워야 하는지 궁금합니다. 임베딩을 문서 필드에 같이 저장하고 파이썬에서 코사인 유사도를 계산해도 되나요?",
     "author": "student08", "tags": ["RAG", "MongoDB", "embedding"],
     "comments": [c("student01", "글이 수백 개 수준이면 numpy로 전부 계산해도 충분히 빨라요.", "2026-12-08T11:40:00"),
                  c("student14", "Atlas를 쓰면 Vector Search 인덱스도 있지만 로컬 Docker면 직접 계산이 간단합니다.", "2026-12-08T12:05:00")],
     "created_at": "2026-12-08T10:55:00"},
    {"title": "RAG 답변이 자꾸 엉뚱한 글을 근거로 들어요",
     "body": "질문과 상관없는 게시글이 검색돼서 답변이 이상해집니다. 검색 단계 문제인지 프롬프트 문제인지 어떻게 구분하나요?",
     "author": "student12", "tags": ["RAG", "debugging", "LLM"],
     "comments": [c("student05", "검색 결과만 먼저 출력해서 보세요. 거기서 틀리면 retrieval 문제예요.", "2026-12-09T14:30:00"),
                  c("student08", "유사도 점수 threshold를 두고 낮으면 '관련 글 없음'으로 답하게 했더니 나아졌어요.", "2026-12-09T15:12:00"),
                  c("student12", "검색 결과 찍어보니 제목만 임베딩하고 있었네요. 본문 포함하니 해결!", "2026-12-09T17:45:00")],
     "created_at": "2026-12-09T13:50:00"},
    {"title": "RAG 성능은 어떻게 평가하나요?",
     "body": "테스트 질문 5개를 만들라고 하는데, 정답을 어떻게 정하고 무엇을 기준으로 채점해야 할지 모르겠어요.",
     "author": "student03", "tags": ["RAG", "evaluation"],
     "comments": [c("student11", "질문마다 '근거가 되어야 할 글 id'를 정해두고 검색 결과에 들어있는지 보면 돼요.", "2026-12-10T09:40:00")],
     "created_at": "2026-12-10T09:05:00"},

    # ---------- MCP / Agent ----------
    {"title": "MCP가 정확히 뭔가요?",
     "body": "Model Context Protocol이라는데 그냥 function calling이랑 뭐가 다른지 잘 모르겠습니다.",
     "author": "student09", "tags": ["MCP", "LLM"],
     "comments": [c("student14", "도구를 정의하고 노출하는 방식을 표준화한 거라 한 번 만든 서버를 여러 클라이언트에서 쓸 수 있어요.", "2026-12-08T16:10:00"),
                  c("student02", "결국 내부에서는 tool call이 일어나는 건 같아요. 연결 규격이 핵심입니다.", "2026-12-08T16:45:00")],
     "created_at": "2026-12-08T15:30:00"},
    {"title": "MCP tool description은 어떻게 써야 모델이 잘 고르나요?",
     "body": "search_posts, get_post, add_comment 세 개 도구를 만들었는데 모델이 엉뚱한 도구를 호출합니다. description 작성 팁이 있을까요?",
     "author": "student14", "tags": ["MCP", "prompt"],
     "comments": [c("student09", "언제 쓰는지, 언제 쓰면 안 되는지를 같이 적어주면 확실히 나아져요.", "2026-12-09T11:20:00"),
                  c("student06", "파라미터 설명에 예시 값을 넣는 것도 도움 됐어요.", "2026-12-09T11:58:00")],
     "created_at": "2026-12-09T10:40:00"},
    {"title": "MCP 서버 stdio 방식과 HTTP 방식 차이",
     "body": "로컬에서 테스트할 때는 stdio가 편하다는데, 나중에 Flask 앱이랑 같이 돌리려면 어떤 걸 써야 하나요?",
     "author": "student06", "tags": ["MCP", "Flask"],
     "comments": [],
     "created_at": "2026-12-10T08:30:00"},
    {"title": "Agent가 같은 도구를 무한 반복 호출해요",
     "body": "검색 도구를 호출하고 결과를 받은 뒤 또 같은 검색을 계속합니다. 루프를 끊는 좋은 방법이 있을까요?",
     "author": "student10", "tags": ["Agent", "MCP", "debugging"],
     "comments": [c("student14", "최대 반복 횟수를 꼭 두세요. 5~8회 정도면 충분합니다.", "2026-12-10T10:05:00"),
                  c("student09", "도구 결과가 비어있을 때 뭘 반환하는지 확인해 보세요. 빈 리스트면 모델이 재시도하는 경우가 많아요.", "2026-12-10T10:20:00")],
     "created_at": "2026-12-10T09:45:00"},
    {"title": "Agent와 정해진 워크플로우는 언제 나눠 쓰나요?",
     "body": "요청 유형이 4가지 이상이어야 하는데, 유형 분류만 LLM에게 맡기고 나머지는 코드로 짜도 Agent라고 할 수 있나요?",
     "author": "student02", "tags": ["Agent", "LLM", "design"],
     "comments": [c("student10", "라우터 + 도구 실행 구조도 충분히 Agent 패턴이라고 생각해요.", "2026-12-09T20:15:00")],
     "created_at": "2026-12-09T19:30:00"},
    {"title": "LLM API 비용 줄이는 팁 공유해요",
     "body": "테스트하다가 하루 만에 생각보다 많이 썼네요. 제가 쓴 방법: 1) 개발 중엔 작은 모델 사용 2) 같은 질문 결과 캐싱 3) 검색 결과를 top-3까지만 프롬프트에 넣기.",
     "author": "student04", "tags": ["LLM", "tip"],
     "comments": [c("student05", "임베딩은 글 저장할 때 한 번만 계산해서 DB에 저장해 두면 비용이 거의 안 들어요.", "2026-12-09T22:10:00")],
     "created_at": "2026-12-09T21:40:00"},
    {"title": "프롬프트에 few-shot 예시를 넣으면 확실히 좋아지나요?",
     "body": "게시글 요약 기능을 만드는데 출력 형식이 매번 달라요. 예시를 몇 개 넣어야 할까요?",
     "author": "student13", "tags": ["LLM", "prompt"],
     "comments": [],
     "created_at": "2026-12-10T10:10:00"},

    # ---------- Flask / MongoDB ----------
    {"title": "Flask에서 잘못된 ObjectId로 조회하면 500 에러가 나요",
     "body": "/api/posts/abc 처럼 요청하면 InvalidId 예외가 나서 서버 에러가 됩니다. 어떻게 처리하는 게 좋나요?",
     "author": "student07", "tags": ["Flask", "MongoDB", "debugging"],
     "comments": [c("student03", "ObjectId.is_valid(id)로 먼저 확인하고 400이나 404를 돌려주세요.", "2026-12-07T13:15:00")],
     "created_at": "2026-12-07T12:50:00"},
    {"title": "pymongo로 페이지네이션 구현하기",
     "body": "skip/limit으로 했는데 글이 많아지면 느려진다고 들었어요. 작은 게시판에서도 신경 써야 하나요?",
     "author": "student11", "tags": ["MongoDB", "Flask"],
     "comments": [c("student07", "과제 규모에선 skip/limit으로 충분해요. created_at 인덱스만 걸어두세요.", "2026-12-08T09:20:00")],
     "created_at": "2026-12-08T08:45:00"},
    {"title": "Flask jsonify 한글이 \\uXXXX로 깨져요",
     "body": "응답에서 한글이 유니코드 이스케이프로 나옵니다.",
     "author": "student15", "tags": ["Flask", "debugging"],
     "comments": [c("student07", "app.json.ensure_ascii = False 설정하면 됩니다.", "2026-11-28T14:30:00")],
     "created_at": "2026-11-28T14:00:00"},
    {"title": "Docker로 MongoDB 띄우는 법 정리",
     "body": "docker run -d --name mongo -p 27017:27017 mongo 한 줄이면 됩니다. 데이터를 유지하려면 -v 옵션으로 볼륨을 연결하세요.",
     "author": "student03", "tags": ["MongoDB", "Docker", "tip"],
     "comments": [c("student15", "감사합니다. 볼륨 안 걸어서 데이터 날린 적 있어요 ㅠ", "2026-11-27T21:00:00")],
     "created_at": "2026-11-27T20:30:00"},

    # ---------- 운영체제 (중복 질문 쌍 포함) ----------
    {"title": "프로세스와 스레드의 차이가 뭔가요?",
     "body": "프로세스는 독립된 메모리 공간을 갖고 스레드는 공유한다는 건 아는데, 실제로 어떤 상황에서 뭘 써야 하는지 감이 안 옵니다.",
     "author": "student04", "tags": ["OS", "process", "thread"],
     "comments": [c("student12", "데이터 공유가 많으면 스레드, 격리가 중요하면 프로세스라고 생각하면 편해요.", "2026-11-27T11:00:00"),
                  c("student06", "크롬이 탭마다 프로세스를 쓰는 이유를 찾아보면 이해가 잘 됩니다.", "2026-11-27T11:35:00")],
     "created_at": "2026-11-27T10:20:00"},
    {"title": "스레드랑 프로세스는 정확히 뭐가 다른가요?",
     "body": "멀티스레드와 멀티프로세스 차이를 설명하라는 면접 질문을 받았는데 제대로 답을 못 했어요. 메모리 구조 관점에서 차이가 궁금합니다.",
     "author": "student13", "tags": ["OS", "thread", "interview"],
     "comments": [c("student04", "예전에 비슷한 질문 올렸었는데 거기 답변도 참고해 보세요!", "2026-12-08T14:10:00")],
     "created_at": "2026-12-08T13:30:00"},
    {"title": "컨텍스트 스위칭 비용은 왜 큰가요?",
     "body": "레지스터만 저장하고 복원하면 될 것 같은데 왜 비싸다고 하는지 모르겠어요.",
     "author": "student06", "tags": ["OS", "context-switch"],
     "comments": [c("student02", "캐시와 TLB가 비워지는 간접 비용이 커요.", "2026-12-01T16:40:00")],
     "created_at": "2026-12-01T16:00:00"},
    {"title": "문맥 교환(context switch) 오버헤드는 어디서 생기나요?",
     "body": "스레드 간 전환과 프로세스 간 전환의 비용 차이가 궁금합니다. 프로세스 전환이 더 비싼 이유가 주소 공간 때문인가요?",
     "author": "student15", "tags": ["OS", "context-switch", "thread"],
     "comments": [c("student06", "네, 프로세스 전환은 페이지 테이블이 바뀌어서 TLB flush가 필요해요.", "2026-12-09T09:50:00"),
                  c("student12", "같은 프로세스의 스레드끼리는 주소 공간이 같아서 그 비용이 없죠.", "2026-12-09T10:15:00")],
     "created_at": "2026-12-09T09:10:00"},
    {"title": "가상 메모리에서 페이지 폴트가 나면 무슨 일이 일어나나요?",
     "body": "페이지 폴트 처리 순서를 그림으로 그려보려는데 디스크에서 읽어오는 과정과 페이지 테이블 갱신 순서가 헷갈립니다.",
     "author": "student10", "tags": ["OS", "virtual-memory"],
     "comments": [],
     "created_at": "2026-12-05T11:30:00"},

    # ---------- 네트워크 ----------
    {"title": "TCP 3-way handshake는 왜 3번인가요?",
     "body": "2번이면 안 되는 이유가 궁금합니다.",
     "author": "student09", "tags": ["network", "TCP"],
     "comments": [c("student11", "양쪽 모두 상대가 내 시퀀스 번호를 받았는지 확인해야 해서 최소 3번이 필요해요.", "2026-12-02T10:30:00")],
     "created_at": "2026-12-02T10:00:00"},
    {"title": "HTTP keep-alive와 소켓 재사용",
     "body": "웹 서버를 직접 만들 때 keep-alive를 지원하려면 연결을 언제 닫아야 하나요?",
     "author": "student07", "tags": ["network", "HTTP", "socket"],
     "comments": [c("student09", "타임아웃을 두고 일정 시간 요청이 없으면 닫으면 됩니다.", "2026-12-04T15:00:00")],
     "created_at": "2026-12-04T14:20:00"},
    {"title": "프록시 서버 동시성 처리는 스레드로 하나요?",
     "body": "proxy lab에서 동시 접속을 처리해야 하는데 요청마다 스레드를 만들면 되나요? 스레드 풀이 꼭 필요한가요?",
     "author": "student01", "tags": ["network", "thread", "proxy"],
     "comments": [c("student13", "과제 수준이면 요청마다 detach된 스레드로도 충분해요.", "2026-12-04T19:40:00"),
                  c("student10", "캐시를 공유하면 읽기/쓰기 락을 꼭 신경 쓰세요.", "2026-12-04T20:10:00")],
     "created_at": "2026-12-04T19:00:00"},

    # ---------- 알고리즘 ----------
    {"title": "다익스트라에서 우선순위 큐에 중복으로 들어가도 되나요?",
     "body": "거리 갱신할 때마다 heappush를 하니까 같은 노드가 여러 번 들어가는데 괜찮은 건가요?",
     "author": "student02", "tags": ["algorithm", "graph"],
     "comments": [c("student05", "꺼낼 때 현재 거리보다 크면 continue 하면 돼요.", "2026-11-29T13:20:00")],
     "created_at": "2026-11-29T12:40:00"},
    {"title": "DP 점화식은 어떻게 세우나요?",
     "body": "문제를 보면 DP인 건 알겠는데 상태를 어떻게 정의해야 할지 모르겠어요.",
     "author": "student13", "tags": ["algorithm", "DP"],
     "comments": [c("student01", "작은 입력으로 손으로 표를 채워보는 게 제일 도움 됐어요.", "2026-11-30T22:00:00"),
                  c("student04", "'마지막에 무엇을 선택했는가'로 상태를 나누는 연습을 해보세요.", "2026-11-30T22:30:00")],
     "created_at": "2026-11-30T21:15:00"},
    {"title": "이분 탐색 경계 조건이 매번 헷갈려요",
     "body": "lo <= hi 인지 lo < hi 인지, mid+1인지 mid인지 문제마다 틀립니다.",
     "author": "student08", "tags": ["algorithm", "binary-search"],
     "comments": [],
     "created_at": "2026-12-02T23:10:00"},
    {"title": "레드블랙트리 삭제가 너무 어려워요",
     "body": "삽입은 이해했는데 삭제 시 형제 노드 색깔에 따른 케이스 분류가 머리에 안 들어옵니다.",
     "author": "student11", "tags": ["algorithm", "data-structure", "RB-tree"],
     "comments": [c("student03", "doubly black을 어디로 밀어낼지 관점에서 보면 케이스가 정리돼요.", "2026-12-01T10:30:00")],
     "created_at": "2026-12-01T09:45:00"},

    # ---------- 회고 (긴 본문: chunking 테스트용) ----------
    {"title": "malloc lab 회고: implicit에서 segregated list까지",
     "body": ("malloc lab을 2주 동안 진행하면서 세 가지 방식을 차례로 구현했습니다. "
              "처음에는 implicit free list로 시작했는데, 모든 블록을 처음부터 훑기 때문에 할당이 많아질수록 처리량 점수가 크게 떨어졌습니다. "
              "first fit, next fit, best fit을 바꿔가며 측정해 보니 next fit이 처리량은 좋았지만 메모리 이용률이 나빠졌습니다.\n\n"
              "두 번째로 explicit free list를 만들었습니다. 가용 블록만 이중 연결 리스트로 관리하니 탐색 시간이 크게 줄었습니다. "
              "다만 free할 때 앞뒤 블록과 병합(coalesce)하는 과정에서 리스트 포인터를 잘못 갱신해 세그폴트가 여러 번 났습니다. "
              "gdb로 힙을 직접 찍어보고, 매 연산 후 힙 일관성을 검사하는 함수를 만든 것이 디버깅에 가장 큰 도움이 되었습니다.\n\n"
              "마지막으로 segregated free list를 구현했습니다. 크기 클래스를 2의 거듭제곱으로 나누고 각 클래스에서 first fit을 했더니 "
              "이용률과 처리량이 모두 개선되었습니다. realloc은 다음 블록이 가용 상태면 제자리에서 확장하도록 바꿔서 점수를 추가로 올렸습니다.\n\n"
              "배운 점: 포인터 연산 매크로를 처음에 꼼꼼히 만들어 두면 이후 버그가 확 줄어든다. 측정 없이 최적화하지 말 것. "
              "팀원과 서로 다른 방식을 구현하고 결과를 비교한 것이 이해에 큰 도움이 되었다."),
     "author": "student05", "tags": ["retrospective", "malloc", "C"],
     "comments": [c("student08", "힙 일관성 검사 함수 아이디어 좋네요. 저도 써봐야겠어요.", "2026-12-05T23:20:00"),
                  c("student02", "realloc 제자리 확장 팁 감사합니다!", "2026-12-06T09:10:00")],
     "created_at": "2026-12-05T22:40:00"},
    {"title": "AI 게시판 프로젝트 첫 주 회고",
     "body": ("이번 주는 Flask와 MongoDB로 게시판을 만들고 RAG를 붙이는 작업을 했습니다.\n\n"
              "1일차에는 글 목록, 상세, 작성, 댓글 API를 만들었습니다. MongoDB의 ObjectId를 JSON으로 바꾸는 부분과 한글 인코딩에서 시간을 썼습니다. "
              "2일차에는 LLM API를 연결하고 시드 데이터를 30개 넘게 만들었습니다. 나중에 검색 품질을 테스트하려면 주제가 겹치는 글과 전혀 다른 글이 섞여 있어야 한다는 걸 알게 됐습니다.\n\n"
              "3일차에는 RAG를 구현했습니다. 게시글 제목과 본문을 합쳐 임베딩하고, 질문과 코사인 유사도로 상위 글을 찾아 프롬프트에 넣었습니다. "
              "처음엔 긴 글 하나가 통째로 들어가서 토큰이 낭비됐고, chunk 단위로 나누니 답변이 훨씬 정확해졌습니다. "
              "chunk size는 300~500자, overlap은 50자 정도가 이 데이터에서는 적당했습니다.\n\n"
              "아쉬운 점은 테스트 질문을 늦게 만든 것입니다. 기능을 만들기 전에 '이 질문에는 이 글이 나와야 한다'를 먼저 정했으면 방향을 덜 헤맸을 것 같습니다. "
              "다음 주에는 MCP 도구와 Agent를 붙이고, 중복 질문 찾기와 게시판 점검 기능을 만들 계획입니다."),
     "author": "student01", "tags": ["retrospective", "RAG", "Flask"],
     "comments": [c("student12", "테스트 질문 먼저 만들기 공감합니다.", "2026-12-10T09:30:00")],
     "created_at": "2026-12-10T08:50:00"},
    {"title": "정글 생활 2주차, 수면 루틴 어떻게 지키세요?",
     "body": "새벽까지 과제하다 보니 생활 패턴이 완전히 무너졌어요. 다들 몇 시에 주무시나요?",
     "author": "student15", "tags": ["jungle", "life"],
     "comments": [c("student04", "저는 2시 컷 정해두고 무조건 잡니다. 다음 날 효율이 훨씬 좋아요.", "2026-11-28T01:30:00"),
                  c("student09", "점심 먹고 20분 낮잠이 생각보다 효과 좋아요.", "2026-11-28T12:40:00")],
     "created_at": "2026-11-28T01:05:00"},

    # 800자를 훨씬 넘는 글: chunk 가 여러 개로 나뉘고, 모든 chunk 에 제목이 붙는지 확인용
    {"title": "Flask + MongoDB 게시판 만들며 겪은 트러블슈팅 총정리",
     "body": ("일주일 동안 Flask와 MongoDB로 게시판을 만들면서 막혔던 문제들을 순서대로 정리해 둡니다. 같은 문제로 시간을 쓰는 분이 없었으면 해서 길게 적었습니다.\n\n"
              "1. ObjectId JSON 직렬화 오류\n"
              "글 목록 API를 처음 만들었을 때 'Object of type ObjectId is not JSON serializable' 오류가 났습니다. "
              "MongoDB가 자동으로 붙이는 _id가 문자열이 아니라 ObjectId 객체라서 jsonify가 변환하지 못하는 것이었습니다. "
              "응답을 만들기 전에 doc['_id'] = str(doc['_id'])로 바꿔 주는 함수를 하나 만들어 모든 API에서 쓰도록 해결했습니다. "
              "반대로 상세 조회처럼 문자열 id로 글을 찾을 때는 ObjectId(post_id)로 다시 바꿔야 하고, 잘못된 형식이면 InvalidId 예외가 나니 400으로 응답하도록 했습니다.\n\n"
              "2. 댓글을 별도 컬렉션으로 둘까, 글 안에 넣을까\n"
              "처음엔 comments 컬렉션을 따로 만들었는데, 상세 페이지마다 쿼리를 두 번 해야 했습니다. "
              "게시판 댓글은 글 하나에 수십 개를 넘기 어렵고 항상 글과 함께 읽히므로, 글 문서 안에 comments 배열로 넣고 $push로 추가하는 방식으로 바꿨습니다. "
              "MongoDB 문서 하나의 최대 크기가 16MB라서 이 규모에서는 걱정할 필요가 없었습니다.\n\n"
              "3. 최신순 정렬과 페이지네이션\n"
              "created_at을 문자열로 저장했더니 정렬이 이상하게 될까 걱정했는데, ISO 8601 형식(2026-12-10T09:00:00)은 문자열로 정렬해도 시간순과 같아서 문제없었습니다. "
              "페이지네이션은 skip과 limit으로 구현했는데, 글이 많아지면 skip이 느려진다고 해서 created_at 기준 커서 방식도 알아봤습니다. 지금 규모에서는 skip/limit으로 충분합니다. "
              "대신 created_at에 인덱스를 만들어 두니 정렬 쿼리의 explain 결과가 COLLSCAN에서 IXSCAN으로 바뀌었습니다.\n\n"
              "4. 프론트에서 fetch 하면 CORS 오류\n"
              "처음에 HTML 파일을 더블클릭으로 열어서 file:// 주소에서 API를 호출했더니 CORS 오류가 났습니다. "
              "flask-cors를 설치하는 방법도 있지만, 결국 Flask가 templates/index.html을 '/' 경로에서 직접 서빙하게 바꾸니 같은 출처가 되어 오류가 사라졌습니다.\n\n"
              "5. 도커로 띄운 MongoDB 데이터가 사라짐\n"
              "docker run으로 몽고DB를 띄우고 컨테이너를 지웠다가 다시 만들었더니 데이터가 전부 없어졌습니다. "
              "-v mongo-data:/data/db 처럼 볼륨을 연결해야 컨테이너를 지워도 데이터가 남습니다. 그 뒤로는 seed.py로 언제든 초기 데이터를 다시 넣을 수 있게 해 두었습니다.\n\n"
              "6. 디버그 모드에서 코드가 두 번 실행됨\n"
              "app.run(debug=True)로 실행하면 시작할 때 로그가 두 번 찍혔습니다. 자동 재시작(reloader)이 프로세스를 하나 더 띄우기 때문이었고, "
              "시작할 때 한 번만 해야 하는 작업은 use_reloader=False로 끄거나 WERKZEUG_RUN_MAIN 환경변수로 구분하면 됩니다.\n\n"
              "정리하면, 대부분의 문제는 에러 메시지를 끝까지 읽고 공식 문서를 확인하면 풀렸습니다. 다음에는 처음부터 볼륨, 인덱스, id 변환 함수를 먼저 만들고 시작할 것 같습니다."),
     "author": "student06", "tags": ["Flask", "MongoDB", "troubleshooting"],
     "comments": [c("student02", "ObjectId 변환 함수 저도 똑같이 만들었어요. 도커 볼륨은 저도 한 번 날려먹었습니다.", "2026-12-12T22:10:00"),
                  c("student11", "use_reloader 얘기는 처음 알았네요. 로그 두 번 찍히는 거 계속 궁금했어요.", "2026-12-12T23:05:00")],
     "created_at": "2026-12-12T21:30:00"},

    # ---------- 의견 충돌 댓글 (모더레이터 시나리오) ----------
    {"title": "AI가 짜준 코드를 그대로 제출해도 될까요?",
     "body": "과제하면서 AI가 생성한 코드를 이해만 하고 그대로 써도 괜찮은 건지, 직접 다 짜야 하는 건지 의견이 궁금합니다.",
     "author": "student10", "tags": ["discussion", "AI", "jungle"],
     "comments": [c("student07", "이해했다면 써도 된다고 봐요. 현업에서도 다 쓰잖아요.", "2026-12-08T20:10:00"),
                  c("student13", "저는 반대예요. 학습 기간에는 직접 짜봐야 실력이 늘어요.", "2026-12-08T20:25:00"),
                  c("student07", "직접 짜는 게 무조건 낫다는 건 너무 옛날 생각 아닌가요?", "2026-12-08T20:40:00"),
                  c("student13", "옛날 생각이라뇨, 말이 좀 심하시네요. 기본기 얘기를 한 겁니다.", "2026-12-08T20:52:00")],
     "created_at": "2026-12-08T19:50:00"},
]

if __name__ == "__main__":  # 다른 파일에서 import 할 때는 DB 를 건드리지 않도록
    db.posts.delete_many({})
    db.posts.insert_many(posts)
    print(len(posts), "개 저장 완료")
