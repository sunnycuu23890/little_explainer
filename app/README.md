# Explainer Desk

一个很轻的本地前后端：粘贴含链接的新闻摘要，后端复用项目现有的
`ingest → Codex content JSON → render → validate` 流水线，为每个来源生成独立 HTML。

当前实现支持：

- 下载默认 4 并发、完整生成默认 2 并发；
- 生成期间继续提交新链接，每篇独立显示进度和结果；
- 标准/快速两种生成档位；
- 重复链接复用已有 HTML，可显式重新生成；
- 抓取结果先经过 `valid / degraded / invalid` 质量闸门：CAPTCHA、追踪像素和
  无 transcript 视频会标为 `source_invalid`，不完整正文标为 `needs_refetch`；
  两者都不会调用 Codex 生成诊断空页；
- 历史任务和 HTML 在刷新页面、重启服务后继续显示。

## 启动

先确保抓取环境已安装、Codex CLI 已登录：

```bash
cd Input_ingest/pipeline
uv sync
codex login status
```

回到项目根目录：

```bash
python3 app/server.py
```

浏览器打开 <http://127.0.0.1:8765>。

## 运行时文件

- 任务输入、状态与日志：`app/runtime/jobs/<job-id>/`
- 生成的 HTML：`app/runtime/generated/<job-id>/<slug>/index.html`

`app/runtime/` 是运行时产物。服务启动时会自动恢复这里的历史记录；旧的
`queued/running` 记录会标记为“已中断”，不会误报成仍在运行。服务默认只监听本机地址。

## 可选环境变量

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `EXPLANATION_HOST` | `127.0.0.1` | 监听地址 |
| `EXPLANATION_PORT` | `8765` | 监听端口 |
| `EXPLANATION_CODEX_BIN` | 自动寻找 `codex` | Codex CLI 路径 |
| `EXPLANATION_CODEX_MODEL` | `gpt-5.6-sol` | 生成模型；设为空使用 Codex 默认模型 |
| `EXPLANATION_CODEX_REASONING` | `medium` | 生成推理强度；提高会明显增加等待时间 |
| `EXPLANATION_FAST_REASONING` | `low` | 快速模式的推理强度 |
| `EXPLANATION_GENERATION_TIMEOUT` | `1800` | 单步超时秒数 |
| `EXPLANATION_GENERATION_ATTEMPTS` | `3` | 校验失败后的最大生成次数 |
| `EXPLANATION_FAST_ATTEMPTS` | `2` | 快速模式的最大生成次数 |
| `EXPLANATION_DOWNLOAD_CONCURRENCY` | `4` | 同时下载的来源数 |
| `EXPLANATION_GENERATION_CONCURRENCY` | `2` | 同时运行 Codex 的来源数 |
| `JINA_API_KEY` | 空 | 提高 Jina Reader 限额 |
| `JINA_BROWSER_FALLBACK` | `1` | 标准 Jina 候选无效时启用 browser + no-cache |
| `JINA_BROWSER_TIMEOUT` | `75` | Jina browser fallback 超时秒数 |
| `FIRECRAWL_API_KEY` | 空 | 可选的动态网页 fallback 和 YouTube transcript |

## HTTP API

- `POST /api/jobs`：创建任务，参数为 `summary`、可选 `mode=standard|fast`、
  可选 `force_regenerate=true|false`。
- `GET /api/jobs/{id}`：读取单个任务及逐来源状态。
- `GET /api/jobs?limit=50&cursor=...`：读取历史任务、下一页游标和当前并发占用。
