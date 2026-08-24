"""CLI 面试会话 JSON 落盘。默认仓库根目录 data/sessions/{session_id}.json。

只给 python -m src.interview 用。HTTP 网页会话走 MySQL，不写本目录。
只负责读写 InterviewSession，不调用 LLM，也不改图节奏。
超长回答等失败应在写入前抛出，调用方不要把失败态存盘。
"""

from __future__ import annotations

import json
import re
import tempfile
from pathlib import Path

from src.domain.interview import InterviewSession
from src.interview.exceptions import InterviewError, InterviewSessionNotFoundError
from src.utils.logger import get_logger

logger = get_logger("interview.store")

_REPO_ROOT = Path(__file__).resolve().parents[2]
_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def default_sessions_dir() -> Path:
    """仓库内本地面试会话目录。"""
    return _REPO_ROOT / "data" / "sessions"


class SessionStore:
    """按 session_id 读写一份 JSON。directory 可换成临时目录供测试。"""

    def __init__(self, directory: Path | None = None) -> None:
        self.directory = Path(directory) if directory is not None else default_sessions_dir()
        self.directory.mkdir(parents=True, exist_ok=True)

    def path_for(self, session_id: str) -> Path:
        return self.directory / f"{_safe_session_id(session_id)}.json"

    def exists(self, session_id: str) -> bool:
        return self.path_for(session_id).is_file()

    def save(self, session: InterviewSession) -> Path:
        """整份 session 覆盖写入；先写临时文件再替换，避免写到一半损坏。"""
        path = self.path_for(session.session_id)
        # mode=json 把 datetime/枚举收成可 JSON 的值；ensure_ascii=False 保留中文
        payload = json.dumps(session.model_dump(mode="json"), ensure_ascii=False, indent=2)
        # 同目录建临时文件，写完再 replace：崩溃时不会留下半截正式 JSON
        fd, tmp_name = tempfile.mkstemp(prefix=f".{path.stem}.", suffix=".tmp", dir=self.directory)
        tmp_path = Path(tmp_name)
        try:
            with open(fd, "w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.write("\n")
            tmp_path.replace(path)  # 同卷上替换，尽量一次到位
        except Exception:
            tmp_path.unlink(missing_ok=True)  # 失败清掉临时文件，不覆盖旧会话
            raise
        logger.info("session saved id=%s path=%s", session.session_id, path)
        return path

    def load(self, session_id: str) -> InterviewSession:
        """读盘并校验成 InterviewSession。文件不存在则 InterviewSessionNotFoundError。"""
        path = self.path_for(session_id)
        if not path.is_file():
            raise InterviewSessionNotFoundError(f"找不到面试会话: {session_id}")
        try:
            raw = path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError) as exc:
            raise InterviewError(f"面试会话损坏: {session_id}") from exc
        try:
            session = InterviewSession.model_validate(data)
        except Exception as exc:
            raise InterviewError(f"面试会话无法还原: {session_id}") from exc
        return session

    def delete(self, session_id: str) -> None:
        """删除会话文件；不存在则当作已删。"""
        path = self.path_for(session_id)
        path.unlink(missing_ok=True)
        logger.info("session deleted id=%s path=%s", session_id, path)


def save_session(session: InterviewSession, *, directory: Path | None = None) -> Path:
    """写入默认 data/sessions，或指定 directory。"""
    return SessionStore(directory).save(session)


def load_session(session_id: str, *, directory: Path | None = None) -> InterviewSession:
    """从默认 data/sessions 或指定 directory 读取。"""
    return SessionStore(directory).load(session_id)


def _safe_session_id(session_id: str) -> str:
    text = (session_id or "").strip()
    if not _ID_PATTERN.fullmatch(text) or ".." in text:
        raise InterviewError("非法 session_id，无法落盘")
    return text
