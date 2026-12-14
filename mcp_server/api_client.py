import math
import os

import httpx


class BoardError(Exception):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def make_client():
    url = os.getenv("BOARD_API_URL", "http://127.0.0.1:5001")
    timeout = float(os.getenv("BOARD_API_TIMEOUT", "5"))
    if not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("BOARD_API_TIMEOUT은 양수여야 합니다.")
    return httpx.AsyncClient(base_url=url, timeout=timeout, trust_env=False)


async def fetch_post(client, post_id):
    try:
        response = await client.get(f"/api/posts/{post_id}")
    except httpx.TimeoutException as exc:
        raise BoardError("API_TIMEOUT", "게시판 응답 시간이 초과되었습니다.") from exc
    except httpx.RequestError as exc:
        raise BoardError("API_CONNECTION_ERROR", "게시판 서버와 통신할 수 없습니다.") from exc

    if response.status_code == 404:
        raise BoardError("POST_NOT_FOUND", "게시글을 찾을 수 없습니다.")
    if response.status_code == 503:
        raise BoardError("DATABASE_ERROR", "게시판 데이터베이스 작업에 실패했습니다.")
    if response.status_code != 200:
        raise BoardError("API_ERROR", "게시판 요청에 실패했습니다.")
    try:
        return response.json()
    except ValueError as exc:
        raise BoardError("INVALID_RESPONSE", "게시판 응답이 JSON 형식이 아닙니다.") from exc
