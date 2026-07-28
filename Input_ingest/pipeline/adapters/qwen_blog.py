"""qwen.ai 博客：JS SPA，探测只能拿到空壳；强制走 SPA 线，默认中文。

已知坑（实测）：
- curl 直抓任何 qwen.ai/blog URL 都只返回应用外壳，正文由前端 API 加载
- 页面把文章作为完整 document 注入，出现双 <body>，会打挂 Playwright 类工具
- Jina Reader 默认返回英文版，中文需 X-Locale: zh-CN
"""
from __future__ import annotations

from urllib.parse import urlparse

from .base import SiteAdapter


class QwenBlogAdapter(SiteAdapter):
    priority = 50

    def matches(self, url: str) -> bool:
        parsed = urlparse(url)
        return parsed.netloc in ("qwen.ai", "www.qwen.ai") and parsed.path.startswith("/blog")

    def force_mode(self, url: str) -> str | None:
        return "spa"

    def default_locale(self, url: str) -> str | None:
        return "zh-CN"
