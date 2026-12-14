"""Gemini 임베딩 호출 (D0-3). 다른 모듈은 이 파일의 함수만 쓰고 SDK를 직접 부르지 않는다.
그래서 테스트는 embed_documents 하나만 가짜로 바꾸면 API 없이 돌아간다."""
import os

import numpy as np
from dotenv import load_dotenv

EMBED_MODEL = "gemini-embedding-001"
EMBED_DIM = 3072                              # D0-3: 기본값으로 시작, 검색 테스트 후 768과 비교
MODEL_TAG = f"{EMBED_MODEL}/{EMBED_DIM}"      # chunks.model 값. 다른 모델·차원 벡터와 섞지 않는 표시

_client = None


def client():
    """처음 쓸 때 만든다: import만으로 키가 없다고 실패하지 않게 (테스트·시드는 키 없이 돈다)."""
    global _client
    if _client is None:
        from google import genai
        load_dotenv()
        _client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    return _client


def embed_documents(texts):
    """chunk 텍스트 목록 → (개수, EMBED_DIM) float32 배열. 한 번의 요청으로 보낸다.
    task_type: 문서는 RETRIEVAL_DOCUMENT, 검색어는 Day 3에 RETRIEVAL_QUERY로 구분해 품질을 올린다."""
    from google.genai import types
    # shortcut: 한 요청에 보낼 수 있는 개수 제한은 확인하지 않음. 노트 하나의 chunk(최대 수십 개)만 보내므로 괜찮다
    result = client().models.embed_content(
        model=EMBED_MODEL,
        contents=list(texts),
        config=types.EmbedContentConfig(task_type="RETRIEVAL_DOCUMENT", output_dimensionality=EMBED_DIM),
    )
    return np.array([e.values for e in result.embeddings], dtype=np.float32)


def embed_query(text):
    """검색어 하나 → (EMBED_DIM,) float32. 문서와 다른 task_type(RETRIEVAL_QUERY)을 써야 질문↔문서 매칭이 좋아진다."""
    from google.genai import types
    result = client().models.embed_content(
        model=EMBED_MODEL,
        contents=[text],
        config=types.EmbedContentConfig(task_type="RETRIEVAL_QUERY", output_dimensionality=EMBED_DIM),
    )
    return np.array(result.embeddings[0].values, dtype=np.float32)
