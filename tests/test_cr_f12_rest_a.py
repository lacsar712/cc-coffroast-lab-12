# -*- coding: utf-8 -*-
"""CR-巴拿马-15 · 静置未满禁止再检色（核心闸）。

失败测甲：静置未满仍写出再检色且色泽列上涨。
收口只看再检色行不改写、拒因停在杯测条、静置仍不足、同窗再检只许单轨。
"""
from __future__ import annotations

import pytest

from db import connect, now_iso
from datetime import datetime, timedelta, timezone


def _iso(delta_minutes: int) -> str:
    moment = datetime.now(timezone.utc).astimezone() + timedelta(minutes=delta_minutes)
    return moment.isoformat(timespec="seconds")


def _count(table: str) -> int:
    with connect() as conn:
        return int(conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"])


def test_rest_insufficient_forbids_recheck_and_no_color_growth(coffroast_env):
    """静置未满：再检色被拒，色泽正式账册零增，拒因落杯测条。"""
    from services import cools_svc, cups_svc

    cool = cools_svc.create_item(
        {
            "cool_no": "COOL-REST-01",
            "batch_no": "BATCH-REST-01",
            "exit_c": 21.5,
            "rest_ready_at": _iso(25),  # 还差 25 分钟才满
        },
        "dispatcher",
    )
    assert cool["rest_ready_at"] == _iso(25) or cool["rest_ready_at"]

    formal_before = _count("cup_color")
    with pytest.raises(ValueError) as excinfo:
        cups_svc.recheck(
            {"batch_no": "BATCH-REST-01", "cup_no": "CUP-RECHK-01", "agtron": 55.0},
            "dispatcher",
        )
    assert "静置未满" in str(excinfo.value)
    assert "禁止再检色" in str(excinfo.value)

    # 色泽正式列绝不因再检而上涨
    assert _count("cup_color") == formal_before

    # 静置仍不足
    state = cools_svc.interval_state("BATCH-REST-01")
    assert state["found"] is True
    assert state["ready"] is False
    assert "未满" in state["state"]
    assert state["can_recheck"] is False

    # 拒因停在杯测条，可被杯测列表读到
    rejections = cups_svc.list_rejections("BATCH-REST-01")
    assert any("静置未满" in row["reason"] for row in rejections)
    bundle = cups_svc.page_bundle()
    assert any("静置未满" in row["reason"] for row in bundle.get("rejections", []))
    assert bundle["summary"]["total"] == formal_before

    # 被拒的再检尝试也不得留下“受理”轨
    assert _count("cup_recheck") >= 1
    accepted = cups_svc.list_accepted("BATCH-REST-01")
    assert accepted == []


def test_rest_full_allows_single_recheck_track(coffroast_env):
    """静置已满：首检受理且只单轨，重复再检被拒；色泽正式零增。"""
    from services import cools_svc, cups_svc

    cools_svc.create_item(
        {
            "cool_no": "COOL-REST-02",
            "batch_no": "BATCH-REST-02",
            "exit_c": 22.0,
            "rest_ready_at": _iso(-30),  # 已满 30 分钟
        },
        "dispatcher",
    )
    formal_before = _count("cup_color")

    first = cups_svc.recheck(
        {"batch_no": "BATCH-REST-02", "cup_no": "CUP-RECHK-02A", "agtron": 60.0},
        "dispatcher",
    )
    assert first["decision"] == "受理"
    assert first["batch_no"] == "BATCH-REST-02"

    # 同窗重复：拒，不叠双份色泽行
    with pytest.raises(ValueError) as excinfo:
        cups_svc.recheck(
            {"batch_no": "BATCH-REST-02", "cup_no": "CUP-RECHK-02B", "agtron": 61.0},
            "dispatcher",
        )
    assert "同窗" in str(excinfo.value)
    assert "已再检" in str(excinfo.value)

    accepted = cups_svc.list_accepted("BATCH-REST-02")
    assert len(accepted) == 1
    assert _count("cup_color") == formal_before


def test_recheck_requires_cool_record(coffroast_env):
    """无出豆冷却记录：再检色直接拒，提示须先落冷却。"""
    from services import cups_svc

    with pytest.raises(ValueError) as excinfo:
        cups_svc.recheck(
            {"batch_no": "BATCH-NO-COOL", "cup_no": "CUP-X", "agtron": 50.0},
            "dispatcher",
        )
    assert "冷却" in str(excinfo.value)
