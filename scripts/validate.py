#!/usr/bin/env python3
"""validate.py — 解读版单文件 HTML 结构校验

用法:
    python3 scripts/validate.py <index.html> [content.json]

检查项（对齐 component-library.md 的恒定骨架 + transform-rules 的硬规则）：
  1. 三视图骨架齐全（op-switchbar 3 段、#op-article/#op-board/#op-comic）
  2. 恒定区块各恒定 1：tldr / trust-bar / srcbox（含「本站说明」行）
  3. 漫画按叙事需要 4-5 张 cm-card
  4. class 白名单（骨架 158 恒定 class + 渲染器产出 class；jx-* bespoke 放行）
  5. 单文件自包含：无外链 css/js（img/video 的 http(s) 资源允许）
  6. bespoke jx-* 组件必须有对应 CSS，防止组件静默退化成普通块
  7. 传 content.json 时：检查中间层的最小结构、文章类型组件画像、核验记录；
     每条 L0/L0-B 必须有足够具体的 keyphrase，且必须出现在正文视图
仅标准库。退出码 0=通过，1=失败。
"""
import html as html_lib
import json
import pathlib
import re
import sys

# 骨架恒定 class（6 篇 golden 交集，提取自 class-stats）+ 渲染器/独立外壳产出
WHITELIST = set("""
act active art-actions art-crumb art-crumb-bar art-footwrap art-trustwrap article-body
article-canvas-wrap b1 b2 b3 ba body-divider body-end brand brand-dot brand-mark brand-sub cat ck
cm-big cm-black cm-bubble cm-cap cm-card cm-dim cm-end cm-focus cm-grid cm-no cm-p cm-panel
cm-sfx cm-shout cm-speed cm-thought cm-tone cm-vert cm-wrap cm-wall cmt dek div eyebrow first
frame ghost h hot ico icon-link inner inner-bar is-on keypoint kick l lbl lead links ls mark mono
n no now ok on op-hint op-lane op-nocan op-race op-race-note op-seg op-switch op-switchbar
op-take op-view primary sec side slash spacer sq sr-k sr-row sr-sep sr-sub sr-t sr-v src srcbox
lane-bar lane-l lane-track lane-v
stat stats t tag ti tldr trust-bar v when why ic stance hook big calib c spec ch flow node hi ar
flow-out bars row lab track fill dim num cap photo-block photo-cap tall jx-fig jx-cap jx-fig-cap
snippet tr pre lg-modal standalone-header standalone-footer end st sm
alist al-h al-tx al-d trycard tc-h tc-row tc-k tk-btn tpack tp-sub note jx-cap3 jx-c jx-ct jx-cq jx-what jx-wh jx-ok jx-okh
near far none
source-profile sp-head sp-kind sp-title sp-discovery sp-summary sp-points sp-k sp-grid sp-cell sp-v sp-boundary sp-evidence sp-brief
""".split())

# bespoke 自绘图解命名空间：放行（每篇 11-46 个独有 class 都在 jx-* 下）
BESPOKE_PREFIX = ("jx-",)


def fail(msgs):
    for m in msgs:
        print(f"  ✗ {m}")
    print("FAIL")
    sys.exit(1)


def between(html, start_id, end_id=None):
    """按视图 id 截取 HTML；找不到起点时返回空串。"""
    start = html.find(f'id="{start_id}"')
    if start < 0:
        return ""
    if not end_id:
        return html[start:]
    end = html.find(f'id="{end_id}"', start)
    return html[start:end if end >= 0 else None]


def visible_text(fragment):
    """移除 CSS/JS/标签后得到用户实际可读文本，避免 keyphrase 命中脚本或样式。"""
    fragment = re.sub(r"<(style|script)\b.*?</\1>", " ", fragment, flags=re.S | re.I)
    fragment = re.sub(r"<[^>]+>", " ", fragment)
    return re.sub(r"\s+", " ", html_lib.unescape(fragment)).strip()


def block_types(data, include_board=False):
    sections = list(data.get("sections", []))
    if include_board:
        sections += list(data.get("board", {}).get("sections", []))
    return {
        b.get("type")
        for section in sections
        for b in section.get("blocks", [])
        if isinstance(b, dict)
    }


def weak_keyphrase(value):
    """拒绝「实」「0」这类极易误命中的单字符审计锚点。"""
    compact = re.sub(r"[\s「」『』“”\"'`，。；：、,.!?！？（）()\[\]【】<>《》+-]", "", value or "")
    return len(compact) < 2


def validate(html_path, content_path=None):
    html = pathlib.Path(html_path).read_text(encoding="utf-8")
    errors = []

    # 1. 三视图骨架
    if html.count('class="op-seg') != 3:
        errors.append(f"op-seg 应恒定 3 段，实际 {html.count(chr(34)+'op-seg')}")
    for vid in ("op-article", "op-board", "op-comic"):
        if f'id="{vid}"' not in html:
            errors.append(f"缺少视图 #{vid}")
    if 'class="op-switchbar"' not in html:
        errors.append("缺少 op-switchbar")

    # 2. 恒定区块
    for cls, want in (("tldr", 1), ("trust-bar", 1), ("srcbox", 1)):
        got = len(re.findall(rf'class="[^"]*\b{cls}\b', html))
        if got != want:
            errors.append(f".{cls} 应恒定 {want}，实际 {got}")
    if "本站说明" not in html:
        errors.append("srcbox 缺「本站说明」行（可信度总闸，不可省略）")

    # 3. 漫画 4-5 卡
    cards = len(re.findall(r'class="cm-card"', html))
    if not 4 <= cards <= 5:
        errors.append(f"cm-card 应为 4-5，实际 {cards}")

    # 3b. 一页纸必含核心机制图（transform-rules §2.6：board 固定有「核心机制一张图看懂」）
    board = html[html.find('id="op-board"'):html.find('id="op-comic"')] if 'id="op-board"' in html else ""
    if board and 'jx-fig' not in board:
        errors.append("一页纸视图缺核心机制图（jx-fig）——规则 §2.6 要求 board 固定有『核心机制一张图看懂』")

    # 4. class 白名单
    unknown = set()
    for m in re.finditer(r'class="([^"]+)"', html):
        for c in m.group(1).split():
            if c in WHITELIST or any(c.startswith(p) for p in BESPOKE_PREFIX):
                continue
            unknown.add(c)
    if unknown:
        errors.append(f"白名单外 class（若为新组件请先入库 component-library.md）: {sorted(unknown)[:20]}")

    # 5. 自包含
    if re.search(r'<link[^>]+stylesheet', html):
        errors.append("存在外链 stylesheet，违反单文件自包含")
    if re.search(r'<script[^>]+src=', html):
        errors.append("存在外链 script，违反单文件自包含")

    # 6. bespoke 组件必须真的有样式，避免白名单放行后静默退化
    content_html = re.sub(r"<(style|script)\b.*?</\1>", " ", html, flags=re.S | re.I)
    used_jx = {
        c
        for m in re.finditer(r'class="([^"]+)"', content_html)
        for c in m.group(1).split()
        if c.startswith("jx-")
    }
    style_text = "\n".join(re.findall(r"<style\b[^>]*>(.*?)</style>", html, flags=re.S | re.I))
    unstyled = sorted(c for c in used_jx if not re.search(rf"\.{re.escape(c)}(?![\w-])", style_text))
    if unstyled:
        errors.append(f"jx-* 组件缺 CSS，会静默退化为普通块: {unstyled[:20]}")

    # 7. 内容级检查
    if content_path:
        data = json.loads(pathlib.Path(content_path).read_text(encoding="utf-8"))
        required = ("meta", "tldr", "sections", "board", "comic", "srcbox", "facts_ledger")
        missing_top = [k for k in required if k not in data]
        if missing_top:
            errors.append(f"content.json 缺顶层字段: {missing_top}")

        meta = data.get("meta", {})
        schema_version = data.get("schema_version", 1)
        article_type = meta.get("article_type")
        source = meta.get("source", {})
        source_kind = source.get("kind", "article")
        article_text = visible_text(between(html, "op-article", "op-board"))
        allowed_article_types = {
            "product", "incident", "research", "guide",
            "open_source_project", "interview_opinion",
        }
        if article_type not in allowed_article_types:
            errors.append(f"article_type 非法: {article_type!r}")
        if article_type != "research" and not data.get("stance"):
            errors.append("非 research 类型必须有 stance 立场条")
        if not isinstance(data.get("tldr"), list) or not 4 <= len(data.get("tldr", [])) <= 6:
            errors.append("tldr 必须为 4-6 条")
        sections = data.get("sections", [])
        if not isinstance(sections, list) or not 5 <= len(sections) <= 14:
            errors.append("正文 sections 必须为 5-14 节")
        elif any(not s.get("blocks") for s in sections):
            errors.append("每个正文 section 至少需要一个解释 block")
        board_sections = data.get("board", {}).get("sections", [])
        if not isinstance(board_sections, list) or not 3 <= len(board_sections) <= 6:
            errors.append("一页纸 sections 必须为 3-6 节")
        cards_data = data.get("comic", {}).get("cards", [])
        if not isinstance(cards_data, list) or not 4 <= len(cards_data) <= 5:
            errors.append("content.json 的 comic.cards 必须为 4-5 张")

        all_types = block_types(data, include_board=True)
        article_types = block_types(data)
        if "figure_svg" not in {
            b.get("type")
            for s in board_sections
            for b in s.get("blocks", [])
            if isinstance(b, dict)
        }:
            errors.append("board 数据层必须包含 figure_svg 核心机制图")
        profile_requirements = {
            "product": (
                ({"jx_what", "cap3"}, "产品类缺少能力白话解释（jx_what/cap3）"),
                ({"trycard"}, "产品类缺少上手卡 trycard（入口/价格或可用性/门槛）"),
            ),
            "incident": (
                ({"calib"}, "事件类缺少已确认/尚未结论 calib"),
                ({"chain", "steps", "flow"}, "事件类缺少因果或处置链（chain/steps/flow）"),
                ({"did_list", "action_list"}, "事件类缺少处置或读者行动清单"),
            ),
            "research": (
                ({"score", "bars", "table", "jx_two", "calib"}, "研究类缺少分维度证据/对照组件"),
            ),
            "guide": (
                ({"code_snippet"}, "指南类至少要保留一个可复制 code_snippet"),
                ({"steps", "action_list"}, "指南类缺少步骤或行动清单"),
            ),
            "open_source_project": (
                ({"code_snippet", "steps"}, "开源项目缺少安装/入口/代码资产"),
                ({"action_list", "trycard"}, "开源项目缺少上手路径"),
            ),
            "interview_opinion": (
                ({"quote"}, "访谈观点类缺少带说话人归属的 quote"),
                ({"chain", "jx_two", "ba"}, "访谈观点类缺少观点冲突或论证链"),
            ),
        }
        for alternatives, message in profile_requirements.get(article_type, ()):
            if not article_types.intersection(alternatives):
                errors.append(message)

        # GitHub / Product Hunt 不能只展示标题或发现简报，必须固定回答产品身份六问。
        if source_kind not in (
            "article", "docs", "video", "podcast",
            "github_repository", "product_hunt",
        ):
            errors.append(f"meta.source.kind 非法: {source_kind!r}")
        if source.get("score") is not None:
            if not isinstance(source["score"], int) or not 0 <= source["score"] <= 100:
                errors.append("meta.source.score 必须为 0-100 整数")
        if source.get("also_in") is not None and not isinstance(source["also_in"], list):
            errors.append("meta.source.also_in 必须是字符串数组")
        if source_kind in ("github_repository", "product_hunt"):
            profile = data.get("source_profile")
            platform_expected = "GitHub" if source_kind == "github_repository" else "Product Hunt"
            platform_text = f'{source.get("platform", "")} {source.get("name", "")}'
            if platform_expected.lower() not in platform_text.lower():
                errors.append(f"{source_kind} 来源的 platform/name 必须明确包含 {platform_expected}")
            if source_kind == "github_repository" and not re.fullmatch(
                    r"[^/\s]+/[^/\s]+", str(source.get("repository", ""))):
                errors.append("GitHub 来源必须提供 repository: owner/repo")
            if source_kind == "product_hunt" and not re.fullmatch(
                    r"[a-z0-9][a-z0-9-]*", str(source.get("product_slug", "")), re.I):
                errors.append("Product Hunt 来源必须提供 product_slug")
            profile_count = len(re.findall(r'class="source-profile"', between(html, "op-article", "op-board")))
            if profile_count != 1:
                errors.append(f"{source_kind} 正文必须恒定展示 1 张 source-profile，实际 {profile_count}")
            if not isinstance(profile, dict):
                errors.append(f"{source_kind} 必须提供 source_profile 产品身份卡")
            else:
                required_profile = (
                    "what_it_is", "core_capabilities", "target_users",
                    "how_to_use", "limitations", "evidence_basis",
                )
                missing_profile = [k for k in required_profile if not profile.get(k)]
                if missing_profile:
                    errors.append(f"source_profile 缺必填内容: {missing_profile}")
                what = str(profile.get("what_it_is", "")).strip()
                target = str(profile.get("target_users", "")).strip()
                usage = str(profile.get("how_to_use", "")).strip()
                evidence = str(profile.get("evidence_basis", "")).strip()
                capabilities = profile.get("core_capabilities", [])
                limitations = profile.get("limitations", [])
                if len(what) < 20:
                    errors.append("source_profile.what_it_is 至少 20 字，必须真正讲清它是什么")
                if not isinstance(capabilities, list) or not 2 <= len(capabilities) <= 6:
                    errors.append("source_profile.core_capabilities 必须为 2-6 条")
                    capabilities = []
                elif any(len(str(x).strip()) < 6 for x in capabilities):
                    errors.append("source_profile.core_capabilities 每条至少 6 字")
                if len(target) < 6:
                    errors.append("source_profile.target_users 过短，必须说明适合谁")
                if len(usage) < 10:
                    errors.append("source_profile.how_to_use 过短，必须说明入口/安装/接入方式")
                if not isinstance(limitations, list) or not 1 <= len(limitations) <= 5:
                    errors.append("source_profile.limitations 必须为 1-5 条边界/未知")
                    limitations = []
                elif any(len(str(x).strip()) < 6 for x in limitations):
                    errors.append("source_profile.limitations 每条至少 6 字")
                if len(evidence) < 10:
                    errors.append("source_profile.evidence_basis 过短，必须交代 README/Product Hunt/maker 口径")
                visible_profile_items = [what, target, usage, evidence, *capabilities, *limitations]
                missing_visible = [x for x in visible_profile_items if x and x not in article_text]
                if missing_visible:
                    errors.append(f"source_profile 重要内容未完整渲染进正文: {missing_visible[:8]}")

        if source_kind == "video" and not source.get("video_id"):
            errors.append("video 来源必须提供 meta.source.video_id")

        # v2 先定编辑主线，再写 sections；证据 ID 是正文引用和事实台账的共同主键。
        evidence = data.get("evidence", [])
        evidence_ids: set[str] = set()
        if schema_version == 2:
            plan = data.get("editorial_plan")
            required_plan = (
                "reader_problem", "one_sentence_thesis", "question_chain",
                "must_preserve_examples", "external_questions", "why_this_order",
            )
            if not isinstance(plan, dict):
                errors.append("schema v2 必须提供 editorial_plan")
            else:
                missing_plan = [key for key in required_plan if key not in plan]
                if missing_plan:
                    errors.append(f"editorial_plan 缺字段: {missing_plan}")
                if not 3 <= len(plan.get("question_chain", [])) <= 10:
                    errors.append("editorial_plan.question_chain 必须为 3-10 问")
            if not isinstance(evidence, list):
                errors.append("schema v2 的 evidence 必须是数组")
                evidence = []
            for item in evidence:
                if not isinstance(item, dict):
                    errors.append("evidence 每项必须是对象")
                    continue
                evidence_id = str(item.get("id", ""))
                if not evidence_id or evidence_id in evidence_ids:
                    errors.append(f"evidence.id 缺失或重复: {evidence_id!r}")
                evidence_ids.add(evidence_id)
                if not re.match(r"^https?://", str(item.get("url", ""))):
                    errors.append(f"evidence {evidence_id!r} 缺可点击 URL")
                if item.get("tier") not in {
                    "primary", "official_secondary", "independent", "discovery_only",
                }:
                    errors.append(f"evidence {evidence_id!r} 的 tier 非法")
            for section in sections:
                unknown = sorted(set(section.get("citations", [])) - evidence_ids)
                if unknown:
                    errors.append(f"section.citations 引用了未知 evidence: {unknown}")

        ledger = data.get("facts_ledger", [])
        missing = []
        missing_anchors = []
        weak_anchors = []
        bad_destinations = []
        for f in ledger:
            level = f.get("level")
            destination = str(f.get("destination", ""))
            keyphrase = f.get("keyphrase")
            if level == "L2" and destination.lower() != "dropped":
                bad_destinations.append(f'{f.get("fact", "")[:30]}…(L2 应为 dropped)')
            if level not in ("L0", "L0-B"):
                continue
            if schema_version == 2:
                source_span = str(f.get("source_span") or "").strip()
                if len(source_span) < 4:
                    errors.append(
                        f"L0/L0-B 缺 source_span 原文锚点: {f.get('fact', '')[:40]}"
                    )
                fact_evidence = set(f.get("evidence_ids", []))
                unknown_evidence = sorted(fact_evidence - evidence_ids)
                if unknown_evidence:
                    errors.append(
                        f"facts_ledger 引用了未知 evidence: {unknown_evidence}"
                    )
                if f.get("certainty") == "external" and not fact_evidence:
                    errors.append(
                        f"external 事实未绑定 evidence_id: {f.get('fact', '')[:40]}"
                    )
            if not isinstance(keyphrase, str) or not keyphrase.strip():
                missing_anchors.append(f.get("fact", "")[:40])
                continue
            if weak_keyphrase(keyphrase):
                weak_anchors.append(f'{f.get("fact", "")[:30]}…(keyphrase: {keyphrase!r})')
            if destination.lower() == "dropped":
                bad_destinations.append(f'{f.get("fact", "")[:30]}…({level} 不得 dropped)')
            if keyphrase not in article_text:
                missing.append(f'{f.get("fact", "")[:30]}…(keyphrase: {keyphrase})')
        if missing_anchors:
            errors.append(f"L0/L0-B 必须逐条提供 keyphrase 审计锚点: {missing_anchors}")
        if weak_anchors:
            errors.append(f"L0/L0-B keyphrase 过短，容易误命中: {weak_anchors}")
        if missing:
            errors.append(f"L0/L0-B 关键短语未出现在正文视图（只在一页纸/漫画也不算）: {missing}")
        if bad_destinations:
            errors.append(f"facts_ledger 去向与分级冲突: {bad_destinations}")
        n_led = [f for f in ledger if str(f.get("level", "")).startswith("L0")]
        if len(n_led) < 5:
            errors.append(f"facts_ledger 仅 {len(n_led)} 条 L0——台账疑似未按原子事实拆分")

        verification = data.get("verification", [])
        fields = " ".join(str(v.get("field", "")) for v in verification if isinstance(v, dict))
        if not verification:
            errors.append("缺 verification 核验记录（发布日期等触发字段不得直接采信）")
        elif not re.search(r"发布|日期", fields):
            errors.append("verification 至少要包含发布日期核验")
        if schema_version == 2:
            for record in verification:
                for source_record in record.get("sources", []):
                    if not isinstance(source_record, dict):
                        errors.append("schema v2 verification.sources 必须是含 URL 的对象")
                        continue
                    if not re.match(r"^https?://", str(source_record.get("url", ""))):
                        errors.append("verification source 缺可点击 URL")
                    if source_record.get("evidence_id") not in evidence_ids:
                        errors.append(
                            "verification source.evidence_id 未出现在 evidence"
                        )

        notes = str(data.get("srcbox", {}).get("notes", ""))
        certainties = {f.get("certainty") for f in ledger}
        if "external" in certainties and not re.search(r"站外|另行查证|外部", notes):
            errors.append("facts_ledger 含 external 事实，但 srcbox.notes 未集中交代站外来源")
        if "inference" in certainties and not re.search(r"推演|估算|外部无法复核", notes):
            errors.append("facts_ledger 含 inference，但 srcbox.notes 未交代推演/估算口径")
        if "figure_svg" in all_types and not re.search(r"绘制|自绘|示意图", notes):
            errors.append("使用了 figure_svg，但 srcbox.notes 未声明自绘/本站示意图")
        if source_kind == "github_repository" and not re.search(r"README|GitHub|仓库", notes, re.I):
            errors.append("GitHub 来源的 srcbox.notes 必须交代 README/仓库口径")
        if source_kind == "product_hunt" and not re.search(r"Product Hunt|产品页|maker", notes, re.I):
            errors.append("Product Hunt 来源的 srcbox.notes 必须交代产品页/maker 自述口径")

    if errors:
        fail(errors)
    print(f"  ✓ 三视图骨架 / 恒定区块 / 漫画 4-5 卡 / class 白名单 / 自包含 / jx 样式覆盖"
          + (" / 类型画像 / 核验记录 / L0 正文覆盖" if content_path else ""))
    print("PASS")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    validate(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
