---
title: 구조체 포인터 사용 정리
category: til
author: jungler00
tags: C, 포인터, 구조체
created: 5 mon
---
## 언제 무엇을 쓰나

| 상황 | 사용 |
|---|---|
| 실제 Stack 만들기 | `Stack s2;` |
| Stack의 주소 | `&s2` |
| Stack 포인터 만들기 | `Stack *s2;` |
| 구조체 변수의 멤버 접근 | `s2.ll` |
| 구조체 포인터의 멤버 접근 | `s->ll` |
| 함수가 `Stack *`를 요구 + 실제 변수 | `&s2` |
| 함수가 `Stack *`를 요구 + 이미 포인터 | `s` |
