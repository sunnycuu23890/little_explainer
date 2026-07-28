"""取数器：direct / Jina Reader / Firecrawl / GitHub raw。

统一约定：成功返回文本，失败抛 FetchError（带可读原因），由上层决定 fallback。
"""
from __future__ import annotations

import json
import os
import re
import time

import requests

from .probe import BROWSER_UA

JINA_PREFIX = "https://r.jina.ai/"
FIRECRAWL_API_URL = "https://api.firecrawl.dev/v2/scrape"


class FetchError(Exception):
    """取数失败（含限流、被封等可识别原因）。"""


# 允许当作文本处理的 content-type 前缀（其余视为二进制，拒绝）
_TEXTUAL_CT = ("text/", "application/json", "application/xml",
               "application/xhtml", "application/rss", "application/atom",
               "application/markdown", "application/ld+json")


def resolve_encoding(resp: requests.Response) -> str:
    """确定响应正文编码，优先级：HTTP 头显式 charset > chardet 猜测 > utf-8。

    不依赖 requests 的 .encoding（它对无 charset 的 text/* 会填默认 ISO-8859-1，
    无法与「服务器真的声明了 latin-1」区分）。改为直接解析 Content-Type 头里的
    charset：有则信任，没有才用 apparent_encoding（对整个 body 跑 chardet）。
    """
    ct = resp.headers.get("Content-Type", "")
    m = re.search(r"charset=([^\s;]+)", ct, re.I)
    if m:
        return m.group(1).strip().strip('"\'')
    return resp.apparent_encoding or "utf-8"


def fetch_direct(url: str, headers: dict[str, str] | None = None,
                 timeout: int = 60, allow_binary: bool = False) -> str:
    """带浏览器 UA 直抓。适用 SSR 站点和 raw 文件。非文本内容默认拒绝。"""
    merged = {"User-Agent": BROWSER_UA, **(headers or {})}
    try:
        resp = requests.get(url, headers=merged, timeout=timeout, allow_redirects=True)
    except requests.RequestException as e:
        raise FetchError(f"direct fetch failed: {e}") from e
    if resp.status_code >= 400:
        raise FetchError(f"direct fetch HTTP {resp.status_code}")
    ct = resp.headers.get("Content-Type", "").split(";")[0].strip().lower()
    if ct and not allow_binary and not ct.startswith(_TEXTUAL_CT):
        raise FetchError(f"non-textual content-type: {ct}")
    resp.encoding = resolve_encoding(resp)
    return resp.text


def fetch_github_raw(url: str, timeout: int = 60) -> str:
    return fetch_direct(url, timeout=timeout)


def _jina_error_message(body: str) -> str | None:
    """Jina 出错时返回 JSON 错误体（如 AbuseAlleviationError 限流），识别出来给上层。"""
    stripped = body.lstrip()
    if not stripped.startswith("{"):
        return None
    try:
        data = json.loads(stripped)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    # code 可能是字符串/None，容错转 int 再比较，避免 TypeError
    try:
        code = int(data.get("code", 200))
    except (TypeError, ValueError):
        code = 200
    if code >= 400 or data.get("name"):
        return f"{data.get('name', 'JinaError')}: {str(data.get('message', ''))[:200]}"
    return None


def fetch_jina(
    url: str,
    fmt: str = "markdown",           # 'markdown' | 'html'
    locale: str | None = None,
    extra_headers: dict[str, str] | None = None,
    timeout: int = 120,
    retries: int = 3,
    backoff: float = 5.0,
) -> str:
    """Jina Reader：服务端渲染 JS 后返回 markdown 或 HTML。

    匿名可用；设置环境变量 JINA_API_KEY 可提高限额。
    """
    headers: dict[str, str] = {}
    if fmt == "html":
        # X-Respond-With 是当前 Reader 接口；保留旧头兼容现有部署。
        headers["X-Respond-With"] = "html"
        headers["X-Return-Format"] = "html"
    if locale:
        headers["X-Locale"] = locale
    api_key = os.environ.get("JINA_API_KEY")
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    headers.update(extra_headers or {})

    last_err = "unknown"
    for attempt in range(1, retries + 1):
        try:
            resp = requests.get(JINA_PREFIX + url, headers=headers, timeout=timeout)
        except requests.RequestException as e:
            last_err = f"request failed: {e}"
        else:
            body = resp.text
            err = _jina_error_message(body)
            if err is None and resp.status_code < 400 and body.strip():
                return body
            last_err = err or f"HTTP {resp.status_code}"
            # 封禁/滥用类错误重试无意义，直接抛给上层走 fallback
            if err and ("abusealleviation" in err.lower() or "blocked" in err.lower()):
                raise FetchError(f"jina blocked: {err}")
            # 4xx（除 429 限流外）是确定性拒绝，重试也没用，快速失败
            if 400 <= resp.status_code < 500 and resp.status_code != 429:
                raise FetchError(f"jina client error HTTP {resp.status_code}")
        if attempt < retries:
            time.sleep(backoff * attempt)
    raise FetchError(f"jina fetch failed after {retries} tries: {last_err}")


def fetch_firecrawl(
    url: str,
    timeout: int = 120,
    only_main_content: bool = True,
) -> str:
    """通过 Firecrawl v2 Scrape 获取正文 Markdown。

    这是可选的付费 fallback；未配置 FIRECRAWL_API_KEY 时快速失败，不发请求。
    """
    api_key = os.environ.get("FIRECRAWL_API_KEY", "").strip()
    if not api_key:
        raise FetchError("FIRECRAWL_API_KEY 未配置")
    endpoint = os.environ.get("FIRECRAWL_API_URL", FIRECRAWL_API_URL).strip()
    payload = {
        "url": url,
        "formats": ["markdown"],
        "onlyMainContent": only_main_content,
    }
    try:
        resp = requests.post(
            endpoint,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            json=payload,
            timeout=timeout,
        )
    except requests.RequestException as e:
        raise FetchError(f"firecrawl request failed: {e}") from e
    if resp.status_code >= 400:
        raise FetchError(f"firecrawl HTTP {resp.status_code}: {resp.text[:200]}")
    try:
        data = resp.json()
    except ValueError as e:
        raise FetchError("firecrawl 返回了非 JSON 响应") from e
    markdown = (data.get("data") or {}).get("markdown") if isinstance(data, dict) else None
    if not isinstance(markdown, str) or not markdown.strip():
        message = data.get("error") if isinstance(data, dict) else None
        raise FetchError(f"firecrawl 未返回 markdown{': ' + str(message) if message else ''}")
    return markdown
