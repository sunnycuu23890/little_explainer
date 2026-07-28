---
name: explanation-html
description: 把一篇文章（URL 或已抓取的 markdown）转化为「小互解读」风格的中文解读版单文件 HTML——三视图（正文/一页纸/秒懂漫画）、杂志感组件化排版、信息分级增删、第三方核查。触发词：生成解读版、做解读页、explanation html、把这篇文章做成解读版
---

# 文章 → 解读版 HTML

把原文转化为三视图解读版单页。**LLM 负责语义（分级、改写、组件选型），Python 负责确定性环节（渲染、校验、对比）。**

## 规则文档（必读，按需加载）

| 文档 | 内容 | 何时读 |
| --- | --- | --- |
| [middle_process/original-to-explainer-transform-rules.md](middle_process/original-to-explainer-transform-rules.md) | 转化规律：解释逻辑（§2）、信息分级 L0/L0-B/L1/L2 六问口径（§3.1）、原子事实台账格式（§3.2）、核验闭环（§3.5）、组件映射（§5）、类型模板（§6） | Step 2-3 前通读 |
| [middle_process/component-library.md](middle_process/component-library.md) | 组件骨架、调色板生成规律（§2.2）、恒定/条件/bespoke 判定 | Step 3 选组件时查 |
| [Input_ingest/web-content-ingest-pipeline.md](Input_ingest/web-content-ingest-pipeline.md) | 原文抓取 pipeline | 输入是 URL 时 |

## 流程

### Step 1 · 输入就位

输入是 URL → 按 Input_ingest pipeline 抓成正文三件套，并读取
`source-metadata.json`、`ingest-report.json`、`evidence.json`。只有
`content_status=valid` 才能进入生成；`degraded` 标为 `needs_refetch`，
`invalid` 标为 `source_invalid`。已有 original.md 也必须补齐这三个契约文件。

### Step 2 · 原子事实台账 + 核验

1. 通读原文，按 transform-rules §3.2 拆**原子事实台账**：每行一个可独立丢失的事实，标限定词、L0/L0-B/L1/L1-E/L2（六问口径 §3.1）、确定性
2. 走 §3.5 **核验闭环**：发布日期、价格、开源状态、可用入口、跑分、外部引用——逐项查证（优先官方一手源），把 URL、来源等级、抓取时间和支持/反驳裁决写入 evidence；无法核实按三种降级输出
3. 分开决定来源模态 `source.kind`（article/docs/video/podcast/repository/product page）
   与编辑类型 `article_type`（product/incident/research/guide/open_source_project/interview_opinion）
4. 先写 editorial_plan：reader_problem、one_sentence_thesis、question_chain、
   must_preserve_examples、external_questions、why_this_order

### Step 3 · 填中间层 JSON

按 [schema/explainer.schema.json](schema/explainer.schema.json) 写 `middle_process/{slug}.content.json`：

- **meta**：钩子标题（§2.1 按类型选）、dek 带硬数字、调色板（组件库 §2.2 规律：定 accent，其余同族派生；与已有篇目撞色则换）
- **schema_version**：固定为 2
- **meta.source**：内容来源模态，不等于 article_type；视频用 `kind=video` 并带
  `video_id`。把 score / discovered_via / also_in / brief 原样带入，供展示与审计
- **editorial_plan**：先定读者问题、单句主张、疑问链、必须保留资产和外部问题
- **source_profile**：GitHub/Product Hunt 强制填写「它是什么 / 2-6 条核心能力 / 适合谁 / 怎么用 / 边界与未知 / 证据口径」。渲染器会固定放在正文开场，不能用一段泛泛简报代替
- **正文 sections**：按 §2.3 类型模板排疑问链；每节 eyebrow + 问题/结论式 h2 + blocks（组件选型查 §5 映射表；抽象机制自绘 SVG 用 figure_svg/html 块，标「本站示意图」）
- **三件套**：tldr 4-6 条、stance（research 可省）、srcbox.notes「本站说明」总闸
- **board**：01-0N 编号节 + **核心机制一张图（figure_svg，validate.py 强制，§2.6）** + stats/race/nocan + 带走一句
- **comic**：按叙事需要使用 4-5 卡（前情→事件→机制/冲突→结论），黑白漫画语言
- **facts_ledger**：L0/L0-B 各给 keyphrase 和 source_span；external 事实还必须
  绑定 evidence_ids
- **evidence / verification / section.citations**：以 evidence.id 为共同主键；
  引用必须带可点击 URL 和来源等级，渲染器会把小节引用和参考资料表输出到正文
- 写作纪律：§2.5 术语四板斧、§2.7 认识论分层与评价降级、§2.9 第三方转述；**语义强化禁令**（不放大量词）

### Step 4 · 渲染

```bash
python3 scripts/render.py middle_process/{slug}.content.json output/{slug}/index.html
```

### Step 5 · 校验（必过）

```bash
python3 scripts/validate.py output/{slug}/index.html middle_process/{slug}.content.json
```

失败 → 回 Step 3 修 JSON（结构问题）或修 facts_ledger keyphrase（L0 丢失）。

### Step 6 · 目检

本地起 http 服务浏览器打开（file:// 不行），三视图各截一屏：检查配色协调、组件密度（大组件之间要有讲解段落缓冲）、漫画分格不溢出。

### 开发/评估模式（有 golden 对照时）

```bash
python3 scripts/compare.py output/{slug}/index.html reference_xiaohu/{slug}/index.html reference_xiaohu/{slug}/original/original.md
```

差距报告四个维度（区块序列/组件分布/#op-article 数字覆盖/关键资产与外部参考）
逐项判读，差距回写 content.json 或规则文档。

## 硬约束（validate.py 强制）

- 三视图骨架恒定：op-seg×3、三个 op-view、cm-card×4-5
- tldr/trust-bar/srcbox 各恒定 1，srcbox 必含「本站说明」
- class 白名单：新组件必须先入库 component-library.md；bespoke 只允许 `jx-*` 命名空间
- 单文件自包含：无外链 css/js（图片/视频 URL 除外）
- L0/L0-B 的具体 keyphrase 必须在**正文视图**全覆盖——只在一页纸/漫画出现不算，重要的绝对不删
- 类型画像必须成立：product 有能力白话解释+上手卡；incident 有校准卡+因果链+行动清单；research 有分维度证据/对照组件
- 使用的 `jx-*` 组件必须有对应 CSS，禁止无样式组件静默退化
- GitHub/Product Hunt 必须恰好展示一张 `source-profile`；what_it_is、核心能力和使用边界必须完整进入正文
- schema v2 必须有 editorial_plan；L0/L0-B 可追溯到 source_span；
  external claim、verification 和 section citation 必须绑定同一 evidence.id

## 常见坑

1. **调色板照抄 hf 酒红**——每篇必须换 accent（组件库 §2.2 有 6 篇已用色）
2. **数字被语义强化**（many thousands→上万）——转述量词只能持平或标注推断
3. **srcbox notes 写成套话**——必须逐项列出：哪些图自绘、哪些信息站外查、哪些是推演、口径怎么取
4. **漫画写成图配文**——漫画是叙事（对白推动），不是压缩版一页纸
5. **research 类硬塞 stance / product 类漏上手卡**——查 §6 类型表
