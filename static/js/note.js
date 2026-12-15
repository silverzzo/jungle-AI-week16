// 상세: 주소 /notes/<id>에서 id를 읽어 API를 부른다.
const noteId = Number(location.pathname.split("/").pop());

function commentNode(c) {
  const box = el("div", "comment");
  const head = el("div", "muted");
  head.textContent = `${c.author} · ${formatDate(c.created_at)}`;
  box.append(head, el("div", "body", c.body));   // 댓글은 마크다운 렌더링 없이 텍스트 그대로
  return box;
}

function setCount(n) {
  document.getElementById("comment-count").textContent = n;
}

async function load() {
  try {
    const note = await api(`/api/notes/${noteId}`);
    document.title = `${note.title} - 정글 공유 노트`;
    document.getElementById("title").textContent = note.title;

    const meta = document.getElementById("meta");
    const parts = [CATEGORIES[note.category], note.company,
                   note.event_date && `행사일 ${note.event_date}`, note.author,
                   formatDate(note.created_at)];
    meta.replaceChildren(...parts.filter(Boolean).map((p) => el("span", "", p)));
    document.getElementById("tags").replaceChildren(tagChips(note.tags));
    renderMarkdown(document.getElementById("body"), note.body);

    document.getElementById("comments").replaceChildren(...note.comments.map(commentNode));
    setCount(note.comments.length);
    document.getElementById("note").hidden = false;
  } catch (e) {
    document.getElementById("error").textContent = e.message;
  }
}

function showFieldErrors(form, error) {
  form.querySelectorAll(".field-error").forEach((d) => { d.textContent = ""; });
  form.querySelectorAll(".invalid").forEach((i) => i.classList.remove("invalid"));
  const slot = error?.field && form.querySelector(`.field-error[data-field="${error.field}"]`);
  if (slot) {
    slot.textContent = error.message;
    form.elements[error.field]?.classList.add("invalid");
  }
  return Boolean(slot);
}

document.getElementById("comment-form").onsubmit = async (event) => {
  event.preventDefault();
  const form = event.target;
  const alertBox = document.getElementById("comment-error");
  alertBox.textContent = "";
  showFieldErrors(form, null);
  try {
    const comment = await api(`/api/notes/${noteId}/comments`, {
      json: { author: form.elements.author.value, body: form.elements.body.value },
    });
    const list = document.getElementById("comments");
    list.append(commentNode(comment));   // D10: 응답이 댓글 하나라 다시 조회하지 않고 붙인다
    setCount(list.children.length);
    form.elements.body.value = "";                 // 작성자는 남겨 두어 연속 작성을 편하게
  } catch (e) {
    if (!showFieldErrors(form, e)) alertBox.textContent = e.message;
  }
};

// "AI 요약" (D22): 노트 번호만 보낸다. get_note는 서버 코드가 먼저 실행한다
document.getElementById("summary").onclick = async (event) => {
  const box = document.getElementById("summary-result");
  const alertBox = document.getElementById("summary-error");
  alertBox.textContent = "";
  try {
    const data = await runAgent(event.currentTarget, { kind: "summary", note_id: noteId });
    box.replaceChildren(...agentParts(data, { answerTitle: "AI 요약" }));
    box.hidden = false;
  } catch (e) {
    alertBox.textContent = e.message;
  }
};

load();
