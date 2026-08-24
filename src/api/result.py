"""统一返回体，对应 Java 的 Result<T>：code / message / data。"""

from __future__ import annotations

from typing import Generic, Optional, TypeVar

from pydantic import BaseModel

T = TypeVar("T")


class ApiResult(BaseModel, Generic[T]):
    """成功 code=200；失败 code 与 HTTP 状态码一致，data 为 null。"""

    code: int = 200
    message: str = "ok"
    data: Optional[T] = None

    @classmethod
    def ok(cls, data: T | None = None, message: str = "ok") -> ApiResult[T]:
        return cls(code=200, message=message, data=data)
