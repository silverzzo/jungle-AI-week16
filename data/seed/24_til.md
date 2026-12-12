---
title: 미니 리액트 전체 구조
category: til
author: jungler00
tags: 프론트엔드, React, VirtualDOM, Hook
created: 3 mon
---
## 세 가지 역할

### ① FunctionComponent — 컴포넌트의 실행과 생명주기 관리

- 컴포넌트 함수 실행
- Hook 저장 공간 관리
- mount / update
- 렌더링 이후 Effect 실행

### ② Hooks — 상태와 렌더링 과정에서 필요한 기능

- `useState`: 상태 저장 및 변경
- `useEffect`: 부수 효과 관리
- `useMemo`: 계산 결과 재사용

### ③ Phase 1 · Virtual DOM — 실제 DOM을 효율적으로 변경

- VNode 생성
- `createDom`
- `diff`
- `applyPatches`

## 세 영역을 연결하는 핵심

- `FunctionComponent`는 Hook이 사용할 상태 저장 공간을 제공한다.
- `Hooks`는 현재 어떤 컴포넌트가 실행 중인지 파악하고, 그 컴포넌트의 상태를 사용한다.
- 상태가 변경되면 `FunctionComponent.update()`를 호출한다.
- `update()`는 Phase 1의 Virtual DOM 시스템으로 실제 DOM을 변경한다.

즉, Phase 2는 Phase 1의 렌더링 시스템 위에 상태 관리와 컴포넌트 생명주기를 추가한 구조다.
