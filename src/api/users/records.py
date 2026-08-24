"""对外用户快照。不含密码哈希，不暴露 ORM。"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class UserRecord:
    id: int
    email: str
    nickname: str
    is_active: bool
    created_at: datetime
