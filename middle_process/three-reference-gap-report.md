# 七篇、多类型 reference 对比：解释 pipeline 还缺什么

对比对象：

- `hf-security-incident-2026-07`
- `opus5-prompting-guide`
- `verification-loops-skills`
- `qwen-image-3`（产品发布）
- `databricks-coding-agent-benchmark`（研究 / benchmark）
- `bolt-slides-open-source`（开源项目）
- `sarah-guo-labs-fear`（视频访谈 / 观点）

对比口径：官方原文 / pipeline 抓取结果 / pipeline HTML / `reference_xiaohu` HTML。`verification-loops-skills` 此前没有 pipeline 产物，本次已用现有标准流程补跑，任务 ID 为 `82903f2528984f11a6e051c4915b8bea`。第二轮新增样本中，Qwen 复用已有产物，其余三篇使用任务 `deaa3d62eaac41d4b267dbc43b50e400` 补跑。

## 结论

当前 pipeline 已经能稳定产出“三视图、结构完整、事实边界保守”的合格页面，但还没有稳定产出 reference 那种“有明确编辑主张、可直接拿走使用、经过站外补料的深度解读页”。扩到七篇后还出现一个更严重的问题：**当前 PASS 甚至不保证页面解释的是用户指定的那篇内容。**

最核心的差距不是 CSS 或组件数量，而是上游四个环节：

1. **原文抓取没有内容有效性闸门**：正文缺代码块、混入整站导航，甚至只抓到广告追踪像素或 YouTube CAPTCHA，报告仍显示成功且 `warnings=[]`。
2. **规则要求站外核验，实际生成链路却禁止站外研究**：app 调用 Codex 时使用 `mcp_servers={}`，并把本地三份抓取文件声明为“唯一事实输入”。
3. **内容类型与来源模态都过窄**：两篇操作指南被迫套进 product 模板；YouTube 又被识别为普通 `article`。指南、开源仓库、访谈都缺少自己的取材方式和组织模板。
4. **多媒体和可执行资产没有成为覆盖目标**：Qwen 的 17 张原图、Bolt 的 GIF / 截图 / 代码、访谈的 transcript / chapters，都没有被完整纳入事实与资产台账。

因此，当前校验通过主要表示“HTML 骨架和模型自建的 L0 锚点合格”，不表示“原文抓全、目标对齐、逻辑讲透、外部资料补足”。

## 量化信号

字符数只作为解释深度的辅助信号，不直接等同于质量。

| 篇目 | 正文视图 pipeline / reference | 一页纸 pipeline / reference | 漫画 pipeline / reference | 正文小节 | 可复制 snippet |
|---|---:|---:|---:|---:|---:|
| HF 安全事件 | 3,771 / 6,309 | 812 / 1,710 | 474 / 761 | 6 / 6 | 0 / 0 |
| Opus 5 提示指南 | 5,302 / 10,145 | 1,028 / 2,229 | 466 / 737 | 10 / 9 | 0 / 7 |
| Verification loops | 5,663 / 9,484 | 865 / 2,182 | 466 / 995 | 10 / 11 | 2 / 4 |

另外，Opus reference 的漫画为 5 卡，pipeline 的硬校验固定要求 4 卡。这说明“四卡恒定”已经被新增 golden 反例推翻。

## 逐篇差异

### 1. Hugging Face 安全事件

这是 pipeline 表现最好的一篇。六节疑问链与 reference 基本一致：异常点 → 入口 → Agent 框架 → 防守侧分析 → 护栏不对称 → 处置与行动。说明事件类模板已经有效。

主要缺口：

- reference 补了 `datasets 4.0.0` 已移除脚本加载的对照，用来解释“普通用户侧已封、平台后台仍暴露”的反差；pipeline 没有。
- reference 补了 GTG-1002 前例和 Semgrep 的 GLM 5.2 / Claude / GPT 安全基准，回答“换成开放权重模型会不会明显掉档”；pipeline 只复述官方通报。
- reference 解释了开放权重与开源的区别、MIT 权重许可、取证数据不出网的二次安全价值；pipeline 只保留结论。
- reference 对短生沙箱、诱饵动作、C2 自迁移分别解释“为什么难封、为什么难取证”；pipeline 有图，但少了后果链。

pipeline 还出现几处语义强化：

- 原文 `many thousands of individual actions` 被写成“上万次动作”；17,000 是 recorded events，动作与事件是否一一对应未说明。
- “业界预警已久的场景”被写成“第一次真实落地”，原文没有“第一次”。
- `frontier models behind commercial APIs` 被标题强化为“最强的商业模型”。
- “过去的入侵背后总有个人在敲键盘”是绝对化概括，不是原文事实。

### 2. Opus 5 提示指南

这是差距最大的一篇。

reference 的编辑主张很明确：**这是一份教你删旧提示词的迁移指南，不是继续往提示里加规则的能力清单。** 它按“删验证 → 审查先全报 → 分别按住三种啰嗦 → 限制子代理 → 写死范围 → 处理 thinking → 选 effort → 带走清单”推进。

pipeline 改成了“能力一到能力八”，覆盖面不差，但主线变成产品能力枚举，读完后不容易知道先改哪一行。

内容上的关键损失：

- 抓取的 `original.md` 在多处 “For example:” 后丢失代码块，但 `ingest-report.json` 仍然 `warnings=[]`。
- 因此 reference 中 7 个可直接复制的提示片段在 pipeline 中全部缺失：回答长度、系统提示尾部短提醒、进度播报、文档长度、子代理限制、任务范围、关闭 thinking 时的缓解指令。
- pipeline 知道代码块缺了，并诚实写了“不伪造模板”，但这只能防止出错，不能恢复文章的使用价值。
- reference 交叉读取官方 Effort 和迁移文档，补齐五档 effort、`thinking: disabled + xhigh/max → 400`、64k `max_tokens` 起点、缓存相关差异；pipeline 只列出 low 到 xhigh 四档，把链接放进延伸阅读但没有读取内容。
- pipeline 强制 product 画像后，加入价格、开放权重、API 可用性等“未披露”段落；这些字段对提示迁移指南不是核心问题，稀释了重点。

### 3. Verification loops

pipeline 抓到了文章主体和两个关键代码示例，也正确整理出 6 类现成入口、4 种落点和 6 步做法，基础逻辑是成立的。

但抓取质量仍有明显问题：

- `original.md` 为 43 KB，含重复的整站导航、下载 CTA、related posts、表单文案、placeholder、`No items found` 等噪声。
- ingest 报告仍然没有 warning，说明目前只检查“文件是否生成”，没有检查“正文是否干净”。

相对 reference 缺失：

- 原文循环图没有进入 pipeline；reference 用原图并解释“验证失败后箭头回到 gather context，而不是直接再改”。
- 四个位置虽然都有，但 reference 先给一张总轴，再逐档解释“何时升级到下一档”，层级关系更强。
- reference 保留 4 个代码/命令 snippet；pipeline 只保留 2 个。
- reference 交叉读取官方 Skills、Commands、GitHub Actions 文档，补了 `/verify` 和 `/code-review` 的版本行为、`/simplify` 的四代理分工、`allowed-tools` 的授权周期、`context: fork`、1,536 字符 listing 截断、compaction 后每技能 5,000 / 总计 25,000 token 等；pipeline 没有站外研究阶段，所以整个“串联为什么贵、怎么省”小节缺失。
- reference 还嵌了官方视频作为真实工作流示例；pipeline 只保留文字。
- pipeline 新增“价格、开源状态、地区套餐”等边界说明，仍是 product 模板错配带来的无关负担。

## 第二轮：四种不同内容类型

### 概览

这里的正文字符数只统计 `#op-article`，不含站点壳、board 和 comic；图片数统计正文中的 `photo-block`。Databricks 和 Sarah 的 pipeline 页虽然通过校验，但产物实际是在解释“为什么抓取失败”，不能视为目标文章的摘要。

原文入口与恢复来源：

- Qwen 官方博客：`https://qwen.ai/blog?id=qwen-image-3.0`
- Databricks 官方文章：`https://www.databricks.com/blog/benchmarking-coding-agents-databricks-multi-million-line-codebase`；浏览器可取得完整正文，证明 466 B 不是源站没有内容。
- Bolt Slides 官方仓库：`https://github.com/stackblitz/bolt-slides`
- Sarah Guo 原视频：`https://youtu.be/XqSQ9ObF8zE`；公开 episode 页面 `https://www.listennotes.com/podcasts/first-principles/why-the-labs-will-build-it-7znDvAqiU9e/` 可取得简介、chapters 和 transcript。

| 类型 / 篇目 | pipeline 抓取 | 正文 pipeline / reference | 小节 pipeline / reference | 关键资产 pipeline / reference | 结果 |
|---|---|---:|---:|---:|---|
| 产品发布 / Qwen Image 3 | 原文可用，原文 Markdown 有 17 张图 | 3,219 / 6,494 | 7 / 9 | 图片 9 / 30 | 可读，但模态与案例覆盖不足 |
| 研究 / Databricks benchmark | 466 B，只剩 1×1 广告追踪像素 | 3,070 / 7,703 | 6 / 8 | 图片 0 / 7 | 生成“抓取失败说明”，仍 PASS |
| 开源项目 / Bolt Slides | 6,402 B，README 主体和代码可用 | 4,904 / 5,501 | 9 / 5 | 代码 2 / 2；媒体 0 / 5 | README 覆盖较好，缺外部演示与源码调查 |
| 视频访谈 / Sarah Guo | 394 B，只有 CAPTCHA / Back / 重复链接 | 2,245 / 8,172 | 5 / 6 | 视频 0 / 1 | 生成“无法解读说明”，仍 PASS |

### 4. Qwen Image 3：好输入也会丢掉“看图才懂”的信息

这个样本把输入失败与生成能力分开了：原文正文是可用的，主要差距发生在内容规划和资产覆盖。

- 原文 Markdown 有 17 张图片，reference 正文用 30 个 `photo-block` 组织成成组案例，pipeline 只用了 9 个。reference 不只是“多放图”，而是用图组分别证明横向并排、递归嵌套、小字排版、材质、图像编辑、成套分镜和知识能力。
- pipeline 把 9 节压成 7 节，完全丢了“生图编辑二合一”和“成套分镜”两个独立能力；“知识厚实”也被和语言、界面仿真、联网知识合并，论证颗粒度更粗。
- reference 的正文来源框包含官方博客、GitHub、Hugging Face、百炼 API 文档；pipeline 只有原文和 Qwen Chat 入口。价格、开放权重、接口状态因此缺少完整的交叉核验路径。
- 这说明 source-quality gate 不是充分条件。对图片驱动的产品发布，还需要 image-to-claim 映射：每张原图证明什么、是否成组、是否在正文中被使用，而不只是检查图片 URL 返回 200。

### 5. Databricks benchmark：完全错误的正文也能产出 PASS

pipeline 的 Jina 结果把标题抓成了 `https://match.adsrvr.org/track/cmf/rubicon`，正文只有一句“a 1x1 image, likely be a tracker probe”。`ingest-report.json` 仍记录：

- `original.md ok=true`
- `source_type=article`
- `warnings=[]`
- 原始页面 638,320 B、抽出的 Markdown 仅 466 B

而官方文章实际包含完整目录、方法、图表与结论：模型形成三档；GLM 5.2 与 Opus 4.8 在该测试中质量相近但每题成本不同；token 单价不等于任务成本；harness 会显著改变成本；任务来自内部 PR，并通过隐藏测试、人工审阅和切断 git 历史来防作弊。

生成器没有幻觉这些不存在于输入中的内容，这是优点；但它生成了六节“来源身份 → 抓取异常 → 证据完整性 → 无法复核 → 日期裁决 → 下一步”，然后 `validate.py` 输出：

> 三视图骨架 / 恒定区块 / 漫画 4 卡 / class 白名单 / 自包含 / jx 样式覆盖 / 类型画像 / 核验记录 / L0 正文覆盖：PASS

这里的 L0 是模型根据错误抓取结果自建的，所以形成闭环自证：**“错误输入 → 以错误输入建立事实台账 → 完整覆盖这份台账 → PASS”。** reference 的八节真正回答模型选择、成本、harness、thinking 档位和测试可信度；pipeline 一节也没有覆盖。

这个案例还说明“诚实降级”和“成功交付”必须是两种状态。抓取失败可以输出诊断页，但任务状态应是 `source_invalid` / `needs_refetch`，不能叫“解释页已生成并通过校验”。

### 6. Bolt Slides：README 摘要不等于开源项目解读

GitHub 专用 adapter 这次表现明显更好：成功取得 6,402 B 的原始 README，包含 Why、Quick start、Authoring、Presenting、组件库、主题、目录结构和 MIT 许可，两个主要代码片段也在。

但它暴露了另一层上限：

- pipeline 的 9 节按“定位 + 六项能力 + 上手 + 证据边界”逐项枚举 README，reference 的 5 节则按“为什么开源 → 网页化的关键变化 → 三个真实场景 → 拆源码 → 两条上手路”形成更紧的编辑主线。节数更多不等于组织更强。
- pipeline 保留了 JSX 和本地启动两段代码，这是四个新增样本里资产保留做得最好的一篇；但正文没有任何图片、GIF 或视频，reference 使用 1 张图和 4 个演示视频。它能讲清功能列表，不能让读者看到“交互式演示”实际是什么样。
- reference 不停在 README 复述，而是实际拆仓库：解释 deck engine 大约 1,200 行、依赖 React / React DOM / framer-motion、3D 地球使用 Canvas、agent skill 如何把“固定引擎”和“内容填充”分工。
- reference 用 launch post 和官方落地页补了房产 3D 漫游、房贷计算器、实时白板、可筛图表等真实演示；这些信息不在当前抓到的 README 主体里。
- reference 保留了 JSX / `Build at={n}` 和本地启动命令，让读者既理解机制又能马上运行。开源项目类型不能只要求“是什么 / 能做什么 / 在哪用”，还应强制“架构入口 / 最小运行路径 / 核心代码机制 / 许可证与维护状态”。
- ingest 的 `image_checks` 只检查了三个 shields.io badge，却漏掉 README 中真正承载内容的相对路径 `demo.gif` 和 `grid-view.png`。这说明现有 asset ledger 连 GitHub 的相对资源解析都还不完整。

### 7. Sarah Guo 访谈：没有 transcript，就没有“原文”

短链被当作普通 `article` 走 Jina，得到的 `original.md` 只有 394 B，标题是 `- YouTube`，正文提示需要登录 / CAPTCHA，没有字幕、简介和 chapters；报告仍然 `ok=true, warnings=[]`。

生成结果和 Databricks 一样保守但无用：五节都在解释“目前能确认的只有链接、抓取记录和页面壳”，正文 2,245 字符；reference 正文 8,172 字符，按“创业者的恐惧 → 大公司的组织物理 → 找机会的方法 → 商业常识 → 放弃单点 wedge → 看懂投资人”组织成六段完整观点链，并保留原视频。

外部可访问的 episode 页面实际提供了节目简介、chapters 和 transcript，说明这不是“互联网没有原文”，而是 pipeline 没有视频 / podcast adapter。对访谈类，最低输入不应是页面 HTML，而应是：

1. 标题、嘉宾、主持人、日期、时长。
2. 带时间戳的 transcript 或可靠字幕。
3. chapters / 议题边界。
4. speaker attribution，避免把主持人的问题或故事写成嘉宾主张。
5. 原视频 / 音频嵌入与时间点回链。

`source_type=article` 也直接暴露出来源模态缺失。这里需要的不是再加一个视觉组件，而是 `video_interview` / `podcast` 的 ingest 与内容画像。

## 跨案例的系统性缺口

### P0：先修，否则后面写得再好也不稳定

#### A. 原文完整性与洁净度闸门

在进入 LLM 前新增 source-quality gate：

- 检测最终抓取 URL、canonical、页面标题与请求目标是否同域同篇；广告域、tracker、重定向错位直接失败。
- 设置按来源类型的最低正文阈值，而不是只看 artifact 是否落盘；同时检查原始页面体积与正文抽取体积的异常比值。
- 把 `CAPTCHA`、`sign in to confirm`、`1x1 image`、`tracker probe`、只有 Back / 图片链接等内容列为硬失败 sentinel。
- 检测 “For example / 示例” 后是否有实际 code block。
- 检测导航重复率、站内链接密度、footer/CTA/related posts 占比。
- 检测 `No items found`、placeholder、订阅表单等站点噪声。
- 对正文主标题到 related posts 之间做主内容边界抽取。
- 对原文图片、视频、表格、代码块建立 asset ledger，至少记录数量、位置、alt/标题和是否成功抓取。
- GitHub 相对图片必须解析为 raw URL，不能只检查 shields badge。
- Claude 官方博客、Databricks 博客和 platform docs 应增加专用 adapter；YouTube / podcast 必须走字幕、transcript 和 chapters adapter，不能继续完全依赖通用 Jina 输出。

若代码示例、正文轮播或 transcript 缺失，应把 ingest 标成 `degraded` 或失败，不能以 `ok=true, warnings=[]` 进入生成。失败可以生成单独的诊断页，但任务状态必须是 `source_invalid` / `needs_refetch`，不能进入正常 render / validate 成功路径。

#### B. 把“研究”做成真实阶段

当前规则文档 §3.5 要求站外核验，但 app 的生成命令关闭全部 MCP，并写明“唯一事实输入”。两者必须统一。

推荐做法不是让最终写作者自由浏览，而是增加一个可审计的 research bundle：

1. 从原文抽取需要核验或补齐的问题。
2. 只抓官方一手源，必要时再抓独立第三方。
3. 生成 `evidence.json`：claim、source URL、来源级别、抓取时间、支持/反驳、可使用的限定词。
4. 最终写作者读取 `original.md + source-metadata + ingest-report + evidence.json`。

这样既能复现 reference 的外部补料，也不会让生成结果依赖不可审计的临时搜索。

#### C. 同时区分内容类型和来源模态

`article_type` 只描述“最后怎么讲”，`source_type` 描述“前面怎么取材”，两者不能混在一个三选一里。

- 内容类型至少补 `guide`、`open_source_project`、`interview_opinion`。
- 来源模态至少区分 article / docs / GitHub repository / video / podcast。
- guide 模板应是“读者当前手动做什么 → 核心原则 → 可直接复制的做法 → 放在哪运行 → 代价 / 边界 → 分步行动清单”，强制组件改为 `code_snippet / decision map / action list / tradeoff`，不再强制价格、开放权重等产品字段。
- 开源项目应抓 README、目录树、核心入口、依赖、license、release / commit 状态和 agent-facing 文档。
- 访谈应以 transcript + speaker + timestamp 为事实单元，正文按观点冲突和论证弧线组织。
- 图片驱动的产品发布应建立 image-to-claim coverage，避免“有图但没有用图证明”。

### P1：决定是否真正接近 reference

#### D. 在写 sections 前先产出编辑主线

中间层增加：

- `reader_problem`
- `one_sentence_thesis`
- `question_chain`
- `must_preserve_examples`
- `external_questions`
- `why_this_order`

HF 能接近 reference，是因为规则本身就用 HF 训练出了六问模板；Opus 和 verification 暴露出当前 pipeline 还不能自主选出指南类文章的编辑主张。

#### E. 把“可直接拿走的资产”当 L0-E

代码块、命令、prompt、关键表格、原图不是普通例子。只要文章以 “For example / 可以直接抄” 为卖点，就必须进入 asset ledger 和正文覆盖校验。缺失时停止生成或显著降级，不能只在 srcbox 里说明缺失。

#### F. 建立 claim → source 的绑定

当前 `verification.sources` 只是字符串数组，允许写来源名称而没有 URL；内容也不会稳定渲染到正文。建议每个 external claim 都带：

- source URL 与来源等级
- 支持的具体 claim ID
- 原文位置或短摘录
- verdict 与限定词
- 正文中的引用位置

srcbox 应输出真正的参考资料表，正文在关键补料旁给出可点击来源。

#### G. 深度与视图长度自适应

当前 board 和 comic 在三篇里普遍只有 reference 的约 40%–63%。建议按“必须讲清的机制节点”决定长度：

- board 允许 4–6 节。
- comic 允许 4–5 卡，不再硬锁 4。
- 每张漫画卡按叙事需要允许 3–4 panel。
- 不用组件数量直接代替解释深度，要求每个核心主张至少有“事实/机制/读者影响”中的两层。

### P2：让校验真正反映解释质量

#### H. 升级 compare.py

当前数字对比对整份 HTML 取文本，混入站点壳和 related cards，已经产生 `470 亿`、`1465 万`、`86%` 等与文章无关的误报。应统一只比较 `#op-article`，并新增：

- snippet / pre / table / photo / video 数量和保留率
- 外部链接去重与 claim 绑定
- 原文 asset ledger 覆盖
- 小节级事实覆盖，而不仅是数字集合
- 标题和正文中的语义强化检查
- guide 类的行动项、复制资产和决策条件覆盖

#### I. 升级 validate.py

现有 PASS 证明的是三视图、class、自包含、L0 keyphrase 等结构条件。建议再加入：

- ingest quality 必须是 `valid`，而不是仅要求 artifact `ok`；`degraded` / `source_invalid` 不得进入正常生成成功路径。
- 校验 requested URL、canonical、抓取标题和正文主主题的一致性，先证明“解释的是目标文章”。
- L0 台账必须能追溯到 source span，而不是由同一个 LLM 自己定义后自己覆盖。
- 对 source span 增加最小覆盖门槛；不能用“抓取失败、无法复核”等元叙事覆盖率替代目标正文覆盖率。
- `verification.sources` 至少有可访问 URL，external 事实必须绑定证据。
- 捕捉原文限定词被强化、最高级/首次/绝对化新增。
- `guide` 类型不得强制价格、开源、API 可用性等无关字段。

## 应保留的现有能力

- 三视图骨架、自包含 HTML、组件白名单和可复现渲染已经很稳定。
- HF 事件类的六问因果链已经接近 reference。
- facts ledger 和“不伪造缺失代码块”的纪律有效降低了幻觉风险。
- Databricks 和 Sarah 的生成器能识别输入不可用并拒绝编造正文，问题在于 ingest 和任务状态仍把这种诊断页当作成功交付。
- GitHub adapter 能稳定取得 README，并在 Bolt 案例中保留两段关键代码，说明按来源做专用 adapter 的方向是有效的。
- verification loops 产物能从噪声原文中抽出大部分主体，说明生成模型的基础信息抽取能力够用。

下一阶段应优先增强“输入有效性、来源模态、研究证据、编辑主线和目标对齐校验”，而不是继续扩充更多视觉组件。
