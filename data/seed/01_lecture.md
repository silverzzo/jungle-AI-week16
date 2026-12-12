---
title: 알고리즘 기초 특강 - Recursion
category: lecture
author: jungler00
tags: 알고리즘, 재귀, 파이썬
created: 8 tue
event: 8 tue
---
연사: 서재귀 (정글 코치)

## 추상화

- 프로그래밍 언어의 기본 요소: Primitive expressions, Means of combination, Means of abstraction
- 추상화: 내부 동작을 매번 신경 쓰지 않고 기능을 하나의 이름으로 묶어 쓰는 것. 함수가 대표적이고, 재사용성이 높아진다
- 함수 평가 순서
  - Applicative order: 인자를 먼저 계산한 뒤 함수 실행 (`square(5+1)` → `square(6)`)
  - Normal order: 인자를 계산하지 않고 펼친 뒤 값이 필요할 때 계산 (`(5+1)*(5+1)`)

## Iteration과 Recursion

```py
def nsum(n):              # 반복
    total = 0             # 반복문 밖에서 한 번만 초기화
    for i in range(n + 1):
        total += i
    return total

def nsum(n):              # 재귀
    if n == 0:            # base case
        return 0
    return n + nsum(n - 1)
```

base case가 없으면 끝없이 호출하다가 `RecursionError`가 난다.

## Tail Recursion

```py
def sum_iter(n, total):
    if n == 0:
        return total
    return sum_iter(n - 1, total + n)
```

일반 재귀는 `5 + (4 + (3 + ...))`처럼 계산을 남겨 두고 내려가고, 꼬리 재귀는 지금까지의 결과를 인자로 들고 내려간다. 단, Python은 tail call optimization을 하지 않는다.

## 거듭제곱과 Fast Exponentiation

```py
def fast_expt(b, n):
    if n == 0:
        return 1
    if n % 2 == 0:
        return square(fast_expt(b, n // 2))   # 짝수면 문제를 절반으로
    return b * fast_expt(b, n - 1)
```

## Tree Recursion

피보나치처럼 한 호출이 여러 갈래로 나뉜다. 비효율의 원인은 함수가 두 개라서가 아니라 **같은 하위 문제(fib(3) 등)를 중복 계산**하기 때문이다. 상태를 들고 한 방향으로 진행하면 중복이 사라진다.

## Counting Change

금액 4를 동전 [1, 2, 3]으로 만드는 방법은 4가지. 첫 동전을 **쓰지 않는 경우 + 쓰는 경우**로 나눈다.

```py
count_change(amount, coins[1:]) + count_change(amount - coins[0], coins)
```

## 재귀 문제를 푸는 순서

1. 이 문제를 자기 자신보다 작은 같은 문제로 표현할 수 있는가?
2. 언제 멈출 것인가? (base case)
3. 더 작은 입력으로 자기 자신을 호출
4. 작은 문제의 답을 합쳐 현재 답을 만든다
