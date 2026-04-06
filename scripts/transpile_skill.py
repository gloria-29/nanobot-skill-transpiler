#!/usr/bin/env python3
"""transpile_skill.py

把一个外来 skill（目录或 .skill/.zip）转换为 Nanobot 兼容的 skill 目录。

设计目标：
- **尽量不猜测语义**：只做可验证的结构/字段/文本替换
- 生成一份 TRANSPILE_REPORT.md，明确告诉你哪里需要人工处理

用法：
  python scripts/transpile_skill.py --input /path/to/skill --output /path/to/workspace/skills

输入支持：
- 目录：包含 SKILL.md
- 压缩包：.skill / .zip（内部包含一个 skill 根目录，或直接包含 SKILL.md）

输出：
- <output>/<normalized-name>/SKILL.md
- <output>/<normalized-name>/TRANSPILE_REPORT.md
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

try:
    import yaml
except ModuleNotFoundError:  # 让脚本在“无 PyYAML”的 Nanobot 环境也能跑
    yaml = None


@dataclass
class ReplaceHit:
    src: str
    dst: str
    count: int


FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?)\n---\s*\n(.*)\Z", re.S)


def normalize_name(name: str) -> str:
    name = name.strip().lower()
    name = re.sub(r"[^a-z0-9]+", "-", name)
    name = name.strip("-")
    name = re.sub(r"-+", "-", name)
    if not name:
        raise ValueError("Skill name is empty after normalization")
    if len(name) > 64:
        name = name[:64].rstrip("-")
    return name


def read_text(p: Path) -> str:
    return p.read_text(encoding="utf-8")


def write_text(p: Path, s: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(s, encoding="utf-8")


def extract_skill_to_temp(input_path: Path) -> Path:
    """返回一个临时目录，其中包含 skill 根（有 SKILL.md）。"""
    if input_path.is_dir():
        return input_path

    if not input_path.is_file():
        raise FileNotFoundError(str(input_path))

    suffix = input_path.suffix.lower()
    if suffix not in {".zip", ".skill"}:
        raise ValueError(f"Unsupported input file type: {suffix}")

    tmp = Path(tempfile.mkdtemp(prefix="nanobot_skill_in_"))
    with zipfile.ZipFile(input_path, "r") as z:
        z.extractall(tmp)

    # 尝试定位 SKILL.md
    # 情况 A：tmp/<skill-name>/SKILL.md
    skill_mds = list(tmp.rglob("SKILL.md"))
    if not skill_mds:
        raise ValueError("Archive does not contain SKILL.md")

    # 选最浅层级的一个
    skill_mds.sort(key=lambda p: len(p.parts))
    skill_md = skill_mds[0]
    return skill_md.parent


def load_mappings(mappings_path: Path) -> dict[str, Any]:
    return json.loads(read_text(mappings_path))


def _parse_simple_frontmatter(frontmatter_raw: str) -> dict[str, Any]:
    """无 PyYAML 时的降级解析：只支持简单 key: value + 多行 | / >。"""
    parsed: dict[str, Any] = {}
    current_key: str | None = None
    for raw_line in frontmatter_raw.splitlines():
        line = raw_line.rstrip("\n")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue

        is_indented = line[:1].isspace()
        if is_indented:
            if current_key is None:
                raise ValueError("Invalid YAML: unexpected indentation")
            prev = str(parsed.get(current_key, ""))
            parsed[current_key] = (prev + "\n" + stripped).strip("\n")
            continue

        if ":" not in stripped:
            raise ValueError("Invalid YAML: missing ':'")
        key, value = stripped.split(":", 1)
        key = key.strip()
        value = value.strip()
        if not key:
            raise ValueError("Invalid YAML: empty key")

        if value in {"|", ">"}:
            parsed[key] = ""
            current_key = key
            continue

        # strip quotes
        if (value.startswith('"') and value.endswith('"')) or (value.startswith("'") and value.endswith("'")):
            value = value[1:-1]

        # bool
        if value.lower() in {"true", "false"}:
            parsed[key] = value.lower() == "true"
        else:
            parsed[key] = value
        current_key = key

    return parsed


def split_frontmatter(skill_md_text: str) -> tuple[dict[str, Any], str]:
    m = FRONTMATTER_RE.match(skill_md_text)
    if not m:
        raise ValueError("Invalid SKILL.md frontmatter format")
    frontmatter_raw = m.group(1)
    body = m.group(2)

    if yaml is not None:
        fm = yaml.safe_load(frontmatter_raw)
        if not isinstance(fm, dict):
            raise ValueError("Frontmatter must be a YAML mapping")
        return fm, body

    fm = _parse_simple_frontmatter(frontmatter_raw)
    return fm, body


def dump_frontmatter(fm: dict[str, Any]) -> str:
    """尽量生成 Nanobot quick_validate 能接受的最简单 YAML。"""
    if yaml is not None:
        return yaml.safe_dump(fm, sort_keys=False, allow_unicode=True).strip() + "\n"

    # 无 PyYAML：只输出平铺 key: value（本脚本只需要 name/description/metadata/always）
    lines: list[str] = []
    for k in ("name", "description", "metadata", "always"):
        if k not in fm:
            continue
        v = fm[k]
        if isinstance(v, bool):
            vv = "true" if v else "false"
            lines.append(f"{k}: {vv}")
            continue
        if v is None:
            continue
        s = str(v)
        # 用双引号包起来，避免 JSON 里的冒号/括号破坏 YAML
        s = s.replace('"', '\\"')
        lines.append(f'{k}: "{s}"')
    return "\n".join(lines).strip() + "\n"


def coerce_metadata(fm: dict[str, Any], report_lines: list[str]) -> None:
    """把 metadata 变成 JSON 字符串，并把 openclaw key 迁移到 nanobot key（若需要）。"""
    meta = fm.get("metadata")
    if meta is None:
        return

    meta_obj: dict[str, Any] | None = None

    if isinstance(meta, str):
        meta_str = meta.strip()
        if meta_str:
            try:
                meta_obj = json.loads(meta_str)
            except json.JSONDecodeError:
                report_lines.append("- [WARN] metadata 不是合法 JSON 字符串：已保留原样，请手工修复")
                return
    elif isinstance(meta, dict):
        # 某些生态会把 metadata 当 YAML 对象写进来
        meta_obj = meta
    else:
        report_lines.append(f"- [WARN] metadata 类型不支持（{type(meta).__name__}）：已删除，请手工补齐")
        fm.pop("metadata", None)
        return

    if meta_obj is None:
        fm.pop("metadata", None)
        return

    if "nanobot" not in meta_obj and "openclaw" in meta_obj:
        meta_obj["nanobot"] = meta_obj.get("openclaw")
        report_lines.append("- [OK] metadata: 已把 openclaw key 迁移到 nanobot key")

    fm["metadata"] = json.dumps(meta_obj, ensure_ascii=False)


def apply_replacements(text: str, replacements: list[dict[str, str]]) -> tuple[str, list[ReplaceHit]]:
    hits: list[ReplaceHit] = []
    out = text
    for r in replacements:
        src = r["from"]
        dst = r["to"]
        count = out.count(src)
        if count:
            out = out.replace(src, dst)
            hits.append(ReplaceHit(src=src, dst=dst, count=count))
    return out, hits


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True, help="外来 skill 目录 或 .skill/.zip")
    ap.add_argument("--output", required=True, help="目标 workspace/skills 目录")
    ap.add_argument(
        "--mappings",
        default=str(Path(__file__).resolve().parent.parent / "references" / "tool_mappings.json"),
        help="映射表 JSON 路径",
    )
    args = ap.parse_args()

    input_path = Path(args.input).expanduser().resolve()
    output_dir = Path(args.output).expanduser().resolve()
    mappings_path = Path(args.mappings).expanduser().resolve()

    mappings = load_mappings(mappings_path)
    replacements = mappings.get("replacements", [])
    allowed_keys = set(mappings.get("frontmatter", {}).get("allowed_keys", ["name", "description", "metadata", "always"]))

    skill_root = extract_skill_to_temp(input_path)
    skill_md_path = skill_root / "SKILL.md"
    if not skill_md_path.exists():
        raise FileNotFoundError(str(skill_md_path))

    raw = read_text(skill_md_path)
    fm, body = split_frontmatter(raw)

    report: list[str] = []
    report.append(f"# Transpile Report\n\n输入：`{input_path}`\n")

    # 规范化 name
    src_name = str(fm.get("name") or skill_root.name)
    norm_name = normalize_name(src_name)
    if fm.get("name") != norm_name:
        report.append(f"- [OK] name: `{fm.get('name')}` → `{norm_name}`")
    fm["name"] = norm_name

    # description 补救
    desc = fm.get("description")
    if not isinstance(desc, str) or not desc.strip():
        fm["description"] = f"[MIGRATED] 从外来生态迁移的 {norm_name} 技能（请补齐 description）"
        report.append("- [WARN] description 为空：已填入占位文本，请手工改成可触发的描述")

    # 清理 frontmatter
    dropped = [k for k in list(fm.keys()) if k not in allowed_keys]
    for k in dropped:
        fm.pop(k, None)
    if dropped:
        report.append(f"- [OK] frontmatter: 删除不支持字段：{', '.join(dropped)}")

    # metadata 迁移
    coerce_metadata(fm, report)

    # body 替换
    body2, hits = apply_replacements(body, replacements)
    if hits:
        report.append("\n## 文本替换统计\n")
        for h in hits:
            report.append(f"- `{h.src}` → `{h.dst}` × {h.count}")

    # 标注未解决项
    unresolved_markers = ["(nanobot:", "(recommend:"]
    if any(m in body2 for m in unresolved_markers):
        report.append("\n## 需要人工处理（脚本无法保证）\n")
        report.append("- 文档里出现 `(nanobot:...)` 或 `(recommend:...)` 标记：这代表原技能依赖 Nanobot 不一定原生支持的能力。")
        report.append("- 建议：优先用 MCP 补齐；或把该段落改写成 Nanobot 可执行的替代流程。")

    out_skill_dir = output_dir / norm_name
    if out_skill_dir.exists():
        shutil.rmtree(out_skill_dir)

    out_skill_dir.mkdir(parents=True, exist_ok=True)

    out_skill_md = out_skill_dir / "SKILL.md"
    write_text(out_skill_md, "---\n" + dump_frontmatter(fm) + "---\n\n" + body2.strip() + "\n")

    write_text(out_skill_dir / "TRANSPILE_REPORT.md", "\n".join(report).strip() + "\n")

    # 如果输入是目录，尽量复制 scripts/references/assets（只复制允许的资源目录）
    for d in ("scripts", "references", "assets"):
        src = skill_root / d
        if src.exists() and src.is_dir():
            shutil.copytree(src, out_skill_dir / d)
            report.append(f"- [OK] 复制资源目录：{d}/")

    # 写回补充 report（包含复制目录结果）
    write_text(out_skill_dir / "TRANSPILE_REPORT.md", "\n".join(report).strip() + "\n")

    print(str(out_skill_dir))


if __name__ == "__main__":
    main()
