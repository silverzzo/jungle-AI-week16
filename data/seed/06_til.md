---
title: 이진트리 재귀로 풀기
category: til
author: jungler00
tags: 알고리즘, 트리, 재귀
created: 7 thu
---
## 문제를 볼 때 던지는 질문

1. 입력은 뭐지?
2. 출력은 뭐지?
3. 손으로 하면 어떤 순서로 풀지?
4. 반복되는 작업은 뭐지?
5. 지금 배운 자료구조/알고리즘 중 뭐랑 닮았지?

## 이진트리

1. 현재 트리에서 무엇을 해야 하는가
2. 왼쪽 서브트리에는 같은 작업을 어떻게 적용하는가
3. 오른쪽에는?
4. 언제 재귀를 멈추는지

ex) 트리의 노드 개수 구하기

```py
def count_nodes(root):
    if root is None:
        return 0
    return count_nodes(root.left) + count_nodes(root.right) + 1
```

**현재 노드의 문제를 풀기 위해 왼쪽 서브트리와 오른쪽 서브트리에 같은 함수를 다시 호출**

```py
def find_depth(root, target):
    if root is None:
        return -1

    if root.value == target:
        return 0

    left_result = find_depth(root.left, target)
    if left_result != -1:
        return left_result + 1

    right_result = find_depth(root.right, target)
    if right_result != -1:
        return right_result + 1

    return -1
```
