"""从 src/prompts/ 读取 Prompt 正文。不做版本号管理，目录里只放当前在用的文件。"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

_PROMPTS_ROOT = Path(__file__).resolve().parent


@dataclass(frozen=True)
class PromptSpec:
    """一份 Prompt：文件头里的 purpose + 正文 body。"""

    purpose: str
    body: str
    path: Path


def load_prompt(relative: str) -> PromptSpec:
    """relative 如 resume/semantic_filler.md。"""
    path = _PROMPTS_ROOT / relative
    if not path.is_file():
        raise FileNotFoundError(f"找不到 Prompt: {path}")
    raw = path.read_text(encoding="utf-8")
    purpose = ""
    body = raw
    # YAML front matter：文件以 --- 开头时，第一段是元数据，正文在第二段 --- 之后
    if raw.startswith("---"):
        parts = raw.split("---", 2)
        if len(parts) >= 3:
            header, body = parts[1], parts[2]
            for line in header.splitlines():
                if ":" not in line:
                    continue
                key, val = line.split(":", 1)
                if key.strip().lower() == "purpose":
                    purpose = val.strip()
            body = body.lstrip("\n")
    return PromptSpec(purpose=purpose, body=body, path=path)
