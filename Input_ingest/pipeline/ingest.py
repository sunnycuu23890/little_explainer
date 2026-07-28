"""网页原文获取 pipeline 入口。

用法：
    uv run ingest.py <URL> [--out DIR] [--slug NAME] [--locale zh-CN] [--keep-scripts]
    uv run ingest.py --batch urls.txt [--out DIR]

产出（每个 URL 一个目录）：
    <out>/<slug>/original.md            正文 markdown（保留图片/超链接）
    <out>/<slug>/original-page.html     原站渲染 HTML（base 注入 + 默认剥 script）
    <out>/<slug>/original-content.html  markdown 转的干净阅读版
    <out>/<slug>/source-metadata.json    来源类型、发现上下文与下游必覆盖项
    <out>/<slug>/ingest-report.json     每条线的方法/结果/警告

零 LLM：全部为确定性代码。站点特化见 adapters/。
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qsl, urlparse

sys.path.insert(0, str(Path(__file__).parent))

from adapters import discovery_warnings, find_adapter
from core.assets import build_asset_ledger
from core.content_quality import assess_markdown
from core.fetchers import (
    FetchError,
    fetch_direct,
    fetch_firecrawl,
    fetch_github_raw,
    fetch_jina,
)
from core.models import ArtifactResult, FetchAttempt, IngestReport
from core.postprocess import (
    extract_md_title,
    inject_base,
    md_with_source_comment,
    render_reading_html,
    strip_jina_preamble,
    strip_md_frontmatter,
    strip_scripts,
)
from core.probe import probe
from core.verify import (
    check_images,
    check_md_content,
    validate_source_metadata,
    write_report,
)


def sanitize_slug(raw: str) -> str:
    """把任意字符串净化成安全的单层目录名（防目录穿越）。

    - 只保留字母/数字/点/下划线/连字符，其余替换为 '-'
    - 去掉首尾的点和连字符，杜绝 '..' / '.' / 隐藏文件名
    - 净化后为空则回退 'page'
    """
    slug = re.sub(r"[^a-zA-Z0-9._-]+", "-", raw).strip(".-").lower()
    # 二次防御：即便正则漏网，也不允许出现路径分隔符或纯点名
    if not slug or slug in (".", "..") or "/" in slug or "\\" in slug:
        return "page"
    return slug


def make_slug(url: str) -> str:
    """从 URL 生成目录名：取最后一段 path；path 太泛（如 /blog）时拼上 query 值。"""
    parsed = urlparse(url)
    segments = [s for s in parsed.path.split("/") if s]
    slug = segments[-1] if segments else parsed.netloc
    if slug in ("blog", "article", "post", "news") or not segments:
        qvals = [v for _, v in parse_qsl(parsed.query)]
        if qvals:
            slug = qvals[0]
    return sanitize_slug(slug)


def _readability_fallback(html: str, url: str) -> str:
    """Jina 不可用时的纯代码兜底：readability 提正文 + markdownify 转 md。"""
    from markdownify import markdownify
    from readability import Document

    doc = Document(html)
    body_html = doc.summary(html_partial=True)
    md = markdownify(body_html, heading_style="ATX")
    title = doc.short_title()
    return f"# {title}\n\n{md}" if title else md


def _safe_hook(report: IngestReport, adapter, method: str, default, *args):
    """调用 adapter 的钩子，任何异常都降级到 default 并记警告，不让坏 adapter 崩掉整个 URL。"""
    if adapter is None:
        return default
    try:
        result = getattr(adapter, method)(*args)
        return default if result is None else result
    except Exception as e:
        report.warnings.append(f"adapter {adapter.name}.{method} 抛异常已忽略: {e}")
        return default


def normalize_source_context(raw: dict | None) -> dict:
    """规范化 newsletter/搜索清单附带的分数、来源、分类与简报。"""
    raw = dict(raw or {})
    context: dict = {}
    if raw.get("title"):
        context["list_title"] = str(raw["title"]).strip()
    if raw.get("score") is not None:
        try:
            score = int(raw["score"])
        except (TypeError, ValueError) as e:
            raise ValueError(f"score 必须是 0-100 的整数，实际: {raw['score']!r}") from e
        if not 0 <= score <= 100:
            raise ValueError(f"score 必须在 0-100，实际: {score}")
        context["score"] = score
    discovered_via = raw.get("discovered_via") or raw.get("source")
    if discovered_via:
        context["discovered_via"] = str(discovered_via).strip()
    also_in = raw.get("also_in", [])
    if isinstance(also_in, str):
        also_in = [x.strip() for x in re.split(r"[,，]", also_in) if x.strip()]
    if also_in:
        context["also_in"] = [str(x).strip() for x in also_in if str(x).strip()]
    if raw.get("brief"):
        context["brief"] = str(raw["brief"]).strip()
    return context


_MD_SOURCE_HEADER_RE = re.compile(
    r"^\s*(?:-\s+)?\*\*\[([^\]]+)\]\((https?://[^)]+)\)\s*[—–-]\s*(.*?)\*\*\s*$",
    re.M,
)


def _normalize_markdown_source_list(text: str) -> str:
    """容忍聊天窗口把相邻来源压在同一行，并还原 URL 中的 Markdown 转义。"""
    text = re.sub(
        r"(?<=\*\*)[ \t]{2,}(?=\*\*\[[^\]\n]+\]\(https?://)",
        "\n",
        text,
    )
    return re.sub(r"\\([\\`*_{}\[\]()#+.!-])", r"\1", text)


def parse_markdown_source_list(text: str) -> list[dict]:
    """解析 newsletter 常见的「链接 — 评分 | 来源（also in）」+「简报」列表。"""
    text = _normalize_markdown_source_list(text)
    matches = list(_MD_SOURCE_HEADER_RE.finditer(text))
    items: list[dict] = []
    for index, match in enumerate(matches):
        title, url, metadata = match.groups()
        chunk_end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        chunk = text[match.end():chunk_end]
        score_match = re.search(r"评分\s*[:：]\s*(\d{1,3})", metadata)
        source_match = re.search(
            r"来源\s*[:：]\s*(.*?)(?=\s*[（(]\s*also\s+in\s*[:：]|$)",
            metadata,
            re.I,
        )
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
            brief = re.sub(r"\s+", " ", brief_match.group(1).replace("==", "")).strip(" ;；")
        item = {
            "title": title.strip(),
            "url": url.strip(),
            "score": int(score_match.group(1)) if score_match else None,
            "source": source_match.group(1).strip() if source_match else "",
            "also_in": (
                [x.strip() for x in re.split(r"[,，/]", also_match.group(1)) if x.strip()]
                if also_match else []
            ),
            "brief": brief,
        }
        items.append({**item, **normalize_source_context(item)})
    return items


def load_manifest(path: Path) -> list[dict]:
    """读取 JSON 数组、{"items": [...]}、JSONL 或 newsletter Markdown 清单。"""
    text = path.read_text(encoding="utf-8").strip()
    if not text:
        return []
    try:
        parsed = json.loads(text)
    except json.JSONDecodeError:
        items = parse_markdown_source_list(text)
        if not items:
            for lineno, line in enumerate(text.splitlines(), 1):
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    item = json.loads(line)
                except json.JSONDecodeError as e:
                    raise ValueError(
                        f"manifest 既不是受支持的 Markdown 来源清单，第 {lineno} 行也不是合法 JSON: {e}"
                    ) from e
                items.append(item)
    else:
        if isinstance(parsed, dict):
            items = parsed.get("items", [])
        else:
            items = parsed
    if not isinstance(items, list):
        raise ValueError("manifest 必须是 JSON 数组、{\"items\": [...]}、JSONL 或来源 Markdown 列表")
    normalized = []
    for i, item in enumerate(items, 1):
        if not isinstance(item, dict) or not item.get("url"):
            raise ValueError(f"manifest 第 {i} 项必须是含 url 的对象")
        normalized.append({**item, **normalize_source_context(item)})
    return normalized


def ingest(url: str, out_root: Path, slug: str | None = None,
           locale: str | None = None, keep_scripts: bool = False,
           source_context: dict | None = None) -> IngestReport:
    slug = sanitize_slug(slug) if slug else make_slug(url)
    out_dir = out_root / slug
    out_dir.mkdir(parents=True, exist_ok=True)

    adapter = find_adapter(url)
    report = IngestReport(
        url=url, slug=slug,
        fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
        adapter=adapter.name if adapter else None,
        discovery=normalize_source_context(source_context),
    )
    report.warnings.extend(discovery_warnings)  # 坏 adapter 等发现阶段问题记入报告
    headers = _safe_hook(report, adapter, "fetch_headers", {}, url)
    locale = locale or _safe_hook(report, adapter, "default_locale", None, url)
    report.source_type = _safe_hook(report, adapter, "source_kind", "article", url)

    # ---- probe：站型判定（adapter 可强制跳过）----
    forced = _safe_hook(report, adapter, "force_mode", None, url)
    probe_html: str | None = None
    if forced:
        report.mode = forced
    else:
        pr = probe(url, headers=headers)
        report.mode = pr.mode
        probe_html = pr.html
        if pr.mode == "blocked":
            report.warnings.append(f"直抓被拒（{pr.error}），排版线与内容线均走 Jina")

    # ---- 内容线 → 候选抓取 + 质量闸门 → original.md ----
    t0 = time.time()
    candidates: list[tuple[str, str, str, object, int]] = []

    def try_candidate(method: str, fetch, note: str = "") -> bool:
        """记录一次候选；valid/degraded 可用，只有 invalid 才升级抓取成本。"""
        started = time.time()
        try:
            raw_md = fetch()
            processed = _safe_hook(report, adapter, "postprocess_md", raw_md, raw_md, url)
            quality = assess_markdown(processed, report.source_type, requested_url=url)
            attempt = FetchAttempt(
                method=method,
                status="accepted" if quality.status == "valid" else "rejected",
                bytes=len(processed.encode()),
                seconds=round(time.time() - started, 1),
                quality=quality,
            )
            report.fetch_attempts.append(attempt)
            candidates.append((processed, method, note, quality, len(report.fetch_attempts) - 1))
            return quality.status != "invalid"
        except Exception as e:  # fetcher/readability/adapter 的失败都进入同一可观测链路
            report.fetch_attempts.append(FetchAttempt(
                method=method,
                status="error",
                seconds=round(time.time() - started, 1),
                error=str(e),
            ))
            return False

    src_md = _safe_hook(report, adapter, "source_md_url", None, url)
    content_ready = False
    if src_md:
        content_ready = try_candidate(
            "github_raw",
            lambda: strip_md_frontmatter(fetch_github_raw(src_md)),
            src_md,
        )

    # SSR 探测已经拿到完整 HTML 时，先在本地提正文：Databricks 这类页面
    # 无需绕到第三方服务，更不会被广告 iframe/追踪像素抢走正文。
    if not content_ready and report.mode == "ssr":
        content_ready = try_candidate(
            "readability",
            lambda: _readability_fallback(
                probe_html or fetch_direct(url, headers=headers),
                url,
            ),
            "direct SSR HTML",
        )

    # Firecrawl 对 YouTube 的 markdown 会返回字幕（若视频有 captions），因此视频优先。
    firecrawl_enabled = bool(os.environ.get("FIRECRAWL_API_KEY", "").strip())
    if not content_ready and report.source_type == "video" and firecrawl_enabled:
        content_ready = try_candidate("firecrawl", lambda: fetch_firecrawl(url))

    if not content_ready:
        content_ready = try_candidate(
            "jina_reader",
            lambda: fetch_jina(url, fmt="markdown", locale=locale),
            f"X-Locale: {locale}" if locale else "",
        )

    # 标准 Reader 返回 CAPTCHA/追踪像素等“成功的垃圾”时，尝试强制浏览器且绕过缓存。
    jina_browser_enabled = os.environ.get("JINA_BROWSER_FALLBACK", "1").lower() not in {
        "0", "false", "no",
    }
    if not content_ready and jina_browser_enabled:
        content_ready = try_candidate(
            "jina_reader_browser",
            lambda: fetch_jina(
                url,
                fmt="markdown",
                locale=locale,
                extra_headers={"X-Engine": "browser", "X-No-Cache": "true"},
                timeout=int(os.environ.get("JINA_BROWSER_TIMEOUT", "75")),
                retries=1,
            ),
            "X-Engine: browser; X-No-Cache: true",
        )

    # 通用网页最后才启用可选的付费服务；视频已经在前面优先尝试过。
    if (
        not content_ready
        and report.source_type != "video"
        and firecrawl_enabled
    ):
        content_ready = try_candidate("firecrawl", lambda: fetch_firecrawl(url))

    md_text, md_method, md_note = None, "", ""
    if candidates:
        # valid > degraded > invalid；同级选择质量分更高的候选。
        rank = {"invalid": 0, "degraded": 1, "valid": 2}
        md_text, md_method, md_note, quality, attempt_index = max(
            candidates,
            key=lambda item: (rank[item[3].status], item[3].score),
        )
        report.content_status = quality.status
        report.content_quality = quality
        report.fetch_attempts[attempt_index].status = "accepted"
    else:
        report.content_status = "invalid"
        report.warnings.append("全部正文抓取途径都失败，没有候选内容")
        report.artifacts.append(ArtifactResult(
            name="original.md",
            ok=False,
            seconds=round(time.time() - t0, 1),
            error="全部正文抓取途径都失败",
        ))

    title = slug
    if md_text is not None:
        title = extract_md_title(md_text, fallback=slug)
        if report.content_status == "invalid" and report.discovery.get("list_title"):
            title = report.discovery["list_title"]
        final_md = md_with_source_comment(md_text, url, md_method, md_note)
        md_path = out_dir / "original.md"
        md_path.write_text(final_md, encoding="utf-8")
        source_invalid = report.content_status == "invalid"
        report.artifacts.append(ArtifactResult(
            name="original.md", ok=not source_invalid, method=md_method, path=str(md_path),
            bytes=len(final_md.encode()), seconds=round(time.time() - t0, 1),
            error=(
                "; ".join(report.content_quality.reasons)
                if source_invalid and report.content_quality else None
            )))
        check_md_content(final_md, report)
        if report.content_status == "degraded" and report.content_quality:
            report.warnings.append(
                "正文质量为 degraded: " + "; ".join(report.content_quality.reasons)
            )
        elif source_invalid and report.content_quality:
            report.warnings.append(
                "正文质量为 invalid，禁止进入解释生成: "
                + "; ".join(report.content_quality.reasons)
            )
        report.asset_ledger = build_asset_ledger(md_text)
        if re.search(r"\bfor example\b|例如|比如|可以直接(?:复制|抄)", md_text, re.I):
            if not any(asset["type"] == "code" for asset in report.asset_ledger):
                report.warnings.append(
                    "正文提到示例/可直接复制，但资产台账没有代码块；指南类应检查是否漏抓"
                )
        report.image_checks = check_images(md_text, url)
        for chk in report.image_checks:
            if not chk["ok"]:
                report.warnings.append(f"图片不可访问: {chk['url']} ({chk.get('status')})")

    # ---- 来源元数据 → source-metadata.json（给 Middle Process 的确定性输入）----
    t0 = time.time()
    adapter_meta = _safe_hook(report, adapter, "source_metadata", {}, url, md_text)
    source_meta = {
        "schema_version": 1,
        "source_type": report.source_type,
        "platform": urlparse(url).netloc,
        "url": url,
        "canonical_url": url,
        "title": title,
        "adapter": report.adapter,
        "discovery": report.discovery,
        "required_coverage": [],
    }
    if isinstance(adapter_meta, dict):
        source_meta.update(adapter_meta)
    metadata_errors = validate_source_metadata(source_meta)
    metadata_path = out_dir / "source-metadata.json"
    metadata_path.write_text(
        json.dumps(source_meta, ensure_ascii=False, indent=2), encoding="utf-8")
    report.artifacts.append(ArtifactResult(
        name="source-metadata.json", ok=not metadata_errors, method="adapter_metadata",
        path=str(metadata_path), bytes=metadata_path.stat().st_size,
        seconds=round(time.time() - t0, 1),
        error="; ".join(metadata_errors) if metadata_errors else None))
    for error in metadata_errors:
        report.warnings.append(f"source-metadata 契约错误: {error}")

    # ---- 证据包骨架：原文是第一条 primary evidence，站外研究只能追加不可覆盖 ----
    t0 = time.time()
    evidence_bundle = {
        "schema_version": 1,
        "status": "source_only",
        "generated_at": report.fetched_at,
        "sources": [{
            "id": "source-original",
            "url": source_meta["canonical_url"],
            "title": source_meta["title"],
            "tier": "primary",
            "content_path": "original.md",
            "content_status": report.content_status,
        }],
        "external_questions": [],
        "notes": "默认只含目标原文；站外研究结果须以带 URL、等级和抓取时间的记录追加。",
    }
    evidence_path = out_dir / "evidence.json"
    evidence_path.write_text(
        json.dumps(evidence_bundle, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    report.artifacts.append(ArtifactResult(
        name="evidence.json",
        ok=report.content_status != "invalid",
        method="source_evidence",
        path=str(evidence_path),
        bytes=evidence_path.stat().st_size,
        seconds=round(time.time() - t0, 1),
        error="目标原文无效，不能作为证据" if report.content_status == "invalid" else None,
    ))

    # ---- 排版线 → original-page.html ----
    t0 = time.time()
    page_html, page_method = None, ""
    if report.mode == "ssr" and probe_html:
        page_html, page_method = probe_html, "direct"
    elif report.mode == "ssr":
        try:
            page_html, page_method = fetch_direct(url, headers=headers), "direct"
        except FetchError as e:
            report.warnings.append(f"SSR 直抓失败（{e}），排版线改走 Jina")
    if page_html is None:
        try:
            page_html = fetch_jina(url, fmt="html", locale=locale)
            page_method = "jina_reader_html"
        except FetchError as e:
            report.artifacts.append(ArtifactResult(
                name="original-page.html", ok=False, error=str(e),
                seconds=round(time.time() - t0, 1)))

    if page_html is not None:
        # 先剥 script 再注入 base：否则 script 里字面量 <base> 会让 inject_base
        # 误判「已有 base」而跳过，随后 script 又被删掉，最终页面反而没有 base
        if not keep_scripts:
            page_html = strip_scripts(page_html)
        page_html = inject_base(page_html, url)
        # postprocess_html 返回 None 或抛异常都降级为「不改动」
        page_html = _safe_hook(report, adapter, "postprocess_html", page_html, page_html, url)
        page_path = out_dir / "original-page.html"
        page_path.write_text(page_html, encoding="utf-8")
        report.artifacts.append(ArtifactResult(
            name="original-page.html", ok=True, method=page_method, path=str(page_path),
            bytes=len(page_html.encode()), seconds=round(time.time() - t0, 1)))

    # ---- 阅读线 → original-content.html ----
    if md_text is not None:
        t0 = time.time()
        body_md = strip_jina_preamble(md_text)
        lang = locale or ("zh-CN" if re.search(r"[一-鿿]", body_md[:2000]) else "en")
        content_html = render_reading_html(body_md, title=title, lang=lang)
        content_path = out_dir / "original-content.html"
        content_path.write_text(content_html, encoding="utf-8")
        report.artifacts.append(ArtifactResult(
            name="original-content.html", ok=report.content_status != "invalid",
            method="markdown_it",
            path=str(content_path), bytes=len(content_html.encode()),
            seconds=round(time.time() - t0, 1),
            error="来源正文无效，仅生成诊断预览" if report.content_status == "invalid" else None))

    write_report(report, out_dir)
    return report


def main() -> int:
    ap = argparse.ArgumentParser(description="网页原文获取 pipeline（零 LLM）")
    ap.add_argument("url", nargs="?", help="目标 URL")
    ap.add_argument("--batch", help="批量模式：一行一个 URL 的文本文件")
    ap.add_argument("--manifest", help="来源清单：JSON/JSONL，或含评分、来源、also in、简报的 Markdown 列表")
    ap.add_argument("--out", default="ingested", help="输出根目录（默认 ./ingested）")
    ap.add_argument("--slug", help="输出目录名（默认从 URL 生成）")
    ap.add_argument("--locale", help="页面语言，如 zh-CN（多语言站点用）")
    ap.add_argument("--keep-scripts", action="store_true",
                    help="保留 page.html 里的 <script>（默认剥掉以冻结 DOM）")
    ap.add_argument("--score", type=int, help="单 URL 的发现评分（0-100）")
    ap.add_argument("--discovered-via", help="单 URL 的发现来源，如 GitHub Search/Product Hunt")
    ap.add_argument("--also-in", action="append", default=[],
                    help="单 URL 同时所属栏目，可重复传入")
    ap.add_argument("--brief", help="单 URL 在 newsletter/搜索清单中的原始简报")
    args = ap.parse_args()

    selected = sum(bool(x) for x in (args.url, args.batch, args.manifest))
    if selected != 1:
        ap.error("需要且只能选择 URL、--batch 或 --manifest 之一")

    if args.url:
        items = [{
            "url": args.url,
            "score": args.score,
            "discovered_via": args.discovered_via,
            "also_in": args.also_in,
            "brief": args.brief,
        }]
    elif args.batch:
        items = [
            {"url": line.strip()}
            for line in Path(args.batch).read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.strip().startswith("#")
        ]
    else:
        try:
            items = load_manifest(Path(args.manifest))
        except ValueError as e:
            ap.error(str(e))
    if not items:
        print("⚠ 没有可处理的 URL（batch 文件为空或全是注释）")
        return 2
    if len(items) > 1 and args.slug:
        print("⚠ 批量/manifest 模式下 --slug 被忽略（每项可自带 slug，否则从 URL 生成）")

    out_root = Path(args.out)
    single = len(items) == 1
    seen_slugs: set[str] = set()   # 已占用的 slug，冲突时追加序号，避免互相覆盖
    failed = 0
    for item in items:
        url = item["url"]
        print(f"→ {url}")
        # 在写盘前算好唯一 slug：单 URL 尊重 --slug，多 URL 各自生成并去重
        requested_slug = args.slug if (single and args.slug) else item.get("slug")
        base_slug = sanitize_slug(requested_slug) if requested_slug else make_slug(url)
        slug = base_slug
        dup = False
        n = 2
        while slug in seen_slugs:
            slug = f"{base_slug}-{n}"
            n += 1
            dup = True
        seen_slugs.add(slug)
        try:
            report = ingest(url, out_root, slug=slug,
                            locale=args.locale, keep_scripts=args.keep_scripts,
                            source_context=item)
        except Exception as e:  # 单个 URL 崩溃不拖垮整批
            print(f"  ✗ 处理失败: {e}")
            failed += 1
            continue
        if dup:
            report.warnings.append(
                f"slug 与之前的 URL 冲突，已改用 '{slug}' 避免覆盖")
            write_report(report, out_root / slug)  # 冲突警告回写进报告
        for art in report.artifacts:
            mark = "✓" if art.ok else "✗"
            print(f"  {mark} {art.name:<24} {art.method:<18} "
                  f"{art.bytes:>8} B  {art.seconds}s" + (f"  [{art.error}]" if art.error else ""))
        for w in report.warnings:
            print(f"  ⚠ {w}")
        if any(not a.ok for a in report.artifacts):
            failed += 1
        print(f"  报告: {out_root / report.slug / 'ingest-report.json'}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
