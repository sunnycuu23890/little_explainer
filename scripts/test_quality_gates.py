#!/usr/bin/env python3
"""解释质量闸门回归测试（仅标准库）。

运行：
    python3 scripts/test_quality_gates.py
"""
import json
import pathlib
import subprocess
import sys
import tempfile
import unittest

from render import render_blocks


ROOT = pathlib.Path(__file__).resolve().parent.parent
PYTHON = sys.executable
VALIDATE = ROOT / "scripts" / "validate.py"
RENDER = ROOT / "scripts" / "render.py"


def run(*args):
    return subprocess.run(
        [PYTHON, *(str(a) for a in args)],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
    )


class QualityGateTests(unittest.TestCase):
    def test_existing_golden_rebuilds_pass(self):
        samples = ("hf-security-incident-2026-07", "qwen-image-3")
        with tempfile.TemporaryDirectory() as tmp:
            for slug in samples:
                content = ROOT / "middle_process" / f"{slug}.content.json"
                output = pathlib.Path(tmp) / f"{slug}.html"
                rendered = run(RENDER, content, output)
                self.assertEqual(rendered.returncode, 0, rendered.stderr or rendered.stdout)
                checked = run(VALIDATE, output, content)
                self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_weak_l0_anchor_is_rejected(self):
        source = ROOT / "middle_process" / "qwen-image-3.content.json"
        data = json.loads(source.read_text(encoding="utf-8"))
        target = next(f for f in data["facts_ledger"] if "关键词是" in f["fact"])
        target["keyphrase"] = "实"
        with tempfile.TemporaryDirectory() as tmp:
            mutated = pathlib.Path(tmp) / "content.json"
            mutated.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            checked = run(VALIDATE, ROOT / "output/qwen-image-3/index.html", mutated)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("keyphrase 过短", checked.stdout)

    def test_l0_only_present_on_board_is_rejected(self):
        source = ROOT / "middle_process" / "qwen-image-3.content.json"
        data = json.loads(source.read_text(encoding="utf-8"))
        target = next(f for f in data["facts_ledger"] if "关键词是" in f["fact"])
        target["keyphrase"] = "核心机制一张图看懂"
        with tempfile.TemporaryDirectory() as tmp:
            mutated = pathlib.Path(tmp) / "content.json"
            mutated.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            checked = run(VALIDATE, ROOT / "output/qwen-image-3/index.html", mutated)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("未出现在正文视图", checked.stdout)

    def test_unstyled_bespoke_component_is_rejected(self):
        source = (ROOT / "output/qwen-image-3/index.html").read_text(encoding="utf-8")
        mutated_html = source.replace(
            '<div class="sec first">',
            '<div class="jx-unstyled"></div><div class="sec first">',
            1,
        )
        with tempfile.TemporaryDirectory() as tmp:
            mutated = pathlib.Path(tmp) / "index.html"
            mutated.write_text(mutated_html, encoding="utf-8")
            checked = run(VALIDATE, mutated)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("缺 CSS", checked.stdout)

    def test_research_score_block_has_three_epistemic_levels(self):
        output = render_blocks([{
            "type": "score",
            "rows": [
                {"dimension": "代码", "verdict": "接近前沿", "evidence": "基准证据", "level": "near"},
                {"dimension": "数学", "verdict": "仍有距离", "evidence": "分数对照", "level": "far"},
                {"dimension": "安全", "verdict": "没有公开数据", "evidence": "原文未披露", "level": "none"},
            ],
            "cap": "数据口径说明",
        }])
        self.assertIn('class="jx-score"', output)
        for level in ("near", "far", "none"):
            self.assertIn(f'class="jx-sv {level}"', output)

    def test_five_card_comic_is_allowed_when_story_needs_it(self):
        data = json.loads(
            (ROOT / "middle_process/qwen-image-3.content.json").read_text(encoding="utf-8")
        )
        data["comic"]["cards"].append(
            json.loads(json.dumps(data["comic"]["cards"][-1], ensure_ascii=False))
        )
        with tempfile.TemporaryDirectory() as tmp:
            content = pathlib.Path(tmp) / "content.json"
            output = pathlib.Path(tmp) / "index.html"
            content.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            rendered = run(RENDER, content, output)
            self.assertEqual(rendered.returncode, 0, rendered.stderr or rendered.stdout)
            checked = run(VALIDATE, output, content)
        self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)

    def test_schema_v2_external_fact_requires_evidence_binding(self):
        data = json.loads(
            (ROOT / "middle_process/qwen-image-3.content.json").read_text(encoding="utf-8")
        )
        data["schema_version"] = 2
        data["editorial_plan"] = {
            "reader_problem": "读者需要判断这次模型发布究竟能做什么，以及哪些宣传仍未被独立验证。",
            "one_sentence_thesis": "用图片证据解释能力边界，并把官方演示与外部核验严格分开。",
            "question_chain": ["它是什么？", "能力证据在哪里？", "边界和入口是什么？"],
            "must_preserve_examples": ["官方图片案例"],
            "external_questions": ["权重和 API 状态是否有官方确认？"],
            "why_this_order": "先建立身份，再看证据，最后落到可用性与限制，避免先被演示效果带走。",
        }
        data["evidence"] = [{
            "id": "source-original",
            "claim": "Qwen Image 3 官方发布页中的能力与案例",
            "url": data["meta"]["source"]["url"],
            "title": data["meta"]["source"]["title"],
            "tier": "primary",
            "verdict": "supports",
            "retrieved_at": "2026-07-27",
            "source_span": "原文正文",
        }]
        for fact in data["facts_ledger"]:
            if fact.get("level") in ("L0", "L0-B"):
                fact["source_span"] = fact.get("keyphrase") or fact["fact"][:20]
                fact["evidence_ids"] = ["source-original"]
        for record in data["verification"]:
            record["sources"] = [{
                "evidence_id": "source-original",
                "url": data["meta"]["source"]["url"],
                "tier": "primary",
            }]
        target = next(f for f in data["facts_ledger"] if f.get("certainty") == "external")
        target["evidence_ids"] = []
        with tempfile.TemporaryDirectory() as tmp:
            content = pathlib.Path(tmp) / "content.json"
            output = pathlib.Path(tmp) / "index.html"
            content.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
            rendered = run(RENDER, content, output)
            self.assertEqual(rendered.returncode, 0, rendered.stderr or rendered.stdout)
            checked = run(VALIDATE, output, content)
        self.assertNotEqual(checked.returncode, 0)
        self.assertIn("external 事实未绑定 evidence_id", checked.stdout)

    def test_github_and_product_hunt_profiles_render_all_required_content(self):
        base = json.loads(
            (ROOT / "middle_process/qwen-image-3.content.json").read_text(encoding="utf-8")
        )
        variants = {
            "github_repository": {
                "source": {
                    "name": "GitHub",
                    "platform": "GitHub",
                    "title": "Frisher1/ClaudeCode-Workflow-Lab",
                    "url": "https://github.com/Frisher1/ClaudeCode-Workflow-Lab",
                    "date": "持续更新",
                    "kind": "github_repository",
                    "score": 82,
                    "discovered_via": "GitHub Search",
                    "also_in": ["造"],
                    "brief": "一份系统梳理 workflow pipeline 与 adversarial budget loop 的实战手册。",
                    "repository": "Frisher1/ClaudeCode-Workflow-Lab",
                },
                "profile": {
                    "what_it_is": "一个把对抗式验证、预算约束循环与流水线质量闸门组合在一起的 GitHub 实战仓库和参考实现。",
                    "core_capabilities": [
                        "用预算循环限制对抗搜索消耗",
                        "用流水线闸门拦截违反规格的模型输出",
                        "提供持续验证与多语言测试的实现蓝图",
                    ],
                    "target_users": "正在设计多 Agent 工作流、验证循环或 AI 交付闸门的开发者。",
                    "how_to_use": "先阅读 README 的三层验证架构，再按仓库中的示例、配置和 labs 对照自己的流程。",
                    "limitations": ["核心能力主要依据仓库 README 自述，成熟度与生产效果仍需自行复核。"],
                    "evidence_basis": "产品身份、功能和使用方式来自 GitHub README；评分来自 GitHub Search 输入清单。",
                },
                "notes": "本篇产品身份、功能和限制依据 GitHub 仓库 README 整理。",
            },
            "product_hunt": {
                "source": {
                    "name": "Product Hunt",
                    "platform": "Product Hunt",
                    "title": "HarnessRouter",
                    "url": "https://www.producthunt.com/products/epsilla",
                    "date": "2026-07-25",
                    "kind": "product_hunt",
                    "score": 80,
                    "discovered_via": "Product Hunt",
                    "also_in": ["造"],
                    "brief": "一个 API 接入多个 AI agent harness，减少重复的后端胶水代码。",
                    "product_slug": "epsilla",
                },
                "profile": {
                    "what_it_is": "一个面向开发者的多 Agent 后端路由服务，用统一 API 在产品里调用 Codex、Claude Code、Hermes 等沙箱 Agent。",
                    "core_capabilities": [
                        "一个 API 统一接入多个 Agent harness",
                        "代管沙箱、编排、重试与成本控制",
                        "把 Agent 的代码、文件、视频或游戏结果交回调用方",
                    ],
                    "target_users": "不想从零搭建 Agent 后端、但要把多个编码或执行 Agent 接进产品的独立开发者和团队。",
                    "how_to_use": "从 Product Hunt 的 Visit website 进入官网，申请或创建 API 凭证后按统一接口接入。",
                    "limitations": ["能力与节省工期的说法来自 Product Hunt 产品页和 maker 自述，价格细节未在该页面完整披露。"],
                    "evidence_basis": "产品定位与能力来自 Product Hunt listing；独立效果、价格和生产稳定性未在本测试中复核。",
                },
                "notes": "本篇定位和能力依据 Product Hunt 产品页与 maker 自述，未把宣传口径当作独立验证。",
            },
        }
        with tempfile.TemporaryDirectory() as tmp:
            for kind, variant in variants.items():
                with self.subTest(kind=kind):
                    data = json.loads(json.dumps(base, ensure_ascii=False))
                    data["meta"]["source"] = variant["source"]
                    data["source_profile"] = variant["profile"]
                    data["srcbox"]["notes"] += " " + variant["notes"]
                    content = pathlib.Path(tmp) / f"{kind}.json"
                    output = pathlib.Path(tmp) / f"{kind}.html"
                    content.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
                    rendered = run(RENDER, content, output)
                    self.assertEqual(rendered.returncode, 0, rendered.stderr or rendered.stdout)
                    checked = run(VALIDATE, output, content)
                    self.assertEqual(checked.returncode, 0, checked.stdout + checked.stderr)
                    html = output.read_text(encoding="utf-8")
                    self.assertIn('class="source-profile"', html)
                    self.assertIn("它到底是什么", html)
                    self.assertIn(variant["profile"]["what_it_is"], html)
                    for item in variant["profile"]["core_capabilities"]:
                        self.assertIn(item, html)


if __name__ == "__main__":
    unittest.main()
