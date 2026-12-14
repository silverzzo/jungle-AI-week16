"""Gemini 채팅 모델 호출 (D0-2). 임베딩(rag/embedding.py)과 같은 클라이언트·키를 쓴다.
테스트는 generate_json 하나만 가짜로 바꾸면 API 없이 돌아간다."""
import json

from rag.embedding import client

CHAT_MODEL = "gemini-3.8-flash"


def generate_json(system, prompt, schema):
    """JSON Schema(dict)에 맞는 JSON 하나를 받아 dict로 돌려준다.
    response_json_schema로 형식을 강제하므로, 필드가 빠지거나 문장으로 답하는 경우를 SDK 쪽에서 막는다 (D19)."""
    from google.genai import types
    result = client().models.generate_content(
        model=CHAT_MODEL,
        contents=prompt,
        config=types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_json_schema=schema,
        ),
    )
    return json.loads(result.text)
