---
title: 핀토스 알람 클락 구현
category: til
author: jungler00
tags: OS, 핀토스, 인터럽트
created: 4 tue
---
## 수정할 곳

1. `devices/timer.c`
   - 타이머 인터럽트에서 깨어날 스레드 찾기
   - 슬립 시간 예외 처리 (0 이하)
2. `threads/thread.c`
   - 슬립 리스트 생성, 깨울 시각 순으로 정렬
   - 깨어난 스레드를 block → unblock 해서 ready_list에 추가

## 흐름

```
① timer_sleep(ticks)    깨어날 시각 계산 · sleep_list에 정렬 삽입
② thread_block()        현재 스레드를 BLOCKED 상태로 전환
③ timer_interrupt()     틱 증가 → 기상 시각이 된 스레드 확인
④ thread_unblock(t)     READY 상태로 바꾸고 ready_list에 등록
```

## timer_sleep

```c
void
timer_sleep (int64_t ticks) {
    struct thread *current = thread_current ();
    int64_t start = timer_ticks ();          // 시작 시점의 타이머 틱
    ASSERT (intr_get_level () == INTR_ON);

    if (ticks <= 0)
        return;

    enum intr_level old_level = intr_disable ();  // 기존 인터럽트 상태 보관하며 끄기

    current->wakeup_tick = start + ticks;         // 깨어날 시각
    list_insert_ordered (&sleep_list, &current->elem, wakeup_tick_less, NULL);
    thread_block ();                              // 스케줄러로 제어가 넘어감

    intr_set_level (old_level);                   // 원래 인터럽트 상태 복원
}
```

## 왜 리스트에 넣기 전에 인터럽트를 꺼야 하나

`timer_sleep()`과 `timer_interrupt()`가 같은 `sleep_list`를 쓴다.

- `timer_sleep()`은 잠들 스레드를 리스트에 넣음
- `timer_interrupt()`는 리스트를 확인해서 깨어날 스레드를 꺼냄

인터럽트가 켜진 채로 진행하면:

1. A 스레드가 `sleep_list`에 들어감
2. 그런데 A는 아직 `THREAD_RUNNING` 상태
3. 이때 타이머 인터럽트가 발생하면 A를 깨우려고 할 수 있음
4. A는 아직 잠들지 않았으므로 `thread_unblock()`에서 문제가 생김
