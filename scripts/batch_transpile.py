#!/usr/bin/env python3
"""batch_transpile.py

批量把一个目录下的多个技能转换为 Nanobot skill。

用法：
  python scripts/batch_transpile.py --input-dir /path/to/skills --output /path/to/workspace/skills

说明：
- 默认只识别“包含 SKILL.md 的子目录”
- 每个子目录都会调用 transpile_skill.py 的核心逻辑
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input-dir", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()

    input_dir = Path(args.input_dir).expanduser().resolve()
    output_dir = Path(args.output).expanduser().resolve()

    if not input_dir.exists() or not input_dir.is_dir():
        raise SystemExit(f"input-dir not found: {input_dir}")

    script = Path(__file__).resolve().parent / "transpile_skill.py"

    skills = [p for p in input_dir.iterdir() if p.is_dir() and (p / "SKILL.md").exists()]
    skills.sort(key=lambda p: p.name)

    if not skills:
        raise SystemExit("No skills found (no subdir contains SKILL.md)")

    output_dir.mkdir(parents=True, exist_ok=True)

    for skill in skills:
        print(f"==> {skill.name}")
        subprocess.run(
            [
                "python",
                str(script),
                "--input",
                str(skill),
                "--output",
                str(output_dir),
            ],
            check=True,
        )


if __name__ == "__main__":
    main()
