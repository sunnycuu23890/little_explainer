"""验证与报告：图片抽查、正文非空检查、生成 ingest-report.json。"""
from __future__ import annotations

import json
import re
from pathlib import Path
from urllib.parse import urljoin

import requests

from .models import IngestReport
from .probe import BROWSER_UA

_MD_IMG_RE = re.compile(r"!\[[^\]]*\]\(([^)\s]+)")

MIN_MD_LENGTH = 300  # 正文短于这个字符数视为可疑（可能只抓到空壳）
PRODUCT_COVERAGE = {
    "what_it_is", "core_capabilities", "target_users",
    "how_to_use", "limitations", "evidence_basis",
}


def check_images(md: str, page_url: str, sample: int = 3, timeout: int = 15) -> list[dict]:
    """抽查 markdown 里前 N 个图片 URL 是否可访问。

    先 HEAD；不少 CDN 对 HEAD 返回 405/403，故失败时回退一次轻量 GET 复核，
    避免「图片其实能访问」的假告警。
    """
    results = []
    headers = {"User-Agent": BROWSER_UA}
    for raw in _MD_IMG_RE.findall(md)[:sample]:
        url = urljoin(page_url, raw.split("#")[0])
        try:
            resp = requests.head(url, headers=headers, timeout=timeout, allow_redirects=True)
            if resp.status_code >= 400:
                # HEAD 被拒，用 GET（stream，不下全量）复核
                resp = requests.get(url, headers=headers, timeout=timeout,
                                    allow_redirects=True, stream=True)
                resp.close()
            results.append({"url": url, "status": resp.status_code,
                            "ok": resp.status_code < 400})
        except requests.RequestException as e:
            results.append({"url": url, "status": None, "ok": False, "error": str(e)[:120]})
    return results


def check_md_content(md: str, report: IngestReport) -> None:
    body = re.sub(r"<!--.*?-->", "", md, flags=re.S).strip()
    if len(body) < MIN_MD_LENGTH:
        report.warnings.append(
            f"original.md 正文只有 {len(body)} 字符，疑似抓到空壳或提取失败，建议人工检查"
        )


def validate_source_metadata(data: dict) -> list[str]:
    """不依赖 jsonschema 的运行时契约检查。"""
    errors = []
    for field in (
        "schema_version", "source_type", "platform", "url",
        "canonical_url", "title", "discovery", "required_coverage",
    ):
        if field not in data:
            errors.append(f"缺字段 {field}")
    kind = data.get("source_type")
    if kind not in ("article", "video", "github_repository", "product_hunt"):
        errors.append(f"source_type 非法: {kind!r}")
    discovery = data.get("discovery", {})
    score = discovery.get("score") if isinstance(discovery, dict) else None
    if score is not None and (not isinstance(score, int) or not 0 <= score <= 100):
        errors.append("discovery.score 必须为 0-100 整数")
    if kind in ("github_repository", "product_hunt"):
        coverage = set(data.get("required_coverage", []))
        missing = sorted(PRODUCT_COVERAGE - coverage)
        if missing:
            errors.append(f"产品来源缺 required_coverage: {missing}")
        identity = data.get("identity", {})
        if kind == "github_repository" and not (
                identity.get("owner") and identity.get("repository")):
            errors.append("GitHub 来源缺 identity.owner/repository")
        if kind == "product_hunt" and not identity.get("product_slug"):
            errors.append("Product Hunt 来源缺 identity.product_slug")
    if kind == "video" and not data.get("identity", {}).get("video_id"):
        errors.append("视频来源缺 identity.video_id")
    return errors


def write_report(report: IngestReport, out_dir: Path) -> Path:
    path = out_dir / "ingest-report.json"
    path.write_text(json.dumps(report.to_dict(), ensure_ascii=False, indent=2),
                    encoding="utf-8")
    return path
