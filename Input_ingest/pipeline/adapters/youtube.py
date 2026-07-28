"""YouTube 视频：按视频来源处理，正文必须是 transcript/章节而不是页面壳。"""
from __future__ import annotations

import re
from urllib.parse import parse_qs, urlparse

from .base import SiteAdapter


_VIDEO_ID_RE = re.compile(r"^[A-Za-z0-9_-]{6,20}$")


def video_id(url: str) -> str | None:
    parsed = urlparse(url)
    host = parsed.netloc.lower().split(":")[0]
    candidate = ""
    if host in {"youtu.be", "www.youtu.be"}:
        candidate = parsed.path.strip("/").split("/")[0]
    elif host in {"youtube.com", "www.youtube.com", "m.youtube.com"}:
        if parsed.path == "/watch":
            candidate = parse_qs(parsed.query).get("v", [""])[0]
        elif parsed.path.startswith(("/shorts/", "/live/", "/embed/")):
            parts = [part for part in parsed.path.split("/") if part]
            candidate = parts[1] if len(parts) > 1 else ""
    return candidate if _VIDEO_ID_RE.fullmatch(candidate) else None


class YouTubeAdapter(SiteAdapter):
    priority = 10

    def matches(self, url: str) -> bool:
        return video_id(url) is not None

    def source_kind(self, url: str) -> str:
        return "video"

    def force_mode(self, url: str) -> str:
        return "spa"

    def source_metadata(self, url: str, md: str | None = None) -> dict:
        vid = video_id(url) or ""
        return {
            "platform": "YouTube",
            "canonical_url": f"https://www.youtube.com/watch?v={vid}",
            "identity": {"video_id": vid},
            "primary_content": "transcript",
        }
