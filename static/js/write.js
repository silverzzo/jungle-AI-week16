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
    const slot = e.field && form.querySelector(`.field-error[data-field="${e.field}"]`);
    if (slot) {
      slot.textContent = e.message;
      form.elements[e.field]?.classList.add("invalid");
      form.elements[e.field]?.focus();
    } else {
      document.getElementById("error").textContent = e.message;
    }
  }
};

toggleFields();
