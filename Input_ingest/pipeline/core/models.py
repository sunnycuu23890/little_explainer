"""数据模型：pipeline 各阶段的结构化结果。"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from typing import Any


@dataclass
class ProbeResult:
    """站型探测结果。"""
    mode: str                 # 'ssr' | 'spa' | 'blocked'
    status: int | None = None
    html: str | None = None   # 直抓拿到的 HTML（SSR 时可直接复用，避免二次请求）
    text_len: int = 0
    error: str | None = None


@dataclass
class ArtifactResult:
    """单个产物（md / page.html / content.html）的生成结果。"""
    name: str
    ok: bool
    method: str = ""          # 'github_raw' | 'jina_reader' | 'direct' | 'readability' | 'markdown_it'
    path: str = ""
    bytes: int = 0
    seconds: float = 0.0
    error: str | None = None


@dataclass
class ContentAssessment:
    """正文候选的确定性质量判定。"""
    status: str               # 'valid' | 'degraded' | 'invalid'
    score: int
    chars: int
    paragraphs: int = 0
    headings: int = 0
    reasons: list[str] = field(default_factory=list)
    signals: list[str] = field(default_factory=list)


@dataclass
class FetchAttempt:
    """一次正文候选抓取及其判定，保留失败链路供排障。"""
    method: str
    status: str               # 'accepted' | 'rejected' | 'error'
    bytes: int = 0
    seconds: float = 0.0
    quality: ContentAssessment | None = None
    error: str | None = None


@dataclass
class IngestReport:
    url: str
    slug: str
    fetched_at: str
    mode: str = ""            # probe 结果
    adapter: str | None = None
    source_type: str = "article"
    content_status: str = "invalid"
    content_quality: ContentAssessment | None = None
    fetch_attempts: list[FetchAttempt] = field(default_factory=list)
    discovery: dict[str, Any] = field(default_factory=dict)
    artifacts: list[ArtifactResult] = field(default_factory=list)
    asset_ledger: list[dict[str, Any]] = field(default_factory=list)
    image_checks: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
