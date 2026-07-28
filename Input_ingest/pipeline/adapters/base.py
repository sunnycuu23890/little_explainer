"""SiteAdapter 基类：站点特化的扩展点。

新站点接入三步：
1. 在 adapters/ 下新建 <site>.py
2. 定义 SiteAdapter 子类，实现 matches() + 需要的钩子（其余走通用逻辑）
3. 跑一次 `uv run ingest.py <该站URL>` 验证 ingest-report.json

注册是自动的（adapters/__init__.py 扫描本目录），不需要改任何核心代码。
"""
from __future__ import annotations

from typing import Any


class SiteAdapter:
    #: 多个 adapter 同时命中时，priority 小者优先
    priority: int = 100

    def matches(self, url: str) -> bool:
        """是否接管此 URL。子类必须实现。"""
        raise NotImplementedError

    # ------- 以下钩子全部可选覆写，返回 None 表示走通用逻辑 -------

    def source_md_url(self, url: str) -> str | None:
        """若原文有 markdown 源文件直链（如 GitHub raw），返回它。"""
        return None

    def fetch_headers(self, url: str) -> dict[str, str]:
        """额外请求头（X-Locale / cookie / 特殊 UA 等）。"""
        return {}

    def force_mode(self, url: str) -> str | None:
        """强制站型 'ssr' | 'spa'，跳过探测（探测不可靠的站点用）。"""
        return None

    def default_locale(self, url: str) -> str | None:
        """该站默认语言（CLI --locale 优先于此值）。"""
        return None

    def source_kind(self, url: str) -> str:
        """来源语义类型。默认是文章；产品/仓库 adapter 应返回更具体的类型。"""
        return "article"

    def source_metadata(self, url: str, md: str | None = None) -> dict[str, Any]:
        """写入 source-metadata.json 的站点特有元数据。不得依赖 LLM。"""
        return {}

    def postprocess_md(self, md: str, url: str) -> str:
        """markdown 清洗钩子（去广告块、修链接等）。"""
        return md

    def postprocess_html(self, html: str, url: str) -> str:
        """page.html 清洗钩子。输入输出都是字符串——不要用会纠正 DOM 的解析器。"""
        return html

    @property
    def name(self) -> str:
        return type(self).__name__
