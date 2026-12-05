# -*- coding: utf-8 -*-
"""CR-巴拿马-15 · 杯测间隔灯 / 冷却间隔条对杯测详情核对。

失败测乙：杯测间隔灯误把不足涂成可再检绿。
冷却间隔条与杯测册必须对不上为零：同一批的灯色、态、可再检位在三处一致。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone


def _iso(delta_minutes: int) -> str:
    moment = datetime.now(timezone.utc).astimezone() + timedelta(minutes=delta_minutes)
    return moment.isoformat(timespec="seconds")


def _bar_for(board, batch_no: str):
    for row in board.get("items", []):
        if row.get("batch_no") == batch_no:
            return row
    raise AssertionError(f"间隔条缺席: {batch_no}")


def test_insufficient_light_is_not_green_and_cup_detail_agrees(coffroast_env):
    from services import cools_svc, cups_svc

    cools_svc.create_item(
        {
            "cool_no": "COOL-LAMP-01",
            "batch_no": "BATCH-LAMP-01",
            "exit_c": 19.0,
            "rest_ready_at": _iso(15),
        },
        "dispatcher",
    )

    state = cools_svc.interval_state("BATCH-LAMP-01")
    assert state["state"] == "静置未满"
    assert state["light"] == "warn"
    assert state["light"] != "ok"  # 不足绝不可涂绿
    assert state["can_recheck"] is False

    bar = _bar_for(cools_svc.interval_board(), "BATCH-LAMP-01")
    assert bar["state"] == "静置未满"
    assert bar["light"] == "warn"
    assert bar["can_recheck"] is False

    detail = cups_svc.interval_detail("BATCH-LAMP-01")
    assert detail["interval"]["state"] == state["state"]
    assert detail["interval"]["light"] == bar["light"]
    assert detail["can_recheck"] is False
    # 拆开不足与已再检：未满时只挂不足轨，已再检轨为空
    assert detail["read_ref"]["insufficient"] >= 1
    assert detail["read_ref"]["already"] == 0
    assert detail["already"] == []


def test_full_light_turns_green_and_detail_reflects_already_rechecked(coffroast_env):
    from services import cools_svc, cups_svc

    cools_svc.create_item(
        {
            "cool_no": "COOL-LAMP-02",
            "batch_no": "BATCH-LAMP-02",
            "exit_c": 23.0,
            "rest_ready_at": _iso(-40),
        },
        "dispatcher",
    )

    state = cools_svc.interval_state("BATCH-LAMP-02")
    assert state["state"] == "静置已满"
    assert state["light"] == "ok"
    assert state["can_recheck"] is True

    bar = _bar_for(cools_svc.interval_board(), "BATCH-LAMP-02")
    assert bar["light"] == "ok"

    detail_before = cups_svc.interval_detail("BATCH-LAMP-02")
    assert detail_before["interval"]["light"] == "ok"
    assert detail_before["can_recheck"] is True

    cups_svc.recheck(
        {"batch_no": "BATCH-LAMP-02", "cup_no": "CUP-LAMP-02", "agtron": 58.0},
        "dispatcher",
    )

    detail_after = cups_svc.interval_detail("BATCH-LAMP-02")
    assert detail_after["read_ref"]["already"] == 1
    assert len(detail_after["already"]) == 1
    assert detail_after["can_recheck"] is False
    assert detail_after["interval"]["state"] == "静置已满"


def test_page_bundle_exposes_interval_rejections(coffroast_env):
    from services import cools_svc, cups_svc

    cools_svc.create_item(
        {
            "cool_no": "COOL-LAMP-03",
            "batch_no": "BATCH-LAMP-03",
            "exit_c": 18.0,
            "rest_ready_at": _iso(10),
        },
        "dispatcher",
    )
    try:
        cups_svc.recheck(
            {"batch_no": "BATCH-LAMP-03", "cup_no": "CUP-LAMP-03", "agtron": 52.0},
            "dispatcher",
        )
    except ValueError:
        pass

    bundle = cups_svc.page_bundle("BATCH-LAMP-03")
    assert bundle["interval"]["state"] == "静置未满"
    assert bundle["can_recheck"] is False
    assert any("静置未满" in r["reason"] for r in bundle["rejections"])
