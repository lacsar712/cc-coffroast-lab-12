# -*- coding: utf-8 -*-
"""CR-巴拿马-15 · 双请求抢再检色只许单轨。

争用失败测：同一批两端抢再检色双写。两个线程同窗抢同一批，只许一条受理轨，色泽正式零增。
"""
from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone


def _iso(delta_minutes: int) -> str:
    moment = datetime.now(timezone.utc).astimezone() + timedelta(minutes=delta_minutes)
    return moment.isoformat(timespec="seconds")


def _count(table: str) -> int:
    from db import connect

    with connect() as conn:
        return int(conn.execute(f"SELECT COUNT(*) AS c FROM {table}").fetchone()["c"])


def test_two_concurrent_rechecks_yield_single_track(coffroast_env):
    from services import cools_svc, cups_svc

    cools_svc.create_item(
        {
            "cool_no": "COOL-RACE-01",
            "batch_no": "BATCH-RACE-01",
            "exit_c": 24.0,
            "rest_ready_at": _iso(-50),
        },
        "dispatcher",
    )
    formal_before = _count("cup_color")

    results: list[dict] = []
    errors: list[Exception] = []
    barrier = threading.Barrier(2)

    def worker(idx: int) -> None:
        payload = {
            "batch_no": "BATCH-RACE-01",
            "cup_no": f"CUP-RACE-{idx:02d}",
            "agtron": 57.0 + idx,
        }
        try:
            barrier.wait(timeout=5)
            results.append(cups_svc.recheck(payload, f"dispatcher{idx}"))
        except Exception as exc:  # noqa: BLE001 - 争用路径按拒收计
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in (1, 2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=10)
        assert not t.is_alive(), "争用线程超时"

    accepted = cups_svc.list_accepted("BATCH-RACE-01")
    assert len(accepted) == 1, f"双轨双写: accepted={accepted} results={results}"
    # 一成一拒：恰好一个受理结果，另一个抛拒因
    assert len(results) == 1
    assert len(errors) == 1
    assert _count("cup_color") == formal_before


def test_repeated_sequential_recheck_rejected(coffroast_env):
    from services import cools_svc, cups_svc

    cools_svc.create_item(
        {
            "cool_no": "COOL-RACE-02",
            "batch_no": "BATCH-RACE-02",
            "exit_c": 25.0,
            "rest_ready_at": _iso(-60),
        },
        "dispatcher",
    )
    cups_svc.recheck(
        {"batch_no": "BATCH-RACE-02", "cup_no": "CUP-RACE-02A", "agtron": 59.0},
        "dispatcher",
    )
    try:
        cups_svc.recheck(
            {"batch_no": "BATCH-RACE-02", "cup_no": "CUP-RACE-02B", "agtron": 60.0},
            "dispatcher",
        )
    except ValueError as exc:
        assert "同窗" in str(exc)
    else:
        raise AssertionError("重复再检未被拒")

    assert len(cups_svc.list_accepted("BATCH-RACE-02")) == 1
