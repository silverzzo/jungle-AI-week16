"""모든 노트를 다시 chunk·임베딩한다 (D2: 시드 직후, 임베딩 실패 복구, 모델·차원 변경 시).

실행: python scripts/build_index.py          (전체)
      python scripts/build_index.py 13 20     (실패한 노트만 다시, 무료 사용량 절약)
노트 단위로 덮어쓰므로(rag.index.index_note) 중간에 실패해도 다른 노트의 이전 chunk는 남는다.
"""
import sys
import time
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from db import get_conn
from rag.embedding import MODEL_TAG
from rag.index import index_note, log_failure

WAIT_SECONDS = 30   # 무료 사용량은 분당 chunk 100개 한도: 429가 나면 잠깐 쉬고 같은 노트를 다시 보낸다
RETRY_CODES = {429, 503}   # 한도 초과, 서버 일시 장애. 그 밖의 오류(키 오류 등)는 다시 해도 같으므로 바로 실패
MAX_TRIES = 4


def index_with_retry(conn, note_id):
    for attempt in range(1, MAX_TRIES + 1):
        try:
            return index_note(conn, note_id)
        except Exception as e:
            if getattr(e, "code", None) not in RETRY_CODES or attempt == MAX_TRIES:
                raise
            print(f"  {note_id}번: {e.code} 오류, {WAIT_SECONDS}초 뒤 다시 시도 ({attempt}/{MAX_TRIES - 1})")
            time.sleep(WAIT_SECONDS)


def main():
    ok, failed, total = 0, [], 0
    with closing(get_conn()) as conn:
        ids = [int(a) for a in sys.argv[1:]] or [r["id"] for r in conn.execute("SELECT id FROM notes ORDER BY id")]
        for note_id in ids:
            try:
                total += index_with_retry(conn, note_id)   # 노트당 API 1번
                ok += 1
            except Exception as e:                   # 한 노트가 실패해도 나머지는 계속
                log_failure(note_id, e)
                failed.append(note_id)
    print(f"{ok}/{len(ids)}개 노트, chunk {total}개 임베딩 ({MODEL_TAG})")
    if failed:
        print(f"실패한 노트 {failed} → logs/embedding.log 확인 후 다시 실행")
        sys.exit(1)


if __name__ == "__main__":
    main()
