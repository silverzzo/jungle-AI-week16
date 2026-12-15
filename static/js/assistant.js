// AI 도우미: 자유 질문 → POST /api/agent/run {message} → 답변·참고 노트·사용한 tool (D21, D22).
const form = document.getElementById("ask-form");
const errorBox = document.getElementById("error");
const fieldError = form.querySelector('.field-error[data-field="message"]');
const result = document.getElementById("result");

form.onsubmit = async (event) => {
  event.preventDefault();
  errorBox.textContent = "";
  fieldError.textContent = "";
  form.elements.message.classList.remove("invalid");
  try {
    const data = await runAgent(document.getElementById("ask"), { message: form.elements.message.value });
    result.replaceChildren(...agentParts(data));
    result.hidden = false;
  } catch (e) {
    if (e.field === "message") {
      fieldError.textContent = e.message;
      form.elements.message.classList.add("invalid");
    } else {
      errorBox.textContent = e.message;   // 503이면 "잠시 뒤 다시 시도" 문구가 그대로 보인다
    }
  }
};
