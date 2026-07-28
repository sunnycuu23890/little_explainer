# Loop 合约：explainer-golden-loop（以 golden 为基准迭代 explanation_html skill）

> run 模式每轮开头重读本文件（尤其 Goal / Verify / Exit）。改合约 = 改 loop 行为，随时可改。

## Gate Test 结论
- [1] 会重复（≥每周）：过 —— skill 是长期资产，每篇新文章都要走同一转化流程；优化轮本身也是同构重复（重建→对比→回写）
- [2] 有客观验收：过 —— `scripts/validate.py` 硬校验（exit code）+ `scripts/compare.py` 三维差距报告（可机械核对）+ loop-verifier 验收清单
- [3] AI 能看到反馈：过 —— 脚本输出、golden 文件对、浏览器截图全部本地可见
- [4] 有硬停止：过 —— 每篇最多 3 轮、全 loop 最多 8 轮，见 Exit
- [5] 不可逆动作前有人工闸门：过 —— 无发布/删除类动作；规则文档（transform-rules/component-library/SKILL.md）的**结构性改动**（增删章节、改分级定义）前停下等人确认，字句级修正可直接改
- **结论**：值得做成 Loop

---

## 1. Goal（一句话目标）
用两个 golden 文件对（hf-security-incident-2026-07 事件类、qwen-image-3 产品类）当基准，反复「从 original.md 重建解读版 → 与 golden 对比 → 差距归因回写」，直到重建产物通过全部机器校验且 loop-verifier 按清单放行——产出物是**更准的规则文档 + 模板 + skill**，不是复刻 golden 本身。

## 2. Trigger（什么时候跑）
一次性（本次会话按合约跑通两篇）；此后事件触发：规则文档/模板发生结构性修改后，或新增 golden 参考对时，重跑一轮回归。

## 3. Discover（每轮从哪找活）
1. 读 `middle_process/explainer-golden-loop.STATE.md`：上轮哪篇、哪些差距项未关闭
2. 未开始的 golden 对（顺序：hf → qwen）
3. 上轮 compare.py 报告中标 ⚠ 的差距项与 loop-verifier 打回项

## 4. Act（每轮干什么，有顺序）
1. 按 `SKILL.md` Step 2-3：从 `reference_xiaohu/{slug}/original/original.md` 建原子事实台账（含 §3.5 核验）→ 写 `middle_process/{slug}.content.json`。**规则盲写纪律：只依据规则文档与原文写作，写完前不看 golden 解读版正文**（否则测的是抄写不是规则）
2. `python3 scripts/render.py middle_process/{slug}.content.json output/{slug}/index.html`
3. `python3 scripts/validate.py output/{slug}/index.html middle_process/{slug}.content.json` —— 不过先修到过
4. `python3 scripts/compare.py output/{slug}/index.html reference_xiaohu/{slug}/index.html reference_xiaohu/{slug}/original/original.md > middle_process/{slug}.gap-report.md`
5. 本地 http 服务 + 浏览器截图：产出三视图 vs golden 同位置，并排目检
6. **差距归因**，每条差距记进 STATE 并归为三类：
   - 规则缺陷 → 回写 `middle_process/original-to-explainer-transform-rules.md`（结构性改动先停，见人工闸门）
   - 模板/渲染缺陷 → 回写 `templates/` 或 `scripts/render.py`
   - 内容 JSON 缺陷 → 改 `middle_process/{slug}.content.json`（并自问：规则文档里哪句话本该拦住这个错？拦不住就同时归因到规则）
7. 调 `loop-verifier` subagent 按 Verify 清单对抗式验收

## 5. Verify（闸门 —— 最关键）
- 类型：机器可判定（validate.py exit code、compare.py 报告逐行核对）+ loop-verifier（解释质量与信息分级的主观项）
- 验收清单（loop-verifier 逐项判，默认打回）：
  - [ ] `validate.py` PASS（三视图骨架/恒定区块/漫画 4-5 卡/class 白名单/自包含/L0 keyphrase 全覆盖）
  - [ ] compare.py「关键数字覆盖」：golden 有而产出缺的数字，每一个都有归因记录（确属 golden 站外补充 → 标注即可；属 L0 丢失 → 打回）
  - [ ] compare.py「组件分布」：恒定组件（tldr/stance/srcbox/cm-card/stats/race/nocan/take）Δ=0；条件组件差异有归因
  - [ ] 抽查 3 个 L0 事实：产出中的表述无语义强化/弱化（对照 §3.1 禁令），限定词保留
  - [ ] srcbox「本站说明」逐项列出自绘图/站外补充/推演/口径，非套话
  - [ ] 三视图截图目检：配色非 6 篇已用色、组件间有讲解缓冲、漫画是叙事不是图配文
- **verifier 只判产出与清单，不重写产物**（造者≠检者）

## 6. Persist（记忆）
- STATE 文件：`middle_process/explainer-golden-loop.STATE.md` —— 每轮记：篇目/轮次/validate 结果/差距清单及归因/回写了哪些文件/verifier 判定
- VISION：否（合约本身即高层目标，每轮重读 Goal 即可）

## 7. Exit（什么时候停）
- 正向：两篇 golden 的重建均通过全部验收清单 → 停止修改，输出终版差距报告与规则修订摘要
- 兜底：每篇最多 3 轮，全 loop 最多 8 轮；超轮说明卡在哪，不硬猜
- 硬预算：本次会话内完成；单轮重建（Act 1-5）超 1 小时中断上报
- 人工闸门：规则文档结构性改动（增删章节/改 L0-L2 定义/改 schema required 字段）前停下等人确认；`reference_xiaohu/` golden 文件只读，任何写入都禁止

---

## 引擎（run 模式用哪个）
主 agent 手动 loop —— 一次性、有界（两篇 × ≤3 轮）、机器可验为主；无需定时或 Workflow 并行。

## 反脆弱自检（pre-flight）
- [x] Verify 是客观闸门（validate.py exit code + 逐行差距核对），非"觉得还行"
- [x] 短跑，无需 VISION（Goal 每轮重读）
- [x] 验收由独立 loop-verifier，非造者自评
- [x] Exit 有硬预算（3 轮/篇、8 轮总、单轮时限）
- [x] 有人工读产出节点（截图并排目检 + 终版报告交人审）
- [x] 不可逆动作：无发布/删除；golden 只读；规则结构性改动有人工闸门
