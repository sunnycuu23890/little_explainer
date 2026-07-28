"""GitHub 仓库：优先抓默认分支 README，并修复相对链接。"""
from __future__ import annotations

import re
from urllib.parse import urlparse

from .base import SiteAdapter


_RESERVED = {
    "about", "apps", "blog", "collections", "contact", "customer-stories",
    "enterprise", "events", "explore", "features", "issues", "marketplace",
    "new", "notifications", "orgs", "pricing", "pulls", "search", "security",
    "settings", "sponsors", "topics", "trending",
}
_LINK_RE = re.compile(r"(!?\[[^\]]*\]\()([^) \t]+)([^)]*\))")


def repository_parts(url: str) -> tuple[str, str] | None:
    parsed = urlparse(url)
    if parsed.netloc.lower() not in ("github.com", "www.github.com"):
        return None
    parts = [p for p in parsed.path.split("/") if p]
    if len(parts) < 2 or parts[0].lower() in _RESERVED:
        return None
    owner, repo = parts[0], parts[1]
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not re.fullmatch(r"[A-Za-z0-9_.-]+", owner) or not re.fullmatch(r"[A-Za-z0-9_.-]+", repo):
        return None
    return owner, repo


class GitHubRepositoryAdapter(SiteAdapter):
    priority = 20

    def matches(self, url: str) -> bool:
        parts = repository_parts(url)
        if not parts:
            return False
        parsed = urlparse(url)
        path_parts = [p for p in parsed.path.split("/") if p]
        # 仓库根页与 README/blob/tree 子页都归到同一仓库；issues/pulls 等页面不接管。
        return len(path_parts) == 2 or (
            len(path_parts) >= 3 and path_parts[2] in ("blob", "tree", "readme")
        )

    def source_kind(self, url: str) -> str:
        return "github_repository"

    def source_md_url(self, url: str) -> str | None:
        parts = repository_parts(url)
        if not parts:
            return None
        owner, repo = parts
        # raw.githubusercontent.com 支持 HEAD，能跟随仓库默认分支，无需猜 main/master。
        return f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/README.md"

    def force_mode(self, url: str) -> str:
        return "ssr"

    def postprocess_md(self, md: str, url: str) -> str:
        parts = repository_parts(url)
        if not parts:
            return md
        owner, repo = parts
        repo_url = f"https://github.com/{owner}/{repo}"
        raw_base = f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/"

        def replace(match: re.Match[str]) -> str:
            prefix, target, suffix = match.groups()
            clean = target.strip("<>")
            if re.match(r"^(?:[a-z][a-z0-9+.-]*:|#|//)", clean, re.I):
                return match.group(0)
            if clean.startswith("/"):
                absolute = "https://github.com" + clean
            elif prefix.startswith("!"):
                absolute = raw_base + clean.lstrip("./")
            else:
                route = "tree" if clean.endswith("/") else "blob"
                absolute = f"{repo_url}/{route}/HEAD/{clean.lstrip('./')}"
            return f"{prefix}{absolute}{suffix}"

        return _LINK_RE.sub(replace, md)

    def source_metadata(self, url: str, md: str | None = None) -> dict:
        owner, repo = repository_parts(url) or ("", "")
        readme_title = ""
        if md:
            match = re.search(r"^#\s+(.+?)\s*$", md, re.M)
            readme_title = match.group(1).strip() if match else ""
        return {
            "platform": "GitHub",
            "canonical_url": f"https://github.com/{owner}/{repo}",
            "title": readme_title or f"{owner}/{repo}",
            "identity": {"owner": owner, "repository": repo},
            "primary_content": "README.md",
            "required_coverage": [
                "what_it_is", "core_capabilities", "target_users",
                "how_to_use", "limitations", "evidence_basis",
            ],
        }
