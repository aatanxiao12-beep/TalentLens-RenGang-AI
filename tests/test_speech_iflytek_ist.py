"""讯飞录音文件转写大模型单元测试。"""

from __future__ import annotations

import json

import pytest

from src.speech.asr import AsrError
from src.speech.providers.iflytek_ist import compute_signature, parse_order_result


def test_compute_signature_stable() -> None:
    params = {
        "accessKeyId": "test_key",
        "appId": "app123",
        "dateTime": "2025-09-08T22:58:29+0800",
        "fileName": "speech.wav",
        "fileSize": "1024",
        "language": "autodialect",
        "signatureRandom": "AbCdEfGhIjKlMnOp",
    }
    sig1 = compute_signature("secret", params)
    sig2 = compute_signature("secret", params)
    assert sig1 == sig2
    assert sig1


def test_compute_signature_ignores_empty_and_signature_key() -> None:
    base = {"accessKeyId": "k", "dateTime": "2025-01-01T00:00:00+0800", "orderId": "oid"}
    with_extra = {**base, "signature": "ignored", "empty": ""}
    assert compute_signature("secret", base) == compute_signature("secret", with_extra)


def test_parse_order_result() -> None:
    inner = {
        "st": {
            "rt": [
                {
                    "ws": [
                        {"cw": [{"w": "你好"}]},
                        {"cw": [{"w": "世界"}]},
                    ]
                }
            ]
        }
    }
    order_result = json.dumps({"lattice": [{"json_1best": json.dumps(inner, ensure_ascii=False)}]})
    assert parse_order_result(order_result) == "你好世界"


def test_parse_order_result_falls_back_to_lattice2() -> None:
    inner = {"st": {"rt": [{"ws": [{"cw": [{"w": "备用结果"}]}]}]}}
    order_result = json.dumps(
        {
            "lattice": [],
            "lattice2": [{"json_1best": json.dumps(inner, ensure_ascii=False)}],
        }
    )
    assert parse_order_result(order_result) == "备用结果"


def test_parse_order_result_prefers_lattice() -> None:
    primary = {"st": {"rt": [{"ws": [{"cw": [{"w": "顺滑"}]}]}]}}
    fallback = {"st": {"rt": [{"ws": [{"cw": [{"w": "原始"}]}]}]}}
    order_result = json.dumps(
        {
            "lattice": [{"json_1best": json.dumps(primary, ensure_ascii=False)}],
            "lattice2": [{"json_1best": json.dumps(fallback, ensure_ascii=False)}],
        }
    )
    assert parse_order_result(order_result) == "顺滑"


def test_parse_order_result_empty() -> None:
    assert parse_order_result("") == ""
    assert parse_order_result("{}") == ""


def test_parse_order_result_invalid_json() -> None:
    with pytest.raises(AsrError):
        parse_order_result("not-json")
