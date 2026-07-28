#!/usr/bin/env python3
"""compare.py — 产出 vs golden 的结构化差距报告（供 loop 迭代用）

用法:
    python3 scripts/compare.py <output.html> <golden.html> [original.md]

对比维度：
  1. 区块序列：正文视图 sec 数、eyebrow/h2 清单并排
  2. 组件使用分布：两边各 class 出现次数的差异表
  3. 关键数字覆盖：只比较 #op-article，避免站点壳/related cards 污染
     —— golden 有而产出没有的数字 = 疑似 L0 丢失
  4. 关键资产：代码、表格、图片、视频与外部链接的保留率
输出 markdown 差距报告到 stdout。不打分定生死，供人/agent 判读。仅标准库。
"""
import collections
import pathlib
import re
import sys


def classes(html):
    c = collections.Counter()
    for m in re.finditer(r'class="([^"]+)"', html):
        for cls in m.group(1).split():
            c[cls] += 1
    return c


def text_of(html):
    html = re.sub(r"<(style|script)\b.*?</\1>", "", html, flags=re.S)
    return re.sub(r"<[^>]+>", " ", html)


def article_view(html):
    """只取正文视图区域（#op-article 到 #op-board 之间），避免外壳/一页纸标题混入。"""
    m = re.search(r'id="op-article"', html)
    n = re.search(r'id="op-board"', html)
    if m and n:
        return html[m.start():n.start()]
    return html


def h2s(html):
    return [re.sub(r"<[^>]+>", "", h).strip()
            for h in re.findall(r"<h2[^>]*>(.*?)</h2>", article_view(html), flags=re.S)]


def eyebrows(html):
    return [re.sub(r"<[^>]+>", "", e).strip()
            for e in re.findall(r'class="eyebrow"[^>]*>(.*?)</div>', article_view(html), flags=re.S)]


def numbers_in(text):
    """抓关键数字 token：百分数、k/K token 数、px、金额、日期、大数。"""
    pats = [
        r"\d+(?:\.\d+)?%", r"\d+(?:\.\d+)?k\b", r"\d+(?:\.\d+)?K\b", r"\d+px",
        r"\d{4}-\d{2}(?:-\d{2})?", r"\d+(?:,\d{3})+", r"\d+(?:\.\d+)? ?[个条张国步倍元亿万]",
    ]
    found = set()
    for p in pats:
        found |= set(re.findall(p, text))
    return found


def asset_counts(html):
    view = article_view(html)
    return {
        "代码块": len(re.findall(r"<pre\b", view, re.I)),
        "表格": len(re.findall(r"<table\b", view, re.I)),
        "图片": len(re.findall(r'class="[^"]*\bphoto-block\b', view)),
        "视频": len(re.findall(r"<(?:video|iframe)\b", view, re.I)),
        "外部链接（去重）": len(set(re.findall(r'href="(https?://[^"]+)"', view, re.I))),
    }


def markdown_asset_counts(markdown):
    return {
        "代码块": len(re.findall(r"(?m)^```", markdown)) // 2,
        "表格": len(re.findall(r"(?m)^\s*\|(?:[^|\n]+\|){2,}\s*$", markdown)),
        "图片": len(re.findall(r"!\[[^\]]*\]\([^)]+\)", markdown)),
        "视频": len(re.findall(r"https?://(?:www\.)?(?:youtube\.com|youtu\.be)/\S+", markdown)),
        "外部链接（去重）": len(set(re.findall(r"(?<!!)\[[^\]]+\]\((https?://[^)]+)\)", markdown))),
    }


def main(out_path, golden_path, original_path=None):
    out_html = pathlib.Path(out_path).read_text(encoding="utf-8")
    gold_html = pathlib.Path(golden_path).read_text(encoding="utf-8")
    # golden 可能是 JSON 转义单行快照
    if gold_html.lstrip().startswith('"<!DOCTYPE'):
        import json
        gold_html = json.loads(gold_html)

    print("# 产出 vs Golden 差距报告\n")

    # 1. 区块序列
    print("## 1. 区块序列（正文视图）\n")
    oe, ge = eyebrows(out_html), eyebrows(gold_html)
    oh, gh = h2s(out_html), h2s(gold_html)
    print(f"- sec 数：产出 {len(oh)} vs golden {len(gh)}")
    print(f"\n| # | 产出 eyebrow→h2 | golden eyebrow→h2 |\n|---|---|---|")
    for i in range(max(len(oh), len(gh))):
        o = f"{oe[i] if i < len(oe) else ''} → {oh[i] if i < len(oh) else '—'}"
        g = f"{ge[i] if i < len(ge) else ''} → {gh[i] if i < len(gh) else '—'}"
        print(f"| {i+1} | {o} | {g} |")

    # 2. 组件分布
    print("\n## 2. 组件使用分布差异\n")
    oc, gc = classes(out_html), classes(gold_html)
    watch = ["tldr", "stance", "why", "keypoint", "calib", "jx-two", "ba", "op-nocan",
             "jx-chain", "jx-steps", "flow", "bars", "stats", "op-race", "photo-block",
             "jx-fig", "jx-what", "jx-score", "note", "did", "alist", "trycard", "cm-card", "cm-panel",
             "sec", "blockquote"]
    print("| 组件 | 产出 | golden | Δ |\n|---|---|---|---|")
    deltas = []
    for w in watch:
        o = sum(v for k, v in oc.items() if k == w or k.startswith(w + "-") or k == "jx-did" and w == "did")
        g = sum(v for k, v in gc.items() if k == w or k.startswith(w + "-") or k == "jx-did" and w == "did")
        if o or g:
            mark = "" if o == g else " ⚠"
            print(f"| {w} | {o} | {g} | {o-g:+d}{mark} |")
            if o != g:
                deltas.append((w, o, g))
    gold_only = {k for k in gc if k.startswith("jx-")} - set(oc)
    if gold_only:
        print(f"\ngolden 独有 bespoke 组件（产出未覆盖的图解思路）：{sorted(gold_only)}")
    # 强制归因：每个 ⚠ 差异都要有一行文字理由，未填 = loop-verifier 打回
    if deltas:
        print("\n### 差异归因（每条 ⚠ 必填，否则 verifier 打回）\n")
        print("| 组件 | Δ | 归因（规则缺陷 / 模板缺陷 / golden 站外补充 / 设计收敛） |\n|---|---|---|")
        for w, o, g in deltas:
            print(f"| {w} | {o-g:+d} | 待填 |")

    # 3. 关键数字覆盖
    print("\n## 3. 关键数字覆盖\n")
    out_text = text_of(article_view(out_html))
    gold_text = text_of(article_view(gold_html))
    gold_nums = numbers_in(gold_text)
    out_nums = numbers_in(out_text)
    missing = sorted(n for n in gold_nums - out_nums if len(n) > 1)
    extra = sorted(n for n in out_nums - gold_nums if len(n) > 1)
    print(f"- golden 有、产出缺的数字（疑似 L0 丢失，逐个人工判定）：{missing or '无'}")
    print(f"- 产出有、golden 无的数字（新增或口径不同，须有 §3.5 核验记录）：{extra or '无'}")
    if original_path:
        original_md = pathlib.Path(original_path).read_text(encoding="utf-8")
        orig_nums = numbers_in(original_md)
        lost = sorted(n for n in orig_nums - out_nums if len(n) > 1)
        print(f"- 原文有、产出缺的数字：{lost or '无'}")

    # 4. 代码/表格/图片/视频/外部链接保留率
    print("\n## 4. 关键资产与外部参考\n")
    out_assets, gold_assets = asset_counts(out_html), asset_counts(gold_html)
    original_assets = markdown_asset_counts(original_md) if original_path else {}
    print("| 资产 | 原文 | 产出 | golden | 产出/golden |")
    print("|---|---:|---:|---:|---:|")
    for name in out_assets:
        out_count = out_assets[name]
        gold_count = gold_assets[name]
        ratio = f"{out_count / gold_count:.0%}" if gold_count else "—"
        original_count = original_assets.get(name, "—")
        print(f"| {name} | {original_count} | {out_count} | {gold_count} | {ratio} |")

    out_links = set(re.findall(r'href="(https?://[^"]+)"', article_view(out_html), re.I))
    gold_links = set(re.findall(r'href="(https?://[^"]+)"', article_view(gold_html), re.I))
    missing_links = sorted(gold_links - out_links)
    print(f"\n- golden 有、产出缺的外部参考：{missing_links or '无'}")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    main(*sys.argv[1:4])
