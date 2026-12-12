---
title: 위상 정렬
category: til
author: jungler00
tags: 알고리즘, 그래프, 위상정렬
created: 7 tue
---
> 누가 먼저 처리되어야 하는가

## Kahn's algorithm

진입차수(in-degree) = 나를 가리키는 화살표 개수 = 내가 시작되기 전에 끝나야 하는 선행 작업 개수

```py
graph = [[] for _ in range(vertices)]
indegree = [0 for _ in range(vertices)]

for edge in edges:
    start, end = edge
    graph[start].append(end)  # start에서 나가는 화살표들의 도착지를 저장 (인접 리스트)
    indegree[end] += 1        # 화살표가 end로 들어올 때마다 1씩 증가
```

## 구현

```py
from collections import deque

def build_order(modules, dependencies):
    graph = [[] for _ in range(modules)]
    indegree = [0 for _ in range(modules)]

    # 1단계: 그래프 + 진입차수 완성
    for d in dependencies:
        start, end = d
        graph[start].append(end)
        indegree[end] += 1

    # 2단계: 진입차수 0인 정점 큐에 넣기
    queue = deque()
    for i in range(modules):
        if indegree[i] == 0:
            queue.append(i)

    result = []

    # 3단계: while queue
    while queue:
        current = queue.popleft()  # 정점 하나 꺼내기
        result.append(current)

        for next_node in graph[current]:
            indegree[next_node] -= 1

            if indegree[next_node] == 0:
                queue.append(next_node)

    if len(result) < modules:
        return []
    else:
        return result
```
