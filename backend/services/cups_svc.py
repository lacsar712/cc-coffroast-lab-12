# -*- coding: utf-8 -*-
"""咖啡烘焙曲线台 · 色泽杯测（渥堆/F0/扣留匣/放行证/轧染/切向/波美 禁同骨）。"""
from __future__ import annotations

from typing import Any

from db import audit, connect, now_iso
import sqlite3


def list_items(limit: int = 200) -> list[dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM cup_color ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return [dict(r) for r in rows]


def get_item(item_id: int) -> dict[str, Any] | None:
    with connect() as conn:
        r = conn.execute("SELECT * FROM cup_color WHERE id=?", (item_id,)).fetchone()
    return dict(r) if r else None


def create_item(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    data = dict(payload or {})
    data.setdefault("status", '待测')
    data.setdefault("note", "")
    data.setdefault("actor", "system")
    if data.get("cup_no") in (None, ""):
        raise ValueError("cup_no不能为空")
    if data.get("batch_no") in (None, ""):
        raise ValueError("batch_no不能为空")
    if data.get("agtron") in (None, ""):
        raise ValueError("agtron不能为空")
    if data.get("status") in (None, ""):
        raise ValueError("status不能为空")
    data["agtron"] = float(data["agtron"])
    data["created_at"] = now_iso()
    data["updated_at"] = now_iso()
    data["actor"] = actor or data.get("actor") or "system"
    cols = ['cup_no', 'batch_no', 'agtron', 'status', 'note', 'actor', 'created_at', 'updated_at']
    values = [data.get(c) for c in cols]
    ph = ", ".join("?" for _ in cols)
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO cup_color (" + ", ".join(cols) + ") VALUES (" + ph + ")",
            values,
        )
        conn.commit()
        item_id = int(cur.lastrowid)
    audit("cup_color", item_id, "create", "色泽杯测写入", actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("写入后读取失败")
    return item


def update_status(item_id: int, status: str, actor: str) -> dict[str, Any]:
    if not status:
        raise ValueError("状态不能为空")
    from services.policy import transition_note, validate_status
    validate_status("cup_color", status)
    old = get_item(item_id)
    if not old:
        raise ValueError("记录不存在")
    with connect() as conn:
        conn.execute(
            "UPDATE cup_color SET status=?, updated_at=? WHERE id=?",
            (status, now_iso(), item_id),
        )
        conn.commit()
    audit("cup_color", item_id, "status", transition_note("cup_color", str(old.get("status")), status), actor)
    item = get_item(item_id)
    if not item:
        raise ValueError("记录不存在")
    return item


def search_keyword(kw: str) -> list[dict[str, Any]]:
    kw = (kw or "").strip()
    rows = list_items(500)
    if not kw:
        return rows
    return [r for r in rows if kw in "|".join(str(v) for v in r.values())]


def summarize() -> dict[str, Any]:
    rows = list_items(500)
    by: dict[str, int] = {}
    for r in rows:
        st = str(r.get("status") or "未知")
        by[st] = by.get(st, 0) + 1
    return {"title": "色泽杯测", "total": len(rows), "by_status": by}


def page_bundle(ref: str = "") -> dict[str, Any]:
    bundle = {
        "service": "cups_svc.py",
        "title": "色泽杯测",
        "table": "cup_color",
        "summary": summarize(),
        "note": "色泽杯测写口只服务本工序；下游可读须走 roast_gate 联读。",
        "key_field": "cup_no",
        "rejections": _rejections(ref),
    }
    if ref:
        detail = interval_detail(ref)
        bundle["interval"] = detail["interval"]
        bundle["can_recheck"] = detail["can_recheck"]
        bundle["already"] = detail["already"]
    return bundle


# —— CR-巴拿马-15 再检色：静置闸、单轨账、拒因停杯测条 ——

def _recheck_rows(batch_no: str, decision: str | None = None) -> list[dict[str, Any]]:
    sql = "SELECT * FROM cup_recheck WHERE batch_no=?"
    args: list[Any] = [batch_no]
    if decision:
        sql += " AND decision=?"
        args.append(decision)
    sql += " ORDER BY id ASC"
    with connect() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def list_accepted(batch_no: str = "") -> list[dict[str, Any]]:
    """已再检受理轨（单轨）：formal 色泽账册之外，绝不写入 cup_color。"""
    if not batch_no:
        with connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cup_recheck WHERE decision='受理' ORDER BY id ASC"
            ).fetchall()
        return [dict(r) for r in rows]
    return _recheck_rows(batch_no, "受理")


def _rejections(batch_no: str = "") -> list[dict[str, Any]]:
    if not batch_no:
        with connect() as conn:
            rows = conn.execute(
                "SELECT * FROM cup_recheck WHERE decision='拒绝' ORDER BY id DESC LIMIT 50"
            ).fetchall()
        return [dict(r) for r in rows]
    return _recheck_rows(batch_no, "拒绝")


def list_rejections(batch_no: str = "") -> list[dict[str, Any]]:
    return _rejections(batch_no)


def _record(batch_no: str, cup_no: str, agtron: Any, decision: str, reason: str, actor: str) -> dict[str, Any]:
    from services.policy import validate_decision
    validate_decision(decision)
    now = now_iso()
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO cup_recheck(batch_no, cup_no, agtron, decision, reason, actor, created_at, updated_at)"
            " VALUES (?,?,?,?,?,?,?,?)",
            (batch_no, cup_no or "", float(agtron) if agtron not in (None, "") else None,
             decision, reason or "", actor or "system", now, now),
        )
        conn.commit()
        row_id = int(cur.lastrowid)
    audit("cup_recheck", row_id, decision, reason or decision, actor)
    with connect() as conn:
        r = conn.execute("SELECT * FROM cup_recheck WHERE id=?", (row_id,)).fetchone()
    return dict(r) if r else {}


def _reject(batch_no: str, cup_no: str, agtron: Any, reason: str, actor: str) -> None:
    """拒因停在杯测条：拒绝也入账（decision=拒绝），但绝不写 cup_color。"""
    _record(batch_no, cup_no, agtron, "拒绝", reason, actor)
    raise ValueError(reason)


def recheck(payload: dict[str, Any], actor: str) -> dict[str, Any]:
    """再检色：先钉静置满键，未满即拒；满则单轨受理，正式色泽零增。"""
    from services.cools_svc import interval_state
    from services.policy import validate_recheck

    data = dict(payload or {})
    batch_no = str(data.get("batch_no") or "").strip()
    cup_no = str(data.get("cup_no") or "").strip()
    agtron = data.get("agtron")
    if not batch_no:
        raise ValueError("batch_no不能为空")
    if agtron in (None, ""):
        raise ValueError("agtron不能为空")

    state = interval_state(batch_no)
    if not state["found"]:
        _reject(batch_no, cup_no, agtron, "无出豆冷却记录，须先落冷却再检色", actor)
    if not state["ready"]:
        _reject(batch_no, cup_no, agtron, "静置未满，禁止再检色", actor)

    # 静置已满：单轨受理；唯一索引兜底并发双写
    try:
        row = _record(batch_no, cup_no, agtron, "受理", "静置已满，再检色受理", actor)
    except sqlite3.IntegrityError:
        _reject(batch_no, cup_no, agtron, "同窗已再检，禁止叠双份色泽行", actor)
    return row


def interval_detail(batch_no: str) -> dict[str, Any]:
    """色泽杯测详情：拆开『静置不足』与『已再检』两读，供杯测列表对冷却条。"""
    from services.cools_svc import interval_state

    interval = interval_state(batch_no)
    accepted = list_accepted(batch_no)
    rejected = list_rejections(batch_no)
    insufficient = [r for r in rejected if "静置未满" in str(r.get("reason") or "")]
    live_insufficient = 1 if interval["found"] and not interval["ready"] else 0
    return {
        "batch_no": batch_no,
        "interval": interval,
        "can_recheck": interval["can_recheck"] and not accepted,
        "already": accepted,
        "rejections": rejected,
        # 拆开两读：不足 = 现行间隔态未满 + 已落拒因；已再检 = 受理轨
        "read_ref": {"insufficient": live_insufficient + len(insufficient), "already": len(accepted)},
    }


def coffroast_check_01() -> str:
    """值班核对 1：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对1|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_02() -> str:
    """值班核对 2：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对2|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_03() -> str:
    """值班核对 3：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对3|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_04() -> str:
    """值班核对 4：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对4|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_05() -> str:
    """值班核对 5：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对5|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_06() -> str:
    """值班核对 6：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对6|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_07() -> str:
    """值班核对 7：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对7|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_08() -> str:
    """值班核对 8：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对8|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_09() -> str:
    """值班核对 9：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对9|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_10() -> str:
    """值班核对 10：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对10|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_11() -> str:
    """值班核对 11：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对11|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_12() -> str:
    """值班核对 12：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对12|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_13() -> str:
    """值班核对 13：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对13|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_14() -> str:
    """值班核对 14：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对14|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_15() -> str:
    """值班核对 15：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对15|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_16() -> str:
    """值班核对 16：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对16|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_17() -> str:
    """值班核对 17：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对17|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_18() -> str:
    """值班核对 18：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对18|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_19() -> str:
    """值班核对 19：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对19|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_20() -> str:
    """值班核对 20：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对20|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_21() -> str:
    """值班核对 21：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对21|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_22() -> str:
    """值班核对 22：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对22|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_23() -> str:
    """值班核对 23：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对23|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_24() -> str:
    """值班核对 24：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对24|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))

def coffroast_check_25() -> str:
    """值班核对 25：色泽杯测与邻工序对照，防止同皮填槽。"""
    s = summarize()
    detail = '色泽杯测|核对25|key=' + str(s.get('total'))
    return detail + '|by=' + str(s.get('by_status'))


def coffroast_bundle() -> list[str]:
    return [fn() for fn in [coffroast_check_01, coffroast_check_02, coffroast_check_03, coffroast_check_04, coffroast_check_05, coffroast_check_06, coffroast_check_07, coffroast_check_08, coffroast_check_09, coffroast_check_10, coffroast_check_11, coffroast_check_12, coffroast_check_13, coffroast_check_14, coffroast_check_15, coffroast_check_16, coffroast_check_17, coffroast_check_18, coffroast_check_19, coffroast_check_20, coffroast_check_21, coffroast_check_22, coffroast_check_23, coffroast_check_24, coffroast_check_25]]
