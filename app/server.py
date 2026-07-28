#!/usr/bin/env python3
"""本地 Explainer Desk：把含链接的新闻摘要转成可访问的解读 HTML。"""

from __future__ import annotations

import argparse
import ipaddress
import itertools
import json
import mimetypes
import os
import queue
import re
import signal
import shutil
import subprocess
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, parse_qsl, unquote, urlencode, urlparse, urlunparse


ROOT = Path(__file__).resolve().parent.parent
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
RUNTIME_DIR = APP_DIR / "runtime"
JOBS_DIR = RUNTIME_DIR / "jobs"
GENERATED_DIR = RUNTIME_DIR / "generated"
PIPELINE_DIR = ROOT / "Input_ingest" / "pipeline"
INGEST_SCRIPT = PIPELINE_DIR / "ingest.py"
RENDER_SCRIPT = ROOT / "scripts" / "render.py"
VALIDATE_SCRIPT = ROOT / "scripts" / "validate.py"
OUTPUT_SCHEMA = ROOT / "schema" / "explainer.schema.json"

MAX_INPUT_CHARS = 50_000
MAX_SOURCES = 8
PUBLIC_JOB_FIELDS = {
    "id", "status", "stage", "progress", "message", "created_at",
    "updated_at", "mode", "items", "results", "errors",
}
ACTIVE_ITEM_STATUSES = {"queued", "downloading", "generating", "validating"}
SUCCESS_ITEM_STATUSES = {"completed", "cached"}
TERMINAL_ITEM_STATUSES = SUCCESS_ITEM_STATUSES | {
    "failed", "source_invalid", "needs_refetch", "interrupted",
}

MARKDOWN_ITEM_RE = re.compile(
    r"^\s*(?:-\s+)?\*\*\[([^\]]+)\]\((https?://[^)]+)\)"
    r"\s*[—–-]\s*(.*?)\*\*\s*$",
    re.M,
)
MARKDOWN_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
RAW_URL_RE = re.compile(r"https?://[^\s<>\])}]+")


class SourceInvalidError(RuntimeError):
    """抓取流程执行完成，但正文质量契约不允许进入生成。"""


class SourceNeedsRefetchError(RuntimeError):
    """已有实质内容但完整性不足，需换抓取路径后再生成。"""


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def sanitize_slug(value: str) -> str:
    value = re.sub(r"[^a-zA-Z0-9._-]+", "-", value).strip(".-").lower()
    if not value or value in {".", ".."} or "/" in value or "\\" in value:
        return "source"
    return value[:80]


def slug_from_url(url: str) -> str:
    parsed = urlparse(url)
    parts = [part for part in parsed.path.split("/") if part]
    if parsed.netloc.lower() == "github.com" and len(parts) >= 2:
        return sanitize_slug(f"{parts[0]}-{parts[1]}")
    return sanitize_slug(parts[-1] if parts else parsed.netloc)


def canonicalize_url(url: str) -> str:
    """生成缓存键：保留内容参数，仅移除 fragment 和常见追踪参数。"""
    parsed = urlparse(markdown_unescape(url))
    ignored = {
        "fbclid", "gclid", "mc_cid", "mc_eid",
        "utm_campaign", "utm_content", "utm_medium", "utm_source", "utm_term",
    }
    query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if key.lower() not in ignored
    ]
    path = parsed.path or "/"
    if path != "/":
        path = path.rstrip("/")
    return urlunparse((
        parsed.scheme.lower(),
        parsed.netloc.lower(),
        path,
        "",
        urlencode(sorted(query)),
        "",
    ))


def markdown_unescape(value: str) -> str:
    return re.sub(r"\\([\\`*_{}\[\]()#+.!-])", r"\1", value)


def normalize_summary(text: str) -> str:
    text = re.sub(
        r"(?<=\*\*)[ \t]{2,}(?=\*\*\[[^\]\n]+\]\(https?://)",
        "\n",
        text,
    )
    return markdown_unescape(text)


def normalize_json_output(text: str) -> dict:
    """从 Codex 最终消息中提取一个 JSON 对象，并拒绝尾随的非空内容。"""
    candidate = text.strip()
    fence = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", candidate, re.S | re.I)
    if fence:
        candidate = fence.group(1).strip()
    start = candidate.find("{")
    if start < 0:
        raise ValueError("Codex 输出中没有 JSON 对象")
    try:
        value, end = json.JSONDecoder().raw_decode(candidate[start:])
    except json.JSONDecodeError as exc:
        raise ValueError(f"Codex 输出不是合法 JSON：{exc}") from exc
    if candidate[start + end:].strip():
        raise ValueError("JSON 对象后仍有额外文本")
    if not isinstance(value, dict):
        raise ValueError("Codex 输出必须是 JSON 对象")
    return value


def _metadata_value(metadata: str, label: str) -> str:
    match = re.search(
        rf"{label}\s*[:：]\s*(.*?)(?=\s*\|\s*|"
        rf"\s*[（(]\s*also\s+in\s*[:：]|$)",
        metadata,
        re.I,
    )
    return match.group(1).strip() if match else ""


def parse_summary(text: str) -> list[dict]:
    """解析 newsletter 风格输入；格式不完整时退化为提取 Markdown 链接或裸 URL。"""
    normalized = normalize_summary(text)
    matches = list(MARKDOWN_ITEM_RE.finditer(normalized))
    items: list[dict] = []
    for index, match in enumerate(matches):
        title, url, metadata = match.groups()
        chunk_end = matches[index + 1].start() if index + 1 < len(matches) else len(normalized)
        chunk = normalized[match.end():chunk_end]
        score_match = re.search(r"评分\s*[:：]\s*(\d{1,3})", metadata)
        also_match = re.search(
            r"[（(]\s*also\s+in\s*[:：]\s*([^)）]+)[)）]",
            metadata,
            re.I,
        )
        brief_match = re.search(
            r"\*\*\s*简报\s*[:：]\s*(.*?)(?:\*\*\s*$|$)",
            chunk,
            re.S,
        )
        brief = ""
        if brief_match:
            brief = re.sub(r"\s+", " ", brief_match.group(1).replace("==", ""))
            brief = brief.strip(" ;；")
        items.append({
            "title": title.strip(),
            "url": url.strip(),
            "score": int(score_match.group(1)) if score_match else None,
            "source": _metadata_value(metadata, "来源"),
            "also_in": (
                [part.strip() for part in re.split(r"[,，/]", also_match.group(1)) if part.strip()]
                if also_match else []
            ),
            "brief": brief,
        })
    if not items:
        seen: set[str] = set()
        for title, url in MARKDOWN_LINK_RE.findall(normalized):
            if url not in seen:
                seen.add(url)
                items.append({"title": title.strip(), "url": url.strip()})
        for url in RAW_URL_RE.findall(normalized):
            if url not in seen:
                seen.add(url)
                items.append({"title": urlparse(url).netloc, "url": url})
    deduped: list[dict] = []
    seen_urls: set[str] = set()
    for item in items:
        url = item["url"].strip()
        if url not in seen_urls:
            seen_urls.add(url)
            deduped.append(item)
    return deduped


def assert_safe_url(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"只支持完整的 http/https 链接：{url}")
    host = parsed.hostname.lower().rstrip(".")
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".local"):
        raise ValueError(f"不允许抓取本地地址：{url}")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return
    if not address.is_global:
        raise ValueError(f"不允许抓取内网或保留地址：{url}")


def unique_slugs(items: list[dict]) -> list[dict]:
    seen: set[str] = set()
    normalized: list[dict] = []
    for item in items:
        base = slug_from_url(item["url"])
        slug = base
        suffix = 2
        while slug in seen:
            slug = f"{base}-{suffix}"
            suffix += 1
        seen.add(slug)
        normalized.append({**item, "slug": slug})
    return normalized


@dataclass
class SourceTask:
    id: str
    index: int
    title: str
    url: str
    canonical_url: str
    slug: str
    source_context: dict
    mode: str = "standard"
    status: str = "queued"
    stage: str = "download"
    progress: int = 0
    message: str = "等待下载"
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    result: dict | None = None
    error: str | None = None
    cache_hit: bool = False
    cache_source_job_id: str | None = None

    def public_dict(self) -> dict:
        return {
            "id": self.id,
            "index": self.index,
            "title": self.title,
            "url": self.url,
            "canonical_url": self.canonical_url,
            "slug": self.slug,
            "mode": self.mode,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "message": self.message,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "result": self.result,
            "error": self.error,
            "cache_hit": self.cache_hit,
            "cache_source_job_id": self.cache_source_job_id,
        }

    def storage_dict(self) -> dict:
        return {**self.public_dict(), "source_context": self.source_context}

    @classmethod
    def from_dict(cls, raw: dict, index: int = 0) -> "SourceTask":
        context = dict(raw.get("source_context") or raw)
        url = str(raw.get("url") or context.get("url") or "")
        return cls(
            id=str(raw.get("id") or uuid.uuid4().hex[:12]),
            index=int(raw.get("index", index)),
            title=str(raw.get("title") or context.get("title") or slug_from_url(url)),
            url=url,
            canonical_url=str(raw.get("canonical_url") or canonicalize_url(url)),
            slug=sanitize_slug(str(raw.get("slug") or context.get("slug") or slug_from_url(url))),
            source_context=context,
            mode=str(raw.get("mode") or "standard"),
            status=str(raw.get("status") or "queued"),
            stage=str(raw.get("stage") or "download"),
            progress=int(raw.get("progress") or 0),
            message=str(raw.get("message") or "等待下载"),
            created_at=str(raw.get("created_at") or utc_now()),
            updated_at=str(raw.get("updated_at") or utc_now()),
            result=raw.get("result"),
            error=raw.get("error"),
            cache_hit=bool(raw.get("cache_hit", False)),
            cache_source_job_id=raw.get("cache_source_job_id"),
        )


@dataclass
class Job:
    id: str
    summary: str
    items: list[SourceTask]
    mode: str = "standard"
    force_regenerate: bool = False
    status: str = "queued"
    stage: str = "queued"
    progress: int = 0
    message: str = "任务已进入队列"
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)

    def refresh(self) -> None:
        if not self.items:
            self.status, self.stage, self.progress = "failed", "failed", 0
            self.message = "任务没有可处理的来源"
            return
        statuses = [item.status for item in self.items]
        success_count = sum(status in SUCCESS_ITEM_STATUSES for status in statuses)
        failed_count = sum(
            status in {"failed", "source_invalid", "needs_refetch", "interrupted"}
            for status in statuses
        )
        active = [item for item in self.items if item.status in ACTIVE_ITEM_STATUSES]
        self.progress = round(sum(item.progress for item in self.items) / len(self.items))
        if active:
            self.status = "running" if any(item.status != "queued" for item in active) else "queued"
            self.stage = next(
                (stage for stage in ("validating", "generating", "downloading", "queued")
                 if any(item.status == stage for item in active)),
                "queued",
            )
            self.message = f"{success_count}/{len(self.items)} 已完成 · {len(active)} 处理中或排队"
        elif success_count == len(self.items):
            self.status, self.stage, self.progress = "completed", "complete", 100
            self.message = f"已生成 {success_count} 个解释页"
        elif success_count:
            self.status, self.stage = "completed_with_errors", "complete"
            self.message = f"已生成 {success_count} 个解释页，{failed_count} 个未完成"
        elif all(status == "interrupted" for status in statuses):
            self.status, self.stage = "interrupted", "interrupted"
            self.message = "任务因服务停止而中断，可重新提交"
        else:
            self.status, self.stage = "failed", "failed"
            self.message = "所有来源都未完成"

    def public_dict(self) -> dict:
        self.refresh()
        item_dicts = [item.public_dict() for item in self.items]
        results = [
            item.result for item in self.items
            if item.status in SUCCESS_ITEM_STATUSES and item.result
        ]
        errors = [
            {"source": item.url, "stage": item.stage, "message": item.error}
            for item in self.items if item.error
        ]
        return {
            "id": self.id,
            "status": self.status,
            "stage": self.stage,
            "progress": self.progress,
            "message": self.message,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "mode": self.mode,
            "items": item_dicts,
            "results": results,
            "errors": errors,
        }

    def storage_dict(self) -> dict:
        return {
            **self.public_dict(),
            "summary": self.summary,
            "force_regenerate": self.force_regenerate,
            "items": [item.storage_dict() for item in self.items],
        }


class JobStore:
    def __init__(
        self,
        jobs_dir: Path = JOBS_DIR,
        generated_dir: Path = GENERATED_DIR,
        load_existing: bool = True,
    ) -> None:
        self.jobs_dir = Path(jobs_dir)
        self.generated_dir = Path(generated_dir)
        self._jobs: dict[str, Job] = {}
        self._cache: dict[str, tuple[str, dict]] = {}
        self._lock = threading.RLock()
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self.generated_dir.mkdir(parents=True, exist_ok=True)
        if load_existing:
            self.load_existing()

    def create(
        self,
        summary: str,
        items: list[dict],
        mode: str = "standard",
        force_regenerate: bool = False,
    ) -> Job:
        source_tasks = [
            SourceTask(
                id=uuid.uuid4().hex[:12],
                index=index,
                title=str(item.get("title") or slug_from_url(item["url"])),
                url=item["url"],
                canonical_url=canonicalize_url(item["url"]),
                slug=item["slug"],
                source_context=dict(item),
                mode=mode,
            )
            for index, item in enumerate(items)
        ]
        job = Job(
            id=uuid.uuid4().hex,
            summary=summary,
            items=source_tasks,
            mode=mode,
            force_regenerate=force_regenerate,
        )
        with self._lock:
            self._jobs[job.id] = job
            job_dir = self.jobs_dir / job.id
            job_dir.mkdir(parents=True, exist_ok=True)
            (job_dir / "input.md").write_text(summary, encoding="utf-8")
            (job_dir / "manifest.json").write_text(
                json.dumps(
                    {"items": [item.source_context for item in source_tasks]},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            self._persist(job)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def get_item(self, job_id: str, item_id: str) -> tuple[Job, SourceTask] | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if not job:
                return None
            item = next((entry for entry in job.items if entry.id == item_id), None)
            return (job, item) if item else None

    def update_item(self, job_id: str, item_id: str, **changes) -> SourceTask | None:
        with self._lock:
            pair = self.get_item(job_id, item_id)
            if not pair:
                return None
            job, item = pair
            for key, value in changes.items():
                setattr(item, key, value)
            item.updated_at = utc_now()
            job.updated_at = item.updated_at
            job.refresh()
            self._persist(job)
            if item.status in SUCCESS_ITEM_STATUSES and item.result:
                self._cache[item.canonical_url] = (job.id, dict(item.result))
            return item

    def list_jobs(self, limit: int = 50, cursor: str | None = None) -> tuple[list[dict], str | None]:
        with self._lock:
            ordered = sorted(
                self._jobs.values(),
                key=lambda job: (job.created_at, job.id),
                reverse=True,
            )
            start = 0
            if cursor:
                start = next(
                    (index + 1 for index, job in enumerate(ordered) if job.id == cursor),
                    len(ordered),
                )
            page = ordered[start:start + limit]
            next_cursor = page[-1].id if start + limit < len(ordered) and page else None
            return [job.public_dict() for job in page], next_cursor

    def cache_lookup(self, canonical_url: str) -> tuple[str, dict] | None:
        with self._lock:
            cached = self._cache.get(canonical_url)
            if not cached:
                return None
            job_id, result = cached
            if not self._result_exists(result):
                self._cache.pop(canonical_url, None)
                return None
            return job_id, dict(result)

    def load_existing(self) -> None:
        with self._lock:
            self._jobs.clear()
            self._cache.clear()
            for status_path in sorted(self.jobs_dir.glob("*/status.json")):
                try:
                    job = self._load_job(status_path)
                except (OSError, ValueError, TypeError, json.JSONDecodeError) as exc:
                    print(f"⚠ 跳过损坏的历史任务 {status_path.parent.name}: {exc}")
                    continue
                self._jobs[job.id] = job
                self._persist(job)
            for job in sorted(self._jobs.values(), key=lambda entry: entry.created_at):
                for item in job.items:
                    if item.status in SUCCESS_ITEM_STATUSES and item.result:
                        self._cache[item.canonical_url] = (job.id, dict(item.result))

    def _load_job(self, status_path: Path) -> Job:
        raw = json.loads(status_path.read_text(encoding="utf-8"))
        job_id = str(raw.get("id") or status_path.parent.name)
        manifest_path = status_path.parent / "manifest.json"
        manifest_items: list[dict] = []
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest_items = manifest.get("items", []) if isinstance(manifest, dict) else manifest
        if raw.get("items"):
            items = [
                SourceTask.from_dict(item, index)
                for index, item in enumerate(raw["items"])
            ]
        else:
            items = self._upgrade_legacy_items(raw, manifest_items)
        job = Job(
            id=job_id,
            summary=str(raw.get("summary") or ""),
            items=items,
            mode=str(raw.get("mode") or "standard"),
            force_regenerate=bool(raw.get("force_regenerate", False)),
            status=str(raw.get("status") or "queued"),
            stage=str(raw.get("stage") or "queued"),
            progress=int(raw.get("progress") or 0),
            message=str(raw.get("message") or ""),
            created_at=str(raw.get("created_at") or utc_now()),
            updated_at=str(raw.get("updated_at") or raw.get("created_at") or utc_now()),
        )
        for item in job.items:
            if item.status in ACTIVE_ITEM_STATUSES:
                item.status = "interrupted"
                item.stage = "interrupted"
                item.message = "服务重启前任务仍在运行，已标记为中断"
                item.error = item.error or "服务停止导致生成中断"
            if item.status in SUCCESS_ITEM_STATUSES and (
                not item.result or not self._result_exists(item.result)
            ):
                item.status = "failed"
                item.stage = "failed"
                item.progress = min(item.progress, 99)
                item.message = "历史 HTML 文件缺失"
                item.error = "历史记录存在，但生成的 HTML 文件已不存在"
                item.result = None
        job.refresh()
        return job

    def _upgrade_legacy_items(self, raw: dict, manifest_items: list[dict]) -> list[SourceTask]:
        results = {
            result.get("slug") or result.get("source_url"): result
            for result in raw.get("results", [])
        }
        errors = raw.get("errors", [])
        items: list[SourceTask] = []
        for index, context in enumerate(manifest_items):
            task = SourceTask.from_dict(context, index)
            result = results.get(task.slug) or results.get(task.url)
            error = next(
                (entry.get("message") for entry in errors if entry.get("source") == task.url),
                None,
            )
            if result:
                task.status, task.stage, task.progress = "completed", "complete", 100
                task.message, task.result = "已从旧版历史恢复", result
            elif raw.get("status") in {"queued", "running"}:
                task.status, task.stage = "interrupted", "interrupted"
                task.message = "旧版任务在服务停止前未完成"
                task.error = error or "服务停止导致生成中断"
            else:
                task.status, task.stage = "failed", "failed"
                task.message = "旧版任务未生成可用 HTML"
                task.error = error or "没有可恢复的生成结果"
            items.append(task)
        return items

    def _result_exists(self, result: dict) -> bool:
        html_url = str(result.get("html_url") or "")
        match = re.fullmatch(
            r"/generated/([a-f0-9]{32})/([a-z0-9._-]+)/index\.html",
            html_url,
        )
        return bool(
            match
            and (self.generated_dir / match.group(1) / match.group(2) / "index.html").is_file()
        )

    def _persist(self, job: Job) -> None:
        job_dir = self.jobs_dir / job.id
        job_dir.mkdir(parents=True, exist_ok=True)
        status_path = job_dir / "status.json"
        temp_path = job_dir / f".status.{threading.get_ident()}.tmp"
        temp_path.write_text(
            json.dumps(job.storage_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        os.replace(temp_path, status_path)


class GenerationService:
    def __init__(
        self,
        store: JobStore,
        download_workers: int | None = None,
        generation_workers: int | None = None,
        auto_start: bool = True,
    ) -> None:
        self.store = store
        self.download_workers = max(
            1,
            download_workers or int(os.getenv("EXPLANATION_DOWNLOAD_CONCURRENCY", "4")),
        )
        self.generation_workers = max(
            1,
            generation_workers or int(os.getenv("EXPLANATION_GENERATION_CONCURRENCY", "2")),
        )
        self.codex_bin = os.getenv("EXPLANATION_CODEX_BIN", shutil.which("codex") or "codex")
        self.codex_model = os.getenv("EXPLANATION_CODEX_MODEL", "gpt-5.6-sol").strip()
        self.standard_reasoning = os.getenv("EXPLANATION_CODEX_REASONING", "medium").strip()
        self.fast_reasoning = os.getenv("EXPLANATION_FAST_REASONING", "low").strip()
        self.timeout = int(os.getenv("EXPLANATION_GENERATION_TIMEOUT", "1800"))
        self.standard_attempts = max(
            1, int(os.getenv("EXPLANATION_GENERATION_ATTEMPTS", "3"))
        )
        self.fast_attempts = max(
            1, int(os.getenv("EXPLANATION_FAST_ATTEMPTS", "2"))
        )
        self._download_queue: queue.PriorityQueue = queue.PriorityQueue()
        self._generation_queue: queue.PriorityQueue = queue.PriorityQueue()
        self._sequence = itertools.count()
        self._threads: list[threading.Thread] = []
        self._stop_event = threading.Event()
        self._coord_lock = threading.RLock()
        self._active_downloads = 0
        self._active_generations = 0
        self._owner_by_url: dict[str, tuple[str, str]] = {}
        self._followers: dict[tuple[str, str], list[tuple[str, str]]] = {}
        if auto_start:
            self.start_workers()

    def start_workers(self) -> None:
        if self._threads:
            return
        for index in range(self.download_workers):
            self._spawn_worker(self._download_worker, f"explainer-download-{index + 1}")
        for index in range(self.generation_workers):
            self._spawn_worker(self._generation_worker, f"explainer-generate-{index + 1}")

    def _spawn_worker(self, target, name: str) -> None:
        thread = threading.Thread(target=target, name=name, daemon=True)
        thread.start()
        self._threads.append(thread)

    def start(self, job: Job) -> None:
        for item in job.items:
            if not job.force_regenerate:
                cached = self.store.cache_lookup(item.canonical_url)
                if cached:
                    source_job_id, result = cached
                    self.store.update_item(
                        job.id,
                        item.id,
                        status="cached",
                        stage="complete",
                        progress=100,
                        message="已复用历史解释页",
                        result=result,
                        error=None,
                        cache_hit=True,
                        cache_source_job_id=source_job_id,
                    )
                    continue
                with self._coord_lock:
                    owner = self._owner_by_url.get(item.canonical_url)
                    if owner:
                        self._followers.setdefault(owner, []).append((job.id, item.id))
                        self.store.update_item(
                            job.id,
                            item.id,
                            status="queued",
                            stage="generate",
                            progress=10,
                            message="同一链接正在生成，等待复用结果",
                        )
                        continue
                    self._owner_by_url[item.canonical_url] = (job.id, item.id)
                    self._followers.setdefault((job.id, item.id), [])
            self._enqueue_download(job, item)

    def _enqueue_download(self, job: Job, item: SourceTask) -> None:
        position = self._download_queue.qsize() + 1
        self.store.update_item(
            job.id,
            item.id,
            status="queued",
            stage="download",
            progress=2,
            message=f"等待下载 · 队列约第 {position} 位",
        )
        self._download_queue.put((item.index, next(self._sequence), job.id, item.id))

    def scheduler_snapshot(self) -> dict:
        with self._coord_lock:
            return {
                "downloads_active": self._active_downloads,
                "downloads_limit": self.download_workers,
                "downloads_queued": self._download_queue.qsize(),
                "generations_active": self._active_generations,
                "generations_limit": self.generation_workers,
                "generations_queued": self._generation_queue.qsize(),
            }

    def shutdown(self, wait: bool = True) -> None:
        self._stop_event.set()
        for _ in range(self.download_workers):
            self._download_queue.put((10**9, next(self._sequence), None, None))
        for _ in range(self.generation_workers):
            self._generation_queue.put((10**9, next(self._sequence), None, None, None))
        if wait:
            for thread in self._threads:
                thread.join(timeout=3)

    def _download_worker(self) -> None:
        while not self._stop_event.is_set():
            _, _, job_id, item_id = self._download_queue.get()
            if job_id is None:
                self._download_queue.task_done()
                break
            with self._coord_lock:
                self._active_downloads += 1
            try:
                pair = self.store.get_item(job_id, item_id)
                if not pair or pair[1].status not in ACTIVE_ITEM_STATUSES:
                    continue
                job, item = pair
                self.store.update_item(
                    job.id,
                    item.id,
                    status="downloading",
                    stage="download",
                    progress=8,
                    message="正在抓取原文与来源元数据",
                )
                source_dir = self._run_ingest_item(job, item)
                content_status = self._validate_ingest_output(source_dir)
                self.store.update_item(
                    job.id,
                    item.id,
                    status="queued",
                    stage="generate",
                    progress=30,
                    message=(
                        f"下载完成（{content_status}）· 等待生成，"
                        f"前方约 {self._generation_queue.qsize()} 篇"
                    ),
                )
                self._generation_queue.put(
                    (item.index, next(self._sequence), job.id, item.id, str(source_dir))
                )
            except SourceInvalidError as exc:
                self._finish_source_invalid(job_id, item_id, str(exc))
            except SourceNeedsRefetchError as exc:
                self._finish_needs_refetch(job_id, item_id, str(exc))
            except Exception as exc:
                self._finish_failure(job_id, item_id, "download", str(exc))
            finally:
                with self._coord_lock:
                    self._active_downloads -= 1
                self._download_queue.task_done()

    def _generation_worker(self) -> None:
        while not self._stop_event.is_set():
            priority, _, job_id, item_id, source_dir_raw = self._generation_queue.get()
            if job_id is None:
                self._generation_queue.task_done()
                break
            with self._coord_lock:
                self._active_generations += 1
            try:
                pair = self.store.get_item(job_id, item_id)
                if not pair or pair[1].status not in ACTIVE_ITEM_STATUSES:
                    continue
                job, item = pair
                lower_items_not_enqueued_or_downloading = any(
                    entry.index < item.index
                    and entry.status in ACTIVE_ITEM_STATUSES
                    and (entry.stage == "download" or entry.status == "queued")
                    for entry in job.items
                )
                if lower_items_not_enqueued_or_downloading:
                    self._generation_queue.put(
                        (priority, next(self._sequence), job_id, item_id, source_dir_raw)
                    )
                    time.sleep(0.02)
                    continue
                job_dir = self.store.jobs_dir / job.id
                content_path = job_dir / "content" / f"{item.slug}.content.json"
                html_path = self.store.generated_dir / job.id / item.slug / "index.html"
                self.store.update_item(
                    job.id,
                    item.id,
                    status="generating",
                    stage="generate",
                    progress=38,
                    message=f"正在生成解释页 · 生成并发 {self._active_generations}/{self.generation_workers}",
                )
                self._generate_one(
                    Path(source_dir_raw),
                    content_path,
                    html_path,
                    job_dir / f"{item.slug}.log",
                    job,
                    item,
                )
                result = {
                    "title": item.title,
                    "source_url": item.url,
                    "html_url": f"/generated/{job.id}/{item.slug}/index.html",
                    "slug": item.slug,
                }
                self.store.update_item(
                    job.id,
                    item.id,
                    status="completed",
                    stage="complete",
                    progress=100,
                    message="解释页已生成并通过校验",
                    result=result,
                    error=None,
                )
                self._resolve_followers(job, item, result=result)
            except Exception as exc:
                self._finish_failure(job_id, item_id, "generate", str(exc))
            finally:
                with self._coord_lock:
                    self._active_generations -= 1
                self._generation_queue.task_done()

    def _run_ingest_item(self, job: Job, item: SourceTask) -> Path:
        python_bin = PIPELINE_DIR / ".venv" / "bin" / "python"
        if not python_bin.exists():
            raise RuntimeError("抓取环境不存在，请先在 Input_ingest/pipeline 运行 uv sync")
        job_dir = self.store.jobs_dir / job.id
        ingested_dir = job_dir / "ingested"
        ingested_dir.mkdir(parents=True, exist_ok=True)
        manifest_path = job_dir / f"manifest-{item.id}.json"
        manifest_path.write_text(
            json.dumps({"items": [item.source_context]}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        command = [
            str(python_bin),
            str(INGEST_SCRIPT),
            "--manifest",
            str(manifest_path),
            "--out",
            str(ingested_dir),
        ]
        result = subprocess.run(
            command,
            cwd=PIPELINE_DIR,
            capture_output=True,
            text=True,
            timeout=self.timeout,
        )
        (job_dir / f"{item.slug}.ingest.log").write_text(
            f"$ {' '.join(command)}\n\nSTDOUT\n{result.stdout}\n\nSTDERR\n{result.stderr}",
            encoding="utf-8",
        )
        source_dir = ingested_dir / item.slug
        return source_dir

    def _validate_ingest_output(self, source_dir: Path) -> str:
        """读取 ingest 的质量契约；文件存在不再等于正文有效。"""
        report_path = source_dir / "ingest-report.json"
        if not report_path.exists():
            raise RuntimeError("抓取结果缺 ingest-report.json，无法验证正文质量")
        try:
            report = json.loads(report_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError, TypeError) as exc:
            raise RuntimeError(f"ingest-report.json 无法读取: {exc}") from exc

        content_status = report.get("content_status")
        quality = report.get("content_quality") or {}
        if content_status == "invalid":
            reasons = quality.get("reasons") or ["未取得可解释的目标正文"]
            raise SourceInvalidError("来源正文无效：" + "；".join(map(str, reasons)))
        if content_status == "degraded":
            reasons = quality.get("reasons") or ["正文完整性不足"]
            raise SourceNeedsRefetchError("来源需要重新抓取：" + "；".join(map(str, reasons)))
        if content_status != "valid":
            raise RuntimeError(f"抓取报告缺合法 content_status: {content_status!r}")

        artifacts = {
            artifact.get("name"): artifact
            for artifact in report.get("artifacts", [])
            if isinstance(artifact, dict)
        }
        for name in ("original.md", "source-metadata.json", "evidence.json"):
            path = source_dir / name
            artifact = artifacts.get(name)
            if not path.exists() or not artifact or not artifact.get("ok"):
                detail = (artifact or {}).get("error") or "文件或成功标记缺失"
                raise RuntimeError(f"{name} 不满足生成契约：{detail}")
        return content_status

    def _finish_failure(self, job_id: str, item_id: str, stage: str, error: str) -> None:
        pair = self.store.get_item(job_id, item_id)
        if not pair:
            return
        job, item = pair
        self.store.update_item(
            job.id,
            item.id,
            status="failed",
            stage=stage,
            progress=min(item.progress, 99),
            message="处理失败，可重新生成",
            error=error,
            result=None,
        )
        self._resolve_followers(job, item, error=error)

    def _finish_source_invalid(self, job_id: str, item_id: str, error: str) -> None:
        pair = self.store.get_item(job_id, item_id)
        if not pair:
            return
        job, item = pair
        self.store.update_item(
            job.id,
            item.id,
            status="source_invalid",
            stage="source_validation",
            progress=min(item.progress, 99),
            message="来源正文无效，已阻止生成解释页",
            error=error,
            result=None,
        )
        self._resolve_followers(job, item, error=error)

    def _finish_needs_refetch(self, job_id: str, item_id: str, error: str) -> None:
        pair = self.store.get_item(job_id, item_id)
        if not pair:
            return
        job, item = pair
        self.store.update_item(
            job.id,
            item.id,
            status="needs_refetch",
            stage="source_validation",
            progress=min(item.progress, 99),
            message="原文可能不完整，已暂停生成并等待重新抓取",
            error=error,
            result=None,
        )
        self._resolve_followers(job, item, error=error)

    def _resolve_followers(
        self,
        job: Job,
        item: SourceTask,
        result: dict | None = None,
        error: str | None = None,
    ) -> None:
        owner = (job.id, item.id)
        with self._coord_lock:
            if self._owner_by_url.get(item.canonical_url) != owner:
                return
            self._owner_by_url.pop(item.canonical_url, None)
            followers = self._followers.pop(owner, [])
        for follower_job_id, follower_item_id in followers:
            if result:
                self.store.update_item(
                    follower_job_id,
                    follower_item_id,
                    status="cached",
                    stage="complete",
                    progress=100,
                    message="同一链接生成完成，已复用结果",
                    result=dict(result),
                    error=None,
                    cache_hit=True,
                    cache_source_job_id=job.id,
                )
            else:
                self.store.update_item(
                    follower_job_id,
                    follower_item_id,
                    status="failed",
                    stage="generate",
                    progress=99,
                    message="关联的同链接任务失败，可重新生成",
                    result=None,
                    error=f"关联任务失败：{error}",
                )

    def _generate_one(
        self,
        source_dir: Path,
        content_path: Path,
        html_path: Path,
        log_path: Path,
        job: Job,
        item: SourceTask,
    ) -> None:
        content_path.parent.mkdir(parents=True, exist_ok=True)
        html_path.parent.mkdir(parents=True, exist_ok=True)
        attempts = self.fast_attempts if item.mode == "fast" else self.standard_attempts
        reasoning = self.fast_reasoning if item.mode == "fast" else self.standard_reasoning
        logs: list[str] = []
        validation_error = ""
        for attempt in range(1, attempts + 1):
            prompt = (
                self._initial_prompt(source_dir) if attempt == 1
                else self._repair_prompt(source_dir, content_path, validation_error)
            )
            command = [
                self.codex_bin,
                "exec",
                "--sandbox",
                "read-only",
                "--skip-git-repo-check",
                "--ephemeral",
                "--ignore-user-config",
                "-C",
                str(ROOT),
                "-c",
                "mcp_servers={}",
                "-o",
                str(content_path),
            ]
            if self.codex_model:
                command.extend(["--model", self.codex_model])
            if reasoning:
                command.extend(["-c", f'model_reasoning_effort="{reasoning}"'])
            command.append(prompt)
            exit_code, process_output = self._run_codex_with_progress(
                command, job.id, item.id, attempt, attempts, log_path
            )
            logs.append(f"ATTEMPT {attempt}\nEXIT {exit_code}\n{process_output}\n")
            if exit_code != 0 or not content_path.exists():
                validation_error = (
                    f"Codex 退出码 {exit_code}: {process_output[-1500:]}"
                )
                continue
            try:
                normalized = normalize_json_output(content_path.read_text(encoding="utf-8"))
            except ValueError as exc:
                validation_error = str(exc)
                continue
            content_path.write_text(
                json.dumps(normalized, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            self.store.update_item(
                job.id,
                item.id,
                status="validating",
                stage="validate",
                progress=82,
                message=f"正在渲染并校验 · 第 {attempt}/{attempts} 轮",
            )
            render = subprocess.run(
                ["python3", str(RENDER_SCRIPT), str(content_path), str(html_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=120,
            )
            logs.append(
                f"RENDER {attempt}\nEXIT {render.returncode}\n"
                f"STDOUT\n{render.stdout}\nSTDERR\n{render.stderr}\n"
            )
            if render.returncode != 0:
                validation_error = f"渲染失败：{(render.stderr or render.stdout)[-2000:]}"
                continue
            validate = subprocess.run(
                ["python3", str(VALIDATE_SCRIPT), str(html_path), str(content_path)],
                cwd=ROOT,
                capture_output=True,
                text=True,
                timeout=120,
            )
            logs.append(
                f"VALIDATE {attempt}\nEXIT {validate.returncode}\n"
                f"STDOUT\n{validate.stdout}\nSTDERR\n{validate.stderr}\n"
            )
            if validate.returncode == 0:
                log_path.write_text("\n".join(logs), encoding="utf-8")
                return
            validation_error = (validate.stdout + "\n" + validate.stderr)[-5000:]
        log_path.write_text("\n".join(logs), encoding="utf-8")
        raise RuntimeError(
            f"连续 {attempts} 次仍未通过校验：{validation_error[-1200:]}"
        )

    def _run_codex_with_progress(
        self,
        command: list[str],
        job_id: str,
        item_id: str,
        attempt: int,
        attempts: int,
        log_path: Path,
    ) -> tuple[int, str]:
        temp_path = log_path.with_name(f".{log_path.stem}.attempt-{attempt}.tmp")
        started = time.monotonic()
        last_update = 0.0
        with temp_path.open("w+", encoding="utf-8") as output:
            process = subprocess.Popen(
                command,
                cwd=ROOT,
                stdout=output,
                stderr=subprocess.STDOUT,
                text=True,
                start_new_session=True,
            )
            timed_out = False
            while process.poll() is None:
                elapsed = time.monotonic() - started
                if elapsed > self.timeout:
                    timed_out = True
                    self._terminate_process(process)
                    break
                if elapsed - last_update >= 5:
                    progress = min(76, 40 + int(elapsed / 12))
                    self.store.update_item(
                        job_id,
                        item_id,
                        status="generating",
                        stage="generate",
                        progress=progress,
                        message=(
                            f"正在生成 · 第 {attempt}/{attempts} 轮 · "
                            f"已用时 {int(elapsed // 60)}分{int(elapsed % 60):02d}秒"
                        ),
                    )
                    last_update = elapsed
                time.sleep(1)
            exit_code = process.wait(timeout=10)
            output.flush()
            output.seek(0)
            combined = output.read()
        temp_path.unlink(missing_ok=True)
        if timed_out:
            return 124, combined + "\n生成超时"
        return exit_code, combined

    @staticmethod
    def _terminate_process(process: subprocess.Popen) -> None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=5)
        except (ProcessLookupError, subprocess.TimeoutExpired):
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass

    @staticmethod
    def _initial_prompt(source_dir: Path) -> str:
        return f"""
你正在 explanation_html 项目中生成一个中文解释页的结构化中间层。

必须完整阅读并遵循：
- {ROOT / "SKILL.md"}
- {ROOT / "middle_process" / "original-to-explainer-transform-rules.md"}
- {ROOT / "middle_process" / "component-library.md"}
- {OUTPUT_SCHEMA}

本次唯一事实输入：
- 原文：{source_dir / "original.md"}
- 来源元数据：{source_dir / "source-metadata.json"}
- 抓取报告：{source_dir / "ingest-report.json"}
- 可审计证据包：{source_dir / "evidence.json"}

要求：
1. 先理解原文和来源身份，再生成完整 explainer content JSON。
2. 输出 schema_version=2；article_type 与 source.kind 分开判断。指南用 guide，
   开源仓库用 open_source_project，访谈观点用 interview_opinion；视频来源 kind=video。
3. 先填写 editorial_plan，再按 question_chain 组织 sections，保留
   must_preserve_examples 中的代码、命令、表格、图片或 transcript 观点。
4. 来源为 GitHub 仓库或 Product Hunt 时，严格填写 source_profile 和全部来源字段。
5. 不要把输入简报或未抓取的链接当成事实。evidence.json 默认只有原文；
   没有站外证据就把 external_questions 保留为待核验，不得伪造外部参考。
6. evidence、verification.sources、section.citations 和 external facts 必须通过
   evidence.id 绑定；所有来源必须有可点击 URL 与来源等级。
7. facts_ledger 的 L0/L0-B 必须填写原文 source_span，且 keyphrase 必须真实
   出现在正文 sections 中。
8. board 必须包含带自有 jx-* CSS 的 figure_svg；漫画按叙事需要使用 4-5 卡。
9. 只输出一个符合 schema 的 JSON 对象，不要 Markdown、代码围栏或解释文字。
""".strip()

    @staticmethod
    def _repair_prompt(source_dir: Path, content_path: Path, error: str) -> str:
        return f"""
修复一个 explanation_html 中间层 JSON。请完整读取：
- 原文：{source_dir / "original.md"}
- 来源元数据：{source_dir / "source-metadata.json"}
- 可审计证据包：{source_dir / "evidence.json"}
- 当前 JSON：{content_path}
- 项目规则：{ROOT / "SKILL.md"}
- 转化规则：{ROOT / "middle_process" / "original-to-explainer-transform-rules.md"}
- 组件库：{ROOT / "middle_process" / "component-library.md"}

上一轮渲染或校验错误：
{error}

保持事实忠实，逐项修掉错误。只输出一个符合 schema 的完整 JSON 对象，
不要 Markdown、代码围栏或解释文字。
""".strip()


STORE = JobStore()
SERVICE = GenerationService(STORE)


class AppHandler(BaseHTTPRequestHandler):
    server_version = "ExplainerDesk/1.0"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        if path == "/":
            self._serve_file(STATIC_DIR / "index.html")
            return
        if path.startswith("/static/"):
            self._serve_under(STATIC_DIR, path.removeprefix("/static/"))
            return
        if path == "/api/jobs":
            query = parse_qs(parsed.query)
            try:
                limit = min(100, max(1, int(query.get("limit", ["50"])[0])))
            except ValueError:
                self._json({"error": "limit 必须是整数"}, HTTPStatus.BAD_REQUEST)
                return
            cursor = query.get("cursor", [None])[0]
            jobs, next_cursor = STORE.list_jobs(limit=limit, cursor=cursor)
            self._json({
                "jobs": jobs,
                "next_cursor": next_cursor,
                "scheduler": SERVICE.scheduler_snapshot(),
            })
            return
        match = re.fullmatch(r"/api/jobs/([a-f0-9]{32})", path)
        if match:
            job = STORE.get(match.group(1))
            if not job:
                self._json({"error": "任务不存在或服务已重启"}, HTTPStatus.NOT_FOUND)
                return
            self._json(job.public_dict())
            return
        match = re.fullmatch(
            r"/generated/([a-f0-9]{32})/([a-z0-9._-]+)/index\.html", path,
        )
        if match:
            self._serve_file(
                STORE.generated_dir / match.group(1) / match.group(2) / "index.html",
                generated=True,
            )
            return
        self._json({"error": "路径不存在"}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/api/jobs":
            self._json({"error": "路径不存在"}, HTTPStatus.NOT_FOUND)
            return
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            self._json({"error": "Content-Length 非法"}, HTTPStatus.BAD_REQUEST)
            return
        if content_length <= 0 or content_length > MAX_INPUT_CHARS * 4:
            self._json({"error": "请求体为空或过大"}, HTTPStatus.REQUEST_ENTITY_TOO_LARGE)
            return
        try:
            payload = json.loads(self.rfile.read(content_length))
            summary = str(payload.get("summary", "")).strip()
            mode = str(payload.get("mode", "standard")).strip().lower()
            force_regenerate = bool(payload.get("force_regenerate", False))
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._json({"error": "请求体必须是 JSON"}, HTTPStatus.BAD_REQUEST)
            return
        if not summary:
            self._json({"error": "请粘贴至少一个含链接的新闻摘要"}, HTTPStatus.BAD_REQUEST)
            return
        if len(summary) > MAX_INPUT_CHARS:
            self._json({"error": f"摘要不能超过 {MAX_INPUT_CHARS} 字"}, HTTPStatus.BAD_REQUEST)
            return
        if mode not in {"standard", "fast"}:
            self._json({"error": "mode 仅支持 standard 或 fast"}, HTTPStatus.BAD_REQUEST)
            return
        items = parse_summary(summary)
        if not items:
            self._json({"error": "没有识别到 http/https 链接"}, HTTPStatus.BAD_REQUEST)
            return
        if len(items) > MAX_SOURCES:
            self._json({"error": f"一次最多处理 {MAX_SOURCES} 个来源"}, HTTPStatus.BAD_REQUEST)
            return
        try:
            for item in items:
                assert_safe_url(item["url"])
        except ValueError as exc:
            self._json({"error": str(exc)}, HTTPStatus.BAD_REQUEST)
            return
        job = STORE.create(
            summary,
            unique_slugs(items),
            mode=mode,
            force_regenerate=force_regenerate,
        )
        SERVICE.start(job)
        self._json(
            {
                "job_id": job.id,
                "source_count": len(items),
                "status": job.status,
                "job": job.public_dict(),
            },
            HTTPStatus.ACCEPTED,
        )

    def _serve_under(self, root: Path, relative: str) -> None:
        target = (root / relative).resolve()
        try:
            target.relative_to(root.resolve())
        except ValueError:
            self._json({"error": "非法路径"}, HTTPStatus.BAD_REQUEST)
            return
        self._serve_file(target)

    def _serve_file(self, path: Path, generated: bool = False) -> None:
        if not path.is_file():
            self._json({"error": "文件不存在"}, HTTPStatus.NOT_FOUND)
            return
        mime = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header(
            "Content-Type", f"{mime}; charset=utf-8" if mime.startswith("text/") else mime,
        )
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Content-Type-Options", "nosniff")
        if generated:
            self.send_header(
                "Content-Security-Policy",
                "sandbox allow-scripts allow-popups allow-popups-to-escape-sandbox; "
                "default-src 'none'; img-src https: data:; font-src data:; "
                "style-src 'unsafe-inline'; script-src 'unsafe-inline'; connect-src 'none'; "
                "base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
            )
        else:
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; frame-src 'self'",
            )
        self.end_headers()
        self.wfile.write(data)

    def _json(self, payload: dict, status: HTTPStatus = HTTPStatus.OK) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, fmt: str, *args) -> None:
        print(f"[{time.strftime('%H:%M:%S')}] {self.address_string()} {fmt % args}")


def main() -> None:
    parser = argparse.ArgumentParser(description="启动 explanation_html 本地前后端")
    parser.add_argument(
        "--host", default=os.getenv("EXPLANATION_HOST", "127.0.0.1"),
        help="监听地址（默认 127.0.0.1）",
    )
    parser.add_argument(
        "--port", type=int, default=int(os.getenv("EXPLANATION_PORT", "8765")),
        help="监听端口（默认 8765）",
    )
    args = parser.parse_args()
    for directory in (JOBS_DIR, GENERATED_DIR):
        directory.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), AppHandler)
    print(f"Explainer Desk 已启动：http://{args.host}:{args.port}")
    print("按 Ctrl+C 停止。生成任务会调用现有抓取、Codex、render、validate 流水线。")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在停止…")
    finally:
        server.server_close()
        SERVICE.shutdown(wait=False)


if __name__ == "__main__":
    main()
