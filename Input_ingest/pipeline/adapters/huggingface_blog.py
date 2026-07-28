"""Hugging Face Blog：原文托管在 GitHub 仓库，直接拿 raw markdown 源文件。"""
from __future__ import annotations

import re

from .base import SiteAdapter

_BLOG_RE = re.compile(r"^https?://huggingface\.co/blog/([a-zA-Z0-9][\w.-]*)/?$")


class HuggingFaceBlogAdapter(SiteAdapter):
    priority = 50

    def matches(self, url: str) -> bool:
        return bool(_BLOG_RE.match(url))

    def source_md_url(self, url: str) -> str | None:
        m = _BLOG_RE.match(url)
        if not m:
            return None
        slug = m.group(1)
        return f"https://raw.githubusercontent.com/huggingface/blog/main/{slug}.md"

    def force_mode(self, url: str) -> str | None:
        return "ssr"  # HF blog 是服务端渲染，跳过探测省一次请求
