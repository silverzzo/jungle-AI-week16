---
title: 네트워크·웹 아키텍처 강의
category: lecture
author: jungler00
tags: 네트워크, HTTP, 웹아키텍처, Redis
created: 2 tue
event: 2 mon
---
연사: 고웹 (정글 코치)

URL 하나를 입력했을 때 일어나는 일(DNS → TCP → HTTP → 렌더링)에서 시작해, 웹이 왜 지금 구조가 됐는지를 "그때 생긴 문제 → 해결책" 순서로 설명한 강의. 결론은 **모든 선택에는 이유가 있어야 한다.**

## 계층과 TCP/UDP

- 소켓 흐름(`socket → bind → listen → accept` / `socket → connect`)은 언어와 플랫폼이 달라도 같다
- TCP/IP 4계층: 애플리케이션(HTTP, DNS) / 전송(TCP, UDP) / 인터넷(IP) / 네트워크 접근
- TCP는 전화(3-way handshake, 순서 보장, 재전송), UDP는 엽서(빠르지만 순서·손실 보장 없음, 실시간 통화·게임)
- 3번인 이유: 두 번째 응답이 A에 도착했는지 B는 모르므로 A가 한 번 더 보내야 서로 확신한다

## DNS, IP, 포트

- DNS는 이름의 점을 기준으로 오른쪽부터 물어본다: 루트 → .com → 도메인 담당 서버
- IP는 네트워크 인터페이스 단위, 포트는 애플리케이션 단위
- telnet으로 `GET / HTTP/1.1` + `Host:`를 보내면 브라우저 없이 응답을 볼 수 있다. 1.1은 Host가 없으면 400

## HTTP 버전

| 버전 | 특징 | 남은 문제 |
|---|---|---|
| 1.0 | 요청마다 연결 | 매번 handshake |
| 1.1 | keep-alive가 기본 | HOL blocking |
| 2.0 | 바이너리, 헤더 압축, 멀티플렉싱 | TCP 수준 HOL |
| 3.0 | UDP 위 QUIC, TLS 1.3 내장 | — |

HTTPS는 TCP로 보내기 전에 TLS로 암호화한다. 도메인(SNI)과 IP는 보일 수 있다.

## Stateless와 세션

HTTP는 요청마다 독립이라 구현이 단순하지만 로그인 같은 상태가 어렵다. 세션은 서버(DB, Redis)에 상태를 두고 키를 쿠키로 내려 준다.

## 정적 → 동적, SSR/CSR/SSG

- CGI는 요청마다 프로세스를 만든다 → FastCGI·풀 → Servlet·WSGI → 프레임워크가 웹 서버 역할까지
- SSR은 검색 노출에 유리하지만 깜빡임, CSR은 부드럽지만 첫 HTML이 비어 검색에 불리, SSG는 안 바뀌는 페이지를 미리 생성
- **"유명해서 썼어요"는 떨어지는 답.** 선택마다 이유를 달 수 있어야 한다

## 2-tier → 3-tier, REST

- 2-tier 문제: 배포가 어렵고, DB 비밀번호가 클라이언트에 있고, 연결 수가 폭발
- 3-tier: UI / 애플리케이션 / 데이터 분리, 커넥션 풀로 DB 연결 제한. Tier는 물리적, Layer는 논리적 분리
- 공통 기능을 API로 빼다 보니 프로토콜 싸움 → 어차피 열려 있는 HTTP + JSON → REST(무상태, 캐시 가능, 균일한 인터페이스)

## 확장

- 스케일 업은 한계와 중단, 스케일 아웃은 처음부터 설계가 필요
- 로드 밸런서: L4는 IP·포트, L7은 URL·헤더·쿠키. L7의 기본은 리버스 프록시. 세션은 sticky 또는 공유 저장소
- API Gateway: 인증·권한을 한 곳에서 처리
- CDN: 사용자 가까이에 캐시를 둔 리버스 프록시. TTL과 캐시 무효화가 핵심
- DB: 쓰기 1대 + 읽기 replica 여러 대. 복제 지연 때문에 "방금 쓴 글이 안 보임" 문제가 생긴다

## Redis의 정확한 정의

캐시 → 인메모리 캐시 → **Shared** 인메모리 캐시 → Shared in-memory data structure. 핵심은 "Shared". 여러 서비스가 같은 데이터를 공유할 필요가 없으면 꼭 Redis일 필요는 없다. 게임 랭킹처럼 Redis에 먼저 쓰고 DB는 나중에 반영하기도 한다.
