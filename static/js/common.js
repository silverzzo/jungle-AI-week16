// 모든 화면이 함께 쓰는 함수. 사용자 입력은 항상 textContent로 넣는다 (XSS 방지).

// D11: 저장 키 → 표시 이름 (services/notes.py CATEGORIES와 같은 값)
const CATEGORIES = {
  til: "TIL",
  coffeechat: "커피챗",
  lecture: "특강",
  recruit: "채용설명회",
  qna: "학습 Q&A",
};

class ApiError extends Error {
  constructor(error) {
    super(error.message);
    this.code = error.code;
    this.field = error.field;
  }
}

// fetch + D9 오류 모양 처리. 실패하면 ApiError(code, message, field)를 던진다.
async function api(path, options = {}) {
  const init = { ...options };
  if (options.json !== undefined) {
    init.method = init.method || "POST";
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(options.json);
  }
  let res;
  try {
    res = await fetch(path, init);
  } catch {
    throw new ApiError({ code: "NETWORK_ERROR", message: "서버에 연결할 수 없습니다", field: null });
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    throw new ApiError(data?.error || { code: "INTERNAL_ERROR", message: `요청 실패 (${res.status})`, field: null });
  }
  return data;
}

// 'YYYY-MM-DDTHH:MM:SS' → 'YYYY-MM-DD HH:MM' (D5: 저장값이 이미 KST라 변환 없음)
function formatDate(iso) {
  return iso ? iso.slice(0, 16).replace("T", " ") : "";
}

// 태그 칩 목록
function tagChips(tags) {
  const box = document.createElement("span");
  box.className = "tags";
  for (const name of tags) {
    const chip = document.createElement("span");
    chip.className = "tag";
    chip.textContent = name;
    box.append(chip);
  }
  return box;
}

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

// 답변 속 [노트 12]를 상세 화면 링크로: 근거를 바로 열어 볼 수 있게 (RAG·Agent 답변 공통)
// LLM이 인용을 `[노트 N]`처럼 코드 표시로 감싸면 링크가 글자로 보이므로 백틱도 함께 바꾼다
const linkCitations = (text) => text.replace(/`?\[노트\s*(\d+)\]`?/g, "[노트 $1](/notes/$1)");

function noteLink(id, title) {
  const a = el("a", "", `${id}번 · ${title}`);
  a.href = `/notes/${id}`;
  return a;
}

// D13: markdown-it html:false — 글 속 HTML은 글자로, javascript: 링크는 막힘
const md = window.markdownit ? window.markdownit({ html: false, linkify: true }) : null;

function renderMarkdown(target, source) {
  if (md) {
    target.innerHTML = md.render(source);   // html:false라 사용자 HTML은 escape된 결과만 들어감
  } else {
    target.textContent = source;            // CDN을 못 불러오면 원문 그대로 (D13 결정의 한계)
    target.style.whiteSpace = "pre-wrap";
  }
}
