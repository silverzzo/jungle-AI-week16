"""Gemini 채팅 모델 호출 (D0-2). 임베딩(rag/embedding.py)과 같은 클라이언트·키를 쓴다.
테스트는 generate_json 하나만 가짜로 바꾸면 API 없이 돌아간다."""
import json

from rag.embedding import client

# D0-2 재검토 (2026-12-15): 3.8-flash(무료 하루 20번, 중앙값 66초) → 3.5-flash-lite(하루 500번, 1~5초).
# 같은 질문 세트에서 근거 부족 판단 31/31, 인용 17/18로 3.8(28/28, 16/17)과 같거나 나았다 (docs/rag-llm-judgment-eval.md)
CHAT_MODEL = "gemini-3.5-flash-lite"
# 기본 모델이 429(한도)·503(과부하)를 내면 같은 요청을 한 번 더 보낼 모델 (D19). flash-lite도 503이 난다(측정 중 1번).
# 질문 세트로 LLM 판단을 측정할 때는 None으로 두어 한 모델로만 잰다 (모델이 섞이면 결과를 비교할 수 없음).
FALLBACK_MODEL = "gemini-3.6-flash"
FALLBACK_CODES = {429, 503}


def _generate(model, system, prompt, schema):
    from google.genai import types
    result = client().models.generate_content(
        model=model,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema,
            # SDK 자체 재시도 끔(시도 1번): 과부하면 같은 모델을 기다리지 않고 바로 대체 모델로 넘어가게.
            # google-genai 3.9는 원래 재시도하지 않지만, 기본값이 바뀌어도 동작이 같도록 적어 둔다.
            http_options=types.HttpOptions(retry_options=types.HttpRetryOptions(attempts=1)),
        ),
    )
    return json.loads(result.text)


def generate_json(system, prompt, schema):
    """JSON Schema(dict)에 맞는 JSON 하나를 받아 (dict, 실제로 답한 모델)로 돌려준다.
    response_json_schema로 형식을 강제하므로, 필드가 빠지거나 문장으로 답하는 경우를 SDK 쪽에서 막는다 (D19).
    대체 모델까지 실패하면 그 오류를 그대로 올린다 → answer.call_gemini가 503/502로 바꾼다."""
    from google.genai import errors
    try:
        return _generate(CHAT_MODEL, system, prompt, schema), CHAT_MODEL
    except errors.APIError as e:
        if not FALLBACK_MODEL or e.code not in FALLBACK_CODES:
            raise
    return _generate(FALLBACK_MODEL, system, prompt, schema), FALLBACK_MODEL
