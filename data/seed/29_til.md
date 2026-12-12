---
title: 웹서버 구현 계획 (시나리오, 설계, 프롬프트)
category: til
author: jungler00
tags: 네트워크, HTTP, 웹서버, C
created: 2 tue
---
## 핵심: 웹서버에서 사용자는 HTTP 클라이언트다

레디스에서는 "`SET key val`을 입력하면 `OK`가 나온다"가 시나리오였다. 웹서버에서는 사용자가 curl이나 브라우저이고, 시나리오는 **"이런 바이트를 보내면 이런 응답이 와야 한다"**가 된다. 시나리오가 그대로 테스트 케이스가 되고, `nc`나 `curl` 한 줄로 검증할 수 있다.

## 1단계: 요구사항을 요청-응답 시나리오로

요구사항마다 정상 1개 + 실패 1~2개.

| # | 시나리오 | 요청 | 기대 응답 |
|---|---|---|---|
| S1 | 정적 HTML | `GET /index.html` + Host | 200, `text/html`, 파일 크기와 같은 Content-Length |
| S2 | 루트 경로 | `GET /` | index.html |
| S3 | 이미지 | `GET /cat.png` | 200, `image/png`, 바이트 단위로 원본과 같음 |
| S4 | 없는 파일 | `GET /nope.html` | 404 + 에러 HTML |
| S5 | 경로 탈출 | `GET /../../etc/passwd` | 403 (또는 404) |
| S6 | 읽기 권한 없음 | `chmod 000` 파일 | 403 |
| S7 | POST 동적 처리 | `POST /cgi-bin/adder` + `a=1&b=2` | 200, 결과 3 |
| S8 | GET 동적 처리 | `GET /cgi-bin/adder?a=1&b=2` | 200, 결과 3 |
| S9 | 미지원 메서드 | `DELETE /index.html` | 501 (또는 405) |
| S10 | 깨진 요청 라인 | `GARBAGE\r\n\r\n` | 400 |
| S11 | HTTP/1.1인데 Host 없음 | Host 누락 | 400 |
| S12 | 헤더 도중 끊김 | 일부만 보내고 close | 서버 생존, 연결만 정리 |
| S13 | body가 덜 옴 | Content-Length 100에 10바이트 | 서버 생존, 자원 해제 |
| S14 | 너무 긴 URI | 10KB URI | 414 |
| S15 | CGI 실패 | CGI 비정상 종료 | 500 |

표를 쓰다 보면 **스펙과 오버스펙**을 정해야 하는 지점이 나온다.

- chunked 전송: 오버스펙 → Content-Length만 지원, chunked는 411이나 501
- keep-alive: `Connection` 헤더는 파싱만 하고 응답은 `Connection: close` (동시성 단계에서 확장)
- HTTP/1.0을 받을지, 1.1만 받을지

결정을 문서에 한 줄씩 남겨 두면 "왜 이렇게 했어?"에 바로 답할 수 있다.

## 2단계: 설계는 파이프라인 + 구조체 + 에러 정책

```
accept → read → parse → route → static / cgi handler → respond → close
```

| 모듈 | 책임 | 공개 함수 |
|---|---|---|
| `net.c` | 소켓 열기 | `open_listenfd(port)` |
| `rio.c` | 견고한 I/O (short count, EINTR) | `rio_readlineb`, `rio_readnb`, `rio_writen` |
| `http_parser.c` | 바이트 → 구조체 | `parse_request(rio_t*, http_request_t*)` |
| `http_response.c` | 상태 라인, 헤더, 에러 페이지 | `send_error(fd, status, msg)` |
| `mime.c` | 확장자 → 타입 | `mime_type(path)` |
| `static.c` | 파일 서빙 | `serve_static(fd, path, size)` |
| `cgi.c` | fork/exec | `serve_dynamic(fd, req)` |
| `server.c` | main, 루프 | `handle_connection(fd)` |

`handle_connection(int fd)` 하나로 묶는 게 포인트. 나중에 동시성을 붙일 때 이 함수를 스레드 풀 워커가 호출하게만 바꾸면 된다.

```c
typedef struct {
    char method[8];
    char uri[2048];       // 상한 = 414 기준
    char version[16];
    char host[256];
    long content_length;  // -1 = 없음
    int  keep_alive;
    char *body;           // malloc, 최대 크기 제한 → 413
} http_request_t;
```

에러 정책 표는 1단계 시나리오 표가 거의 그대로 된다.

## 3단계: 기능 단위로 끝까지 관통시키기

모듈을 다 만들고 마지막에 합치기보다, 얇게라도 처음부터 끝까지 동작하는 버전을 먼저 만들고 기능을 얹는다.

1. echo 서버 (socket, bind, listen, accept 직접 타이핑) → `nc`로 확인
2. GET 하드코딩 응답 → curl 확인 (S10)
3. 정적 파일 + MIME + 404/403 → S1~S6
4. 헤더 파싱 + 400/414 → S11, S14
5. POST body 읽기 → S13
6. CGI (GET은 `QUERY_STRING`, POST는 body를 pipe로 자식 stdin에) → S7, S8, S15

CSAPP Tiny는 POST를 지원하지 않으므로 5~6단계가 직접 개선한 부분이다. 단계마다 시나리오를 `tests/run.sh`에 추가하면 회귀 테스트가 쌓인다.

## AI 프롬프트 원칙

**설계 결정은 내가 하고, AI는 구현·검토·테스트를 맡는다.** "웹서버 만들어 줘" 같은 한 방 프롬프트는 피한다.

- 요구사항 검토: "빠진 엣지 케이스를 RFC 근거와 함께 제안해 줘. 스펙/오버스펙 의견만 주고 결정은 내가 할게. 코드는 아직 쓰지 마."
- 설계 리뷰: 내가 쓴 헤더 파일을 주고 메모리 소유권(누가 malloc, 누가 free)이 명확한지 리뷰. 수정안은 선택지 2개로
- 구현: 모듈 하나씩, 인터페이스 고정, assert 기반 단위 테스트 먼저
- 검증·이해: "read가 0일 때 / -1 + EINTR일 때 / Content-Length가 음수일 때 어떤 줄에서 무슨 일이 일어나는지 추적해 줘. 면접 질문 5개를 내되 답은 주지 마."

소켓 부분은 AI 없이 CSAPP 11.4를 보고 직접 타이핑한다.
