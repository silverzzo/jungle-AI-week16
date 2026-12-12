---
title: 우선순위 스케줄링 매뉴얼 정리
category: til
author: jungler00
tags: OS, 핀토스, 스케줄링, 동기화
created: 4 wed
---
현재 실행 중인 스레드보다 우선순위가 높은 스레드가 ready list에 추가되면 → 현재 스레드가 새 스레드에게 CPU를 양보한다.

## threads/thread.c — 스레드와 스케줄러

| 함수 | 알아야 하는 이유 |
|---|---|
| `thread_create()` | 새 스레드를 만들고 초기 우선순위 설정 |
| `thread_unblock()` | BLOCKED → READY |
| `thread_yield()` | 현재 스레드가 CPU를 양보 |
| `thread_block()` | 현재 스레드를 BLOCKED로 |
| `thread_current()` | 현재 실행 중인 스레드 |
| `thread_set_priority()` | 현재 스레드 우선순위 변경 |
| `thread_get_priority()` | 현재 스레드의 유효 우선순위 반환 |
| `schedule()` | 다음에 실행할 스레드를 정하는 흐름 |

높은 우선순위 스레드가 준비되면 현재 스레드가 양보하도록 연결한다. 단, `thread_unblock()`이 호출되는 모든 상황에서 무조건 yield해야 하는 건 아니다 (인터럽트 문맥 등).

`thread.h`의 구조체에는 기부 받기 전 원래 우선순위, 현재 기다리는 lock, 나에게 기부한 스레드 목록이 필요하다.

## threads/synch.c — 락, 세마포어, 조건 변수

| 함수 | 역할 | 확인할 내용 |
|---|---|---|
| `sema_down()` | 자원을 얻을 때까지 기다림 | 언제 BLOCKED가 되는가 |
| `sema_up()` | 증가시키고 대기자를 깨움 | 어떤 대기자를 먼저 깨울 것인가 |
| `lock_acquire()` | 락 획득 | 다른 스레드가 소유하면 어떻게 기다리나 |
| `lock_release()` | 락 해제 | 기부받은 우선순위를 언제 회수하나 |
| `cond_wait()` | 조건 충족까지 대기 | 대기 목록을 어떻게 관리하나 |
| `cond_signal()` | 대기자 하나를 깨움 | 최고 우선순위를 깨우는가 |

`sema_up()`을 볼 때 따라갈 질문 (`lock_release()`, `cond_signal()`도 같음):

1. 기다리는 스레드들은 어디에 저장되는가?
2. 어떤 조건에서 깨우는가?
3. 여러 개라면 누가 먼저 깨어나는가?
4. 깨어난 스레드보다 현재 스레드의 우선순위가 낮다면?

우선순위 기부는 lock에 대해서만 구현하지만, 우선순위에 따른 깨우기 순서는 세마포어와 조건 변수에서도 지켜야 한다.

## 인터럽트 관련 함수

| 함수 | 역할 |
|---|---|
| `intr_disable()` | 인터럽트를 끄고 기존 상태를 반환 |
| `intr_set_level()` | 지정한 상태로 복원 |
| `intr_context()` | 지금 인터럽트 문맥인지 확인 |

인터럽트를 끄는 것 ≠ CPU 양보. 비활성화는 특정 작업 중 인터럽트 처리를 막는 것이고, yield는 현재 스레드의 실행을 넘기는 것이다.

## 우선순위 기부 개념

- 기본 우선순위(original): 원래 우선순위
- 유효 우선순위(effective): 기부까지 반영한 현재 우선순위
- Multiple donation: 여러 스레드에게 기부받기
- Nested donation: 기부가 락 대기 사슬을 따라 전파

## 팀 분업에서 먼저 합의할 것

1. **우선순위 값을 어디서 읽을지**: 비교 함수가 `thread_get_priority()`를 쓸지 필드를 직접 읽을지. 기부가 들어오면 값이 달라지기 때문
2. **비교 함수 공유**: `thread_priority_less` 같은 같은 기준의 함수를 `thread.h`에 두고 같이 씀. 기준이 다르면 ready list와 대기 리스트 동작이 어긋남
3. **깨운 뒤 선점 확인**: `sema_up()`에서 깨운 스레드가 더 높으면 yield. 선점 함수 이름과 위치를 미리 정함
4. **구조체 필드**: 필드 추가는 한 사람이 먼저 올리고 나머지가 기다려야 충돌이 없음

## cond_wait / cond_signal 흐름

```c
// cond_wait
waiter.thread = thread_current ();
list_push_back (&cond->waiters, &waiter.elem);  // 상자를 조건 줄에 세움
lock_release (lock);                            // 다른 스레드가 들어오게 락을 풂
sema_down (&waiter.semaphore);                  // 상자 안 세마포어에서 잠듦
lock_acquire (lock);                            // 깨어나면 락을 다시 잡음

// cond_signal
e = list_min (&cond->waiters, cond_sema_priority_less, NULL);  // 최고 우선순위 상자
list_remove (e);
waiter = list_entry (e, struct semaphore_elem, elem);
sema_up (&waiter->semaphore);
```

조건 변수 줄에서 "누구를 깨울지" 정하고, 실제 깨우기는 세마포어가 한다. `cond_signal`은 신호만 보내므로, 보낸 쪽이 아직 락을 들고 있으면 깨어난 스레드는 `lock_acquire`에서 다시 잠든다. 보낸 쪽이 `lock_release`를 해야 진행된다.

## 전체 흐름

1. 자원을 기다리는 스레드는 `sema->waiters`, cond의 상자 세마포어, `sleep_list` 중 하나에 들어가 `thread_block`으로 잠든다
2. 깨우는 쪽은 줄에서 **최고 우선순위를 골라 빼내고** `thread_unblock`을 부른다
3. 깨워진 스레드는 `ready_list`에 정렬되어 들어가고, 현재 스레드보다 높으면 바로 양보받는다
4. CPU는 항상 `ready_list` 맨 앞 스레드가 받는다

→ 줄에 설 때는 순서 없이 세우고, 깨울 때 최고를 빼고, 깨워진 스레드는 ready 줄에서 우선순위 순으로 기다린다.
