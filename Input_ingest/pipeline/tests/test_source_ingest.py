#!/usr/bin/env python3
"""GitHub / Product Hunt 来源适配与 metadata 端到端测试。"""
from __future__ import annotations

import json
import pathlib
import sys
import tempfile
import unittest
from unittest.mock import patch


PIPELINE = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PIPELINE))

import ingest as ingest_module
from adapters.github_repository import GitHubRepositoryAdapter
from adapters.product_hunt import ProductHuntAdapter
from adapters.youtube import YouTubeAdapter
from core.assets import build_asset_ledger
from core.content_quality import assess_markdown
from core.models import ProbeResult
from core.verify import validate_source_metadata


GITHUB_URL = "https://github.com/Frisher1/ClaudeCode-Workflow-Lab"
PRODUCT_HUNT_URL = "https://www.producthunt.com/products/epsilla"
YOUTUBE_URL = "https://youtu.be/XqSQ9ObF8zE"

GITHUB_MD = """# AdversarialFlow Engine

AdversarialFlow Engine is a runnable reference implementation for budget-aware
adversarial verification pipelines in AI development workflows.

## Core features

- Budget-aware loops
- Pipeline integrity gates
- Continuous verification

![Preview](preview.svg)
[License](LICENSE)
"""

PRODUCT_HUNT_MD = """Title: HarnessRouter
URL Source: https://www.producthunt.com/products/epsilla
Markdown Content:
# HarnessRouter

## Bring the world's best AI agents into your app with one API

HarnessRouter lets developers run multiple sandboxed agents, including Codex,
Claude Code, and Hermes, inside their products through one API. It turns months
of agent backend work into minutes.

Building an AI agent backend yourself takes months: sandboxes, orchestration,
retries, and cost controls. One API in, finished work out.

## Similar Products

# Langchain
Unrelated recommendation noise.
"""


class AdapterTests(unittest.TestCase):
    def test_github_readme_uses_default_branch_head_and_absolutizes_links(self):
        adapter = GitHubRepositoryAdapter()
        self.assertTrue(adapter.matches(GITHUB_URL))
        self.assertEqual(
            adapter.source_md_url(GITHUB_URL),
            "https://raw.githubusercontent.com/Frisher1/ClaudeCode-Workflow-Lab/HEAD/README.md",
        )
        processed = adapter.postprocess_md(GITHUB_MD, GITHUB_URL)
        self.assertIn(
            "https://raw.githubusercontent.com/Frisher1/ClaudeCode-Workflow-Lab/HEAD/preview.svg",
            processed,
        )
        self.assertIn(
            "https://github.com/Frisher1/ClaudeCode-Workflow-Lab/blob/HEAD/LICENSE",
            processed,
        )

    def test_product_hunt_keeps_current_product_and_removes_recommendation_noise(self):
        adapter = ProductHuntAdapter()
        self.assertTrue(adapter.matches(PRODUCT_HUNT_URL))
        processed = adapter.postprocess_md(PRODUCT_HUNT_MD, PRODUCT_HUNT_URL)
        self.assertTrue(processed.startswith("# HarnessRouter"))
        self.assertIn("multiple sandboxed agents", processed)
        self.assertNotIn("Similar Products", processed)
        self.assertNotIn("Langchain", processed)
        metadata = adapter.source_metadata(PRODUCT_HUNT_URL, processed)
        self.assertEqual(metadata["title"], "HarnessRouter")
        self.assertIn("best AI agents", metadata["tagline"])

    def test_manifest_preserves_score_source_categories_and_brief(self):
        payload = [{
            "url": GITHUB_URL,
            "score": 82,
            "source": "GitHub Search",
            "also_in": ["造"],
            "brief": "一份系统梳理 workflow pipeline 的实战手册。",
        }]
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sources.json"
            path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
            items = ingest_module.load_manifest(path)
        self.assertEqual(items[0]["score"], 82)
        self.assertEqual(items[0]["discovered_via"], "GitHub Search")
        self.assertEqual(items[0]["also_in"], ["造"])
        self.assertIn("workflow pipeline", items[0]["brief"])

    def test_newsletter_markdown_list_is_accepted_without_manual_json_conversion(self):
        markdown = """- **[Frisher1/ClaudeCode-Workflow-Lab](https://github.com/Frisher1/ClaudeCode-Workflow-Lab) — 评分: 82 | 来源: GitHub Search（also in: 造）**
  **简报: 一份系==统梳理 workflow pipeline 与 adversarial budget loop 的实战手册==，适合检查 loop 设计。**

- **[HarnessRouter](https://www.producthunt.com/products/epsilla) — 评分: 80 | 来源: Product Hunt（also in: 造）**
  **简报: ==一个 API 接入多个 AI agent harness==，减少重复的后端胶水代码。**
"""
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "sources.md"
            path.write_text(markdown, encoding="utf-8")
            items = ingest_module.load_manifest(path)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[0]["list_title"], "Frisher1/ClaudeCode-Workflow-Lab")
        self.assertEqual(items[0]["score"], 82)
        self.assertEqual(items[0]["discovered_via"], "GitHub Search")
        self.assertEqual(items[1]["score"], 80)
        self.assertEqual(items[1]["discovered_via"], "Product Hunt")
        self.assertNotIn("==", items[1]["brief"])
        self.assertIn("一个 API 接入多个 AI agent harness", items[1]["brief"])

    def test_chat_pasted_list_accepts_dashless_adjacent_item_and_unclosed_brief(self):
        markdown = """- **[one](https://example.com/one) — 评分: 80 | 来源: GitHub Search（also in: 造）**
  **简报: 第一条；**  **[two](https://example.com/two?utm\\_source=digest) — 评分: 78 | 来源: TLDR AI**
  **简报: 第二条来自聊天窗口，末尾没有粗体闭合
"""
        items = ingest_module.parse_markdown_source_list(markdown)
        self.assertEqual(len(items), 2)
        self.assertEqual(items[1]["url"], "https://example.com/two?utm_source=digest")
        self.assertEqual(items[1]["score"], 78)
        self.assertIn("末尾没有粗体闭合", items[1]["brief"])

    def test_product_source_metadata_contract_requires_identity_and_six_coverage_fields(self):
        errors = validate_source_metadata({
            "schema_version": 1,
            "source_type": "github_repository",
            "platform": "GitHub",
            "url": GITHUB_URL,
            "canonical_url": GITHUB_URL,
            "title": "Example",
            "discovery": {},
            "required_coverage": ["what_it_is"],
            "identity": {},
        })
        self.assertTrue(any("required_coverage" in e for e in errors))
        self.assertTrue(any("identity.owner/repository" in e for e in errors))

    def test_youtube_is_a_video_source_with_transcript_identity(self):
        adapter = YouTubeAdapter()
        self.assertTrue(adapter.matches(YOUTUBE_URL))
        self.assertEqual(adapter.source_kind(YOUTUBE_URL), "video")
        self.assertEqual(
            adapter.source_metadata(YOUTUBE_URL)["identity"]["video_id"],
            "XqSQ9ObF8zE",
        )


class ContentQualityTests(unittest.TestCase):
    def test_asset_ledger_tracks_code_image_table_and_video_positions(self):
        md = """# Demo

![diagram](https://example.com/a.png)

```python
print("ok")
```

| A | B |
|---|---|
| 1 | 2 |

Watch https://youtu.be/XqSQ9ObF8zE
"""
        assets = build_asset_ledger(md)
        self.assertEqual(
            {asset["type"] for asset in assets},
            {"image", "code", "table", "video"},
        )
        self.assertTrue(all(asset["line"] > 0 for asset in assets))

    def test_tracker_pixel_and_captcha_are_hard_failures(self):
        tracker = """Title: https://match.adsrvr.org/track/cmf/rubicon
Markdown Content:
A 1x1 image, likely be a tacker probe"""
        captcha = """Title: - YouTube
Warning: This page maybe requiring CAPTCHA.
Markdown Content:
Back [![Image 1](https://youtu.be/id)](https://youtu.be/)"""
        self.assertEqual(assess_markdown(tracker).status, "invalid")
        self.assertIn("tracker_pixel", assess_markdown(tracker).signals)
        self.assertEqual(assess_markdown(captcha, "video").status, "invalid")
        self.assertIn("captcha_challenge", assess_markdown(captcha, "video").signals)

    def test_jina_source_or_title_domain_mismatch_is_invalid(self):
        wrong = """Title: https://ads.example.net/pixel
URL Source: https://mirror.example.net/not-the-requested-page
Markdown Content:
""" + ("This is unrelated but long enough to bypass a pure length check. " * 60)
        quality = assess_markdown(
            wrong,
            "article",
            requested_url="https://docs.example.com/intended-article",
        )
        self.assertEqual(quality.status, "invalid")
        self.assertIn("wrong_source_url", quality.signals)
        self.assertIn("wrong_title_domain", quality.signals)

    def test_normal_structured_article_is_valid(self):
        md = "# Benchmark methodology\n\n" + "\n\n".join(
            f"## Section {index}\n\n" + ("Evidence and analysis. " * 30)
            for index in range(5)
        )
        quality = assess_markdown(md, "article")
        self.assertEqual(quality.status, "valid")
        self.assertGreaterEqual(quality.score, 90)


class IngestTests(unittest.TestCase):
    def test_ssr_article_uses_local_readability_before_jina(self):
        article_html = """<!doctype html><html><head>
<title>Benchmarking coding agents</title></head><body><article>
<h1>Benchmarking coding agents on a large codebase</h1>
<p>{body}</p><h2>Methodology</h2><p>{body}</p>
<h2>Results</h2><p>{body}</p></article></body></html>""".format(
            body="The team evaluated real engineering tasks with reproducible evidence. " * 35
        )
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(
                    ingest_module,
                    "probe",
                    return_value=ProbeResult(
                        mode="ssr", status=200, html=article_html, text_len=5000
                    ),
                ), \
                patch.object(ingest_module, "fetch_jina") as jina, \
                patch.object(ingest_module, "check_images", return_value=[]):
            report = ingest_module.ingest(
                "https://www.databricks.com/blog/benchmarking-coding-agents",
                pathlib.Path(tmp),
            )
        self.assertEqual(report.content_status, "valid")
        self.assertEqual(report.fetch_attempts[0].method, "readability")
        self.assertEqual(report.fetch_attempts[0].status, "accepted")
        self.assertEqual(
            next(a for a in report.artifacts if a.name == "original.md").method,
            "readability",
        )
        jina.assert_not_called()

    def test_github_ingest_writes_source_metadata(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(ingest_module, "fetch_github_raw", return_value=GITHUB_MD), \
                patch.object(ingest_module, "fetch_direct", return_value="<html><head></head><body>repo</body></html>"), \
                patch.object(ingest_module, "check_images", return_value=[]):
            report = ingest_module.ingest(
                GITHUB_URL,
                pathlib.Path(tmp),
                source_context={
                    "score": 82,
                    "source": "GitHub Search",
                    "also_in": ["造"],
                    "brief": "workflow pipeline 与 adversarial budget loop 实战手册",
                },
            )
            out = pathlib.Path(tmp) / report.slug
            metadata = json.loads((out / "source-metadata.json").read_text(encoding="utf-8"))
            original = (out / "original.md").read_text(encoding="utf-8")
        self.assertEqual(report.source_type, "github_repository")
        self.assertEqual(metadata["platform"], "GitHub")
        self.assertEqual(metadata["identity"]["repository"], "ClaudeCode-Workflow-Lab")
        self.assertEqual(metadata["discovery"]["score"], 82)
        self.assertIn("raw.githubusercontent.com", original)
        self.assertTrue(next(a for a in report.artifacts if a.name == "source-metadata.json").ok)

    def test_product_hunt_ingest_writes_trimmed_product_metadata(self):
        with tempfile.TemporaryDirectory() as tmp, \
                patch.object(ingest_module, "fetch_jina", return_value=PRODUCT_HUNT_MD), \
                patch.object(ingest_module, "fetch_direct", return_value="<html><head></head><body>product</body></html>"), \
                patch.object(ingest_module, "check_images", return_value=[]):
            report = ingest_module.ingest(
                PRODUCT_HUNT_URL,
                pathlib.Path(tmp),
                source_context={
                    "score": 80,
                    "source": "Product Hunt",
                    "also_in": ["造"],
                    "brief": "一个 API 接入多个 AI agent harness。",
                },
            )
            out = pathlib.Path(tmp) / report.slug
            metadata = json.loads((out / "source-metadata.json").read_text(encoding="utf-8"))
            original = (out / "original.md").read_text(encoding="utf-8")
        self.assertEqual(report.source_type, "product_hunt")
        self.assertEqual(metadata["title"], "HarnessRouter")
        self.assertEqual(metadata["discovery"]["score"], 80)
        self.assertNotIn("Similar Products", original)
        self.assertIn("multiple sandboxed agents", original)
        self.assertTrue(next(a for a in report.artifacts if a.name == "source-metadata.json").ok)

    def test_youtube_captcha_is_invalid_and_cannot_masquerade_as_article(self):
        captcha = """Title: - YouTube
Warning: This page maybe requiring CAPTCHA, please sign in to confirm.
Markdown Content:
Back [![Image 1](https://youtu.be/XqSQ9ObF8zE)](https://youtu.be/)"""
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict("os.environ", {"JINA_BROWSER_FALLBACK": "0"}, clear=True), \
                patch.object(ingest_module, "fetch_jina", return_value=captcha), \
                patch.object(ingest_module, "check_images", return_value=[]):
            report = ingest_module.ingest(YOUTUBE_URL, pathlib.Path(tmp))
            metadata = json.loads(
                (pathlib.Path(tmp) / report.slug / "source-metadata.json").read_text()
            )
        self.assertEqual(report.source_type, "video")
        self.assertEqual(report.content_status, "invalid")
        self.assertIn("captcha_challenge", report.content_quality.signals)
        self.assertFalse(next(a for a in report.artifacts if a.name == "original.md").ok)
        self.assertEqual(metadata["identity"]["video_id"], "XqSQ9ObF8zE")

    def test_youtube_prefers_firecrawl_transcript_when_configured(self):
        transcript = "# Why the labs will build it\n\n" + "\n\n".join(
            f"## Chapter {index}\n\n" + ("Sarah explains the company-building tradeoff. " * 20)
            for index in range(6)
        )
        with tempfile.TemporaryDirectory() as tmp, \
                patch.dict("os.environ", {"FIRECRAWL_API_KEY": "test-key"}, clear=True), \
                patch.object(ingest_module, "fetch_firecrawl", return_value=transcript), \
                patch.object(ingest_module, "fetch_jina", return_value="<html></html>"), \
                patch.object(ingest_module, "check_images", return_value=[]):
            report = ingest_module.ingest(YOUTUBE_URL, pathlib.Path(tmp))
        self.assertEqual(report.content_status, "valid")
        self.assertEqual(report.fetch_attempts[0].method, "firecrawl")
        self.assertEqual(report.fetch_attempts[0].status, "accepted")


if __name__ == "__main__":
    unittest.main()
