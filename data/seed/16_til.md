---
title: 프로세스·스레드와 malloc, calloc, realloc
category: til
author: jungler00
tags: OS, 프로세스, 스레드, 메모리
created: 5 sat
---
## 프로세스

- 실행 중에 있는 프로그램. 스케줄링의 대상이 되는 작업
- 프로세스 내부에는 최소 하나의 스레드를 가짐. 실제로는 스레드 단위로 스케줄링함
- 하드디스크의 프로그램 실행 → 메모리 할당 → 할당된 메모리 공간으로 바이너리 코드가 올라감 ⇒ 이 순간부터 프로세스

## 프로세스의 메모리 구조

```
코드   : 소스코드
데이터 : 전역 변수, static 변수
↓ 힙   : 동적 할당을 위한 메모리 영역
↑ 스택 : 지역 변수, 파라미터
```

## 프로세스 스케줄링과 상태 변화

동시에 실행을 필요로 하는 여러 프로세스가 있을 때, 스케줄링 알고리즘으로 CPU를 할당할 순서와 방법을 결정한다.

- new → ready: 생성 시 Ready Queue에 올라감 (OS 커널에 존재)
- ready → running: 스케줄링 알고리즘에 따라 CPU 할당
- running → ready: Ready Queue의 B가 실행 중인 A보다 우선순위가 높으면
  - 선점형(preemptive): A를 강제로 중단해 ready로 돌리고 B에게 CPU 할당
  - 비선점형(non-preemptive): A가 CPU를 반납하거나 종료될 때까지 B는 대기
- running → blocked: I/O 이벤트 발생
- blocked → ready: I/O 종료
- running → terminate: 종료

ready, blocked 상태에는 여러 프로세스가 있을 수 있지만, 싱글 코어 CPU에서 running 상태는 단 하나다.

## 스레드

- 프로세스 내부 작업의 흐름, 단위. 한 프로세스에 적어도 하나 존재
- 여러 개면 멀티 스레드: 각 스레드끼리 프로세스의 일정 메모리 영역을 공유
- **같은 프로세스 내부의 스레드 간 컨텍스트 스위칭이 프로세스끼리의 컨텍스트 스위칭보다 빠르다** → 상대적으로 바꿔야 할 메모리 영역이 적기 때문

## 동적 할당 (`<stdlib.h>`)

메모리 낭비나 메모리 공간 부족으로 인한 번거로움을 해결한다.

### malloc — `void *malloc(size_t size);`

- 배열은 한 번 선언하면 크기를 바꿀 수 없어 넉넉하게 잡게 됨 → 비효율. 이를 개선
- 할당받을 메모리 크기를 인자로 받음
- `void *`를 리턴하는 이유: 무엇을 저장할지(자료형) 모르기 때문. 모든 자료형용 malloc을 만들 수 없으니 어떤 타입으로든 바꿀 수 있는 `void *`를 돌려준다
- `int *arr = (int *)malloc(sizeof(int) * n);` — 왼쪽 포인터 타입 == 캐스팅한 타입
- 크기를 바꾸려면 free 후 다시 할당하거나 realloc 사용
- 할당 실패 시 NULL

### calloc — `void *calloc(size_t num, size_t size);`

- 데이터형 단위로 할당 (malloc은 바이트 단위)
- 할당된 메모리를 0으로 초기화하고 첫 바이트의 포인터를 리턴
- 실패하거나 크기가 0이면 NULL
- `int *arr = (int *)calloc(num, sizeof(int));` — 첫 인자는 요소 개수, 둘째는 요소 크기

### realloc — `void *realloc(void *ptr, size_t size);`

- malloc/calloc으로 잡은 메모리의 크기를 free 없이 바꿀 수 있음 (확장 또는 새로 할당)
- 성공하면 주소 반환, 실패하면 NULL → **무조건 NULL 체크**
- `arr = (int *)realloc(arr, sizeof(int) * n);`

## 꼭 free

- 동적으로 생성한 메모리는 사용이 끝나면 free 해야 한다
- 해제하지 않으면 그 메모리를 다른 곳에서 사용할 수 없게 됨 → 메모리 누수
