const form = document.querySelector("#generate-form");
const summaryInput = document.querySelector("#summary");
const submitButton = document.querySelector("#submit-button");
const sourceCount = document.querySelector("#source-count");
const formError = document.querySelector("#form-error");
const resultsList = document.querySelector("#results-list");
const resultsSummary = document.querySelector("#results-summary");
const historyCount = document.querySelector("#history-count");
const historyEmpty = document.querySelector("#history-empty");
const loadMoreButton = document.querySelector("#load-more");
const schedulerState = document.querySelector("#scheduler-state");
const schedulerNote = document.querySelector("#scheduler-note");
const previewDialog = document.querySelector("#preview-dialog");
const previewFrame = document.querySelector("#preview-frame");
const previewTitle = document.querySelector("#preview-title");
const previewOpen = document.querySelector("#preview-open");

const state = {
  jobs: [],
  filter: "all",
  nextCursor: null,
  loadedMore: false,
  posting: false,
  refreshTimer: null,
};

const statusLabels = {
  queued: "排队",
  downloading: "下载中",
  generating: "生成中",
  validating: "校验中",
  completed: "已完成",
  cached: "复用历史",
  failed: "失败",
  source_invalid: "原文无效",
  needs_refetch: "需重新抓取",
  interrupted: "已中断",
  completed_with_errors: "部分完成",
  running: "制作中",
};

document.querySelector("#today").textContent = new Intl.DateTimeFormat("zh-CN", {
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
}).format(new Date());

function countLinks(value) {
  return new Set(value.match(/https?:\/\/[^\s<>\])}]+/g) || []).size;
}

summaryInput.addEventListener("input", () => {
  const count = countLinks(summaryInput.value);
  sourceCount.textContent = count ? `识别到 ${count} 个链接` : "等待输入";
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  await submitSummary({
    summary: summaryInput.value,
    mode: new FormData(form).get("mode") || "standard",
    forceRegenerate: false,
    clearInput: true,
  });
});

async function submitSummary({ summary, mode, forceRegenerate, clearInput }) {
  if (state.posting) return;
  state.posting = true;
  setSubmitBusy(true);
  hideError();
  try {
    const response = await fetch("/api/jobs", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        summary,
        mode,
        force_regenerate: forceRegenerate,
      }),
    });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "任务创建失败");
    if (payload.job) mergeJobs([payload.job]);
    if (clearInput) {
      summaryInput.value = "";
      sourceCount.textContent = "可继续输入下一批";
      summaryInput.focus();
    }
    renderHistory();
    await refreshJobs();
  } catch (error) {
    showError(error.message);
  } finally {
    state.posting = false;
    setSubmitBusy(false);
  }
}

async function refreshJobs() {
  clearTimeout(state.refreshTimer);
  try {
    const response = await fetch("/api/jobs?limit=50", { cache: "no-store" });
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "读取历史失败");
    mergeJobs(payload.jobs || []);
    if (!state.loadedMore) state.nextCursor = payload.next_cursor;
    renderScheduler(payload.scheduler || {});
    renderHistory();
    schedulerState.textContent = "LIVE";
    schedulerState.className = "state-pill is-done";
  } catch (error) {
    schedulerState.textContent = "OFFLINE";
    schedulerState.className = "state-pill is-error";
    schedulerNote.textContent = error.message;
  } finally {
    state.refreshTimer = setTimeout(refreshJobs, 2000);
  }
}

async function loadMore() {
  if (!state.nextCursor) return;
  loadMoreButton.disabled = true;
  try {
    const response = await fetch(
      `/api/jobs?limit=50&cursor=${encodeURIComponent(state.nextCursor)}`,
      { cache: "no-store" },
    );
    const payload = await response.json();
    if (!response.ok) throw new Error(payload.error || "读取旧刊失败");
    mergeJobs(payload.jobs || []);
    state.nextCursor = payload.next_cursor;
    state.loadedMore = true;
    renderHistory();
  } catch (error) {
    showError(error.message);
  } finally {
    loadMoreButton.disabled = false;
  }
}

function mergeJobs(incoming) {
  const jobsById = new Map(state.jobs.map((job) => [job.id, job]));
  incoming.forEach((job) => jobsById.set(job.id, job));
  state.jobs = [...jobsById.values()].sort(
    (left, right) => new Date(right.created_at) - new Date(left.created_at),
  );
}

function renderScheduler(scheduler) {
  const values = {
    "downloads-active": scheduler.downloads_active || 0,
    "downloads-limit": scheduler.downloads_limit || 4,
    "downloads-queued": scheduler.downloads_queued || 0,
    "generations-active": scheduler.generations_active || 0,
    "generations-limit": scheduler.generations_limit || 2,
    "generations-queued": scheduler.generations_queued || 0,
  };
  Object.entries(values).forEach(([id, value]) => {
    document.getElementById(id).textContent = value;
  });
  const busy = values["downloads-active"] + values["generations-active"];
  const queued = values["downloads-queued"] + values["generations-queued"];
  schedulerNote.textContent = busy || queued
    ? `${busy} 个工位运行中 · ${queued} 篇等待 · 新任务仍可加入`
    : "全部工位空闲，等待新的新闻来源。";
}

function renderHistory() {
  const jobs = state.jobs.filter(matchesFilter);
  historyCount.textContent = `${state.jobs.length} 个任务 · ${jobs.length} 个当前可见`;
  resultsSummary.textContent = summarizeHistory();
  historyEmpty.hidden = jobs.length > 0;
  resultsList.replaceChildren(...jobs.map(renderJob));
  loadMoreButton.hidden = !state.nextCursor;
}

function matchesFilter(job) {
  if (state.filter === "all") return true;
  if (state.filter === "active") return ["queued", "running"].includes(job.status);
  if (state.filter === "completed") {
    return ["completed", "completed_with_errors"].includes(job.status);
  }
  return ["failed", "interrupted", "completed_with_errors"].includes(job.status)
    || (job.items || []).some(
      (item) => ["failed", "source_invalid", "needs_refetch", "interrupted"].includes(item.status)
    );
}

function summarizeHistory() {
  const active = state.jobs.filter((job) => ["queued", "running"].includes(job.status)).length;
  const completed = state.jobs.filter((job) =>
    ["completed", "completed_with_errors"].includes(job.status)
  ).length;
  return active
    ? `${active} 个任务正在制作；已有 ${completed} 个任务留下可恢复的历史记录。`
    : `当前没有运行任务；已有 ${completed} 个任务完成或部分完成。`;
}

function renderJob(job) {
  const article = document.createElement("article");
  article.className = `history-job status-${job.status}`;
  article.dataset.jobId = job.id;

  const head = document.createElement("header");
  head.className = "job-head";
  const identity = document.createElement("div");
  identity.className = "job-identity";
  const time = document.createElement("time");
  time.dateTime = job.created_at;
  time.textContent = formatDate(job.created_at);
  const mode = document.createElement("span");
  mode.className = `mode-stamp mode-${job.mode}`;
  mode.textContent = job.mode === "fast" ? "FAST" : "STANDARD";
  const id = document.createElement("span");
  id.textContent = `#${job.id.slice(0, 7).toUpperCase()}`;
  identity.append(time, mode, id);

  const status = document.createElement("div");
  status.className = "job-status";
  const statusName = document.createElement("strong");
  statusName.textContent = statusLabels[job.status] || job.status;
  const statusMessage = document.createElement("span");
  statusMessage.textContent = job.message;
  status.append(statusName, statusMessage);
  head.append(identity, status);

  const progress = document.createElement("div");
  progress.className = "job-progress";
  const fill = document.createElement("span");
  fill.style.width = `${job.progress || 0}%`;
  progress.append(fill);

  const itemList = document.createElement("div");
  itemList.className = "source-task-list";
  itemList.replaceChildren(...(job.items || []).map((item) => renderItem(job, item)));
  article.append(head, progress, itemList);
  return article;
}

function renderItem(job, item) {
  const row = document.createElement("section");
  row.className = `source-task status-${item.status}`;

  const marker = document.createElement("div");
  marker.className = "task-marker";
  marker.textContent = String(item.index + 1).padStart(2, "0");

  const copy = document.createElement("div");
  copy.className = "task-copy";
  const titleLine = document.createElement("div");
  titleLine.className = "task-title-line";
  const title = document.createElement("h3");
  title.textContent = item.title;
  const badge = document.createElement("span");
  badge.className = "task-state";
  badge.textContent = statusLabels[item.status] || item.status;
  titleLine.append(title, badge);

  const source = document.createElement("a");
  source.href = item.url;
  source.target = "_blank";
  source.rel = "noopener";
  source.textContent = item.url;

  const detail = document.createElement("div");
  detail.className = "task-detail";
  const message = document.createElement("span");
  message.textContent = item.message;
  const percentage = document.createElement("b");
  percentage.textContent = `${item.progress || 0}%`;
  detail.append(message, percentage);

  const track = document.createElement("div");
  track.className = "task-track";
  const taskFill = document.createElement("span");
  taskFill.style.width = `${item.progress || 0}%`;
  track.append(taskFill);
  copy.append(titleLine, source, detail, track);

  const actions = document.createElement("div");
  actions.className = "task-actions";
  if (item.result) {
    const preview = document.createElement("button");
    preview.type = "button";
    preview.textContent = "预览";
    preview.addEventListener("click", () => openPreview(item.result));
    const open = document.createElement("a");
    open.className = "open-link";
    open.href = item.result.html_url;
    open.target = "_blank";
    open.rel = "noopener";
    open.textContent = "打开 HTML ↗";
    const regenerate = document.createElement("button");
    regenerate.type = "button";
    regenerate.textContent = "重新生成";
    regenerate.addEventListener("click", () => resubmitItem(item, true));
    actions.append(preview, open, regenerate);
  } else if (["failed", "source_invalid", "needs_refetch", "interrupted"].includes(item.status)) {
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "retry-button";
    retry.textContent = "重新加入队列";
    retry.addEventListener("click", () => resubmitItem(item, true));
    actions.append(retry);
  }
  if (item.cache_hit) {
    const cache = document.createElement("span");
    cache.className = "cache-note";
    cache.textContent = "↳ 历史复用";
    actions.prepend(cache);
  }
  row.append(marker, copy, actions);
  return row;
}

async function resubmitItem(item, forceRegenerate) {
  const summary = `- **[${item.title}](${item.url}) — 来源: 历史任务**`;
  await submitSummary({
    summary,
    mode: item.mode || "standard",
    forceRegenerate,
    clearInput: false,
  });
}

function formatDate(value) {
  if (!value) return "时间未知";
  return new Intl.DateTimeFormat("zh-CN", {
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  }).format(new Date(value));
}

function openPreview(result) {
  previewTitle.textContent = result.title;
  previewOpen.href = result.html_url;
  previewFrame.src = result.html_url;
  previewDialog.showModal();
}

document.querySelectorAll("[data-filter]").forEach((button) => {
  button.addEventListener("click", () => {
    state.filter = button.dataset.filter;
    document.querySelectorAll("[data-filter]").forEach((entry) => {
      entry.classList.toggle("is-on", entry === button);
    });
    renderHistory();
  });
});

loadMoreButton.addEventListener("click", loadMore);
document.querySelector("#preview-close").addEventListener("click", () => previewDialog.close());
previewDialog.addEventListener("close", () => {
  previewFrame.src = "about:blank";
});
previewDialog.addEventListener("click", (event) => {
  if (event.target === previewDialog) previewDialog.close();
});

function setSubmitBusy(busy) {
  submitButton.disabled = busy;
  submitButton.querySelector("span:first-child").textContent = busy
    ? "正在入队…"
    : "加入制作队列";
}

function showError(message) {
  formError.textContent = message;
  formError.hidden = false;
}

function hideError() {
  formError.hidden = true;
  formError.textContent = "";
}

refreshJobs();
