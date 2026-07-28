# 网页原文获取 Pipeline（Web Content Ingest）

> 记录日期：2026-07-27
> 已跑通场景：小互解读站存档（Cloudflare 反爬）、qwen.ai 博客（JS SPA）、Hugging Face Blog（服务端渲染）
> 产出示例：`reference_xiaohu/*/index.html`、`reference_xiaohu/*/original/`

## 一、Pipeline 总览

从一个 URL 拿到「内容 + 排版」的完整流程。抓取响应成功不再等于正文
成功；所有正文候选都必须先通过质量闸门：

```
URL
 ├─ probe / adapter：识别 SSR、SPA、仓库、产品、视频
 ├─ 要内容（markdown，含图片/超链接）
 │   ├─ SSR：直抓 HTML → Readability
 │   ├─ 站点原生源：GitHub raw / YouTube transcript
 │   └─ Jina 标准 → Jina browser+no-cache → Firecrawl（可选）
 │       ↓
 │     质量闸门（valid / degraded / invalid）
 │       ├─ valid/degraded → original.md → original-content.html
 │       └─ invalid → 保留诊断产物，但阻止解释生成
│
 └─ 要排版（还原原站视觉效果）
     ├─ 服务端渲染站点：curl 拿 HTML → 注入 <base> → original-page.html
     └─ JS SPA 站点：Jina Reader HTML → 注入 <base> → 剥 <script> → original-page.html
```

每篇来源的标准归档形态（正文三件套 + 来源元数据）：

| 文件 | 内容 | 用途 |
| --- | --- | --- |
| `original.md` | 正文 markdown，保留图片和超链接 | 内容分析、喂给 LLM |
| `original-page.html` | 原站渲染 HTML，视觉排版还原 | 对照原站样式 |
| `original-content.html` | markdown 转的干净 HTML + 极简阅读样式 | 本地阅读 |
| `source-metadata.json` | article / video / github_repository / product_hunt 类型、发现评分与下游必覆盖项 | Middle Process 决定来源画像与固定展示 |
| `evidence.json` | 原文 primary evidence 与后续站外研究的追加合同 | claim → source 可审计绑定的入口 |
| `ingest-report.json` | `content_status`、质量信号、每次抓取尝试、asset ledger、产物状态 | 调度层决定是否允许生成，并支持排障/资产覆盖 |

## 二、工具决策表（按优先级）

| 优先级 | 工具 | 适用场景 | 关键点 |
| --- | --- | --- | --- |
| 1 | **站点原生源** | GitHub README、已有 markdown 源 | 信息损耗最低 |
| 2 | **直抓 + Readability** | SSR 文章 | 复用 probe HTML；Databricks 实测可从 638 KB HTML 提取 13 KB 正文 |
| 3 | **Firecrawl transcript** | YouTube 视频（配置 key 时） | captions 可直接形成 markdown transcript；无字幕时仍会失败 |
| 4 | **Jina Reader**（`r.jina.ai`） | SPA 和通用网页 | 先标准模式；垃圾响应才升级 browser + no-cache |
| 5 | **Firecrawl Scrape** | 通用链仍无效的动态/反爬网页 | 可选付费 fallback，需要 API key；结果同样必须过质量闸门 |
| 6 | **Playwright MCP 浏览器** | 需要交互（点击/滚动加载）的人工排障 | 不在自动 pipeline 内 |
| 不用 | WebFetch 工具 | — | 对 Cloudflare 站直接 403，遇到就换 Jina/curl |

本地 agent-reach skill（`~/.claude/skills/agent-reach/references/web.md`）的推荐与此一致；其提到的 exa / web-reader MCP 本机未配置。

## 三、常用命令

### Jina Reader（主力）

```bash
# 拿 markdown（默认，保留图片/链接）
curl -s "https://r.jina.ai/<完整URL>"

# 拿渲染后的 HTML（SPA 页面的排版存档用这个）
curl -s -H "X-Return-Format: html" "https://r.jina.ai/<完整URL>"

# 指定页面语言（多语言站点，如 qwen.ai 默认给英文）
curl -s -H "X-Locale: zh-CN" "https://r.jina.ai/<完整URL>"

# 标准结果命中 CAPTCHA/追踪像素时才用
curl -s \
  -H "X-Engine: browser" \
  -H "X-No-Cache: true" \
  "https://r.jina.ai/<完整URL>"
```

### curl 直抓（服务端渲染站点）

```bash
curl -sL -m 60 \
  -A "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0 Safari/537.36" \
  "<URL>" -o page.html
```

### 注入 `<base>`（保存的 HTML 必做，否则相对路径资源全挂）

```python
raw = open('page.html', encoding='utf-8').read()
out = raw.replace('<head>', f'<head>\n<base href="<原文URL>">', 1)
open('page.html', 'w', encoding='utf-8').write(out)
```

### SPA 页面剥 script（冻结抓取时的 DOM）

```python
import re
out = re.sub(r'<script\b[^>]*>.*?</script>', '', raw, flags=re.S | re.I)
```

### markdown → 干净 HTML

```bash
# 本机无 pandoc / python-markdown，用 npx marked
npx -y marked -o body.html body.md
# 再套阅读样式模板（max-width 760px、响应式图片、暗色模式），见
# reference_xiaohu/qwen-image-3/original/original-content.html 的 <style> 部分
```

### 验证（每次归档后做）

```bash
# 1) 图片链接抽查
grep -o 'https://[^)" ]*\.\(png\|jpg\|webp\)' original.md | head -3 | \
  while read u; do echo "$(curl -s -o /dev/null -w '%{http_code}' -I -m 15 "$u") $u"; done

# 2) 本地起服务用浏览器截图确认排版（file:// 被 playwright 拦，必须走 http）
python3 -m http.server 8757 &
# playwright navigate → screenshot → kill 服务
```

## 四、已知坑（都踩过）

1. **WebFetch 对 Cloudflare 站点 403** —— 小互解读站直接拒绝，换 Jina Reader 或 curl + 浏览器 UA 就通
2. **SPA 双 body 会打挂整个 Playwright MCP** —— qwen.ai 把文章作为完整 document 注入，页面出现两个 `<body>`，所有 playwright 工具（evaluate/screenshot/network）在快照阶段因 strict mode 报错，无一幸免。解法：根本不用浏览器抓 SPA，直接 Jina Reader
3. **保存的 SPA HTML 本地打开会被自己的 JS 清空** —— SPA 脚本重新执行、重渲染，注入的文章内容消失，只剩站点外壳。解法：剥掉全部 `<script>` 冻结 DOM
4. **Jina Reader 有匿名限流** —— huggingface.co 曾被临时封禁数小时（别人滥用连坐）。解法：换 GitHub raw 或 curl 直抓；急用可注册 Jina API key
5. **多语言站点 Jina 默认返回英文** —— qwen.ai 的中文版要加 `X-Locale: zh-CN` 头；改 URL 加 locale 参数没用（返回空壳）
6. **playwright 偶发导航超时** —— 同一 URL 连续超时三次（服务端 curl 却正常），直接降级 curl，不要反复重试浏览器
7. **非空小响应不代表成功** —— Databricks 曾返回 1×1 广告追踪像素，YouTube
   曾返回 CAPTCHA/Back 页面。`CAPTCHA`、`sign in to confirm`、tracker pixel、
   access denied 是硬失败信号；长度与段落结构用于识别其他空壳。
8. **Firecrawl 不是绕过一切的保证** —— 需要 key，会消耗 credits，且无字幕视频、
   登录墙或更强风控仍可能失败。因此它是候选抓取器，不是质量判定器。

## 五、按站点类型速查

| 站点类型 | 判断方法 | 内容线 | 排版线 |
| --- | --- | --- | --- |
| 静态/服务端渲染 | curl 拿到的 HTML 里有正文 | 直抓 HTML + Readability；无效才走 Jina/Firecrawl | curl + base 注入 |
| JS SPA | curl 只有空壳，正文 0 命中 | Jina Reader（自动渲染） | Jina `X-Return-Format: html` + base + 剥 script |
| GitHub 托管博客 | 页面有 "Update on GitHub" 之类入口 | GitHub raw md | curl 页面 + base 注入 |
| GitHub 仓库 | `github.com/<owner>/<repo>` | 默认分支 README raw；相对图片/链接绝对化 | GitHub SSR 页面 |
| Product Hunt 产品 | `producthunt.com/products/<slug>` | Jina Reader；裁到当前产品主体，剥 Similar Products | SSR 直抓，失败走 Jina |
| YouTube 视频 | `youtu.be` / `youtube.com/watch|shorts|live` | Firecrawl transcript（有 key）→ Jina；必须通过 video 长度/段落门槛 | Jina HTML 仅供排障，不代替 transcript |
| 微信公众号 | — | Exa（Jina 被 CAPTCHA 拦，见 agent-reach web.md） | — |
| 强反爬（Cloudflare） | WebFetch/无 UA curl 403 | Jina Reader 或 curl + 浏览器 UA | 同左 |
