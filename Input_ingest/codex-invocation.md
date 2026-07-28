# 可靠调用 Codex 的终局方案（别再掉进超时坑）

> 记录日期：2026-07-23
> 一句话：**不要用 `mcp__codex__codex` MCP 工具，改用 Bash 跑 `codex exec`。**

## 结论先行

| 方式 | 结果 | 用不用 |
| --- | --- | --- |
| `mcp__codex__codex`（MCP 工具） | 静默超时 1800s 被中止 | ❌ 别用 |
| Bash 跑 `codex exec` | 稳定 ~35–40s 出结果 | ✅ 用这个 |
| 封装脚本 `~/.claude/tools/codex-exec.sh` | 同上，包好了参数 | ✅ 首选 |

## 为什么 MCP 工具会一直超时

1. Claude Code 的 codex MCP 配置（`~/.claude.json` → `/mcpServers/codex`）是 `codex mcp-server`，即「把 codex 当 MCP server 启动」
2. 这个 codex server 一收到调用，就加载完整 `~/.codex/config.toml`，**连带把里面一整套嵌套 MCP server 全拉起**：figma（要 OAuth 授权）、node_repl（120s 启动超时）、supabase / playwright（`npx -y ...@latest` 每次重下）等
3. 嵌套启动 + OAuth 授权卡住 → 主调用一直静默 → 到 30 分钟被 harness 强杀

日志特征：`worker quit with fatal: ... Auth(AuthorizationRequired)`

`codex exec` 不阻塞等待这些嵌套 server，所以稳定出结果。

## 怎么用（封装脚本）

脚本：`~/.claude/tools/codex-exec.sh`

```bash
# 只读审核（最常用）
~/.claude/tools/codex-exec.sh "审核当前目录的 X，找出真实缺陷，按严重度排序"

# 允许改文件
~/.claude/tools/codex-exec.sh -w "按这些问题修 core/fetchers.py"

# 长 prompt 从 stdin
echo "很长的多行 prompt..." | ~/.claude/tools/codex-exec.sh -

# 结果同时存文件
~/.claude/tools/codex-exec.sh -o review.md "..."
```

等价的裸命令（脚本内部就是这条）：

```bash
codex exec \
  --sandbox read-only \
  --skip-git-repo-check \
  --model gpt-5.6-sol \
  -c 'mcp_servers={}' \
  "你的 prompt" 2>/dev/null
```

- `-c 'mcp_servers={}'` — 禁掉嵌套 MCP，提速去噪。**确需 codex 侧某个 MCP 工具时才删掉这段**（会慢、可能有 auth 噪音）
- `2>/dev/null` — 滤掉非致命的 stderr 噪音（models manager timeout 之类），只留正文
- 沙箱：`read-only`（默认）/ `-w` workspace-write / `-f` danger-full-access

## 已做的清理

- **关掉 figma 集成**：`~/.codex/config.toml` 里 `[mcp_servers.figma]` 加了 `enabled = false`，OAuth auth 错误噪音已消除（备份在 `~/.codex/config.toml.bak-2026-07-23`）
- 用户不需要 codex 的 figma 集成，故直接禁用

## 前置条件（本机已满足）

- codex CLI 已装：`/opt/homebrew/bin/codex`（0.144.4）
- 已登录：`codex login status` → Logged in using ChatGPT
- 无 `timeout` 命令（macOS 默认没有），需要限时就靠调用方（如 Claude Bash 工具的 timeout 参数）

## 实战验证

用这条路对 `Input_ingest/pipeline/` 做了独立交叉审核：codex 确认了 deep-reasoner 报告里 4 个高危项全部成立，并新发现 1 个缺陷（`core/fetchers.py:48` JSON `code` 字段类型不稳会抛 TypeError）。可用性已证实。
