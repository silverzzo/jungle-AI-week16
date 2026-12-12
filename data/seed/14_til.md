---
title: malloc & free (ptmalloc2 구조)
category: til
author: jungler00
tags: C, 메모리, malloc
created: 5 thu
---
## ptmalloc2

- 리눅스에서 사용하는 할당기
- 목적: 메모리 낭비 방지, 바로 재사용, 단편화(내부/외부) 방지 → 병합, 분할
- malloc 할 때 쓰는 단위: 청크 — 16바이트 단위 (비슷한 범위의 바이트를 할당할 가능성이 더 높음)
- 내부 단편화는 좀 생길 수 있지만 외부 단편화는 줄일 수 있음

## 청크 구조

```
[ prev_size (8) : 앞 청크 크기. 어느 주소에서 시작하는지 ]
[ size : 내 크기 - 하위 3비트에 정보 저장 (A, M, P - 앞 청크 사용/미사용) ]
[ fd / bk : free 상태일 때만 사용 ]
[ data ]
```

## bin

free 후 free list로 간다.

- **Fast bin** (32~176바이트): LIFO 구조, 병합 안 일어남
- **Unsorted bin**: 정렬 X, LIFO처럼 동작
- **Small bin**: 작은 크기, 병합할 시간이 필요해서 FIFO 원형 연결 리스트
- **Large bin**: 큰 크기(범위로), 값의 크기를 계산해서 넣음

아레나 영역은 프로세스(프로그램)마다 붙어 있음. 여러 개 만들 수 있지만 너무 느리니까 tcache(32~1024바이트, LIFO)를 붙여 줌.

탐색 순서: **tcache 확인 → fast bin → …**

## 남은 질문

- 병합은 언제마다 일으키나? 병합 비용은 괜찮나?
- unsorted bin을 찾아야 할 때 거기 있는 애들을 정리한다 — 그럼 언제 unsorted bin에 넣나?
- malloc 구현 채점 기준: 같은 시간에 얼마나(처리량)? 같은 공간에 얼마나(메모리 이용률)?

## malloc vs calloc

- malloc: 메모리 주소만 줌
- calloc: 집 세워 주고 빈 땅을 0으로 밀어 줌 → 쓰레기값을 밀어 줌
