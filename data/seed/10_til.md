---
title: C - 포인터, 배열, 구조체
category: til
author: jungler00
tags: C, 포인터, 구조체
created: 6 fri
---
## 포인터

```c
int a = 10;
int *p = &a;  // p라는 포인터 변수를 만들고, p에 a의 주소 저장 → *p == 10
```

함수 안에서 원본 `a` 자체를 바꾸려면 `a`의 값이 아니라 `a`가 있는 주소를 알려 줘야 한다.

```c
void change(int *x) {
    *x = 100;   // 3. x가 가리키는 곳의 값을 바꿈
}

int main(void) {
    int a = 10;   // 1. a의 주소
    change(&a);   // 2. a의 주소가 x에 들어감
}
```

값만 쓰면 복사본을 다루고, 주소를 넘기면 원본이 있는 메모리에 접근할 수 있다.

## 배열과 포인터

```c
int arr[3] = {10, 20, 30};

// C에서는 arr 자체가 배열의 첫 번째 요소를 가리키는 주소처럼 동작
arr == &arr[0]
arr[0] == *arr
arr[1] == *(arr + 1)
```

```c
cur->item   // cur이 가리키는 노드의 item
cur->next   // cur이 가리키는 노드의 next
ll->head    // ll이 가리키는 LinkedList의 head
```

## 구조체

관련된 여러 값을 하나로 묶고 싶을 때 `struct`를 사용한다.

```c
struct Student {
    char name[20];
    int age;
    int score;
};

struct Student s1;   // 실제 변수 생성
s1.age = 24;         // 값을 넣을 때
```

## 문자열 멤버

```c
struct Book {
    char title[30];
    int price;
};

struct Book b1;
b1.title = "C Programming";          // X: 이미 만들어진 배열에 통째로 = 대입 불가능
char title[30] = "C Programming";    // O: 배열을 만들 때 초기화하는 건 가능
strcpy(b1.title, "C Programming");   // O: 문자열의 문자들을 배열 안으로 복사
```

`char title[30]`은 문자 하나가 아니라 char 30개짜리 배열이다.

## 구조체 포인터

```c
struct Book *p = &b1;   // p == &b1

(*p).price   // p가 가리키는 구조체로 가서 price 멤버에 접근 == b1.price == p->price
*p.price     // '.' 연산을 먼저 보기 때문에 *(p.price)가 됨 → 의도와 다름
```
