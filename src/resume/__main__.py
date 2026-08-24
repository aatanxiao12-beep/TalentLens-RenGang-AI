"""python -m src.resume <简历.pdf> [--json] [--no-fill]"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from src.resume.pipeline import parse_resume


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TalentLens 简历解析：PDF/DOCX → CandidateProfile")
    parser.add_argument("file", help="简历路径（.pdf / .docx）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument(
        "--no-fill",
        action="store_true",
        help="只走规则解析，不调用 LLM；此时不收口 unmapped_blocks",
    )
    args = parser.parse_args(argv)

    path = Path(args.file)
    if not path.exists():
        print(f"文件不存在: {path}", file=sys.stderr)
        return 2

    try:
        result = parse_resume(path, fill=not args.no_fill)
    except Exception as exc:
        print(f"处理失败: {exc}", file=sys.stderr)
        return 1

    profile = result.profile
    if args.json:
        print(profile.model_dump_json(indent=2, exclude_none=True))
    else:
        print(profile.model_dump(exclude_none=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
