# 工具名映射（外来生态 → Nanobot）

## 目的

把外来技能里写死的“工具名/函数名”替换成 Nanobot 更常见、可实现的 tool 名。

> 重要：脚本只做**文本替换**，不保证语义完全等价。凡是涉及权限、路径、安全沙箱、登录态的工具，都需要你人工复查。

## 默认映射（优先覆盖 ClawHub/OpenClaw / AnyGen 常见工具）

| 外来工具名（常见） | Nanobot 候选 | 说明 |
|---|---|---|
| `sandbox_read_file` / `read_file` | `read_file` | Nanobot 内置文件读取 tool（名称以实际运行时为准；若你的 Nanobot 改名了，更新映射 JSON） |
| `sandbox_write_file` / `write_file` | `write_file` | |
| `sandbox_edit_file` / `edit_file` | `edit_file` | |
| `sandbox_exec_command` / `exec` | `exec` | shell 执行；注意 Nanobot 可能启用 sandbox / restrictToWorkspace |
| `search_web` | `web_search` | Nanobot 的内置 web search tool（duckduckgo/brave/tavily 等） |
| `get_web_page_contents` / `web_fetch` | `web_fetch` | Nanobot 的内置 web fetch tool |
| `browser_activate` / `browser_*` | （建议）改成 MCP 浏览器 server | Nanobot 不一定内置浏览器自动化；用 MCP 更稳 |
| `generate_image` | （建议）改成外部服务 + MCP | Nanobot 可能没有同名能力 |

## 你应该怎么用它

1. 先跑 `scripts/transpile_skill.py` 得到初版
2. 打开生成的 `TRANSPILE_REPORT.md` 看哪些没法映射
3. 对于缺口工具：
   - 先看 Nanobot 是否有对应 built-in tools
   - 没有就接 MCP：filesystem / github / browser / google 等

## JSON 映射表

详见：`tool_mappings.json`
