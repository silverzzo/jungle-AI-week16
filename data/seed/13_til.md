---
title: gdb 사용법
category: til
author: jungler00
tags: C, 디버깅, gdb
created: 5 tue
---
## gdb란

- GNU Debugger의 줄임말. Unix 계열 시스템에서 동작하는 디버거
- GUI 없음 → CLI 사용
- embedded 실행 환경에서 디버깅하기 위해 gdb를 사용해야 하는 경우가 많음

## 주요 명령어

- `b / break <줄 번호>`: 해당 줄에 중단점 설정
  - `break <함수>`: 함수 시작 지점에 중단점
  - `break <함수>:<줄 번호>`: 함수 내부 해당 줄에 중단점
- `r / run`: 프로그램 실행
- `n / next`: 다음 코드 한 줄씩 실행
- `info breakpoints`: 현재 설정된 중단점 목록
- `delete <번호>`: 해당 번호 중단점 삭제
- `list <첫 줄>, <끝 줄>`: 그 사이 소스코드 조회 (크로스 컴파일 시 host의 source 파일을 target으로 옮겨야 조회 가능)
- `info source`: 현재 참조하는 소스 코드 경로
- `info locals`: 현재 프레임의 지역 변수명·값
- `info args`: 현재 프레임(호출된 함수)의 인자명·값
- `print <변수명>` / `p`: 변수 값 조회. 포인터면 `print *<변수명>`으로 역참조
- `set args <인자>`: 실행 시 인자 전달
- `q / quit`: 종료

```
gcc -g -o my_program my_program.c   # 디버깅 가능하게 컴파일
gdb ./my_program                    # GDB 실행
(gdb) break main                    # main 함수에서 중단
(gdb) run
(gdb) next
(gdb) print variable_name
(gdb) continue                      # 다음 중단점까지 실행
(gdb) quit
```

## 실제로 segfault 위치 찾기

```
(gdb) r
...
Program received signal SIGSEGV, Segmentation fault.
screen_render (s=0x7fffffffddd0) at challenges/01_use_after_free/bug.c:124
124             w->vtbl->render(w);
```

```
(gdb) bt
#0  screen_render (s=0x7fffffffddd0) at challenges/01_use_after_free/bug.c:124
#1  0x00005555555556b8 in main () at challenges/01_use_after_free/bug.c:167
```

`main()` → `screen_render()` → `w->vtbl->render(w)` ← 여기서 터짐 (use-after-free)

## 저수준 명령어

| 명령어 | 예시 | 설명 |
|---|---|---|
| `b` | `b *main`, `b *0x주소`, `b +2` | 함수/메모리 주소/현재 행에서 2줄 뒤에 중단점 |
| `c` | `c` | 다시 진행 |
| `si` | step into | 함수 내부까지 들어감 |
| `ni` | next instruction | 다음 행으로 이동 |
| `disass` | `disass main` | 함수의 어셈블리 코드 |
| `x` | `x/10x $rip`, `x/s 0x1234`, `x/10i $rip` | 메모리 값을 원하는 형식(o/x/u/t/f/a/i/c/s, 크기 g/w)으로 조회 |
| `tele` | `tele` | 메모리가 참조하는 주소를 재귀적으로 따라가며 표시 |
| `vmmap` | `vmmap` | 가상 메모리 레이아웃 |
| `info` | `info b`, `info locals`, `info variables` | 중단점 / 지역 변수 / 전역 변수 |
| `finish` | `finish` | si로 들어온 함수를 수행하고 빠져나옴 |
| `return` | `return` | 함수를 수행하지 않고 빠져나옴 |
| `jump` | `jump *0x주소` | 해당 주소로 점프해 수행 |
