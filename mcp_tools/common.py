"""tool 공통 처리 (D20). 모든 tool 호출이 run()을 지나가므로 입력 검증·오류 모양·호출 로그가 한 곳에 있다.

입구는 둘이다 (D18): Agent가 함수로 직접 부르는 것(caller="agent")과 MCP 서버(caller="mcp").
어느 입구든 같은 run()을 거치므로 같은 인자에 같은 결과·같은 로그가 나온다.
"""
import inspect
import json
import re
import time
from pathlib import Path

from services.notes import ServiceError, invalid, now

LOG_PATH = Path(__file__).resolve().parent.parent / "logs" / "tool_calls.jsonl"
CLIP = 100                 # D20: 로그에 남길 문자열 최대 길이
SQLITE_MAX_INT = 2**63 - 1  # 이보다 크면 sqlite3가 OverflowError를 낸다


def to_note_id(value, field="id"):
    """D4: 뜻이 분명한 값만 정수로 바꾼다. 12, "12", 12.0 → 12 / True, "12abc", 12.5, 0 이하 → 거절.
    bool을 먼저 거르는 이유: 파이썬에서 True는 int라서 그냥 두면 1번 노트가 된다."""
    n = None
    if isinstance(value, bool):
        pass
    elif isinstance(value, int):
        n = value
    elif isinstance(value, float) and value.is_integer():
        n = int(value)
    elif isinstance(value, str) and re.fullmatch(r"\s*[0-9]+\s*", value):   # \d는 '١٢' 같은 유니코드 숫자도 받음
        n = int(value)
    if n is None or not 0 < n <= SQLITE_MAX_INT:
        raise invalid("노트 id는 1 이상의 정수여야 합니다", field)
    return n


def clip(value):
    """D20: 긴 문자열만 100자 + …(전체 N자)로 자른다. id·태그 같은 짧은 값은 그대로."""
    if isinstance(value, str) and len(value) > CLIP:
        return f"{value[:CLIP]}…(전체 {len(value)}자)"
    if isinstance(value, list):
        return [clip(v) for v in value]
    if isinstance(value, dict):
        return {k: clip(v) for k, v in value.items()}
    return value


def log_call(entry, path=None):
    """path를 주면 그 파일에 쓴다 (Agent 실행 로그도 같은 JSON Lines 형식, D22)."""
    path = path or LOG_PATH
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")   # 한 줄에 JSON 하나 (JSON Lines)


def run(conn, name, fn, args, caller):
    """tool 하나를 실행하고 결과 dict를 돌려준다. 실패해도 예외를 올리지 않고 {"error": {code, message, field}}를 돌려준다
    (D9 모양. Agent는 이 code로 재시도 여부를 정하고, 실패 이유를 답변에 넣는다)."""
    start = time.perf_counter()
    entry = {"ts": now(), "caller": caller, "tool": name, "args": clip(args)}
    try:
        if not isinstance(args, dict):
            raise invalid("tool 인자는 객체(JSON object)여야 합니다")
        try:
            inspect.signature(fn).bind(conn, **args)   # LLM이 없는 인자 이름을 만들거나 필수 인자를 빼먹은 경우
        except TypeError as e:
            raise invalid(f"{name}의 인자가 맞지 않습니다: {e}")
        result = fn(conn, **args)
        entry.update(ok=True, error=None)
    except ServiceError as e:
        result = {"error": e.to_dict()}
        entry.update(ok=False, error=e.to_dict())
    except Exception as e:   # 버그·DB 오류: 응답에는 내부 정보를 넣지 않고(D9) 로그에만 원인을 남긴다
        err = ServiceError("INTERNAL_ERROR", "tool 실행 중 서버 오류가 발생했습니다")
        result = {"error": err.to_dict()}
        entry.update(ok=False, error=err.to_dict(), exception=f"{type(e).__name__}: {e}")
    entry["ms"] = round((time.perf_counter() - start) * 1000)
    log_call(entry)
    return result
