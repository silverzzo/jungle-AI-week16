// 작성: 미리보기(D13), 카테고리에 맞는 칸만 보이기(D12), 서버 오류의 field를 해당 칸에 표시(D9).
const COMPANY_CATEGORIES = ["lecture", "recruit"];                // services/notes.py와 같은 규칙
const EVENT_CATEGORIES = ["coffeechat", "lecture", "recruit"];

const form = document.getElementById("form");

for (const [key, label] of Object.entries(CATEGORIES)) {
  const option = el("option", "", label);
  option.value = key;
  form.elements.category.append(option);
}

function toggleFields() {
  const c = form.elements.category.value;
  document.getElementById("company-box").hidden = !COMPANY_CATEGORIES.includes(c);
  document.getElementById("event-box").hidden = !EVENT_CATEGORIES.includes(c);
}
form.elements.category.onchange = toggleFields;

const preview = document.getElementById("preview");
form.elements.body.oninput = () => renderMarkdown(preview, form.elements.body.value);

function clearErrors() {
  form.querySelectorAll(".field-error").forEach((d) => { d.textContent = ""; });
  form.querySelectorAll(".invalid").forEach((i) => i.classList.remove("invalid"));
  document.getElementById("error").textContent = "";
}

function showError(e) {
  const slot = e.field && form.querySelector(`.field-error[data-field="${e.field}"]`);
  if (slot) {
    slot.textContent = e.message;
    form.elements[e.field]?.classList.add("invalid");
    form.elements[e.field]?.focus();
  } else {
    document.getElementById("error").textContent = e.message;
  }
}

// "AI로 점검" (D22): 지금 입력한 제목·본문·카테고리를 그대로 보낸다. 저장은 하지 않는다
const checkResult = document.getElementById("check-result");
document.getElementById("check").onclick = async (event) => {
  clearErrors();
  const draft = { title: form.elements.title.value, body: form.elements.body.value,
                  category: form.elements.category.value || null };
  try {
    const data = await runAgent(event.currentTarget, { kind: "duplicate", draft });
    checkResult.replaceChildren(el("h2", "", "AI 점검 결과"), ...checkParts(data, {
      onTitle: (t) => { form.elements.title.value = t; },
      onTag: (t) => {   // 이미 있는 태그는 다시 넣지 않는다 (대소문자 무시, D1과 같은 비교)
        const current = form.elements.tags.value.split(",").map((s) => s.trim()).filter(Boolean);
        if (!current.some((c) => c.toLowerCase() === t.toLowerCase())) form.elements.tags.value = [...current, t].join(", ");
      },
    }));
    checkResult.hidden = false;
  } catch (e) {
    showError(e);   // 본문이 비었으면 body 칸에 표시 (서버 field 그대로)
  }
};

form.onsubmit = async (event) => {
  event.preventDefault();
  clearErrors();
  const companyShown = !document.getElementById("company-box").hidden;
  const eventShown = !document.getElementById("event-box").hidden;
  const payload = {
    title: form.elements.title.value,
    category: form.elements.category.value,
    author: form.elements.author.value,
    tags: form.elements.tags.value.split(","),           // 공백·빈 값·중복 정리는 서버가 (D1)
    body: form.elements.body.value,
    company: companyShown ? form.elements.company.value : null,      // 숨긴 칸은 보내지 않음
    event_date: eventShown ? form.elements.event_date.value : null,
  };
  try {
    const note = await api("/api/notes", { json: payload });
    location.href = `/notes/${note.id}`;
  } catch (e) {
    showError(e);
  }
};

toggleFields();
