# Nanobot Skill 规范（迁移必读）

## 目录结构

Nanobot 会在两个位置找 skills：

1. **workspace skills（优先）**：`<workspace>/skills/<skill-name>/SKILL.md`
2. **builtin skills（兜底）**：`nanobot/skills/<skill-name>/SKILL.md`

同名时 workspace 会 **shadow** builtin。

## SKILL.md frontmatter（YAML）

必须字段：

- `name`：必须是 **hyphen-case**（小写/数字/单连字符），且必须与目录名一致
- `description`：不能空；不能包含 TODO；不要用尖括号 `< >`；建议写清楚触发场景

可选字段（谨慎用）：

- `always: true|false`：为 true 时，每次 prompt 都注入 skill body
- `metadata: "{...}"`：JSON 字符串（注意：是字符串，不是 YAML 对象）

Nanobot 会在 `metadata` JSON 里优先读取 `nanobot` key；如果没有，会回退读取旧的 `openclaw` key。

### metadata JSON 推荐结构

```json
{
  "nanobot": {
    "emoji": "🧩",
    "requires": {
      "bins": ["curl"],
      "env": ["GITHUB_TOKEN"]
    }
  }
}
```

- `requires.bins`：`PATH` 中必须存在的可执行文件名（Nanobot 会 `shutil.which` 检查）
- `requires.env`：必须存在的环境变量名

> 迁移技巧：如果外来 skill 写的是依赖 `gh`、`jq`、`node` 等，把它们放进 `requires.bins`。

## 资源目录

skill 根目录只能有：

- `SKILL.md`
- `scripts/`
- `references/`
- `assets/`（可选；本技能默认不需要）

其他文件会导致快速校验失败。

## 重要提醒

- Nanobot 的 skill 本质是“说明书 + 可选脚本”，不是 OpenClaw 那种深度 runtime hook。
- **工具能力缺口优先用 MCP 补**：在 SKILL.md 里写清楚 MCP server 配置与工具名，然后让用户在 `~/.nanobot/config.json` 配好。
