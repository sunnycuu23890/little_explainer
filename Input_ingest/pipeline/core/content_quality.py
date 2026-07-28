"""正文质量闸门：区分“HTTP 抓取成功”和“拿到了可解释的原文”。"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .models import ContentAssessment


_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
_LINK_RE = re.compile(r"!?\[([^\]]*)\]\([^)]+\)")
_HTML_RE = re.compile(r"<[^>]+>")
_MARKUP_RE = re.compile(r"(?m)^[ \t]*(?:#{1,6}|[-*+>])[ \t]+|[*_`~]")
_JINA_META_RE = re.compile(
    r"(?im)^(?:Title|URL Source|Published Time|Warning|Markdown Content):.*$"
)
_HARD_FAILURES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "captcha_challenge",
        re.compile(
            r"(?im)^warning:.*captcha|requiring captcha|"
            r"captcha (?:challenge|required|verification)|\brecaptcha\b",
        ),
    ),
    (
        "human_verification",
        re.compile(
            r"sign in to confirm|verify (?:that )?you are human|checking (?:your )?browser|"
            r"enable javascript and cookies|unusual traffic",
            re.I,
        ),
    ),
    (
        "tracker_pixel",
        re.compile(
            r"1\s*[x×]\s*1 image.*(?:tracker|tacker) probe|"
            r"match\.adsrvr\.org/track|doubleclick\.net/(?:track|pagead)",
            re.I | re.S,
        ),
    ),
    (
        "access_blocked",
        re.compile(r"access denied|request blocked|temporarily unavailable", re.I),
    ),
)

_THRESHOLDS = {
    "article": (500, 1200),
    "video": (1000, 1800),
    "github_repository": (180, 350),
    "product_hunt": (220, 500),
}


def _plain_text(markdown: str) -> str:
    text = _COMMENT_RE.sub(" ", markdown)
    text = _JINA_META_RE.sub(" ", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _HTML_RE.sub(" ", text)
    text = _MARKUP_RE.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def _same_source_family(left: str, right: str) -> bool:
    def normalized(host: str) -> str:
        host = host.lower().removeprefix("www.")
        if host in {"youtu.be", "youtube.com", "m.youtube.com"}:
            return "youtube.com"
        return host
    return normalized(left) == normalized(right)


def assess_markdown(
    markdown: str,
    source_type: str = "article",
    requested_url: str | None = None,
) -> ContentAssessment:
    """用硬失败信号、长度和结构给正文候选分级。

    invalid 不得进入生成；degraded 可继续，但报告必须显式暴露风险。
    """
    raw = markdown or ""
    plain = _plain_text(raw)
    chars = len(plain)
    paragraphs = sum(
        1
        for block in re.split(r"\n\s*\n", _COMMENT_RE.sub("", raw))
        if len(_plain_text(block)) >= 40
    )
    headings = len(re.findall(r"(?m)^#{1,6}\s+\S", raw))
    reasons: list[str] = []
    signals: list[str] = []

    for name, pattern in _HARD_FAILURES:
        if pattern.search(raw):
            signals.append(name)
    if requested_url:
        requested_host = urlparse(requested_url).hostname or ""
        source_match = re.search(r"(?im)^URL Source:\s*(https?://\S+)", raw)
        if source_match:
            source_host = urlparse(source_match.group(1)).hostname or ""
            if source_host and not _same_source_family(requested_host, source_host):
                signals.append("wrong_source_url")
        title_match = re.search(r"(?im)^Title:\s*(https?://\S+)", raw)
        if title_match:
            title_host = urlparse(title_match.group(1)).hostname or ""
            if title_host and not _same_source_family(requested_host, title_host):
                signals.append("wrong_title_domain")
    # 长文章可能在正常讨论 CAPTCHA / access denied。除精确的追踪像素信号外，
    # 失败词只在短响应中作为硬失败，避免误伤安全类文章。
    always_hard = {"tracker_pixel", "wrong_source_url", "wrong_title_domain"}
    if signals and (always_hard.intersection(signals) or chars < 2500):
        reasons.append("命中抓取失败硬信号: " + ", ".join(signals))
        return ContentAssessment(
            status="invalid",
            score=0,
            chars=chars,
            paragraphs=paragraphs,
            headings=headings,
            reasons=reasons,
            signals=signals,
        )

    invalid_below, valid_at = _THRESHOLDS.get(source_type, _THRESHOLDS["article"])
    if chars < invalid_below:
        reasons.append(f"有效正文仅 {chars} 字符，低于 {source_type} 下限 {invalid_below}")
        return ContentAssessment(
            status="invalid",
            score=min(35, round(chars / max(invalid_below, 1) * 35)),
            chars=chars,
            paragraphs=paragraphs,
            headings=headings,
            reasons=reasons,
            signals=signals,
        )

    score = 45
    score += min(35, round(chars / max(valid_at, 1) * 35))
    score += min(12, paragraphs * 3)
    score += min(8, headings * 2)
    score = min(score, 100)

    if chars < valid_at:
        reasons.append(f"正文 {chars} 字符，低于完整性目标 {valid_at}")
    if paragraphs < 2:
        reasons.append("缺少至少两个实质段落")
    if source_type == "video" and paragraphs < 4:
        reasons.append("视频来源缺少足够的 transcript/章节段落")

    degraded = bool(reasons)
    return ContentAssessment(
        status="degraded" if degraded else "valid",
        score=score,
        chars=chars,
        paragraphs=paragraphs,
        headings=headings,
        reasons=reasons,
        signals=signals,
    )
