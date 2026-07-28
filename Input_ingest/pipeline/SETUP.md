# Setup — 网页原文获取 Pipeline

> 记录日期：2026-07-23
> 位置：`Input_ingest/pipeline/`
> 原则：能用代码就不用 LLM —— 本 pipeline 零 LLM 参与，全部确定性代码

## 环境前置

| 依赖 | 状态 | 说明 |
| --- | --- | --- |
| macOS + Homebrew | 已有 | — |
| `uv` | 已装（`/opt/homebrew/bin/uv`） | 依赖管理 + 运行器，`brew install uv` 可重装 |
| Python ≥ 3.11 | 已有（本机 3.14.4） | uv 会自动匹配 |

**明确不需要**：node/npx、pandoc、playwright、任何 LLM API key

## 安装

```bash
cd Input_ingest/pipeline
uv sync
```

Python 依赖（uv 自动装，见 `pyproject.toml`）：

- `requests` — HTTP 请求
- `beautifulsoup4` + `lxml` — HTML 解析（仅用于安全场景，page.html 后处理刻意用正则，见坑 2）
- `markdown-it-py` — markdown → 阅读版 HTML（替代 npx marked）
- `readability-lxml` + `markdownify` — Jina 不可用时的正文提取兜底链

## 可选环境变量

```bash
export JINA_API_KEY=jina_xxx   # 匿名被限流时提高额度；不设也能跑
export JINA_BROWSER_FALLBACK=1  # 标准结果 invalid 时强制浏览器渲染，默认 1
export JINA_BROWSER_TIMEOUT=75  # browser fallback 单次超时秒数
export FIRECRAWL_API_KEY=fc-xxx # 可选：动态网页 fallback / YouTube transcript
# export FIRECRAWL_API_URL=https://api.firecrawl.dev/v2/scrape
```

Firecrawl 不设 key 时不会发请求，也不影响其他抓取器。配置后会消耗服务 credits：
视频在 Jina 前优先尝试 transcript，通用网页在免费路径均无效后才使用。

## 运行

```bash
# 单个 URL（自动探测站型、自动匹配 adapter）
uv run ingest.py "https://huggingface.co/blog/security-incident-july-2026"

# 多语言站点指定语言
uv run ingest.py "https://qwen.ai/blog?id=qwen-image-3.0" --locale zh-CN

# 批量（一行一个 URL，# 开头为注释）
uv run ingest.py --batch urls.txt --out ../../reference_xiaohu
```

每个 URL 产出六个文件：

```
<out>/<slug>/
├── original.md            正文 markdown（保留图片/超链接）
├── original-page.html     原站渲染 HTML（base 注入 + 剥 script 冻结 DOM）
├── original-content.html  干净阅读版（内嵌样式，含暗色模式）
├── source-metadata.json   来源类型、发现评分/渠道/栏目/简报、Middle Process 必覆盖项
├── evidence.json          可审计证据包骨架（目标原文为 primary，站外研究按同一合同追加）
└── ingest-report.json     各线方法/字节数/耗时/图片抽查/警告
```

### GitHub / Product Hunt 来源

```bash
# GitHub：自动读取默认分支 README.md，并修复相对图片与链接
uv run ingest.py "https://github.com/Frisher1/ClaudeCode-Workflow-Lab" \
  --score 82 --discovered-via "GitHub Search" --also-in "造" \
  --brief "一份系统梳理 workflow pipeline 与 adversarial budget loop 的实战手册"

# Product Hunt：保留当前产品主体，剥掉 Similar Products 等推荐噪音
uv run ingest.py "https://www.producthunt.com/products/epsilla" \
  --score 80 --discovered-via "Product Hunt" --also-in "造" \
  --brief "一个 API 接入多个 AI agent harness"
```

批量保留 newsletter/搜索清单上下文时使用 manifest。`--manifest` 可直接读取
`Input_ingest/examples/sources-github-producthunt.md` 这种「评分｜来源｜also in｜简报」
Markdown，也支持下面的 JSON/JSONL：

```json
[
  {
    "url": "https://github.com/Frisher1/ClaudeCode-Workflow-Lab",
    "score": 82,
    "source": "GitHub Search",
    "also_in": ["造"],
    "brief": "一份系统梳理 workflow pipeline 与 adversarial budget loop 的实战手册"
  },
  {
    "url": "https://www.producthunt.com/products/epsilla",
    "score": 80,
    "source": "Product Hunt",
    "also_in": ["造"],
    "brief": "一个 API 接入多个 AI agent harness"
  }
]
```

```bash
uv run ingest.py --manifest sources.json --out ingested
```

## 架构与扩展（后续 cover 更多网站看这里）

```
ingest.py            CLI + 编排（probe → 三条产出线 → verify）
core/
  probe.py           站型探测（SSR / SPA / blocked）
  fetchers.py        direct / jina_reader / firecrawl / github_raw 取数器
  content_quality.py valid / degraded / invalid 质量状态机与硬失败信号
  postprocess.py     base 注入、script 剥离、md 渲染
  verify.py          图片抽查、报告生成
adapters/            ★ 扩展点：站点特化逻辑，自动发现注册
  base.py            SiteAdapter 基类（钩子清单看这个文件）
  huggingface_blog.py  示例：markdown 源文件直链
  qwen_blog.py         示例：强制 SPA + 默认中文
  github_repository.py GitHub 仓库：默认分支 README + 相对链接绝对化
  product_hunt.py      Product Hunt：产品主体裁剪 + 推荐噪音剥离
  youtube.py           YouTube：识别视频 ID，要求 transcript 语义正文
```

**新站点接入三步**（不改核心代码）：

1. `adapters/` 下新建 `<site>.py`
2. 定义 `SiteAdapter` 子类：实现 `matches(url)`，按需覆写钩子
   （`source_md_url` / `fetch_headers` / `force_mode` / `default_locale` / `postprocess_md` / `postprocess_html`）
3. 跑 `uv run ingest.py <该站URL>`，检查 `ingest-report.json` 无 warning

大多数常规站点**不需要 adapter**：通用线（probe 自动判 SSR/SPA + Jina 兜底）直接可用。只有遇到这些情况才写 adapter：有更干净的源文件通道、需要特殊请求头/语言、探测不可靠、需要清洗特定 DOM

## fallback 链与质量契约（内容线）

```
adapter.source_md_url（如 GitHub raw）
  → SSR probe HTML + readability
    → 视频且有 key：Firecrawl transcript
      → Jina Reader 标准
        → Jina browser + no-cache
          → 通用网页且有 key：Firecrawl Scrape
            → 选择最高质量候选
```

每个候选都写入 `ingest-report.json.fetch_attempts`，包括方法、耗时、字节数、
错误和质量判定。最终 Markdown 中的图片、代码块、表格和视频另写入
`asset_ledger`（类型、行号、URL/alt/语言/行数），供中间层检查关键资产是否保留。
最终 `content_status` 的合同是：

| 状态 | 含义 | 下游行为 |
| --- | --- | --- |
| `valid` | 正文长度和结构充分，未命中失败信号 | 正常生成 |
| `degraded` | 有实质正文，但完整性偏弱 | CLI 保留产物并告警；App 标为 `needs_refetch`，暂停生成 |
| `invalid` | CAPTCHA、追踪像素、拦截页、空壳或无 transcript | `original.md.ok=false`，CLI 退出 1，App 标为 `source_invalid` 并阻止 Codex |

## 已知坑（代码里都已处理，改代码前必读）

1. **WebFetch/无 UA curl 对 Cloudflare 站 403** → 所有直抓都带浏览器 UA
2. **SPA 双 body 会被 lxml/bs4「纠正」** → page.html 后处理只用正则，禁止用解析器重写（`core/postprocess.py` 顶部注释）
3. **保存的 SPA HTML 被自己的 JS 清空** → 默认剥 `<script>`，`--keep-scripts` 可关
4. **Jina 匿名限流（连坐封禁）** → 识别 AbuseAlleviationError 直接走 fallback，不做无谓重试
5. **多语言站 Jina 默认英文** → `--locale` / adapter `default_locale` 加 `X-Locale` 头
6. **playwright 对 SPA 页面全线挂** → pipeline 根本不依赖本地浏览器
7. **HTTP 200 / 非空 markdown 仍可能是失败页** → 所有候选必须经过
   `content_quality.py`；禁止用单一 300 字节门槛代替语义硬信号
8. **YouTube 页面 HTML 不是视频原文** → source_type 必须是 `video`，没有
   transcript/章节正文就标 `invalid`

## 验证记录

三站型 E2E（2026-07-23，全绿）：

| URL | 站型 | 内容线 | 排版线 | 结果 |
| --- | --- | --- | --- | --- |
| qwen.ai/blog?id=qwen-image-3.0 | SPA（adapter 强制） | jina_reader (zh-CN) | jina_reader_html | ✓ |
| huggingface.co/blog/security-incident-july-2026 | SSR（adapter 强制） | github_raw | direct | ✓ |
| best.xiaohu.ai/article/linear-loops/ | SSR（探测） | jina_reader | direct | ✓ |

边界/健壮性测试（全过）：路径穿越 slug（`../ESCAPE` → 净化为 `escape/`，不逃逸 out_root）、
空 batch 文件（警告 + exit 2）、slug 冲突去重（`intro` / `intro-2`）、坏 adapter 文件
（跳过 + 警告 + 记入报告，不拖垮抓取）、adapter 钩子抛异常（`_safe_hook` 捕获降级 + 记警告）。

2026-07-27 新增回归：Databricks SSR 正文优先 Readability、1×1 tracker 硬失败、
YouTube CAPTCHA 硬失败、Firecrawl transcript 优先、正常结构化文章、GitHub/Product
Hunt 兼容，以及 App 在生成前阻断 `source_invalid`。

## 加固记录（2026-07-23，两轮审核-修复循环）

经 deep-reasoner + codex exec 两轮对抗式交叉审核，修复了以下缺陷（详见代码注释）：

- **健壮性**：批量循环单 URL 崩溃不再中断整批；adapter 自动发现/实例化/`matches`/所有钩子全程异常隔离
- **安全**：`sanitize_slug()` 净化 slug 与 `--slug`，杜绝 `..` 目录穿越
- **正确性**：Jina 错误体 `code` 字段类型容错（防 TypeError）；`blocked` 大小写；非文本 content-type 拒绝；编码优先从 Content-Type 头解析 charset（不靠 requests 的 latin-1 默认）；`base` 注入与 `strip_scripts` 顺序（先剥 script 再注 base）；frontmatter 正则收紧且支持 CRLF；title/base href 做 HTML 转义
- **可用性**：Jina 4xx（非 429）快速失败不空转重试；readability 兜到空壳标 `degraded`；图片抽查 HEAD 失败回退 GET 复核；slug 冲突自动追加序号

> 复审工具用 `~/.claude/tools/codex-exec.sh`（Bash 跑 codex exec），**不要用 codex MCP 工具**（会静默超时，详见 `../codex-invocation.md`）。
