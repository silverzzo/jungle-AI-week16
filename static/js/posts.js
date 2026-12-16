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
    const check = byId("draft-check-button");
    const feedback = byId("draft-check-feedback");
    const output = byId("draft-check-result");
    const title = byId("title");
    const body = byId("body");
    const tags = byId("tags");
    const readDraft = () => ({ title: title.value.trim(), body: body.value.trim() });
    form.addEventListener("input", (event) => {
        if (event.target === title || event.target === body) output.replaceChildren();
    });

    function offerRecommendation(draft) {
        const section = element("section");
        const prompt = element("p", "", "아래와 같은 유사 게시글이 이미 존재합니다. 제목 및 태그 추천을 진행할까요?");
        const proceed = element("button", "button button-ai", "추천 진행");
        proceed.type = "button";
        const status = element("p", "feedback");
        status.setAttribute("role", "status");
        const recommendation = element("div");
        section.append(prompt, proceed, status, recommendation);
        output.append(section);

        proceed.addEventListener("click", async () => {
            proceed.disabled = true;
            showStatus(status, "제목과 태그를 추천 중입니다.");
            recommendation.replaceChildren();
            try {
                const result = await requestJson(check.dataset.url, { ...draft, recommend_only: true });
                if (!output.contains(section)) return;
                showStatus(status, "");
                renderAgentResult(recommendation, result);
                if (result.writing) {
                    applyWritingRecommendation(result.writing, title, tags, recommendation, status);
                }
            } catch (error) {
                showStatus(status, error.message, true);
            } finally {
                proceed.disabled = false;
            }
        });
    }

    check.addEventListener("click", async () => {
        const draft = readDraft();
        output.replaceChildren();
        if (!draft.body) {
            showStatus(feedback, "AI 점검을 하려면 본문을 입력해 주세요.", true);
            body.focus();
            return;
        }
        check.disabled = true;
        showStatus(feedback, "초안을 점검 중입니다. ");
        const elapsed = element("span", "rag-elapsed");
        elapsed.setAttribute("aria-hidden", "true");
        feedback.append(elapsed);
        const startedAt = performance.now();
        const updateElapsed = () => {
            elapsed.textContent = Math.floor((performance.now() - startedAt) / 1000) + "초";
        };
        updateElapsed();
        const timer = window.setInterval(updateElapsed, 1000);
        try {
            const result = await requestJson(check.dataset.url, draft);
            const current = readDraft();
            if (current.title !== draft.title || current.body !== draft.body) {
                showStatus(feedback, "초안이 바뀌었습니다. 다시 점검해 주세요.");
                return;
            }
            showStatus(feedback, "");
            if (result.duplicate_candidates?.length) offerRecommendation(draft);
            renderAgentResult(output, result);
            if (result.writing) {
                applyWritingRecommendation(result.writing, title, tags, output, feedback);
            }
        } catch (error) {
            showStatus(feedback, error.message, true);
        } finally {
            window.clearInterval(timer);
            check.disabled = false;
        }
    });
}

function applyWritingRecommendation(writing, title, tags, output, feedback) {
    const recommendedTags = writing.tags.join(", ");
    const fillTitle = !title.value.trim();
    const fillTags = !tags.value.trim();
    if (fillTitle) title.value = writing.title;
    if (fillTags) tags.value = recommendedTags;

    if (fillTitle && fillTags) {
        showStatus(feedback, "추천 제목과 태그를 입력했습니다.");
        return;
    }

    const actions = element("div", "form-actions draft-check-actions");
    const apply = element("button", "button button-ai", "적용");
    apply.type = "button";
    apply.addEventListener("click", () => {
        title.value = writing.title;
        tags.value = recommendedTags;
        actions.replaceChildren(element("p", "feedback", "추천 제목과 태그를 적용했습니다."));
    });
    actions.append(apply);
    output.append(actions);
}

function renderRagAnswer(node, text, unverifiedItems = []) {
    const parts = text.split(/(\*\*[^*\n]+\*\*)/g);
    for (const [index, part] of parts.entries()) {
        node.append(index % 2 ? element("strong", "", part.slice(2, -2)) : part);
    }
    if (unverifiedItems.length) {
        const labels = unverifiedItems.join(", ");
        const last = labels.charCodeAt(labels.length - 1);
        const suffix = last >= 0xac00 && last <= 0xd7a3
            ? ((last - 0xac00) % 28 === 0 ? "는" : "은")
            : " 항목은";
        node.append(`\n\n※ ${labels}${suffix} 게시판 자료에서 확인할 수 없습니다.`);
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
    const details = element("details", "rag-source-details");
    details.append(element("summary", "", "검색 근거 보기"));
    for (const source of sources) {
        const group = element("div", "rag-source-detail");
        group.append(element("h4", "", source.title));
        const scores = element("ul", "rag-source-scores");
        for (const chunk of source.chunks) {
            const similarity = chunk.cosine_similarity.toFixed(3);
            const keywords = chunk.matched_keywords.join(", ") || "없음";
            const item = element("li");
            item.append(
                element("span", "", `청크 ${chunk.chunk_index + 1} · 코사인 유사도 ${similarity}`),
                element("span", "", `일치 검색어 · ${keywords}`),
            );
            scores.append(item);
        }
        group.append(scores);
        details.append(group);
    }
    entry.append(
        element("h3", "rag-source-heading", "참고 게시글"),
        list,
        element("hr", "rag-source-divider"),
        details,
    );
}

function appendRagDiagnostics(entry, diagnostics) {
    if (!diagnostics) return;
    const details = element("details", "rag-source-details");
    details.append(
        element("summary", "", "검색 후보와 근거 부족 사유 보기"),
        element("p", "", diagnostics.reason),
    );
    for (const candidate of diagnostics.candidates) {
        const group = element("div", "rag-source-detail");
        const scores = element("ul", "rag-source-scores");
        const item = element("li");
        const terms = candidate.matched_keywords;
        const decision = candidate.selected ? "모델에 전달" : "제외 · " + candidate.reason;
        item.append(
            element("span", "", `청크 ${candidate.chunk_index + 1} · 코사인 유사도 ${candidate.cosine_similarity.toFixed(3)}`),
            element("span", "", `일치 검색어 ${terms.length}개 · ${terms.join(", ") || "없음"}`),
            element("span", "", decision),
        );
        scores.append(item);
        group.append(element("h4", "", `${candidate.question ? candidate.question + " · " : ""}통합 ${candidate.rank}위 · ${candidate.title}`), scores);
        details.append(group);
    }
    entry.append(element("hr", "rag-source-divider"), details);
}

function appendLlmDebug(entry, debug) {
    if (!debug) return;
    if (debug.calls) {
        const split = element("details", "rag-source-details rag-llm-debug");
        split.append(
            element("summary", "", `방식 ${debug.mode} · 질문 분해 및 개별 검색 보기`),
            element("pre", "", debug.split_instructions),
            element("pre", "", JSON.stringify(debug.searches, null, 2)),
        );
        entry.append(split);
        debug.calls.forEach((call, i) => {
            const title = debug.mode === "B" ? "통합 답변" : debug.parts[i];
            entry.append(element("h4", "", title));
            if (call) appendLlmDebug(entry, call);
            else entry.append(element("p", "", "검색 근거가 없어 답변 모델 호출 생략"));
        });
        return;
    }
    const input = element("details", "rag-source-details rag-llm-debug");
    input.append(
        element("summary", "", "LLM 입력 데이터 보기"),
        element("h4", "", "답변 지침"),
        element("pre", "", debug.instructions),
        element("h4", "", "사용자 질문"),
        element("pre", "", debug.input.question),
    );
    if (debug.input.groups) {
        input.append(element("pre", "", JSON.stringify(debug.input.groups, null, 2)));
    }
    debug.input.evidence.forEach((row, i) => {
        input.append(
            element("h4", "", `근거 ${i + 1} · 출처 ${row.source_id} · 청크 ${debug.chunk_numbers[i]} · ${debug.post_ids[row.source_id - 1]}`),
            element("pre", "", row.text),
        );
    });
    const output = element("details", "rag-source-details rag-llm-debug");
    output.append(
        element("summary", "", "LLM 원본 응답 보기"),
        element("pre", "", debug.raw_output),
    );
    entry.append(input, output);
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
            renderRagAnswer(answer, result.answer, result.unverified_items);
            if (result.status === "answered") appendRagSources(entry, result.sources);
            else appendRagDiagnostics(entry, result.diagnostics);
            appendLlmDebug(entry, result.llm_debug);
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

function agentPostLink(post) {
    const link = element("a", "post-link", post.title);
    link.href = "/posts/" + encodeURIComponent(post.post_id);
    return link;
}

function renderCommentSummary(text) {
    const content = element("div", "rag-answer");
    let list = null;
    for (const line of text.split(/\r?\n/)) {
        const bullet = /^\s*[-*+]\s+(.+)$/.exec(line);
        if (!bullet) list = null;
        if (!line.trim()) continue;
        const row = element(bullet ? "li" : "p");
        const parts = (bullet ? bullet[1] : line).split(/\*\*([^*]+)\*\*/g);
        parts.forEach((part, index) => row.append(index % 2 ? element("strong", "", part) : part));
        if (bullet) {
            if (!list) {
                list = element("ul");
                content.append(list);
            }
            list.append(row);
        } else {
            content.append(row);
        }
    }
    return content;
}

function renderAgentResult(entry, result) {
    if (result.status !== "answered") {
        const labels = {
            no_results: "검색 결과 없음",
            insufficient_evidence: "근거 부족",
            tool_error: "도구 오류",
            invalid_input: "입력 확인",
        };
        entry.append(element("h3", "", labels[result.status]));
        if (result.message) entry.append(element("p", "", result.message));
    }
    for (const item of result.answer_items ?? []) {
        const section = element("section");
        const sources = element("ul");
        for (const source of item.sources) {
            const row = element("li");
            row.append(agentPostLink(source));
            sources.append(row);
        }
        section.append(element("h3", "", item.item), element("p", "rag-answer", item.answer), sources);
        entry.append(section);
    }
    if (result.comment_summary) {
        const summary = result.comment_summary;
        const heading = element("h3");
        heading.append(agentPostLink(summary));
        entry.append(heading, element("p", "post-byline", `댓글 ${summary.comment_count}개`),
                     renderCommentSummary(summary.text));
    }
    if (result.writing) {
        const tags = element("div", "tags");
        renderTags(tags, result.writing.tags);
        entry.append(element("h3", "", "추천 제목"), element("p", "", result.writing.title),
                     element("h3", "", "추천 태그"), tags);
    }
    if (result.unverified_items?.length) {
        const list = element("ul");
        for (const item of result.unverified_items) list.append(element("li", "", item));
        entry.append(element("h3", "", "미확인"), list);
    }
    if (result.posts?.length) {
        const list = element("ul", "post-list");
        for (const post of result.posts) list.append(renderPostRow({ ...post, id: post.post_id }));
        entry.append(list);
    }
    if (result.duplicate_candidates?.length) {
        const candidates = element("ol");
        for (const candidate of result.duplicate_candidates) {
            const row = element("li");
            const scores = [
                `결합 ${candidate.similarity.toFixed(2)}`,
                `제목 ${candidate.title_similarity.toFixed(2)}`,
                `본문 ${candidate.body_similarity.toFixed(2)}`,
            ];
            row.append(
                agentPostLink(candidate),
                element("p", "post-byline", `유사도 · ${scores.join(" · ")}`),
                element("p", "rag-answer", candidate.excerpt),
            );
            candidates.append(row);
        }
        entry.append(element("h3", "", "유사 게시글"), candidates);
    }
    for (const post of result.details ?? []) {
        const details = element("section");
        const title = element("h3");
        title.append(agentPostLink(post));
        details.append(title, element("p", "rag-answer", post.body));
        if (post.comments) {
            const comments = element("ul");
            for (const comment of post.comments) {
                const row = element("li");
                row.append(element("strong", "", comment.author), element("p", "rag-answer", comment.body));
                comments.append(row);
            }
            details.append(element("h4", "", `댓글 ${post.comments.length}개`), comments);
        }
        entry.append(details);
    }
}

function bindAgentForm() {
    const form = byId("agent-form");
    const field = byId("agent-question");
    const feedback = byId("agent-feedback");
    const button = form.querySelector('button[type="submit"]');
    form.addEventListener("submit", async (event) => {
        event.preventDefault();
        if (button.disabled) return;
        const question = field.value.trim();
        if (!question) {
            showStatus(feedback, "요청을 입력해 주세요.", true);
            field.focus();
            return;
        }
        const requestedAt = new Date().toISOString();
        button.disabled = true;
        showStatus(feedback, "게시판 요청을 처리 중입니다.");
        try {
            const result = await requestJson(form.action, { question });
            const answeredAt = new Date().toISOString();
            const requestTime = element("time");
            const answerTime = element("time");
            setDate(requestTime, requestedAt, longDate);
            setDate(answerTime, answeredAt, longDate);
            const times = element("div", "metadata");
            const requestLabel = element("span", "", "질문 시각 ");
            const answerLabel = element("span", "", "답변 시각 ");
            requestLabel.append(requestTime);
            answerLabel.append(answerTime);
            times.append(requestLabel, answerLabel);
            const entry = element("article", "panel rag-entry");
            entry.append(element("h2", "rag-question", question), times, element("hr", "agent-answer-divider"));
            renderAgentResult(entry, result);
            byId("agent-history").prepend(entry);
            if (result.status === "invalid_input") field.focus();
            else field.value = "";
            showStatus(feedback, "");
        } catch (error) {
            showStatus(feedback, error.message, true);
        } finally {
            button.disabled = false;
        }
    });
}

if (main.dataset.page === "agent") bindAgentForm();
if (main.dataset.page === "rag") bindRagForm();
if (main.dataset.page === "list") loadList();
if (main.dataset.page === "detail") loadDetail();
if (main.dataset.page === "form") bindPostForm();
