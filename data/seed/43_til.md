---
title: MCP 개념과 실행 흐름
category: til
author: jungler00
tags: AI, MCP, Agent
created: 1 sat
---
## MCP란

AI **모델**에게 프로그램의 **사용법**을 알려 주는 **규약**

- 클라이언트: LLM이 실제로 실행되는 쪽. AI가 도구나 서비스를 쓸 수 있도록 요청을 보냄
- 서버: LLM이 활용할 실제 기능이나 데이터를 제공하는 쪽

## 실행 흐름 (1~7단계)

1. **유저 프롬프트 입력**: 사용자가 앱(Claude Desktop, Cursor 등)에 "주문해 줘!" 입력
2. **MCP 서버 선택 (LLM → MCP Client)**: LLM이 의도를 파악해 실행할 서버와 기능을 정해 Client에 전달
3. **요청 전달 (Client → Server)**: Client가 서버 규격(JSON-RPC)에 맞게 변환해 실행 요청
4. **실제 처리 (Server ↔ 외부 서비스)**: Server가 어댑터로서 외부 서비스 API를 호출하고 결과를 받음
5. **결과 응답 (Server → Client)**: 결과 데이터를 정리해 Client로 반환
6. **결과 정리 (Client → LLM)**: raw 데이터를 LLM에 전달하면 LLM이 자연스러운 문장으로 가공
7. **최종 응답 (LLM → 유저)**: "주문 완료했어요"
