"""后处理：base 注入、script 剥离、来源注释、markdown 渲染阅读版。

注意：page.html 的处理用正则而非 bs4 —— SPA 注入型页面可能出现双 <body>
等非法结构，lxml/bs4 解析会「纠正」DOM 从而破坏冻结的渲染状态（实测踩坑）。
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from html import escape

from markdown_it import MarkdownIt

_HEAD_RE = re.compile(r"<head\b[^>]*>", re.I)
_SCRIPT_RE = re.compile(r"<script\b[^>]*>.*?</script>", re.S | re.I)
# 只在真正的 <base ...> 标签处判定「已有 base」，不误伤注释/属性里的字样
_BASE_RE = re.compile(r"<base\b[^>]*>", re.I)


def inject_base(html: str, base_url: str) -> str:
    """在 <head> 后注入 <base>，让相对路径资源仍从原站加载。已有 base 则不动。"""
    if _BASE_RE.search(html):
        return html
    tag = f'<base href="{escape(base_url, quote=True)}">'
    m = _HEAD_RE.search(html)
    if m:
        return html[: m.end()] + "\n" + tag + html[m.end():]
    return tag + "\n" + html


def strip_scripts(html: str) -> str:
    """剥掉全部 <script>，冻结抓取时的 DOM（防 SPA 本地重渲染清空内容）。"""
    return _SCRIPT_RE.sub("", html)


def md_with_source_comment(md: str, url: str, method: str, note: str = "") -> str:
    extra = f" | {note}" if note else ""
    stamp = datetime.now(timezone.utc).date().isoformat()
    header = f"<!-- source: {url} | fetched: {stamp} via {method}{extra} -->\n"
    return header + md


def strip_jina_preamble(md: str) -> str:
    """去掉 Jina Reader 输出头部的 Title/URL Source/Markdown Content 元信息行。"""
    m = re.search(r"^Markdown Content:\s*\n", md, re.M)
    return md[m.end():] if m else md


_FRONTMATTER_RE = re.compile(r"\A﻿?---[ \t]*\r?\n.*?\r?\n---[ \t]*\r?\n", re.S)


def strip_md_frontmatter(md: str) -> str:
    """去掉 markdown 文件头部的 YAML frontmatter（GitHub 博客源文件常见）。

    只匹配「首行是单独的 ---，且后面有单独一行 --- 闭合」的真 frontmatter，
    避免误伤正文首行恰好是主题分隔线 --- 的情况。
    """
    m = _FRONTMATTER_RE.match(md)
    return md[m.end():] if m else md


READING_CSS = """
body{max-width:760px;margin:2rem auto;padding:0 1.2rem;font-family:-apple-system,"PingFang SC","Microsoft YaHei",sans-serif;line-height:1.75;color:#222}
img{max-width:100%;height:auto;display:block;margin:1rem auto}
h1,h2,h3{line-height:1.35}
pre{overflow-x:auto;background:#f6f6f6;padding:1rem;border-radius:6px}
code{background:#f2f2f2;padding:.1em .35em;border-radius:4px;font-size:.92em}
pre code{background:none;padding:0}
blockquote{border-left:4px solid #ddd;margin-left:0;padding-left:1rem;color:#555}
table{border-collapse:collapse}td,th{border:1px solid #ccc;padding:.4em .7em}
@media(prefers-color-scheme:dark){body{background:#111;color:#ddd}pre{background:#1c1c1c}code{background:#222}blockquote{border-color:#444;color:#aaa}td,th{border-color:#444}}
""".strip()


def render_reading_html(md_text: str, title: str, lang: str = "zh-CN") -> str:
    """markdown → 干净阅读版 HTML（内嵌样式，含暗色模式，零外部依赖）。"""
    parser = MarkdownIt("commonmark").enable("table").enable("strikethrough")
    body = parser.render(md_text)
    safe_title = escape(title, quote=True)
    safe_lang = escape(lang, quote=True)
    return f"""<!DOCTYPE html>
<html lang="{safe_lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{safe_title}</title>
<style>
{READING_CSS}
</style>
</head>
<body>
{body}
</body>
</html>
"""


def extract_md_title(md: str, fallback: str) -> str:
    for line in md.splitlines():
        line = line.strip()
        if line.startswith("Title:"):
            return line[len("Title:"):].strip()
        if line.startswith("# "):
            return line[2:].strip()
    return fallback
