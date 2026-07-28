"""从最终 Markdown 建立图片、代码、表格、视频资产台账。"""
from __future__ import annotations

import re


def _line_number(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def build_asset_ledger(markdown: str) -> list[dict]:
    assets: list[dict] = []
    for match in re.finditer(r"!\[([^\]]*)\]\(([^)\s]+)(?:\s+[^)]*)?\)", markdown):
        assets.append({
            "type": "image",
            "line": _line_number(markdown, match.start()),
            "alt": match.group(1).strip(),
            "url": match.group(2),
        })
    for match in re.finditer(r"(?ms)^```([^\n]*)\n(.*?)^```\s*$", markdown):
        body = match.group(2).strip()
        assets.append({
            "type": "code",
            "line": _line_number(markdown, match.start()),
            "language": match.group(1).strip(),
            "lines": len(body.splitlines()) if body else 0,
            "preview": body[:160],
        })
    for match in re.finditer(
        r"(?ms)^(?:\|[^\n]+\|\s*\n)(?:\|?\s*:?-{3,}.*\n)(?P<body>(?:\|[^\n]+\|\s*\n?)+)",
        markdown,
    ):
        assets.append({
            "type": "table",
            "line": _line_number(markdown, match.start()),
            "rows": len(match.group("body").splitlines()),
        })
    seen_videos: set[str] = set()
    for match in re.finditer(
        r"https?://(?:www\.)?(?:youtube\.com/(?:watch|shorts|live)\S*|youtu\.be/\S+)",
        markdown,
        re.I,
    ):
        url = match.group(0).rstrip(").,]")
        if url in seen_videos:
            continue
        seen_videos.add(url)
        assets.append({
            "type": "video",
            "line": _line_number(markdown, match.start()),
            "url": url,
        })
    return sorted(assets, key=lambda item: (item["line"], item["type"]))
