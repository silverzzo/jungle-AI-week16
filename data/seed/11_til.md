---
title: 이중포인터와 double free
category: til
author: jungler00
tags: C, 포인터, 연결리스트, 메모리
created: 6 sun
---
## 이중포인터

```c
int a = 10;
int *p = &a;
int **pp = &p;

pp   == &p   // p의 주소
*pp  == p
**pp == a    // p가 가리키는 값 == 10
```

## 연결 리스트에서의 이중포인터

`ListNode *head;`

- head → 첫 번째 노드의 주소를 저장하는 포인터 변수
- head의 타입 → `ListNode *`
- head의 주소 → `ListNode **`
- ∴ `ptrHead` = head 변수의 주소, `*ptrHead` = head

ex) 함수에서 head 자체를 바꾸고 싶다면 (리스트 뒤집기)

```
head                 새로운 head
 ↓                    ↓
10 -> 20 -> 30       30 -> 20 -> 10
```

→ `next`들만 바꾸는 게 아니라 **head라는 포인터 변수에 저장된 주소 자체도 10의 주소 → 30의 주소로 바뀌어야 함.**

**원본 변수를 함수 안에서 바꾸려면 그 변수의 주소를 넘긴다.**

## double free error

참고: OWASP "Doubly freeing memory"

**같은 메모리 주소를 `free()`로 두 번 이상 해제하는 오류**

```c
int *p = malloc(sizeof(int));
free(p);
free(p);   // 문제 발생
```

첫 번째 `free(p)`에서 이미 해당 메모리는 해제됐는데, 두 번째로 또 같은 주소를 해제하려고 해서 문제가 생긴다.

## 왜 위험한가

`free()`는 단순히 "이 메모리 이제 안 써요"라고 표시만 하는 게 아니라, **메모리 관리자 내부의 힙 구조를 갱신**한다. 이미 해제된 메모리를 또 해제하면 힙 관리 정보가 꼬일 수 있다.

- 프로그램이 바로 종료될 수 있음
- 메모리 구조가 망가질 수 있음
- 다른 메모리 영역이 잘못 수정될 수 있음
- 심한 경우 공격자가 이를 악용해서 프로그램 실행 흐름을 바꿀 수도 있음

## 흔한 원인

1. 같은 포인터를 두 번 free
2. 같은 메모리를 여러 포인터가 가리키고 있는데 둘 다 free

```c
int *p = malloc(sizeof(int));
int *q = p;
free(p);
free(q);   // 같은 메모리 주소를 또 free
```

`p`와 `q`는 다른 포인터 변수지만 **같은 메모리를 가리키고 있기 때문에** 두 번째 `free(q)`도 더블 프리다. 연결 리스트 문제에서 자주 나온다.

```
ll->head --------┐
                 v
                 1 -> 2 -> 3
                 ^
frontList->head -┘
```

`ll->head`와 `frontList->head`가 같은 노드를 가리키는데 `freeList(ll); freeList(frontList);`를 하면 같은 노드들이 두 번 해제된다. 실제로 본 에러: `free(): double free detected in tcache 2`

3. **"누가 이 메모리를 해제해야 하는지" 책임이 애매한 경우** — 함수 A와 B가 둘 다 해제해 버리면 더블 프리. 그래서 C에서는 **메모리 소유권을 명확히 하는 것**이 중요하다.

## 방지 방법

1. 한 번 할당한 메모리는 한 번만 해제
2. `free()` 후 포인터를 `NULL`로 — `free(NULL)`은 안전하게 처리된다

```c
if (p != NULL) {
    free(p);
    p = NULL;
}
```

3. 누가 free할지 명확하게 정하기 (이 노드는 listA가 소유 → listA만 free, listB는 참조만)

## frontBackSplitLinkedList()에 적용

`resultFrontList->head = ll->head;`는 노드를 복사한 게 아니라 같은 노드를 가리키게 한 것이다. 그래서 마지막에 `ll->head = NULL;`로 원본 리스트가 더 이상 그 노드들을 소유하지 않게 만들었다. 사실상 "이 노드들은 이제 resultFrontList/resultBackList가 관리한다"고 소유권을 넘긴 것.

## 요약

> **포인터 변수가 여러 개여도 같은 주소를 가리키면, 실제 메모리는 하나이므로 `free()`도 한 번만 해야 한다.**
