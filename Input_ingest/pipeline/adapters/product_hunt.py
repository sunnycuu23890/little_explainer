"""Product Hunt 产品页：保留当前产品主体，剥离相似产品与站点导航噪音。"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .base import SiteAdapter


_PRODUCT_RE = re.compile(r"^/products/([a-z0-9][a-z0-9-]*)/?$", re.I)
_CUT_RE = re.compile(
    r"^##\s+(?:Similar Products|Alternatives|Social|Top Product Categories)\s*$",
    re.M | re.I,
)
_PLAIN_CUT_RE = re.compile(r"^(?:Awards|Similar Products)\s*$", re.M | re.I)


def product_slug(url: str) -> str | None:
    parsed = urlparse(url)
    if parsed.netloc.lower() not in ("producthunt.com", "www.producthunt.com"):
        return None
    match = _PRODUCT_RE.match(parsed.path)
    return match.group(1).lower() if match else None


class ProductHuntAdapter(SiteAdapter):
    priority = 20

    def matches(self, url: str) -> bool:
        return product_slug(url) is not None

    def source_kind(self, url: str) -> str:
        return "product_hunt"

    def force_mode(self, url: str) -> str:
        return "ssr"

    def postprocess_md(self, md: str, url: str) -> str:
        # Jina 的 Title/URL Source/Markdown Content 前导信息不属于产品正文。
        preamble = re.search(r"^Markdown Content:\s*\n", md, re.M)
        body = md[preamble.end():] if preamble else md
        start = re.search(r"^#\s+.+$", body, re.M)
        if start:
            body = body[start.start():]
        cut = _CUT_RE.search(body)
        plain_cut = _PLAIN_CUT_RE.search(body)
        cut_at = min(
            (m.start() for m in (cut, plain_cut) if m is not None),
            default=None,
        )
        if cut_at is not None:
            body = body[:cut_at]
        # Product Hunt 常把标题/tagline/评分头部重复一次，连续重复行压成一行。
        lines: list[str] = []
        previous = None
        for line in body.splitlines():
            normalized = line.strip()
            if normalized and normalized == previous:
                continue
            lines.append(line)
            previous = normalized if normalized else previous
        return "\n".join(lines).strip() + "\n"

    def source_metadata(self, url: str, md: str | None = None) -> dict:
        title = ""
        tagline = ""
        summary = ""
        if md:
            h1 = re.search(r"^#\s+(.+?)\s*$", md, re.M)
            title = h1.group(1).strip() if h1 else ""
            h2 = re.search(r"^##\s+(.+?)\s*$", md[h1.end():] if h1 else md, re.M)
            tagline = h2.group(1).strip() if h2 else ""
            for paragraph in re.split(r"\n\s*\n", md):
                text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", paragraph)
                text = re.sub(r"^[#>*\-\s]+", "", text).strip()
                if len(text) >= 60 and not text.startswith(("Bring the world's", "Similar Products")):
                    summary = text
                    break
        slug = product_slug(url) or ""
        return {
            "platform": "Product Hunt",
            "canonical_url": f"https://www.producthunt.com/products/{slug}",
            "title": title or slug,
            "identity": {"product_slug": slug},
            "tagline": tagline,
            "listing_summary": summary,
            "primary_content": "Product Hunt listing",
            "required_coverage": [
                "what_it_is", "core_capabilities", "target_users",
                "how_to_use", "limitations", "evidence_basis",
            ],
        }
