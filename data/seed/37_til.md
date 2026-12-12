---
title: mini GPT 구현 셀프 체크 정리
category: til
author: jungler00
tags: AI, LLM, GPT, 어텐션
created: 1 tue
---
## 사전 학습과 미세 튜닝

- 사전 학습: 레이블 없는 대규모 데이터로 다음 토큰 예측
- 미세 튜닝: 레이블 있는 데이터로 파운데이션 모델의 출력만 분류용으로 바꾸고 가중치를 조금 더 학습
- 레이블 없이 사전 학습이 되는 이유: 입력을 한 칸 밀면 다음 토큰이 정답이 됨 (자기 지도 학습). 미래 토큰을 못 보게 하는 건 causal mask
- BERT(인코더)는 마스킹된 빈칸을 앞뒤 모두 보고 채움(양방향). GPT(디코더)는 앞쪽만 보고 다음 토큰을 생성
- GPT가 긴 문장을 만드는 법: 예측한 토큰을 입력 끝에 붙여 다시 넣기를 반복 (자기 회귀)

## 토크나이저 (BPE)

- byte token은 byte 하나, 학습 전부터 존재. merge token은 자주 붙어 나온 pair를 합친 byte 묶음, 학습 과정에서 순서대로 생김
- 한글 한 글자(3 byte)가 복원되는 이유: decode가 모든 token을 byte로 펼쳐 이어 붙인 뒤 마지막에 한 번만 UTF-8로 바꿈. token 경계가 글자 중간을 자를 수 있어서 token마다 바꾸면 깨짐
- 학습 한 번 반복: 이웃 pair 빈도를 세고, 가장 많은 짝을 새 토큰으로 등록하고 merges에 순서를 기록 (encode 때 같은 순서로 다시 병합하려고). 어휘 크기에 도달하거나 2번 이상 나온 짝이 없으면 멈춤

## 데이터셋과 임베딩

- target은 input을 한 칸 민 것 → 샘플 하나로 길이 T만큼의 다음 토큰 예측을 한꺼번에 학습
- stride가 max_length보다 작을수록 샘플 수가 늘고 겹침이 많아짐 (token 10개, max_length 4일 때 stride 4는 2개, stride 1은 6개)
- token embedding은 어떤 토큰인지, position embedding은 몇 번째 위치인지. 둘을 더해 (B, T, C)

## 어텐션

- score(i, j) = i번째 query와 j번째 key의 내적. 클수록 i의 출력에 j의 value가 많이 섞임
- `sqrt(head_dim)`으로 나누는 이유: 차원이 크면 내적이 커져 softmax가 한 칸에 몰리고 기울기가 0에 가까워짐
- causal mask는 미래(j > i)만 가림 (`triu(diagonal=1)`). 대각선까지 가리면 첫 행이 전부 -inf → NaN
- multi-head: (B, H, T, D)로 넣으면 B×H개 attention이 한 번에 계산됨. head마다 다른 기준의 관계를 보고, 이어 붙인 뒤 out_proj로 합침
- 미래 토큰을 바꿔도 과거 출력이 그대로인지 검증 → causal mask가 제대로 동작한다는 보장
- transpose는 stride만 바꾸고 view는 연속 메모리가 필요 → 합치기 전에 `contiguous()`

## 블록과 학습

- LayerNorm은 토큰 하나의 C개 값으로 평균·분산 (`dim=-1`). batch 크기와 무관 (BatchNorm과 차이)
- attention은 토큰 사이 정보를 섞고, FeedForward는 각 토큰을 독립적으로 4C로 확장 → GELU → 축소
- residual은 원소별 덧셈이라 shape이 같아야 하고, 블록 입출력이 (B, T, C)라 여러 개를 쌓을 수 있음
- out_head의 logits (B, T, V)는 각 어휘가 다음 토큰일 점수 (확률 아님)
- position index는 `device=in_idx.device`로 만들어야 GPU에서 device 불일치 에러가 안 남
- 학습 전 loss ≈ `ln(vocab_size)`: 모든 어휘가 1/V 확률이라 `-ln(1/V)`
- tiny-batch overfit (실측 5.718 → 0.003): loss → backward → step 사슬이 이어졌다는 것만 확인. 일반화는 validation loss로 봐야 함

## 분류 미세 튜닝

- 마지막 non-pad token을 쓰는 이유: causal 모델에서 그 위치만 문장 전체를 봄. `[:, -1]`이면 짧은 문장은 pad가 선택됨
- out_head를 `Linear(C, 2)`로 바꾸고, 새 head와 마지막 block, final_norm만 학습 (적은 데이터로 사전 학습 지식을 망가뜨리지 않으려고)
- 사전 학습 loss는 모든 위치에서 다음 토큰, 분류 loss는 문장마다 위치 하나로 2개 class
