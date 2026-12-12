---
title: 핀토스 프로젝트1 개념 정리 (스레드, 동기화, 스케줄링)
category: til
author: jungler00
tags: OS, 핀토스, 동기화, 스케줄링
created: 4 mon
---
## 학습 목표

1. **Race condition을 해결하는 동기화 도구의 의미 체득** — 세마포어, 락, 조건 변수를 "쓸 줄 아는 것"이 아니라 왜 이 도구가 race condition을 막는지 설명할 수 있는 것
2. **MLFQS를 통한 스케줄러 설계 원리 이해** — 공식 암기가 아니라 스케줄러가 "지금까지 얼마나 CPU를 썼는지"를 보고 우선순위를 조정하는 이유

다섯 키워드는 하나의 질문으로 이어진다.

> **스레드를 언제 멈추고, 언제 깨우고, 누구에게 CPU를 줄 것인가?**

## threads

- 스레드는 독립된 실행 흐름. Pintos에서는 `struct thread`(TCB)와 커널 스택이 한 4KB 페이지에 함께 있다 → 스택이 깊어지면 TCB가 조용히 깨짐
- 컨텍스트 스위치 흐름: `thread_yield()` / `thread_block()` → `schedule()` → `switch_threads()` → 다음 스레드 복귀
- ready_list 관리: `thread_unblock()`이 ready_list에 넣고, `next_thread_to_run()`이 꺼냄

## 인터럽트

- 현재 프로그램을 일시적으로 중단시키고 다른 루틴을 시작하게 하는, 외부 장치나 내부 이벤트가 프로세서에 보내는 신호. 명령어 흐름과 상관없는 비동기적 사건
- 인터럽트 서비스 루틴 / 인터럽트 벡터: 인터럽트를 처리하는 루틴
- `intr_disable()` / `intr_enable()`로 임계 구역 보호. 인터럽트 핸들러 안에서는 sleep과 락 획득 불가. 선점은 인터럽트 리턴 직전에 처리

## Race condition과 동기화

두 개 이상의 실행 흐름이 공유 자원을 동시에 읽거나 쓸 때, 접근 순서에 따라 결과가 달라지는 상황.

- 문제점: 예측 불가능(A가 수정한 결과를 B가 덮어씀), 일관성 손실, 디버깅 어려움, 무분별한 락 사용 시 대기 시간으로 성능 저하
- 제어 문제
  1. 상호 배제: 한 프로세스가 공용 데이터를 쓰는 동안 다른 프로세스가 못 쓰게 막기
  2. 교착 상태(Deadlock): 각자 자원 하나를 쥔 채 상대 자원을 기다리며 둘 다 진행하지 못함
  3. 기아 상태: 특정 프로세스가 계속 자원을 못 받아 진행하지 못함 → 해결책: 에이징
- 동기화 도구
  - **Semaphore**: 카운터 + 대기 리스트. `sema_down`은 카운터가 0이면 블록, `sema_up`은 카운터를 올리고 대기자 하나를 깨움. 여러 스레드를 들여보낼 수 있음
  - **Lock**: 값이 0 또는 1인 세마포어에 holder(소유자)를 더한 것. 한 번에 하나만 임계 구역에 들어감
  - **Condition variable**: 조건이 참이 될 때까지 기다림. 락과 함께 쓰며, Pintos에서는 waiter마다 세마포어를 하나씩 둠

## priority scheduling과 priority inversion

- `ready_list`를 우선순위 순으로 유지하고, 더 높은 우선순위가 생기면 CPU를 넘겨줌. 세마포어·condvar의 waiter도 우선순위 순으로 깨움
- 우선순위 역전: H가 L이 가진 락을 기다리는데, M이 L보다 먼저 CPU를 차지해 L이 락을 못 놓음 → H가 M 때문에 기다림
- 해결: **priority donation** — H가 L에게 우선순위를 빌려주고, L이 락을 놓으면 되돌림

## MLFQS

- 4.4BSD 방식. `nice`, `recent_cpu`, `load_avg`로 우선순위를 계산해 주기적으로 갱신
- CPU를 많이 쓴 스레드는 우선순위를 낮춘다 (독점 방지)
- `recent_cpu`는 시간이 지나면 감쇠 → 과거보다 최근 사용량을 더 반영
- `nice`는 양보 정도. 클수록 우선순위가 낮아짐

## 과제 문서가 강조하는 원칙

- 모든 동기화를 `intr_disable()`로 해결하지 않기. 세마포어·락·조건 변수 우선
- 인터럽트 끄는 범위는 최소로 (타이머 틱을 놓치지 않도록)
- busy-wait 금지: 반복문에서 `thread_yield()`를 계속 호출하는 방식은 감점
- 스택은 4KB 미만: 큰 배열은 `palloc`이나 `malloc`
- 테스트 이름을 보고 동작을 바꾸는 코드는 0점
- 제출 전 디버깅 코드는 주석 처리가 아니라 삭제

## 구현 순서

1. 코드 읽기: `schedule()`에 breakpoint를 걸고 GDB로 따라가기, `synch.c`·`timer.c`·`thread.c` 훑기
2. Alarm clock: busy-wait 제거, `sleep_list`에 넣고 block, 타이머 인터럽트에서 만료된 스레드 unblock
3. Priority scheduling: ready_list 정렬, 선점, waiter 우선순위 순 깨우기
4. Priority donation (가장 어려움): `lock->holder`, `donations` 리스트, `waiting_lock` 설계, 중첩 전파, release 시 해당 락의 donation만 제거
5. MLFQS: 17.14 고정소수점, 갱신 주기(매 틱, 4틱마다, 1초마다)

## 자기 점검 질문

1. 카운터가 0인 세마포어에서 `sema_down`을 호출하면?
2. 락은 세마포어와 무엇이 다르고, 왜 holder가 필요한가?
3. condvar를 `while`문으로 조건을 다시 확인하며 기다리는 이유는?
4. priority inversion은 어떤 순서로 발생하나? 중간 우선순위 스레드가 등장하는 이유는?
5. MLFQS에서 `recent_cpu`가 시간에 따라 감쇠하는 이유는?
