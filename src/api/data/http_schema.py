"""HTTP 表结构。MySQL 与 SQLite 共用同一套逻辑表；启动时 CREATE IF NOT EXISTS。

users / auth_sessions 由 src.api.users ORM 维护；解析稿与会话仍是整包 JSON。
"""

from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import SQLAlchemyError

from src.interview.exceptions import InterviewError

_OWNED_TABLES = frozenset(
    {
        "resume_drafts",
        "job_drafts",
        "match_drafts",
        "interview_sessions",
    }
)

_MYSQL_CREATE = {
    "interview_sessions": """
CREATE TABLE IF NOT EXISTS interview_sessions (
  session_id VARCHAR(64) NOT NULL,
  user_id INT NOT NULL,
  status VARCHAR(32) NOT NULL,
  payload JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  updated_at DATETIME(6) NOT NULL,
  PRIMARY KEY (session_id),
  KEY idx_interview_sessions_user_id (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",
    "resume_drafts": """
CREATE TABLE IF NOT EXISTS resume_drafts (
  draft_id VARCHAR(64) NOT NULL,
  user_id INT NOT NULL,
  payload JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  PRIMARY KEY (draft_id),
  KEY idx_resume_drafts_user_id (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",
    "job_drafts": """
CREATE TABLE IF NOT EXISTS job_drafts (
  draft_id VARCHAR(64) NOT NULL,
  user_id INT NOT NULL,
  payload JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  PRIMARY KEY (draft_id),
  KEY idx_job_drafts_user_id (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",
    "match_drafts": """
CREATE TABLE IF NOT EXISTS match_drafts (
  draft_id VARCHAR(64) NOT NULL,
  user_id INT NOT NULL,
  resume_id VARCHAR(64) NOT NULL,
  job_id VARCHAR(64) NOT NULL,
  payload JSON NOT NULL,
  created_at DATETIME(6) NOT NULL,
  PRIMARY KEY (draft_id),
  KEY idx_match_drafts_user_id (user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
""",
}

_SQLITE_CREATE = {
    "interview_sessions": """
CREATE TABLE IF NOT EXISTS interview_sessions (
  session_id TEXT NOT NULL PRIMARY KEY,
  user_id INTEGER NOT NULL,
  status TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
)
""",
    "resume_drafts": """
CREATE TABLE IF NOT EXISTS resume_drafts (
  draft_id TEXT NOT NULL PRIMARY KEY,
  user_id INTEGER NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL
)
""",
    "job_drafts": """
CREATE TABLE IF NOT EXISTS job_drafts (
  draft_id TEXT NOT NULL PRIMARY KEY,
  user_id INTEGER NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL
)
""",
    "match_drafts": """
CREATE TABLE IF NOT EXISTS match_drafts (
  draft_id TEXT NOT NULL PRIMARY KEY,
  user_id INTEGER NOT NULL,
  resume_id TEXT NOT NULL,
  job_id TEXT NOT NULL,
  payload TEXT NOT NULL,
  created_at TEXT NOT NULL
)
""",
}

_SQLITE_INDEXES = {
    "interview_sessions": "idx_interview_sessions_user_id",
    "resume_drafts": "idx_resume_drafts_user_id",
    "job_drafts": "idx_job_drafts_user_id",
    "match_drafts": "idx_match_drafts_user_id",
}


def ensure_http_schema(engine: Engine) -> None:
    """建解析稿与面试会话表；已存在的旧表补上 user_id。"""
    dialect = engine.dialect.name
    try:
        with engine.begin() as conn:
            creates = _MYSQL_CREATE if dialect == "mysql" else _SQLITE_CREATE
            for table in _OWNED_TABLES:
                conn.execute(text(creates[table]))
                if dialect != "mysql":
                    index = _SQLITE_INDEXES[table]
                    conn.execute(
                        text(
                            f"CREATE INDEX IF NOT EXISTS {index} ON {table} (user_id)"
                        )
                    )
            for table in _OWNED_TABLES:
                ensure_user_id_column(conn, table, dialect)
    except SQLAlchemyError as exc:
        label = "MySQL" if dialect == "mysql" else "SQLite"
        raise InterviewError(f"无法初始化 {label} 表: {exc}") from exc


def ensure_user_id_column(conn: Connection, table: str, dialect: str) -> None:
    """旧表没有 user_id 时补列；无主行记 0，登录用户看不见。"""
    if table not in _OWNED_TABLES:
        raise ValueError(f"非法表名: {table}")
    if _column_exists(conn, table, "user_id", dialect):
        _ensure_index(conn, table, f"idx_{table}_user_id", "user_id", dialect)
        return
    if dialect == "mysql":
        conn.execute(
            text(f"ALTER TABLE `{table}` ADD COLUMN user_id INT NOT NULL DEFAULT 0")
        )
    else:
        conn.execute(
            text(f"ALTER TABLE {table} ADD COLUMN user_id INTEGER NOT NULL DEFAULT 0")
        )
    _ensure_index(conn, table, f"idx_{table}_user_id", "user_id", dialect)


def _column_exists(conn: Connection, table: str, column: str, dialect: str) -> bool:
    if dialect == "mysql":
        count = conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.COLUMNS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = :table_name
                  AND COLUMN_NAME = :column_name
                """
            ),
            {"table_name": table, "column_name": column},
        ).scalar()
        return bool(count)
    rows = conn.execute(text(f"PRAGMA table_info({table})")).fetchall()
    return any(str(row[1]) == column for row in rows)


def _ensure_index(
    conn: Connection, table: str, index: str, column: str, dialect: str
) -> None:
    if table not in _OWNED_TABLES:
        raise ValueError(f"非法表名: {table}")
    if dialect == "mysql":
        count = conn.execute(
            text(
                """
                SELECT COUNT(*) FROM information_schema.STATISTICS
                WHERE TABLE_SCHEMA = DATABASE()
                  AND TABLE_NAME = :table_name
                  AND INDEX_NAME = :index_name
                """
            ),
            {"table_name": table, "index_name": index},
        ).scalar()
        if count:
            return
        conn.execute(text(f"CREATE INDEX `{index}` ON `{table}` (`{column}`)"))
        return
    conn.execute(
        text(f"CREATE INDEX IF NOT EXISTS {index} ON {table} ({column})")
    )
