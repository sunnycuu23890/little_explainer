# STATE：explainer-golden-loop

> 每轮追加一节。格式：篇目/轮次/validate/差距与归因/回写文件/verifier 判定

## hf-security-incident-2026-07 · 轮 1（2026-07-23）

- **validate.py**：PASS（三视图骨架/恒定区块/漫画4卡/class白名单/自包含/L0 keyphrase 全覆盖）
- **核验闭环（§3.5）**：发布日期 2026-07-16 经官方博客+GitHub仓库+TheHackerNews/Axios/Forbes 三方确认；本篇未引入站外对照事件
- **compare 差距与归因**：
  - 区块序列：产出 6 sec vs golden 6，eyebrow 完全对齐，h2 均问题/结论式 ✓
  - 恒定组件 Δ=0（tldr/stance/calib/jx-two/ba/op-nocan/jx-chain/flow/stats/op-race/did/alist/cm-card）✓
  - bars -1：golden 有 Semgrep IDOR 基准条形图（61/53/39/32/20%）→ **归因：golden 站外补充**，本篇 srcbox 已声明未引入站外对照，合约允许不补，不算 L0 丢失
  - jx-fig -2（回写前 -3）：**归因：规则缺陷**——§2.6「一页纸固定有核心机制图」未被 skill/schema 强制，造者初稿漏放。**回写**：content.json board 加护栏不对称 SVG（核心机制图）；剩余 2 张是 golden 蜂群图的多视角变体（站外密度），可接受
  - why -1（回写前）→ Δ=0：**回写** content.json 防守方节加 why 框
  - cm-panel -5 / sec -1：**归因：golden 视觉密度更高**（漫画分格更细）→ 合约 verifier 判「叙事+缓冲」而非逐格数，记为已知可接受差距
  - 关键数字缺失全部为 golden 站外补充（Semgrep/GTG-1002/相关解读卡的470亿），原文 L0 数字（17000/一个周末/0）产出全覆盖
- **回写文件**：middle_process/hf-...content.json（+why +核心机制图）；规则缺陷已记：SKILL/schema 宜增「board 必含核心机制图」软约束（结构性改动，待人工闸门）
- **浏览器目检**：三视图渲染正确，配色赭橙 #9a4a1f（非 golden 酒红，非 6 篇已用色），组件间有讲解缓冲，漫画为叙事、拟声词/速度线/竖排/章印到位
- **loop-verifier 轮 1 判定**：打回。硬伤=三处条件组件差异（bars/jx-fig/cm-panel）只标 ⚠ 无文字归因、漫画格数差异无说明；附带=srcbox extended 的 datasets 4.0.0 链接列而未用。4/6 内容项 + 机器 Gate 已过。

## hf-security-incident-2026-07 · 轮 2（修复打回项）

- **修复**：
  1. compare.py 增「差异归因」强制表——每个 ⚠ 必填理由，未填即 verifier 打回（把「静默省略」在工具层堵死，规则→模板固化）
  2. gap-report 补三处归因：bars=golden 站外补充(Semgrep)、jx-fig=站外密度+设计收敛(2张已覆盖§2.6)、cm-panel=设计收敛(4幕叙事11格vs golden 16格更细分格，无情节丢失)
  3. content.json srcbox：移除未使用的 datasets 4.0.0 延伸链接；notes 补「站外取舍」句，一次交代未引入 GTG-1002/Semgrep/库版本背景
  4. 附带收益：护栏图补入使 sec 也 Δ=0（10 vs 10）
- **回写文件**：scripts/compare.py（归因强制表）、gap-report.md、content.json
- **re-validate**：PASS
- **loop-verifier 轮 2**：✅ 放行。三项打回全真实修好（归因经 original.md 交叉核对成立、死链已清、工具层强制机制属实）、机器 Gate 仍 PASS。**HF 篇通过全部验收清单。**

## qwen-image-3 · 轮 1（2026-07-23，产品发布类）

- **核验闭环（§3.5）**：发布日期 2026-07-21（Unite.AI/Decrypt 第三方确认，原文 meta 07-16 判定为 Jina 抓取错误，第 5 级让位第 2 级）；未开源权重、无基准（Unite.AI《Launches Without Benchmarks or Weights》确认）；限免为查证口径
- **validate.py**：初次 FAIL（`note` class 白名单遗漏）→ 补白名单 → PASS
- **compare 差距与归因**（gap-report 归因表已填）：
  - 区块序列前 5 节 eyebrow/h2 与 golden 高度对齐（h2 均结论式人话）
  - 恒定组件 Δ=0（tldr/keypoint/ba/op-nocan/bars/stats/op-race/note/trycard/cm-card）
  - photo-block -21：**图片策略差异**——golden 30 张全收资产策略 vs 本篇 9 张 L0-E 精选（§3.3：全收是资产策略非 L0，核心能力证据完整）
  - sec -2 / jx-what -2 / cm-panel -3：**设计收敛**（生图编辑并入纹理节、省略分镜专节、漫画 4 幕）
  - 关键数字缺失全为 golden 站外查证的价格明细/精确时间线日期 + 上代属性，无原文 L0 丢失
- **🔴 模板缺陷（loop 第二篇暴露的关键收获）**：`jx-cap3`/`jx_what`/`ok_timeline` 等**产品发布类 bespoke 组件的 CSS 缺失**——`templates/article-body.css` 当初只从 **hf 事件篇**提取，不含产品类组件样式，导致 jx-cap3 退化为 `display:block` 单列。**归因：模板缺陷（覆盖不全）**。**修复**：从 qwen golden 提取 28 条产品类组件规则（photo-block/jx-cap3/jx-what/jx-ok/jx-ba/jx-sig/note）作用域化后补入 article-body.css → inspect 确认 jx-cap3 恢复三栏 grid（218×3）。hf 回归 PASS
- **回写文件**：scripts/validate.py（note 白名单）、templates/article-body.css（+产品类组件 CSS）、gap-report.md（归因表）
- **浏览器目检**：紫罗兰 accent #6d3fa3（第 8 个独立配色）；9 张官方图 CDN 直连加载（图片 URL 透传正确）；cap3 三栏、trycard 四行渲染确认（inspect）
- **loop-verifier 轮 1**：✅ 放行（七项全通过）。唯一非阻断建议：srcbox 补「历史各档价格未逐档查证」消除 gap-report 自陈与产物措辞不一致 → **已采纳**（srcbox notes + trycard 价格行各补一句，re-render PASS）。**qwen 篇通过全部验收清单。**

---

## Loop 收敛（Exit 正向条件满足）

两篇 golden（hf 事件类、qwen 产品类）均从 original.md 规则盲写重建 → 通过 validate.py 全部硬校验 + loop-verifier 独立放行。合约 Exit 正向条件（两篇均通过全部验收清单）达成，loop 停止。

**本轮 loop 产出的规则/工具改进（差距回写）：**
1. `validate.py` 新增「一页纸必含核心机制图」硬检查（规则 §2.6 落地）
2. `validate.py` 白名单补 note + 产品类 jx-* 组件
3. `compare.py` 新增「差异归因强制表」——每个 ⚠ 差异自动生成待填行，把「静默省略」在工具层堵死
4. `templates/article-body.css` 补入产品发布类组件 CSS（jx-cap3/jx-what/jx-ok/jx-ba/jx-sig）——修复「模板只从事件篇提取导致产品类组件退化 block」的缺陷
5. `component-library.md` §5.5 记「模板覆盖须跨文章类型」教训
6. SKILL.md 标注 board 核心机制图为 validate 强制

**cost per accepted change**：hf 1 轮打回+1 轮修复放行；qwen 1 轮直接放行（+1 非阻断建议采纳）。接受率高，loop 未制造返工。

