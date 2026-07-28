#!/usr/bin/env python3
"""render.py — 中间层 JSON + templates/ → 单文件解读版 index.html

用法:
    python3 scripts/render.py <content.json> <output.html>

确定性渲染层（转化规律见 middle_process/original-to-explainer-transform-rules.md，
组件骨架见 middle_process/component-library.md）。仅标准库。
"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TPL = ROOT / "templates"


def esc(s):
    """转义纯文本字段；内容字段允许 <b>/<a>/<code> 等内联标记，由调用处区分。"""
    return (s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ── 内容块渲染器（正文/一页纸共用；骨架 1:1 对齐 component-library §3） ──

def r_p(b):
    return f'<p>{b["text"]}</p>'

def r_lead(b):
    return f'<p class="lead">{b["text"]}</p>'

def r_hook_big(b):
    return f'<div class="hook"><p class="big">{b["text"]}</p></div>'

def r_why(b):
    return f'<div class="why"><span class="ic">⚑</span><p>{b["html"]}</p></div>'

def r_keypoint(b):
    tag = f'<span class="tag">{esc(b.get("tag",""))}</span>' if b.get("tag") else ""
    paras = "".join(f"<p>{p}</p>" for p in b["paras"])
    return f'<div class="keypoint">{tag}{paras}</div>'

def r_jx_what(b):
    return f'<div class="jx-what"><div class="jx-wh">这条能力是什么</div><p>{b["text"]}</p></div>'

def r_note(b):
    return f'<div class="note">{b["text"]}</div>'

def r_calib(b):
    ok = "".join(f"<li>{i}</li>" for i in b["ok"])
    spec = "".join(f"<li>{i}</li>" for i in b["spec"])
    return (f'<div class="calib">'
            f'<div class="c ok"><div class="ch">已确认</div><ul>{ok}</ul></div>'
            f'<div class="c spec"><div class="ch">尚未结论</div><ul>{spec}</ul></div></div>')

def r_jx_two(b):
    cards = ""
    for c in b["cards"]:
        paras = "".join(f"<p>{p}</p>" for p in c.get("paras", []))
        sub = f'<p class="jx-sub">{c["sub"]}</p>' if c.get("sub") else ""
        cards += f'<div class="jx-card"><div class="jx-kh">{esc(c["head"])}</div>{paras}{sub}</div>'
    return f'<div class="jx-two">{cards}</div>'

def r_ba(b):
    def side(s, now):
        cls = "side now" if now else "side"
        lines = "<br>".join(esc(x) for x in s["lines"])
        return f'<div class="{cls}"><div class="t">{esc(s["title"])}</div><div class="mono">{lines}</div></div>'
    return f'<div class="ba">{side(b["left"], False)}{side(b["right"], True)}</div>'

def r_op_nocan(b):
    return (f'<div class="op-nocan"><span class="ok">✔ {b["ok"]}</span><br>'
            f'<span class="no">✘ {b["no"]}</span><br>'
            f'<span class="cmt">{b["cmt"]}</span></div>')

def r_chain(b):
    steps = ""
    for i, s in enumerate(b["steps"], 1):
        steps += (f'<div class="jx-step"><div class="jx-num">{i}</div><div>'
                  f'<div class="jx-sh">{esc(s["head"])}</div>'
                  f'<p class="jx-sd">{s["desc"]}</p></div></div>')
    span = f'<div class="jx-span">{esc(b["span"])}</div>' if b.get("span") else ""
    return (f'<div class="jx-chain"><div class="jx-ct">{esc(b.get("title","攻击链"))}</div>'
            f'{steps}{span}</div>')

def r_steps(b):
    lis = ""
    items = b["items"]
    for i, it in enumerate(items):
        cls = ' class="end"' if (b.get("end_last") and i == len(items) - 1) else ""
        tag = f'<span class="sm">{esc(it["tag"])}</span>' if it.get("tag") else ""
        lis += f'<li{cls}><div class="st">{it["text"]}</div>{tag}</li>'
    return f'<ol class="jx-steps">{lis}</ol>'

def r_flow(b):
    outs = "".join(f'<div class="node">{esc(o)}</div>' for o in b["outputs"])
    return (f'<div class="flow"><div class="node">{esc(b["input"])}</div><div class="ar">→</div>'
            f'<div class="node hi">{esc(b["node"])}</div><div class="ar">→</div>'
            f'<div class="flow-out">{outs}</div></div>')

def r_bars(b):
    rows = ""
    for r in b["rows"]:
        dim = " dim" if r.get("dim") else ""
        rows += (f'<div class="row"><div class="lab">{esc(r["label"])}</div>'
                 f'<div class="track"><div class="fill{dim}" style="width:{r["pct"]}%"></div></div>'
                 f'<div class="num">{esc(str(r["num"]))}</div></div>')
    cap = f'<p class="cap">{b["cap"]}</p>' if b.get("cap") else ""
    return f'<div class="bars">{rows}{cap}</div>'

def r_stats(b):
    items = "".join(f'<div class="stat"><div class="v">{esc(i["v"])}</div><div class="l">{esc(i["l"])}</div></div>'
                    for i in b["items"])
    return f'<div class="stats">{items}</div>'

def r_race(b):
    lanes = ""
    for i, ln in enumerate(b["lanes"], 1):
        hot = " hot" if ln.get("hot") else ""
        lanes += (f'<div class="op-lane"><div class="lane-l">{esc(ln["label"])}</div>'
                  f'<div class="lane-track"><div class="lane-bar b{i}" style="width:{ln["pct"]}%"></div></div>'
                  f'<div class="lane-v{hot}">{esc(ln["value"])}</div></div>')
    note = f'<p class="op-race-note">{b["note"]}</p>' if b.get("note") else ""
    return f'<div class="op-race">{lanes}{note}</div>'

def r_photo(b):
    tall = " tall" if b.get("tall") else ""
    return (f'<div class="photo-block{tall}"><img loading="lazy" src="{b["src"]}" alt="{esc(b.get("alt",""))}">'
            f'<div class="photo-cap">{b["cap"]}</div></div>')

def r_figure_svg(b):
    cap = f'<p class="jx-cap">{b["cap"]}</p>' if b.get("cap") else ""
    return f'<div class="jx-fig">{b["svg"]}{cap}</div>'

def r_table(b):
    head = "".join(f"<th>{esc(h)}</th>" for h in b["headers"])
    body = ""
    for i, row in enumerate(b["rows"]):
        cls = ' class="hi"' if i in b.get("hi_rows", []) else ""
        body += f'<tr{cls}>' + "".join(f"<td>{c}</td>" for c in row) + "</tr>"
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'

def r_quote(b):
    cite = f'<cite>{esc(b["cite"])}</cite>' if b.get("cite") else ""
    return f'<blockquote>{b["text"]}{cite}</blockquote>'

def r_code_snippet(b):
    lbl = f'<div class="lbl">{esc(b.get("label",""))}</div>' if b.get("label") else ""
    tr = f'<div class="tr">{b["translation"]}</div>' if b.get("translation") else ""
    return f'<div class="snippet">{lbl}{tr}<pre>{esc(b["pre"])}</pre></div>'

def r_did_list(b):
    return '<ul class="jx-did">' + "".join(f"<li>{i}</li>" for i in b["items"]) + "</ul>"

def r_action_list(b):
    labels = ""
    for it in b["items"]:
        detail = f'<span class="al-d">{esc(it["detail"])}</span>' if it.get("detail") else ""
        md = esc(f'**{it["bold"]}（{it.get("who","")}）**：{it["text"]}')
        labels += (f'<label><input type="checkbox" data-md="{md}">'
                   f'<span class="al-tx"><b>{esc(it["bold"])}</b> · {esc(it.get("who",""))}：{it["text"]}{detail}</span></label>')
    return (f'<div class="alist" data-title="{esc(b["title"])}">'
            f'<div class="al-h">✅ {esc(b["title"])}</div>{labels}</div>')

def r_trycard(b):
    rows = "".join(f'<div class="tc-row"><span class="tc-k">{esc(r["k"])}</span><span>{r["v"]}</span></div>'
                   for r in b["rows"])
    return (f'<div class="trycard" data-tk="1"><div class="tc-h">🧰 上手卡 · {esc(b["product"])}</div>'
            f'{rows}<button type="button" class="tk-btn">⧉ 复制上手卡</button></div>')

def r_cap3(b):
    cols = ""
    for c in b["cols"]:
        items = "".join(f"<li>{esc(i)}</li>" for i in c["items"])
        cols += (f'<div class="jx-c"><div class="jx-ct">{esc(c["title"])}</div>'
                 f'<div class="jx-cq">{esc(c["q"])}</div><ul>{items}</ul></div>')
    return f'<div class="jx-cap3">{cols}</div>'

def r_ok_timeline(b):
    items = "".join(f"<li>{i}</li>" for i in b["items"])
    return f'<div class="jx-ok"><div class="jx-okh">{esc(b["title"])}</div><ul>{items}</ul></div>'

def r_score(b):
    rows = ""
    for row in b["rows"]:
        level = row["level"]
        if level not in ("near", "far", "none"):
            raise ValueError(f"score.level 仅允许 near/far/none，实际: {level}")
        rows += (
            f'<div class="jx-sr">'
            f'<div class="jx-sd">{esc(row["dimension"])}</div>'
            f'<div class="jx-sv {level}">{esc(row["verdict"])}</div>'
            f'<div class="jx-sn">{row["evidence"]}</div>'
            f'</div>'
        )
    cap = f'<p class="jx-score-cap">{b["cap"]}</p>' if b.get("cap") else ""
    return f'<div class="jx-score">{rows}{cap}</div>'

def r_html(b):
    return b["html"]

RENDERERS = {
    "p": r_p, "lead": r_lead, "hook_big": r_hook_big, "why": r_why, "keypoint": r_keypoint,
    "jx_what": r_jx_what, "note": r_note, "calib": r_calib, "jx_two": r_jx_two, "ba": r_ba,
    "op_nocan": r_op_nocan, "chain": r_chain, "steps": r_steps, "flow": r_flow, "bars": r_bars,
    "stats": r_stats, "race": r_race, "photo": r_photo, "figure_svg": r_figure_svg,
    "table": r_table, "quote": r_quote, "code_snippet": r_code_snippet, "did_list": r_did_list,
    "action_list": r_action_list, "trycard": r_trycard, "cap3": r_cap3,
    "ok_timeline": r_ok_timeline, "score": r_score, "html": r_html,
}


def render_blocks(blocks):
    out = []
    for b in blocks:
        t = b["type"]
        if t not in RENDERERS:
            raise ValueError(f"未知 block type: {t}")
        out.append(RENDERERS[t](b))
    return "\n".join(out)


# ── 三视图 ──

def render_source_profile(data):
    source = data["meta"]["source"]
    kind = source.get("kind", "article")
    profile = data.get("source_profile")
    if kind == "article" and not profile:
        return ""
    if not profile:
        raise ValueError(f"{kind} 来源必须提供 source_profile")
    kind_label = {
        "github_repository": "GitHub 仓库",
        "product_hunt": "Product Hunt 产品",
    }.get(kind, "产品来源")
    capabilities = "".join(f"<li>{esc(item)}</li>" for item in profile["core_capabilities"])
    limitations = "".join(f"<li>{esc(item)}</li>" for item in profile["limitations"])
    discovery_bits = []
    if source.get("score") is not None:
        discovery_bits.append(f'评分 {esc(str(source["score"]))}')
    if source.get("discovered_via"):
        discovery_bits.append(f'来源 {esc(source["discovered_via"])}')
    if source.get("also_in"):
        discovery_bits.append("also in " + " / ".join(esc(x) for x in source["also_in"]))
    discovery = (
        f'<div class="sp-discovery">{" · ".join(discovery_bits)}</div>'
        if discovery_bits else ""
    )
    brief = (
        f'<div class="sp-brief"><span>输入简报</span>{esc(source["brief"])}</div>'
        if source.get("brief") else ""
    )
    return (
        f'<section class="source-profile" aria-label="{kind_label} 产品身份卡">'
        f'<div class="sp-head"><span class="sp-kind">{kind_label}</span>'
        f'<span class="sp-title">它到底是什么</span>{discovery}</div>'
        f'<p class="sp-summary">{esc(profile["what_it_is"])}</p>'
        f'<div class="sp-points"><div class="sp-k">必须知道的重点</div><ul>{capabilities}</ul></div>'
        f'<div class="sp-grid">'
        f'<div class="sp-cell"><div class="sp-k">适合谁</div><div class="sp-v">{esc(profile["target_users"])}</div></div>'
        f'<div class="sp-cell"><div class="sp-k">怎么用</div><div class="sp-v">{esc(profile["how_to_use"])}</div></div>'
        f'</div>'
        f'<div class="sp-boundary"><div class="sp-k">边界与未知</div><ul>{limitations}</ul></div>'
        f'<div class="sp-evidence"><span>证据口径</span>{esc(profile["evidence_basis"])}</div>'
        f'{brief}</section>'
    )


def render_article_view(data):
    m = data["meta"]
    evidence_by_id = {
        item["id"]: item
        for item in data.get("evidence", [])
        if isinstance(item, dict) and item.get("id")
    }
    tldr = "".join(f"<li>{i}</li>" for i in data["tldr"])
    stance = (f'<div class="stance"><span>⚑</span><span>{data["stance"]}</span></div>'
              if data.get("stance") else "")
    source_profile = render_source_profile(data)
    secs = ""
    for i, s in enumerate(data["sections"]):
        first = " first" if i == 0 else ""
        citations = []
        for evidence_id in s.get("citations", []):
            item = evidence_by_id.get(evidence_id)
            if item:
                citations.append(
                    f'<a href="{esc(item["url"])}" target="_blank" rel="noopener">'
                    f'{esc(item["title"])}</a>'
                )
        citation_note = (
            f'<div class="note">参考：{" · ".join(citations)}</div>'
            if citations else ""
        )
        secs += (f'<div class="sec{first}"><div class="eyebrow">{esc(s["eyebrow"])}</div>'
                 f'<h2>{esc(s["h2"])}</h2>\n{render_blocks(s["blocks"])}'
                 f'{citation_note}</div>')
    sb = data["srcbox"]
    extended = list(sb["extended"])
    seen_urls = {item.get("url") for item in extended}
    for item in evidence_by_id.values():
        if item["url"] != m["source"]["url"] and item["url"] not in seen_urls:
            extended.append({"label": item["title"], "url": item["url"]})
            seen_urls.add(item["url"])
    ext = '<span class="sr-sep">·</span>'.join(
        f'<a href="{esc(e["url"])}" target="_blank" rel="noopener">{esc(e["label"])}</a>'
        for e in extended
    )
    srcbox = (f'<div class="srcbox">'
              f'<div class="sr-row"><div class="sr-k">来源</div><div class="sr-v">'
              f'<span class="sr-t">{esc(m["source"]["title"])}</span>'
              f'<span class="sr-sub">{esc(m["source"]["name"])}<span class="sr-sep">·</span>'
              f'<a href="{m["source"]["url"]}" target="_blank" rel="noopener">原文</a>'
              f'<span class="sr-sep">·</span>{esc(m["source"]["date"])}</span></div></div>'
              f'<div class="sr-row"><div class="sr-k">延伸</div><div class="sr-v">{ext}</div></div>'
              f'<div class="sr-row"><div class="sr-k">本站说明</div><div class="sr-v">{sb["notes"]}</div></div>'
              f'</div>')
    return (f'<div id="op-article" class="op-view"><div class="inner">'
            f'<div class="kick">{esc(m["category"])} · AI 解读</div>'
            f'<h1>{esc(m["title"])}</h1>'
            f'<p class="dek">{esc(m["dek"])}</p>'
            f'<div class="tldr"><div class="h">一分钟速览</div><ul>{tldr}</ul></div>'
            f'{stance}{source_profile}{secs}{srcbox}</div></div>')


def render_board_view(data):
    b = data["board"]
    secs = ""
    for i, s in enumerate(b["sections"]):
        first = " first" if i == 0 else ""
        secs += (f'<div class="sec{first}">'
                 f'<div class="eyebrow"><span class="n">{esc(s["num"])}</span>{esc(s["eyebrow"])}</div>'
                 f'{render_blocks(s["blocks"])}</div>')
    take = f'<div class="keypoint op-take">{b["take"]}</div>'
    return (f'<div id="op-board" class="op-view" hidden><div class="inner">'
            f'<div class="kick">ONE-PAGER · 一页纸</div>'
            f'<h1>{esc(b["title"])}</h1><p class="dek">{esc(b["dek"])}</p>'
            f'<p class="op-hint">{esc(b.get("hint", "读完这页 ≈ 读完全文"))}</p>'
            f'{secs}{take}</div></div>')


def render_comic_view(data):
    cards = ""
    n = len(data["comic"]["cards"])
    for ci, card in enumerate(data["comic"]["cards"], 1):
        grids = ""
        for g in card["grids"]:
            panels = ""
            for p in g["panels"]:
                cls = "cm-panel"
                if p.get("texture"):
                    cls += f' cm-{p["texture"]}'
                if p.get("black"):
                    cls += " cm-black"
                inner = ""
                if p.get("cap"):
                    inner += f'<div class="cm-cap">{esc(p["cap"])}</div>'
                if p.get("svg"):
                    inner += p["svg"]
                if p.get("sfx"):
                    inner += f'<div class="cm-sfx">{esc(p["sfx"])}</div>'
                if p.get("vert"):
                    inner += f'<div class="cm-vert">{esc(p["vert"])}</div>'
                if p.get("bubble"):
                    bt = {"thought": " cm-thought", "shout": " cm-shout"}.get(p.get("bubble_type") or "", "")
                    inner += f'<div class="cm-bubble{bt}">{esc(p["bubble"])}</div>'
                if p.get("big"):
                    inner += f'<div class="cm-big">{esc(p["big"])}</div>'
                if p.get("p"):
                    inner += f'<div class="cm-p">{p["p"]}</div>'
                if p.get("wall"):
                    inner += '<ul class="cm-wall">' + "".join(f"<li>{esc(w)}</li>" for w in p["wall"]) + "</ul>"
                if p.get("dim"):
                    inner += f'<div class="cm-dim">{p["dim"]}</div>'
                panels += f'<div class="{cls}">{inner}</div>'
            grids += f'<div class="cm-grid" style="grid-template-columns:{g["cols"]};gap:10px">{panels}</div>'
        end = '<div class="cm-end">終</div>' if card.get("end") else ""
        cards += f'<div class="cm-card"><div class="cm-no">{ci:02d}/{n:02d}</div>{grids}{end}</div>'
    return f'<div id="op-comic" class="op-view" hidden><div class="cm-wrap">{cards}</div></div>'


def render(content_path, out_path):
    data = json.loads(pathlib.Path(content_path).read_text(encoding="utf-8"))
    m = data["meta"]
    slug = m["slug"]
    pal = m["palette"]

    body_css = (TPL / "article-body.css").read_text(encoding="utf-8").replace("__SLUG__", slug)
    # 注入每篇调色板（覆盖模板中 hf 的默认值）
    palette_css = (f'#body-{slug}{{--p-bg:{pal["bg"]};--p-ink:{pal["ink"]};--p-dim:{pal["dim"]};'
                   f'--p-accent:{pal["accent"]};--p-line:{pal["line"]}}}')
    shell_css = (TPL / "shell-subset.css").read_text(encoding="utf-8")
    # 自托管字体内嵌为 data URI（单文件自包含）
    font = ROOT / "reference_xiaohu" / "fonts" / "space-grotesk-latin.woff2"
    if font.exists():
        import base64
        b64 = base64.b64encode(font.read_bytes()).decode()
        shell_css = shell_css.replace("url(fonts/space-grotesk-latin.woff2)",
                                      f"url(data:font/woff2;base64,{b64})")
    blocks_css = (TPL / "blocks.css").read_text(encoding="utf-8")
    css = "\n".join([shell_css, blocks_css, body_css, palette_css])

    switch_js = (TPL / "view-switch.js").read_text(encoding="utf-8").replace("__SLUG__", slug)
    extra_js = """
// 上手卡复制 + 行动清单（独立产物极简版，替代站点 blocks.js）
document.querySelectorAll('.tk-btn').forEach(function(btn){
  btn.addEventListener('click', function(){
    var card = btn.closest('.trycard');
    var lines = Array.from(card.querySelectorAll('.tc-row')).map(function(r){
      return r.querySelector('.tc-k').textContent + '：' + r.children[1].textContent;});
    navigator.clipboard.writeText(card.querySelector('.tc-h').textContent + '\\n' + lines.join('\\n'))
      .then(function(){ btn.textContent = '✓ 已复制'; setTimeout(function(){ btn.textContent = '⧉ 复制上手卡'; }, 1500); });
  });
});
"""
    article = (f'<article class="article-body" id="body-{slug}">'
               f'<div class="op-switchbar" role="tablist"><div class="op-switch">'
               f'<button class="op-seg is-on" data-v="article">正文</button>'
               f'<button class="op-seg" data-v="board">一页纸</button>'
               f'<button class="op-seg" data-v="comic">秒懂漫画</button>'
               f'</div></div>'
               f'{render_article_view(data)}{render_board_view(data)}{render_comic_view(data)}'
               f'</article>')

    html = (TPL / "shell.html").read_text(encoding="utf-8")
    for k, v in {
        "__TITLE__": m["title"],
        "__DEK__": m["dek"],
        "__CSS__": css,
        "__BRAND__": "AI 解读",
        "__BRAND_SUB__": "explanation_html",
        "__CATEGORY__": m["category"],
        "__SOURCE_NAME__": m["source"]["name"],
        "__DATE__": m["source"]["date"],
        "__MINUTES__": str(m["read_minutes"]),
        "__ARTICLE__": article,
        "__SOURCE_URL__": m["source"]["url"],
        "__FOOTER_NOTE__": "本页为 AI 解读产物 · 事实以原文与 srcbox 标注为准",
        "__JS__": switch_js + extra_js,
    }.items():
        html = html.replace(k, v)

    out = pathlib.Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html, encoding="utf-8")
    print(f"rendered {out} ({len(html)} bytes)")


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    render(sys.argv[1], sys.argv[2])
