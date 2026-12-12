---
title: RAG에서 chunk는 얼마나 잘게 나눠야 하나요?
category: qna
author: jungler01
tags: AI, RAG, 청킹
created: 1 sat
---
게시글을 RAG 문서로 만들 때 chunk_size를 얼마로 잡아야 할지 감이 안 와요.
짧은 글은 통째로, 긴 글은 나누는 게 맞나요? 기준이 있나요?

@@ comment jungler04 +3h
정답은 없고 데이터 모양에 맞추는 게 좋아요. 글이 `##` 소제목으로 나뉘어 있으면 소제목 단위로 자르는 게 의미가 덜 끊겨요. 너무 길면 그 안에서 다시 자르고요.

@@ comment jungler02 +5h
chunk_overlap을 조금 주면 경계에서 문맥이 끊기는 걸 줄일 수 있어요. 그리고 chunk마다 원글 id·제목을 같이 저장해야 답변에 출처를 달 수 있어요.

@@ comment jungler01 +20h
테스트 질문 몇 개를 정해 두고 크기를 바꿔 가며 검색 결과를 비교해 봤더니 소제목 단위가 제일 나았어요.
