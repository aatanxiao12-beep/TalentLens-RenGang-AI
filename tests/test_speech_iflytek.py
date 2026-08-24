"""讯飞听写适配单元测试（不连真实 WebSocket）。"""

from __future__ import annotations

import json

import pytest

from src.speech.asr import AsrError
from src.speech.providers.iflytek_iat import build_auth_url, parse_ws_message


def test_build_auth_url_contains_query() -> None:
    url = build_auth_url(
        "wss://iat-api.xfyun.cn/v2/iat",
        "test_key",
        "test_secret",
    )
    assert url.startswith("wss://iat-api.xfyun.cn/v2/iat?")
    assert "authorization=" in url
    assert "date=" in url
    assert "host=" in url


def test_parse_ws_message_ok() -> None:
    raw = json.dumps(
        {
            "code": 0,
            "data": {
                "status": 2,
                "result": {
                    "ws": [{"cw": [{"w": "你好"}, {"w": "世界"}]}],
                },
            },
        }
    )
    status, text = parse_ws_message(raw)
    assert status == 2
    assert text == "你好世界"


def test_parse_ws_message_error() -> None:
    raw = json.dumps({"code": 10105, "message": "invalid credential"})
    with pytest.raises(AsrError, match="invalid credential"):
        parse_ws_message(raw)
