# 小互解读版组件库速查（Component Library）

> 记录日期：2026-07-23
> 提取来源：`reference_xiaohu/` 下 6 篇解读版 index.html + 线上补抓的 `shell.css` / `blocks.css` / `blocks.js`（已存 `reference_xiaohu/`）
> 数据口径：6 篇共 348 个 distinct class，其中 **158 个在全部 6 篇恒定出现**（交集），构成固定模板骨架；每篇独有 class 几乎全是 `jx-*` 自绘图解
> 配套文档：[original-to-explainer-transform-rules.md](original-to-explainer-transform-rules.md)（转化规律）

## 一、样式归属（三层结构，谁管什么）

| 层 | 文件/位置 | 管什么 | 关键证据 |
| --- | --- | --- | --- |
| 站点外壳 | `shell.css`（外链，72KB，全站一份） | header/footer/面包屑/信任条/srcbox/related/登录弹窗/收藏按钮 + 站点其他页面 | `.trust-bar` `.srcbox` `.related-card` `.art-crumb` `.body-divider` 都只在 shell.css 里定义 |
| 带走块 | `blocks.css` + `blocks.js`（外链，成对） | `.alist`（可勾选清单）`.trycard`（上手卡）`.tpack`（指令包）三种「takeaway 块」 | 文件头注释：「仅 takeaway 标记的文章页由 build.py 注入…正文只写声明式标记，样式全在这里——**生成模型勿写这些块的样式**」 |
| 文章体 | 每篇 index.html 内联 `<style>`（5-7 块） | `#body-{slug}` 作用域内的一切：调色板、正文排版、信息框、可视化组件、一页纸套件、漫画套件 | 漫画块注释「comic.py 生成，勿手改」；一页纸块注释「onepager.py 生成」 |

**重要工程事实**：小互自己就是「build.py 装配 + comic.py/onepager.py 生成脚手架 + 生成模型只写声明式标记」的脚本化流水线。我们的 skill 架构（LLM 写内容标记、Python 装配渲染）与其同构。

## 二、设计系统

### 2.1 全站外壳变量（`:root`，shell.css）

```css
--bg:#f4f1ea  --bg-2:#eee9df  --surface:#fff  --surface-2:#faf8f3   /* 暖纸色底 */
--ink:#1b1a17  --ink-2:#4a463f  --muted:#857f73                      /* 墨色文字 */
--line:#e4ddcf  --line-2:#d9d1c1                                     /* 米色分隔线 */
--ember:#df5130  --ember-soft:#fbe8e1                                /* 余烬橙主强调 */
--verify:#2f7d57（核对绿）  --stance:#a9791d（立场金）  --err:#c0392b
```
`html.dark` 整套覆盖为深色（`--bg:#131211`、`--ember:#f2694b` 等）。**外壳是暖橙系恒定；文章体每篇换色**（body-divider 明示「每篇配色字体各不相同」）。

### 2.2 每篇文章调色板（`#body-{slug}` 作用域，5 个变量）

| 篇目 | 分类 | --p-bg | --p-ink | --p-dim | --p-accent | --p-line |
| --- | --- | --- | --- | --- | --- | --- |
| hf-security-incident | 深度 | #f6f4f6 | #221a20 | #6c6069 | **#8a2c4d 酒红** | #e8e0e5 |
| qwen-image-3 | 产品发布 | #f4f6f1 | #1c211d | #5f6a62 | **#1e6b4f 墨绿** | #dfe5da |
| gemini-3-6-flash | 产品发布 | #f2f5fa | #1b1f27 | #5f6773 | **#1558c0 宝蓝** | #dbe3ef |
| linear-loops | 产品发布 | #f6f7fa | #1b1c24 | #62647a | **#4b53c4 靛紫** | #e2e4ee |
| chinese-models | 深度 | #f6f8fa | #1b2228 | #5b6874 | **#1f5582 钢蓝** | #e2e8ee |
| openai-hf-eval | 深度 | #f2f6f6 | #182325 | #5c6a6c | **#0d6e73 青绿** | #dbe6e6 |

**生成规律**：先定 accent（每篇一个饱和主色），bg = 近白掺 2-4% 主色调，ink = 近黑偏主色相，dim = 中灰偏主色相，line = 浅主色调线。组件内一切浅底/边框用 `color-mix(in srgb, var(--p-accent) N%, transparent)` 派生（N 常用 3/6/7/9/10/12/13/22/26/28/30/34），**换一个 accent 全篇变色**。辅助硬编码：`#b3543f`（危险/对比暖红）、`#2f7d57`（ok 绿）。

### 2.3 字体、排版与断点

- 正文：`-apple-system,BlinkMacSystemFont,"PingFang SC","Hiragino Sans GB","Microsoft YaHei",sans-serif`
- 标签/数字/eyebrow：`ui-monospace,"SF Mono",Menlo,monospace`；一页纸与数字大字用自托管 **Space Grotesk**（`reference_xiaohu/space-grotesk-latin.woff2`，latin 子集 woff2，@font-face 内嵌 shell.css）
- 字号梯度（正文视图）：h1 33px/1.32/800 · h2 25px/1.4/800 · h3 17px/700 · lead 18.5px · p 17px/1.95 · 图注/mono 11-13px
- 内容宽度：正文/一页纸 `max-width:680px`，漫画 660px；`.inner{padding:54px 24px}`
- 分节：`.sec{margin:48px 0 0;padding-top:32px;border-top:1px solid var(--p-line)}`，首节 `.first` 去上边框
- 圆角：框类 12-14px，气泡 18px，按钮/徽章 999px；漫画反其道（0 圆角 + 3px 黑描边 + 硬阴影 `5px 5px 0`）
- 响应式：**单断点 `@media(max-width:560px)`**——所有 grid 降单列、flow 竖排（箭头旋转 90°）、bars 标签换行、表格缩字号（外壳另有 900px 断点管导航）
- 动效：条形入场 `bwipe`/`opRace`（scaleX 0→1）、视图切换 `opIn/opOut`、SVG 呼吸 `jxpulse`/`jxfade`、`animateMotion` 小球；**`@media(prefers-reduced-motion:reduce)` 一律全关**
- 暗色：外壳随 `html.dark` 切换（localStorage `xh-theme` + 27 行 FOUC 预防内联脚本）；**文章体固定浅色**，不随暗色切换

## 三、组件清单

以下骨架均从参考页面原样提取（省略部分重复子项）。标注：〔恒定〕= 6/6 篇出现；〔标配〕= 一页纸或漫画视图内固定；〔条件〕= 按内容类型出现；〔bespoke〕= 单篇自绘。CSS 归属默认为文章体内联，标 shell/blocks 的除外。

### 3.1 页面骨架与三视图〔恒定〕

```html
<article class="article-body" id="body-{slug}">
  <div class="op-switchbar" role="tablist">
    <div class="op-switch">
      <button class="op-seg is-on" data-v="article">正文</button>
      <button class="op-seg" data-v="board">一页纸</button>
      <button class="op-seg" data-v="comic">秒懂漫画</button>
    </div>
  </div>
  <div id="op-article" class="op-view">…</div>
  <div id="op-board" class="op-view" hidden>…</div>
  <div id="op-comic" class="op-view" hidden>…</div>
</article>
```
- 切换 JS（每篇逐字节相同）：点击换 `is-on`、`hidden` 切换、`op-in/op-out` 动画、`history.replaceState` 写 `#board/#comic` hash、进场按 hash 恢复
- `.op-switchbar` sticky 吸顶，`MutationObserver` 跟随 header 高度
- 三视图标签文案 6 篇全部一致：`正文 / 一页纸 / 秒懂漫画`

### 3.2 外壳组件（shell.css 管样式）〔恒定〕

| 组件 | class | 骨架要点 |
| --- | --- | --- |
| 面包屑 | `.art-crumb-bar > .art-crumb.mono` | `<a>解读</a> <span class="slash">/</span> <a>深度｜产品发布</a> / <span class="no">№ 1054</span>`（全站连续编号） |
| 信任条 | `.trust-bar` | `✓已核对`（`--verify` 绿）· `来源 {出处}` · `.when` 日期+阅读分钟 · `☆收藏 .fav-btn` |
| MD 导出 | `.md-export` | 复制/下载按钮 + `会员专享` 徽章 + hint「可粘进 Obsidian / Notion」 |
| 正文分隔 | `.body-divider` | `↓ 以下为文章正文 · 每篇配色字体各不相同` |
| 文末动作 | `.art-actions` | `阅读原文 ↗`（原文链接）· `👍 这篇讲明白了` · 分享（带 board/comic 分享图 png 路径） |
| 相关解读 | `.related-wrap > .related-grid > .related-card×3` | 每卡 `style="--tint:#{色}"` + `.cat`(分类) + `.ti`(标题) + `.when` |
| 站点 footer | `.site-footer` | 品牌语「真实为底，讲透为骨，人话为形，朋友感为声」+ 分类列 + 订阅表单 |
| 登录弹窗 | `.lg-modal .lgm-*` | 邮箱/Google/magic-link，fetch `/m/api/*` |

### 3.3 开场三件套〔恒定，正文视图顶部固定顺序〕

标题区 → tldr → stance：

```html
<div class="kick">深度 · 小互解读</div>           <!-- 或「产品发布 · 小互解读」 -->
<h1>{重写的反差钩子标题}</h1>
<p class="dek">{斜体一句话导语}</p>

<div class="tldr">
  <div class="h">一分钟速览</div>
  <ul><li>{要点，共 4-6 条}</li>…</ul>            <!-- li::before content:"→" accent 色 -->
</div>

<div class="stance"><span>⚑</span><span>{立场/口径免责：谁发布的、评估状态、站外补充说明}</span></div>
```
CSS 要点：tldr 底色 `color-mix(accent 7%)`、边框 `color-mix(accent 28%)`；stance 全 mono 小字 accent 色。`stance` 在纯事实综述型文章（chinese-models）省略。

### 3.4 正文小节循环单元〔恒定结构〕

```html
<div class="sec [first]">
  <div class="eyebrow">[<span class="n">1</span>] {分类 · 小节题}</div>
  <h2>{结论式人话标题}</h2>
  <p class="lead">{本节导语，18.5px}</p>
  <!-- 讲解段落 + 按内容类型选配下方组件 -->
</div>
```
`eyebrow .n` = 21px 圆形编号章（一页纸 01-0N 必带；正文视图事件类用数字时序，产品类用「能力一」式）。`.hook .big`（21px 加粗强调句）用于开篇「哪里不一样」。

**source-profile 产品身份卡**〔GitHub/Product Hunt 来源恒定〕——位于 stance 后、正文第一节前，固定展示来源徽标、评分/发现渠道、`它到底是什么`、核心能力、适合谁、怎么用、边界与未知、证据口径；输入简报只作为审计附注。该卡由顶层 `source_profile` 确定性渲染，不走 `html` 逃生舱。

### 3.5 信息框类

| 组件 | class | 用途 | 触发条件 | 骨架 |
| --- | --- | --- | --- | --- |
| 为什么重要 | `.why`〔恒定〕 | 编辑视角点评/量级感 | 每篇 1-2 处 | `<div class="why"><span class="ic">⚑</span><p>…<b>17000 多条</b>…</p></div>` |
| 核心矛盾 | `.keypoint`〔恒定〕 | 全文最核心的判断 | 每篇 1-2 处；一页纸尾固定 `.keypoint.op-take`「带走一句」 | `<div class="keypoint"><span class="tag">核心矛盾</span><p>…</p></div>` |
| 是什么 | `.jx-what > .jx-wh`〔条件〕 | 能力/术语白话解释 | 产品发布类每节 1 个 | `<div class="jx-what"><div class="jx-wh">这条能力是什么</div><p>…</p></div>` |
| 考据小注 | `.note`〔条件〕 | 单点考据/口径辨析 | 有勘误点时 | `<div class="note">画心题款是「萬里鷹揚」，发布页称「鹰搏图」，这里按题款写。</div>` |
| 风险警示 | `.warn`〔条件〕 | 权限/安全提醒 | 工具类 | linear 的 `.pm.warn` 权限卡 |

### 3.6 对照/校准类

**calib 已确认 vs 尚未结论**〔条件：事件/研究类〕——把混在原文段落里的确定/不确定事实拆两栏：
```html
<div class="calib">
  <div class="c ok"><div class="ch">已确认</div><ul><li>…</li></ul></div>     <!-- li::before "✓" -->
  <div class="c spec"><div class="ch">尚未结论</div><ul><li>…</li></ul></div> <!-- 虚线框，li::before "≈" -->
</div>
```

**jx-two 两栏对照卡**〔条件：两个并列概念〕：
```html
<div class="jx-two">
  <div class="jx-card"><div class="jx-kh">入口 A · 远程代码加载器</div><p>…</p><p class="jx-sub">{补充/类比}</p></div>
  <div class="jx-card"><div class="jx-kh">入口 B · 配置里的模板注入</div>…</div>
</div>
```

**ba 前后对比**〔一页纸标配〕——「以前 vs 现在」，右栏 `.side.now` 上 accent 12% 底色：
```html
<div class="ba">
  <div class="side"><div class="t">以前的入侵</div><div class="mono">人工操作<br>…</div></div>
  <div class="side now"><div class="t">这次的入侵</div><div class="mono">AI Agent 全自动<br>…</div></div>
</div>
```

**op-nocan 能/不能**〔一页纸标配〕：
```html
<div class="op-nocan">
  <span class="ok">✔ 平台原本防得住的：…</span><br>
  <span class="no">✘ 平台没防住的：…</span><br>
  <span class="cmt">{一句机制点评}</span>
</div>
```

**对比表 `<table>` + `tr.hi`**〔条件：多维两方对比〕——关键行 accent 10% 高亮；th 全 mono。

### 3.7 流程/链条类

**jx-chain 编号阶梯**〔条件：因果链/攻击步骤〕——竖连线 + 圆号，末尾 `.jx-span` 收一句时间跨度：
```html
<div class="jx-chain">
  <div class="jx-ct">攻击链</div>
  <div class="jx-step"><div class="jx-num">1</div><div><div class="jx-sh">{步骤名}</div><p class="jx-sd">{说明}</p></div></div>
  …
  <div class="jx-span">第 3 步到第 5 步，全程发生在一个周末</div>
</div>
```

**jx-steps 有序列表版**（openai 变体）：`<ol class="jx-steps"><li><div class="st">{叙述}</div><span class="sm">{术语标签}</span></li>…<li class="end">…` ——步骤叙述配术语角标，终点行特殊标记。

**flow 一进多出流程**〔条件：数据流〕：
```html
<div class="flow">
  <div class="node">17000+ 条事件</div><div class="ar">→</div><div class="node hi">分析 Agent</div><div class="ar">→</div>
  <div class="flow-out"><div class="node">时间线</div><div class="node">入侵痕迹</div>…</div>  <!-- 输出节点虚线框 -->
</div>
```

### 3.8 数据可视化类

**bars 横向对比条**〔条件：量化对比/跑分〕——`.fill` 宽度=数值%，弱项 `.dim` 半透明，`.cap` 必带数据口径说明：
```html
<div class="bars">
  <div class="row"><div class="lab">GPT 5.5 + Semgrep 专用脚手架</div><div class="track"><div class="fill" style="width:61%"></div></div><div class="num">61%</div></div>
  …
  <p class="cap">{数据来源、口径、局限说明——必写}</p>
</div>
```

**stats 数字磁贴**〔一页纸标配，正文也用〕——2-4 宫格，`.v` Space Grotesk 24px accent：
```html
<div class="stats">
  <div class="stat"><div class="v">17,000+</div><div class="l">攻击者动作日志里记下的事件条数</div></div>
  …
</div>
```

**op-race 赛道条**〔一页纸标配〕——快慢对比 + 动画 + 估算口径注：
```html
<div class="op-race">
  <div class="op-lane"><div class="lane-l">人工捋日志</div><div class="lane-track"><div class="lane-bar b1" style="width:100%"></div></div><div class="lane-v">约 3 天</div></div>
  <div class="op-lane"><div class="lane-l">分析 Agent 跑</div><div class="lane-track"><div class="lane-bar b2" style="width:8%"></div></div><div class="lane-v hot">约 6 小时</div></div>
  <p class="op-race-note">{估算方式与「外部无法复核」声明}</p>
</div>
```

**jx-cap3 概念矩阵**〔bespoke，qwen〕——三栏「维度名 + 一句问题 + 4 条特性」；**jx-score 评分对照**〔研究类一等组件〕——中间层使用 `score{rows[{dimension,verdict,evidence,level}]}`，`level` 只允许 `near/far/none` 三档，分别表达接近、落后、无数据；**jx-chart**〔bespoke，gemini〕——官方图表复用 photo-block 变体。

### 3.9 图文类

**photo-block 官方图**〔条件：原文有图，尽量全收〕：
```html
<div class="photo-block [tall]">
  <img loading="lazy" src="{图}" alt="{描述性 alt}">
  <div class="photo-cap">{重写的精确图注，末尾统一标}图片来源：Qwen 发布页</div>
</div>
```

**jx-fig 自绘 SVG 示意图**〔恒定（一页纸核心机制图必有）〕——原文无图时自造，内联 SVG 手绘 rect/line/text + `jxpulse/jxfade/animateMotion` 动画，`.jx-cap`/`.jx-fig-cap` 标「本站示意图/据描述绘制」。

**video-block**〔条件：原文有视频，gemini〕——`<video poster controls preload="metadata" playsinline>` + photo-cap。

### 3.10 清单/带走块类

**jx-did 已做勾选清单**〔条件：官方处置列表〕——`<ul class="jx-did"><li>…`（li::before "✓"）。

**alist 可交互行动清单**〔条件：行动建议；blocks.css/js 管〕——每项 `data-md` 供 Markdown 导出：
```html
<div class="alist" data-title="{清单名}">
  <div class="al-h">✅ {清单名}</div>
  <label><input type="checkbox" data-md="{导出用 md 文本}"><span class="al-tx"><b>{动作}</b> · {对象}：{说明}<span class="al-d">{补充}</span></span></label>
  …
</div>
```

**trycard 上手卡**〔条件：可上手的产品；blocks.css/js 管〕：
```html
<div class="trycard" data-tk="1">
  <div class="tc-h">🧰 上手卡 · {产品名}</div>
  <div class="tc-row"><span class="tc-k">入口</span><span>{链接}</span></div>
  <div class="tc-row"><span class="tc-k">价格</span><span>{查证后的价格}</span></div>
  <div class="tc-row"><span class="tc-k">门槛</span><span>{前置条件}</span></div>
  <button type="button" class="tk-btn">⧉ 复制上手卡</button>
</div>
```

**tpack 指令包**〔条件：可复制的 prompt/命令，linear〕——`.tp-sub` 说明 + `.snippet`（`.lbl` 标签 + `.tr` 中文译文 + `<pre>` 原文）。

**jx-ok 时间线记录**〔bespoke，qwen〕——带日期前缀的事实清单（如开源权重发布记录）。

### 3.11 引用与代码

- `blockquote + cite`：原文金句直引，左边框斜体
- `code`：行内代码，accent 9% 底 + accent 色
- `.snippet pre`：多行命令/指令原文

### 3.12 srcbox 来源框〔恒定，正文视图末尾必有〕

```html
<div class="srcbox">
  <div class="sr-row"><div class="sr-k">来源</div><div class="sr-v"><span class="sr-t">{原文标题}</span><span class="sr-sub">{出处} · <a>原文</a> · {日期}</span></div></div>
  <div class="sr-row"><div class="sr-k">延伸</div><div class="sr-v"><a>{延伸链接 2-3 个}</a></div></div>
  <div class="sr-row"><div class="sr-k">本站说明</div><div class="sr-v">{诚实清单：哪些插图是自绘、哪些信息是站外另查、哪些是本站推演、数据取哪个口径}</div></div>
</div>
```
**「本站说明」是可信度支柱**：集中交代全部增补与推演，与正文内散布的标注呼应。

### 3.13 漫画套件 cm-*〔恒定，秒懂漫画视图，按叙事需要 4-5 张卡〕

黑白硬核漫画风：0 圆角、3px 黑描边、硬阴影、网点纹理。与文章体调色板无关（固定 `#1a1a1a/#fff/#efefec`）。

```html
<div class="cm-wrap">
  <div class="cm-card">
    <div class="cm-no">01/04</div>
    <div class="cm-grid" style="grid-template-columns:1.7fr 1fr;gap:10px">
      <div class="cm-panel cm-tone">                      <!-- cm-tone 半调网点 / cm-speed 速度线 / cm-focus 集中线 -->
        <div class="cm-cap">{旁白框}</div>
        <svg viewBox="0 0 200 110">…</svg>                <!-- 手绘线稿：rect/path 4px 黑描边 -->
        <div class="cm-bubble">{对白气泡}</div>           <!-- cm-thought 思考泡 / cm-shout 爆炸吼叫框 -->
        <div class="cm-p">{说明文字}</div>
      </div>
      <div class="cm-panel"><div class="cm-p">…</div><div class="cm-dim">{弱化小字}</div></div>
    </div>
    <div class="cm-grid" style="grid-template-columns:1fr">
      <div class="cm-panel cm-black"><div class="cm-big">{大字结论}</div><div class="cm-p">…</div></div>
    </div>
  </div>
  <!-- 02/04…04/04；必要时可到 05/05，末卡右下 <div class="cm-end">終</div> -->
</div>
```
特殊件：`.cm-sfx` 拟声词（64px 旋转扭曲 +灰阴影，如「轟」「唰」）、`.cm-vert` 竖排大字（`writing-mode:vertical-rl`，英文版自动转横排）、`.cm-wall` 勘误墙（qwen 用于列官方物料的错误）。

## 四、恒定 vs 浮动统计（跨 6 篇）

| 组件 | hf | qwen | gemini | linear | chinese | openai | 判定 |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 三视图 op-view | 3 | 3 | 3 | 3 | 3 | 3 | 恒定 3 |
| 漫画 cm-card | 4 | 4 | 4 | 4 | 4 | 4 | 恒定 4 |
| cm-panel | ~14 | 14 | 13 | 14 | 15 | 13 | 稳定 13-15 |
| sec/eyebrow 小节 | ~12 | 13 | 11 | 11 | 12 | 10 | 稳定 10-13 |
| tldr / trust-bar / srcbox | 1 | 1 | 1 | 1 | 1 | 1 | 各恒定 1 |
| related-card | 3 | 3 | 3 | 3 | 3 | 3 | 恒定 3 |
| photo-block | 0(自绘) | **30** | 5 | 5 | 15 | 1 | 随原文图量 |
| stat 磁贴 | 3 | 3 | 12 | 7 | 6 | 3 | 随数据密度 |
| stance | 2 | 2 | 2 | 2 | **0** | 2 | 事实综述型可省 |
| trycard | 0 | 1 | 1 | 1 | 0 | 0 | 仅可上手产品 |
| alist | 1 | 0 | — | — | — | — | 有行动建议时 |

**每篇独有 class 数**：hf 18 / qwen 11 / gemini 46 / linear 20 / chinese 12 / openai 28 ——全部集中在 `jx-*`（自绘图解）和视图内局部小类，即**自由发挥区被严格限定在「本站示意图」这一层**，骨架从不变。

按文章类型的 bespoke 倾向：
- **产品发布类**：jx-what 解释框、trycard/价格表、概念矩阵（jx-cap3）、基准图表（jx-chart/jx-vs/jx-roster）、video-block
- **事件/安全类**：jx-chain/jx-steps 攻击链、jx-gate/jx-break 权限图解、calib 校准、alist 行动清单；无 trycard、无价格
- **研究/对比类**：jx-score 评分对照（near/far/none 三档）、jx-two 双尺子、数字 eyebrow 01-08；无 stance、无 trycard

## 五、JS 行为清单（全部原生，无框架）

| 行为 | 位置 | 说明 |
| --- | --- | --- |
| 主题切换 | 外壳内联头部 | localStorage `xh-theme`，FOUC 预防；文章体不受影响 |
| 三视图切换 | 文章体尾 | 见 §3.1，6 篇逐字节相同 |
| checklist 勾选/导出 | blocks.js | `data-md` 拼 Markdown，`window.__TAKE={slug,title,url}` 由 build.py 注入 |
| 上手卡复制 | blocks.js | `.tk-btn` 剪贴板 |
| MD 导出 | shell | fetch `/m/api/md`，会员校验 |
| 收藏/点赞/分享 | shell | fetch `/m/api/fav` 等；分享带预渲染 png（`/covers/board/{slug}.png`） |
| 阅读进度打点 | shell | `navigator.sendBeacon('/m/api/track')`，25/50/75/90% |
| 播客播放器 | shell | 自定义控件，真实 mp3 |

**核心阅读体验不依赖任何 JS**（无 JS 时正文视图完整可读）。

## 五点五、模板覆盖必须跨文章类型（loop 教训）

`templates/article-body.css` 若只从单一 golden 篇提取，会漏掉其他类型的条件组件样式。实测：初版只从 hf **事件篇**提取，导致产品类的 `jx-cap3`/`jx-what`/`jx-ok` 渲染时无 CSS、退化为 `display:block` 单列。**规则**：模板须合并覆盖三类文章的条件组件——事件类（jx-chain/jx-steps/calib/alist）、产品类（jx-cap3/jx-what/jx-ok/photo-block/jx-ba/jx-sig）、研究类（jx-score/jx-two 判定）。`validate.py` 会拒绝任何已使用但没有 CSS 选择器的 `jx-*` class；新增 bespoke 组件时必须同时提供样式。

## 六、对 skill 的落地映射

- `templates/base.css` ← 本文档 §2 + §3 各组件 CSS（文章体内联部分全量提取；shell/blocks 样式按需子集化——我们的单文件产物需把三层合并内联）
- `templates/components/*.html` ← §3 各骨架
- `templates/shell.html` ← §3.1 + §3.2（站点专属功能——登录/会员/收藏/打点——在独立产物中降级为静态或移除）
- 调色板生成规则（§2.2）与「内容类型→组件」触发条件（§3 各〔条件〕标注）进 SKILL.md 规则层
