// Agent 결과 그리기 (D22). AI 도우미·"AI로 점검"·"AI 요약"이 함께 쓴다. common.js 다음에 불러온다.
// 응답: {kind, answer, stopped, tools_used, steps, model, sources, check?}

const KIND_LABELS = { find: "노트 찾기", duplicate: "중복·병합 확인", summary: "노트·댓글 요약",
                      compare: "회사별 비교", other: "기타" };
const BY_LABELS = { code: "코드 실행", llm: "LLM 선택" };

// POST /api/agent/run. 기다리는 동안 버튼을 막고 경과 시간을 보여 준다 (D22: 멈춘 건지 구분되게)
async function runAgent(button, payload) {
  const label = button.textContent;
  const started = Date.now();
  const tick = () => { button.textContent = `처리 중… ${Math.round((Date.now() - started) / 1000)}초`; };
  button.disabled = true;
  tick();
  const timer = setInterval(tick, 1000);
  try {
    return await api("/api/agent/run", { json: payload });
  } finally {
    clearInterval(timer);
    button.disabled = false;
    button.textContent = label;
  }
}

function section(title, ...children) {
  const box = el("div", "agent-section");
  box.append(el("h3", "", title), ...children);
  return box;
}

// 답변 + 참고 노트 + 사용한 tool + 펼치는 실행 과정 → 노드 목록
function agentParts(data, { answerTitle = "답변" } = {}) {
  const head = el("h3", "", answerTitle);
  if (data.stopped) head.append(" ", el("span", "tag", "중단됨"));   // D17-4: 최대 반복에 도달해 모은 결과로 답함
  const answer = el("div", "markdown");
  renderMarkdown(answer, linkCitations(data.answer));
  const meta = el("p", "muted", [`요청 유형: ${KIND_LABELS[data.kind] || data.kind}`,
                                 data.model && `답변 모델: ${data.model}`].filter(Boolean).join(" · "));
  const answerBox = el("div", "agent-section");
  answerBox.append(head, answer, meta);

  const sources = el("ul", "note-list");
  for (const s of data.sources) {
    const li = el("li", "");
    li.append(noteLink(s.id, s.title));
    sources.append(li);
  }
  const sourceBox = section("참고한 노트", data.sources.length ? sources : el("p", "muted", "답변에 인용한 노트가 없습니다."));
  return [answerBox, sourceBox, toolsSection(data)];
}

// 과제 필수 "사용한 tool 목록". 실패 이유는 서버 코드가 모은 값 그대로 (D17-1)
function toolsSection(data) {
  const list = el("ul", "tool-list");
  for (const u of data.tools_used) {
    const li = el("li", u.ok ? "" : "failed");
    li.append(el("code", "", u.tool), ` · ${BY_LABELS[u.by] || u.by} · `,
              el("span", "", u.ok ? "성공" : `실패: ${u.error}`));
    list.append(li);
  }
  const details = el("details", "");
  details.append(el("summary", "muted", "실행 과정 펼치기"), stepsList(data.steps));
  return section("사용한 tool", data.tools_used.length ? list : el("p", "muted", "tool을 사용하지 않았습니다."), details);
}

// D22-b: 분류 결과, tool별 인자, 같은 호출로 막힌 것까지
function stepsList(steps) {
  const list = el("ol", "steps");
  for (const s of steps) {
    if (s.type === "classify") {
      list.append(el("li", "", `분류: ${KIND_LABELS[s.result] || s.result}`));
      continue;
    }
    let args = JSON.stringify(s.args);
    if (args.length > 160) args = `${args.slice(0, 160)}…`;
    const result = s.repeated ? "같은 호출이라 실행하지 않음" : s.ok ? "성공" : `실패 (${s.error.code}): ${s.error.message}`;
    const li = el("li", "");
    li.append(el("code", "", `${s.tool}(${args})`), ` · ${BY_LABELS[s.by] || s.by} · ${result}`);
    list.append(li);
  }
  return list;
}

// check 항목 하나의 상태 (D22: "확인 안 함"과 "실패: 이유"를 구분)
function checkStatus(item) {
  if (item.status === "not_run") return el("p", "muted", "확인 안 함");
  if (item.status === "failed") return el("p", "failed", `실패: ${item.error}`);
  return null;
}

// 통합 시나리오 6개 항목 (D22-b). 제목 후보·태그는 눌러서 입력 칸에 채운다 (D22-ㄴ)
function checkParts(data, { onTitle, onTag }) {
  const dup = data.check.duplicate;
  const level = el("p", "");
  const related = el("ul", "note-list");
  if (dup.status === "ok") {
    level.append(el("strong", "", dup.level));
    for (const n of dup.notes) {
      const li = el("li", "");
      const link = noteLink(n.id, n.title);
      link.append(" ", el("span", "tag", `${n.level} ${n.score.toFixed(3)}`));
      li.append(link);
      related.append(li);
    }
  }
  const pol = data.check.polish;
  const titles = el("div", "choices");
  const tags = el("div", "choices");
  if (pol.status === "ok") {
    for (const t of pol.titles) {
      const b = el("button", "", t);
      b.type = "button";
      b.onclick = () => onTitle(t);
      titles.append(b);
    }
    for (const t of pol.tags) {
      const b = el("button", "", pol.new_tags.includes(t) ? `${t} (새 태그)` : t);
      b.type = "button";
      b.onclick = () => onTag(t);
      tags.append(b);
    }
  }
  const [answerBox, sourceBox, toolBox] = agentParts(data, { answerTitle: "새 노트 vs 댓글로 덧붙이기" });
  return [
    section("중복 가능성", checkStatus(dup) || level),
    section("관련 노트", checkStatus(dup) || (dup.notes.length ? related : el("p", "muted", "비슷한 노트가 없습니다."))),
    answerBox,
    section("제목 후보 (누르면 제목 칸에)", checkStatus(pol) || titles),
    section("추천 태그 (누르면 태그 칸에)", checkStatus(pol) || tags),
    toolBox,
    sourceBox,
  ];
}
