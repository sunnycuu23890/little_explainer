"""站型探测：判断目标 URL 是服务端渲染（SSR）还是 JS SPA。

判定方法：带浏览器 UA 直抓一次，剥掉 script/style 后测可见文本量。
超过阈值说明正文在服务端 HTML 里（SSR），否则是客户端渲染的空壳（SPA）。
"""
from __future__ import annotations

import re

import requests

from .models import ProbeResult

BROWSER_UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)

# 可见文本超过这个字符数判定为 SSR（经 qwen.ai 空壳 vs 小互/HF 正文实测校准）
SSR_TEXT_THRESHOLD = 1500

_TAG_STRIP_RE = re.compile(r"<(script|style|noscript)\b[^>]*>.*?</\1>", re.S | re.I)
_ALL_TAGS_RE = re.compile(r"<[^>]+>")


def visible_text_len(html: str) -> int:
    """粗略估算 HTML 的可见文本长度（不追求精确，只用于站型判定）。"""
    text = _TAG_STRIP_RE.sub(" ", html)
    text = _ALL_TAGS_RE.sub(" ", text)
    return len(re.sub(r"\s+", "", text))


def probe(url: str, headers: dict[str, str] | None = None, timeout: int = 60) -> ProbeResult:
    merged = {"User-Agent": BROWSER_UA, **(headers or {})}
    try:
        resp = requests.get(url, headers=merged, timeout=timeout, allow_redirects=True)
    except requests.RequestException as e:
        return ProbeResult(mode="blocked", error=f"request failed: {e}")

    if resp.status_code >= 400:
        return ProbeResult(mode="blocked", status=resp.status_code,
                           error=f"HTTP {resp.status_code}")

    # 编码优先级：HTTP 头显式 charset > chardet 猜 > utf-8
    # （不用 resp.encoding，它对无 charset 的 text/* 会填默认 latin-1）
    m = re.search(r"charset=([^\s;]+)", resp.headers.get("Content-Type", ""), re.I)
    resp.encoding = m.group(1).strip().strip('"\'') if m else (resp.apparent_encoding or "utf-8")
    html = resp.text
    tlen = visible_text_len(html)
    mode = "ssr" if tlen >= SSR_TEXT_THRESHOLD else "spa"
    return ProbeResult(mode=mode, status=resp.status_code, html=html, text_len=tlen)
