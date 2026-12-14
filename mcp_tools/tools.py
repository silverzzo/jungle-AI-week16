"""MCP tool 함수 (D20). 모두 조회·제안만 하고 게시판에 쓰지 않는다.

tool 함수는 (conn, 인자...)를 받아 dict를 돌려준다. 직접 부르지 말고 call()로 부른다:
call()이 공통 검증·오류 모양·호출 로그(mcp_tools/common.py)를 붙인다.
docstring은 MCP 서버가 tool 설명으로 LLM에게 보여 준다.

타입 힌트는 MCP 클라이언트에게 보여 줄 인자 스키마용이다. 값 검사·변환은 하지 않는다:
실제 검증은 함수 안(to_note_id, _draft_args, 서비스)에서 하므로 Agent·MCP 어느 경로든 같다 (D4).
"""
from typing import Literal

from mcp_tools import polish
from mcp_tools.common import run, to_note_id
from rag import answer as rag_answer, duplicate
from rag.answer import call_gemini
from services import notes as notes_service

Category = Literal["til", "coffeechat", "lecture", "recruit", "qna"]   # D11. CATEGORIES와 같은 값 (테스트로 확인)
Period = Literal["this_week", "last_week", "last_7_days"]             # D5. PERIODS와 같은 값


def get_note(conn, id: int) -> dict:
    """노트 하나의 상세 내용(본문, 댓글, 태그, 카테고리, 회사, 행사일)을 가져온다.
    id는 노트 번호다. search_notes·detect_duplicate 결과의 id나 답변 속 [노트 12]의 숫자를 넣는다."""
    # 인자 이름을 id로 둔 이유: 다른 tool 결과의 필드 이름(id)과 같아야 LLM이 그대로 옮겨 넣고,
    # 오류의 field("id")를 보고 어느 인자를 고칠지 바로 안다.
    return notes_service.get_note(conn, to_note_id(id))


def detect_duplicate(conn, body: str, title: str = "", category: Category | None = None) -> dict:
    """쓰려는 초안과 비슷한 기존 노트를 최대 3개 찾는다. 새 노트로 쓸지, 기존 노트에 댓글로 덧붙일지 정할 때 쓴다.
    body는 초안 본문(필수), title은 초안 제목, category는 til·coffeechat·lecture·recruit·qna 중 하나(모르면 비움).
    결과의 level: "거의 같음"(점수 0.95 이상)이면 이미 같은 내용이 있고, "비슷한 주제"(0.88 이상)면 주제가 겹친다.
    기준보다 낮은 노트는 돌려주지 않으므로 notes가 비어 있으면 겹치는 노트가 없는 것이다."""
    title, category = _draft_args(body, title, category)
    # Gemini 실패는 RAG와 같은 규칙으로 503/502 code (D19)
    notes = call_gemini(duplicate.find_similar, conn, title, body.strip(), category)
    return {"notes": notes,
            "criteria": {"거의 같음": duplicate.SAME_SCORE, "비슷한 주제": duplicate.SIMILAR_SCORE}}


def _draft_args(body, title, category):
    """초안을 받는 tool(detect_duplicate, polish_draft) 공통 검증 → (다듬은 제목, 카테고리 또는 None)."""
    if not isinstance(body, str) or not body.strip():
        raise notes_service.invalid("초안 본문은 비어 있을 수 없습니다", "body")
    if title is None:
        title = ""
    if not isinstance(title, str):
        raise notes_service.invalid("제목은 문자열이어야 합니다", "title")
    if category in ("", None):
        return title.strip(), None
    if category not in notes_service.CATEGORIES:
        raise notes_service.invalid(f"카테고리는 {', '.join(notes_service.CATEGORIES)} 중 하나여야 합니다", "category")
    return title.strip(), category


def search_notes(conn, keywords: list[str] | None = None, category: Category | None = None, tag: str | None = None,
                 period: Period | None = None) -> dict:
    """조건으로 노트 목록을 찾는다 (최대 20개, 전체 개수는 total). 모든 인자는 선택이고, 준 조건은 모두 만족해야 한다.
    keywords: 찾을 단어 목록. 제목·본문·태그·댓글에 글자 그대로 들어 있는지 본다(뜻이 같은 다른 말은 못 찾음).
      그러니 동의어·영문 표기를 함께 넣는다. 예: ["데드락", "deadlock", "교착"]. 하나라도 맞으면 찾고,
      많이 맞은 노트가 위에 온다(matched_count). preview는 키워드가 나온 부분의 앞뒤 글이다.
    category: til·coffeechat·lecture·recruit·qna 중 하나. tag: 태그 하나 (예: "OS").
    period: this_week(이번 주 월~일), last_week(지난주 월~일), last_7_days(오늘 포함 7일) 중 하나.
      날짜는 행사일(특강·커피챗·채용설명회), 없으면 작성일로 비교한다. 결과의 period에 실제 적용한 날짜가 있다.
    의미로 찾는 질문("문맥 교환이 왜 비싸?")은 ask_notes를 쓴다."""
    # shortcut: now는 호출 시각으로 구한다. Agent 프롬프트의 "오늘 날짜"와 같은 값을 쓰려면(D5) Day 5에 now를 넘기는 길을 낸다
    return notes_service.search_notes(conn, keywords, category or None, tag, period or None)


def polish_draft(conn, body: str, title: str = "", category: Category | None = None) -> dict:
    """노트 초안을 게시하기 좋게 다듬는다. 저장은 하지 않고 제안만 돌려준다.
    body는 초안 본문(필수), title은 초안 제목, category는 til·coffeechat·lecture·recruit·qna 중 하나(모르면 비움).
    결과: titles(제목 후보 3개), body(구조·표현만 정리한 본문, 내용은 더하지 않음), tags(추천 태그 1~5개, 기존 태그 우선),
    new_tags(그중 게시판에 처음 생기는 태그), suggestions(더 적어 보면 좋을 내용), changes(바꾼 점), model(답한 모델)."""
    title, category = _draft_args(body, title, category)
    return polish.polish(conn, title, body.strip(), category)


def ask_notes(conn, question: str) -> dict:
    """게시판 노트를 근거로 질문에 답한다 (RAG). 의미로 찾으므로 표현이 달라도 된다. 예: "스레드 전환이 왜 싸?"
    결과: answer(답변, 출처는 [노트 N]), insufficient(근거가 부족하면 true), sources(인용한 노트 {id, title}),
    model(답한 모델, 관련 노트가 없어 LLM을 부르지 않았으면 null).
    insufficient가 true면 게시판에 답이 없다는 뜻이므로 지어내지 말고 그대로 전한다.
    정확한 단어·태그·기간으로 노트 목록을 찾을 때는 search_notes를 쓴다."""
    result = rag_answer.ask(conn, question)   # 질문 검증·Gemini 오류 변환은 ask가 한다 (D19)
    # retrieved(검색 점수 표)는 화면의 임계값 조정용이라 빼고, D20에서 정한 필드만 Agent에게 준다
    return {key: result[key] for key in ("answer", "insufficient", "sources", "model")}


TOOLS = {
    "get_note": get_note,
    "detect_duplicate": detect_duplicate,
    "search_notes": search_notes,
    "polish_draft": polish_draft,
    "ask_notes": ask_notes,
}


def call(conn, name, args, caller):
    """tool 이름과 인자(dict)로 실행한다. caller는 입구가 고정으로 넣는다: Agent는 "agent", MCP 서버는 "mcp"."""
    fn = TOOLS.get(name)
    if fn is None:
        fn = _unknown_tool(name)
    return run(conn, name, fn, args, caller)


def _unknown_tool(name):
    # 없는 tool 이름도 run()을 거치게 해서 같은 오류 모양과 로그를 남긴다
    def fail(conn, **_):
        raise notes_service.invalid(f"없는 tool입니다: {name}. 사용 가능: {', '.join(TOOLS)}", "name")
    return fail
