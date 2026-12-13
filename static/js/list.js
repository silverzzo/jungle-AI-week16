// 목록: API는 전체를 돌려주고(D7), 카테고리 필터(D8-1)와 10개씩 페이지는 여기서 처리한다.
const PAGE_SIZE = 10;
let notes = [];
let category = "";   // "" = 전체
let page = 1;

function renderTabs() {
  const tabs = document.getElementById("tabs");
  tabs.replaceChildren();
  for (const [key, label] of [["", "전체"], ...Object.entries(CATEGORIES)]) {
    const btn = el("button", "", label);
    btn.setAttribute("aria-pressed", String(key === category));
    btn.onclick = () => { category = key; page = 1; renderTabs(); renderList(); };
    tabs.append(btn);
  }
}

function renderList() {
  const filtered = category ? notes.filter((n) => n.category === category) : notes;
  const pages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  page = Math.min(page, pages);
  const shown = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  const list = document.getElementById("list");
  list.replaceChildren(...shown.map((n) => {
    const link = el("a");
    link.href = `/notes/${n.id}`;
    const meta = el("div", "meta muted");
    meta.append(el("span", "", CATEGORIES[n.category]), el("span", "", n.author),
                el("span", "", formatDate(n.created_at)), tagChips(n.tags));
    link.append(el("div", "title", n.title), meta);
    const li = el("li");
    li.append(link);
    return li;
  }));

  document.getElementById("empty").hidden = filtered.length > 0;
  document.getElementById("page-info").textContent = `${page} / ${pages}`;
  document.getElementById("prev").disabled = page <= 1;
  document.getElementById("next").disabled = page >= pages;
}

document.getElementById("prev").onclick = () => { page--; renderList(); window.scrollTo(0, 0); };
document.getElementById("next").onclick = () => { page++; renderList(); window.scrollTo(0, 0); };

renderTabs();
api("/api/notes")
  .then((data) => { notes = data.notes; renderList(); })
  .catch((e) => { document.getElementById("error").textContent = e.message; });
