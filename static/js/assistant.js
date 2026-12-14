// AI 도우미: 질문 → POST /api/rag/ask → 답변(마크다운)·참고 노트·검색 점수 표시 (D19).
const form = document.getElementById("ask-form");
const button = document.getElementById("ask");
const errorBox = document.getElementById("error");
const fieldError = form.querySelector('.field-error[data-field="question"]');

// 답변 속 [노트 12]를 상세 화면 링크로: 근거를 바로 열어 볼 수 있게
const linkCitations = (text) => text.replace(/\[노트\s*(\d+)\]/g, "[노트 $1](/notes/$1)");

function noteLink(id, title) {
  const a = el("a", "", `${id}번 · ${title}`);
  a.href = `/notes/${id}`;
  return a;
}

function render(data) {
  document.getElementById("insufficient").hidden = !data.insufficient;
  renderMarkdown(document.getElementById("answer"), linkCitations(data.answer));
  // 대체 모델(3.6)이 답했는지 구분하려고 표시 (D19). 점수에서 막혀 LLM을 안 부르면 model은 null
  const model = document.getElementById("model");
  model.textContent = data.model ? `답변 모델: ${data.model}` : "";
  model.hidden = !data.model;

  const sources = data.sources.map((s) => { const li = el("li", ""); li.append(noteLink(s.id, s.title)); return li; });
  document.getElementById("sources").replaceChildren(...sources);
  document.getElementById("no-sources").hidden = sources.length > 0;

  // 임계값을 조정할 때 "1위 0.73이라 통과"를 화면에서 바로 보기 위한 표 (D19)
  const rows = data.retrieved.map((r) => {
    const tr = el("tr", "");
    const note = el("td", "");
    note.append(noteLink(r.note_id, r.title));
    tr.append(el("td", "", r.score.toFixed(3)), note, el("td", "", r.comment_id ? "댓글" : "본문"));
    return tr;
  });
  document.getElementById("retrieved").replaceChildren(...rows);
  document.getElementById("result").hidden = false;
}

form.onsubmit = async (event) => {
  event.preventDefault();
  errorBox.textContent = "";
  fieldError.textContent = "";
  form.elements.question.classList.remove("invalid");
  button.disabled = true;                       // 답변 생성 중 중복 요청 방지 (수 초 걸림)
  button.textContent = "답변 생성 중…";
  try {
    render(await api("/api/rag/ask", { json: { question: form.elements.question.value } }));
  } catch (e) {
    if (e.field === "question") {
      fieldError.textContent = e.message;
      form.elements.question.classList.add("invalid");
    } else {
      errorBox.textContent = e.message;         // 503이면 "잠시 뒤 다시 시도" 문구가 그대로 보인다
    }
  } finally {
    button.disabled = false;
    button.textContent = "질문하기";
  }
};
