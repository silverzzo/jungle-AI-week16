const main = document.querySelector("main[data-page]");
const longDate = new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium", timeStyle: "short" });
const shortDate = new Intl.DateTimeFormat("ko-KR", { dateStyle: "medium" });
const byId = (id) => document.getElementById(id);

async function requestJson(url, data) {
    const options = data === undefined ? {} : {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(data),
    };

    let response;
    try {
        response = await fetch(url, options);
    } catch {
        throw new Error("서버에 연결할 수 없습니다. 잠시 후 다시 시도해 주세요.");
    }
    const result = await response.json().catch(() => null);
    if (!response.ok || result === null) {
        throw new Error(result?.error ?? "요청을 처리하지 못했습니다. 잠시 후 다시 시도해 주세요.");
    }
    return result;
}

function element(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
}

function showStatus(node, message, isError = false) {
    node.textContent = message;
    node.classList.toggle("error", isError);
}

function setDate(node, date, formatter) {
    node.dateTime = date;
    node.textContent = formatter.format(new Date(date));
}

function renderTags(container, tags) {
    container.replaceChildren(...tags.map((tag) => element("span", "tag", tag)));
}

function renderPostRow(post) {
    const row = element("li", "post-row");
    const heading = element("div", "post-main");
    const link = element("a", "post-link", post.title);
    link.href = "/posts/" + encodeURIComponent(post.id);
    const tags = element("div", "tags");
    renderTags(tags, post.tags);
    heading.append(link, tags);

    const author = element("span", "post-byline", post.author);
    const date = element("time", "post-date");
    setDate(date, post.created_at, shortDate);
    row.append(heading, author, date);
    return row;
}

async function loadList() {
    const status = byId("list-status");
    try {
        const posts = await requestJson("/api/posts");
        byId("post-list").replaceChildren(...posts.map(renderPostRow));
        if (posts.length) {
            status.hidden = true;
        } else {
            showStatus(status, "아직 게시글이 없습니다. 첫 질문을 남겨 보세요.");
        }
    } catch (error) {
        showStatus(status, error.message, true);
    }
}

function renderComments(comments) {
    byId("comment-count").textContent = comments.length;
    byId("comment-empty").hidden = comments.length > 0;
    const items = comments.map((comment) => {
        const item = element("li");
        const metadata = element("div", "metadata");
        const author = element("strong", "", comment.author);
        const date = element("time");
        setDate(date, comment.created_at, longDate);
        const summaryButton = element("button", "summary-button", "댓글 AI 요약");
        summaryButton.type = "button";
        summaryButton.disabled = true;

        const timestamp = element("div", "comment-timestamp");
        timestamp.append(date, summaryButton);
        metadata.append(author, timestamp);
        item.append(metadata, element("p", "", comment.body));
        return item;
    });
    byId("comment-list").replaceChildren(...items);
}

function bindForm(form, feedback, submit) {
    const button = form.querySelector('button[type="submit"]');
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (button.disabled) return;
        button.disabled = true;
        showStatus(feedback, "저장 중입니다.");

        try {
            await submit(new FormData(form));
        } catch (error) {
            showStatus(feedback, error.message, true);
        } finally {
            button.disabled = false;
        }
    });
}

async function loadDetail() {
    const status = byId("detail-status");
    const postId = encodeURIComponent(main.dataset.postId);
    try {
        const post = await requestJson("/api/posts/" + postId);
        byId("post-title").textContent = post.title;
        byId("post-author").textContent = post.author;
        byId("post-body").textContent = post.body;
        setDate(byId("post-date"), post.created_at, longDate);
        renderTags(byId("post-tags"), post.tags);
        renderComments(post.comments);
        document.title = post.title + " | 정글 막힘노트";
        byId("post-detail").hidden = false;
        byId("comment-section").hidden = false;
        status.hidden = true;
    } catch (error) {
        showStatus(status, error.message, true);
        return;
    }

    const summaryButton = byId("post-summary-button");
    const summaryStatus = byId("post-summary");
    summaryButton.addEventListener("click", async () => {
        summaryButton.disabled = true;
        summaryStatus.hidden = false;
        showStatus(summaryStatus, "본문을 요약하는 중입니다.");

        try {
            const result = await requestJson(summaryButton.dataset.url, {});
            showStatus(summaryStatus, "요약 · " + result.summary);
        } catch (error) {
            showStatus(summaryStatus, error.message, true);
        } finally {
            summaryButton.disabled = false;
        }
    });
    summaryButton.disabled = false;

    const form = byId("comment-form");
    const feedback = byId("comment-feedback");
    bindForm(form, feedback, async (fields) => {
        const result = await requestJson(form.action, {
            author: fields.get("author"),
            body: fields.get("body"),
        });
        renderComments(result.comments);
        byId("comment-body").value = "";
        showStatus(feedback, "댓글을 등록했습니다.");
    });
}

function bindPostForm() {
    const form = byId("post-form");
    bindForm(form, byId("post-feedback"), async (fields) => {
        const post = await requestJson(form.action, {
            title: fields.get("title"),
            body: fields.get("body"),
            tags: fields.get("tags").split(",").map((tag) => tag.trim()).filter(Boolean),
            author: fields.get("author"),
        });
        window.location.assign("/posts/" + encodeURIComponent(post.id));
    });
}

function renderRagAnswer(node, text) {
    const parts = text.split(/(\*\*[^*\n]+\*\*)/g);
    for (const [index, part] of parts.entries()) {
        node.append(index % 2 ? element("strong", "", part.slice(2, -2)) : part);
    }
}

function appendRagSources(entry, sources) {
    if (!sources.length) return;

    const list = element("ul", "rag-sources");
    for (const source of sources) {
        const item = element("li");
        const link = element("a", "", source.title);
        link.href = source.url;
        item.append(link);
        list.append(item);
    }
    entry.append(element("h3", "rag-source-heading", "참고 게시글"), list);
}

function bindRagForm() {
    const form = byId("rag-form");
    const field = byId("rag-question");
    const feedback = byId("rag-feedback");
    const history = byId("rag-history");
    const button = form.querySelector('button[type="submit"]');

    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (button.disabled) return;

        const question = field.value.trim();
        const limit = Number(field.dataset.limit);
        if (!question || [...question].length > limit) {
            showStatus(feedback, `질문을 1~${limit}자로 입력해 주세요.`, true);
            field.focus();
            return;
        }

        const entry = element("article", "panel rag-entry");
        const answer = element("p", "rag-answer");
        const spinner = element("span", "rag-spinner");
        spinner.setAttribute("aria-hidden", "true");
        const progress = element("span", "", "검색 및 답변 생성 중");
        const elapsed = element("span", "rag-elapsed");
        elapsed.setAttribute("aria-hidden", "true");
        const timing = element("p", "rag-timing");
        timing.append(spinner, progress, elapsed);
        entry.append(element("h2", "rag-question", question), timing, answer);
        history.append(entry);
        button.disabled = true;
        field.value = "";
        showStatus(feedback, "");

        const startedAt = performance.now();
        const updateElapsed = () => {
            elapsed.textContent = Math.floor((performance.now() - startedAt) / 1000) + "초";
        };
        updateElapsed();
        const timer = window.setInterval(updateElapsed, 1000);

        try {
            const result = await requestJson(form.action, { question });
            renderRagAnswer(answer, result.answer);
            if (result.status === "answered") appendRagSources(entry, result.sources);
        } catch (error) {
            showStatus(answer, error.message, true);
        } finally {
            window.clearInterval(timer);
            updateElapsed();
            spinner.remove();
            progress.textContent = "소요 시간";
            elapsed.removeAttribute("aria-hidden");
            button.disabled = false;
        }
    });
}

if (main.dataset.page === "rag") bindRagForm();
if (main.dataset.page === "list") loadList();
if (main.dataset.page === "detail") loadDetail();
if (main.dataset.page === "form") bindPostForm();
