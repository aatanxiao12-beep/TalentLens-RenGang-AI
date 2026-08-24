"""python -m src.job --title "Java开发工程师" --jd-file jd.txt [--json]"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from src.job.profiler import parse_job


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="TalentLens 岗位画像：岗位名称 + JD 文本 → JobProfile")
    parser.add_argument("--title", required=True, help="岗位名称")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--jd", help="岗位描述原文")
    source.add_argument("--jd-file", type=Path, help="岗位描述文本文件（UTF-8）")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    args = parser.parse_args(argv)

    if args.jd_file is not None:
        if not args.jd_file.exists():
            print(f"文件不存在: {args.jd_file}", file=sys.stderr)
            return 2
        description = args.jd_file.read_text(encoding="utf-8")
    else:
        description = args.jd or ""

    try:
        profile = parse_job(args.title, description)
    except Exception as exc:
        print(f"处理失败: {exc}", file=sys.stderr)
        return 1

    if args.json:
        print(profile.model_dump_json(indent=2, exclude_none=True))
    else:
        print(profile.model_dump(exclude_none=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
