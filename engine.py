# -*- coding: utf-8 -*-
"""模拟盘核心口径：订单重放、T+1、费用、持仓、快照、胜率。

所有状态（现金 / 持仓 / 已实现盈亏）都由 sim_orders 按时间顺序重放得到，
sim_account 只作为初始资金与缓存镜像，杜绝状态不一致。
纯 Python，不依赖 Streamlit，便于单独验证。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from quotes import CN_TZ, is_etf, now_cn, today_str


def fees_for(symbol, side, price, qty, cfg) -> tuple[float, float, float]:
    """返回 (手续费, 印花税, 成交金额[不含费])。"""
    etf = is_etf(symbol)
    if side == "buy":
        fee = cfg["fee_buy_etf" if etf else "fee_buy_stock"]
    else:
        fee = cfg["fee_sell_etf" if etf else "fee_sell_stock"]
    amount = round(float(price) * int(qty), 2)
    tax = 0.0 if (etf or side == "buy") else round(amount * float(cfg["stamp_tax_rate"]), 2)
    return float(fee), float(tax), amount


def make_order(symbol, name, side, price, qty, fee, tax, amount, note="") -> dict:
    n = now_cn()
    return {
        "id": str(uuid.uuid4()),
        "trade_datetime": n.isoformat(timespec="seconds"),
        "trade_date": n.strftime("%Y-%m-%d"),
        "symbol": str(symbol),
        "name": str(name or ""),
        "side": side,
        "price": round(float(price), 4),
        "qty": int(qty),
        "fee": float(fee),
        "tax": float(tax),
        "amount": float(amount),
        "note": str(note or ""),
        "created_at": datetime.now(CN_TZ).isoformat(timespec="seconds"),
    }


def order_cash_flow(o) -> float:
    """买入为负现金流，卖出为正（净回款）。"""
    a, fee, tax = float(o.get("amount") or 0), float(o.get("fee") or 0), float(o.get("tax") or 0)
    return -(a + fee) if o.get("side") == "buy" else (a - fee - tax)


def ordered(orders) -> list[dict]:
    return sorted(
        [dict(o) for o in (orders or [])],
        key=lambda x: (str(x.get("trade_datetime") or ""), str(x.get("created_at") or ""),
                       str(x.get("id") or "")),
    )


def replay(orders, cfg, initial_cash: float, today: str | None = None) -> dict:
    """按时间顺序重放订单，返回账户状态。"""
    today = today or today_str()
    cash = float(initial_cash)
    realized = 0.0
    pos: dict = {}

    for o in ordered(orders):
        sym = str(o.get("symbol") or "")
        side = o.get("side")
        qty = int(o.get("qty") or 0)
        amount = float(o.get("amount") or 0)
        fee = float(o.get("fee") or 0)
        tax = float(o.get("tax") or 0)
        d = str(o.get("trade_date") or "")
        if qty <= 0 or not sym:
            continue
        p = pos.get(sym)
        if side == "buy":
            if p is None:
                p = {"symbol": sym, "name": str(o.get("name") or ""), "qty": 0,
                     "total_cost": 0.0, "unit_cost": 0.0, "frozen_qty": 0,
                     "first_buy_date": d, "notes": [], "last_date": d}
                pos[sym] = p
            cash -= amount + fee
            p["qty"] += qty
            p["total_cost"] += amount + fee
            p["unit_cost"] = p["total_cost"] / p["qty"]
            if d == today:
                p["frozen_qty"] += qty
            if d < p["first_buy_date"]:
                p["first_buy_date"] = d
            p["last_date"] = max(p["last_date"], d)
            if o.get("name"):
                p["name"] = str(o["name"])
            if str(o.get("note") or "") and str(o["note"]) not in p["notes"]:
                p["notes"].append(str(o["note"]))
        elif side == "sell":
            if p is None:                    # 撤销订单后的异常流水：忽略，避免负持仓
                continue
            q = min(qty, p["qty"])
            if q <= 0:
                continue
            net = (amount - fee - tax) * (q / qty)
            cost_before = p["unit_cost"]
            realized += net - q * cost_before
            cash += net
            p["qty"] -= q
            p["total_cost"] -= q * cost_before
            if p["qty"] <= 0:
                del pos[sym]
            else:
                p["unit_cost"] = p["total_cost"] / p["qty"]

    for p in pos.values():
        p["available_qty"] = max(0, p["qty"] - p["frozen_qty"])
        p["total_cost"] = round(p["total_cost"], 2)
        p["unit_cost"] = round(p["unit_cost"], 4)
    return {"initial_cash": float(initial_cash), "cash": round(cash, 2),
            "realized_pnl": round(realized, 2), "positions": pos, "today": today}


def position_view(state, quote_map) -> list[dict]:
    """持仓 + 行情 -> 展示数据；行情缺失时价格/市值/浮盈亏为 None，不用成本冒充。"""
    out = []
    for p in state["positions"].values():
        q = (quote_map or {}).get(p["symbol"])
        price = float(q["price"]) if q and q.get("ok") else None
        mv = round(price * p["qty"], 2) if price is not None else None
        pnl = round(price * p["qty"] - p["total_cost"], 2) if price is not None else None
        pnl_pct = (pnl / p["total_cost"] * 100) if (pnl is not None and p["total_cost"] > 0) else None
        out.append({**p, "price": price, "market_value": mv, "float_pnl": pnl,
                    "float_pnl_pct": pnl_pct,
                    "note": " / ".join(p["notes"][-3:]) if p["notes"] else ""})
    return sorted(out, key=lambda x: x["symbol"])


def totals(state, positions_view) -> dict:
    """任一持仓行情缺失 -> 返回 valid=False，禁止写入/覆盖当日快照。"""
    if any(v["market_value"] is None for v in positions_view):
        return {"valid": False}
    mv = round(sum(v["market_value"] for v in positions_view), 2)
    cash = float(state["cash"])
    asset = round(cash + mv, 2)
    ic = float(state["initial_cash"])
    float_pnl = round(mv - sum(v["total_cost"] for v in positions_view), 2)
    return {"valid": True, "total_asset": asset, "cash": cash, "market_value": mv,
            "float_pnl": float_pnl, "realized_pnl": float(state["realized_pnl"]),
            "total_pnl": round(asset - ic, 2),
            "total_return_pct": round((asset - ic) / ic * 100, 2) if ic > 0 else 0.0,
            "initial_cash": ic}


def validate_order(side, qty, quote, state, symbol, cfg) -> tuple[bool, str]:
    """下单前统一校验，返回 (通过, 原因)。"""
    if not quote or not quote.get("ok"):
        return False, (quote or {}).get("reason") or "行情获取失败，无法下单"
    if int(qty) <= 0 or int(qty) % 100 != 0:
        return False, "数量必须为100的整数倍"
    fee, tax, amount = fees_for(symbol, side, quote["price"], qty, cfg)
    if side == "buy":
        if state["cash"] < amount + fee - 1e-9:
            return False, f"现金不足：需要 {amount + fee:.2f} 元，可用 {state['cash']:.2f} 元"
    else:
        p = state["positions"].get(str(symbol))
        avail = p["available_qty"] if p else 0
        if qty > avail:
            return False, f"卖出超过可用持仓：可用 {avail} 份/股（当日买入冻结 {p['frozen_qty'] if p else 0}）"
    return True, ""


def completed_trades(orders, cfg) -> tuple[list[dict], dict]:
    """一笔交易 = 同一标的从首次买入到全部卖出清仓（分批买卖合并成一个完整回合）。"""
    rounds: dict = {}
    done: list[dict] = []

    for o in ordered(orders):
        sym = str(o.get("symbol") or "")
        side = o.get("side")
        qty = int(o.get("qty") or 0)
        d = str(o.get("trade_date") or "")
        note = str(o.get("note") or "")
        amount = float(o.get("amount") or 0)
        fee = float(o.get("fee") or 0)
        tax = float(o.get("tax") or 0)
        if qty <= 0 or not sym:
            continue
        r = rounds.get(sym)
        if side == "buy":
            if r is None:
                r = {"symbol": sym, "name": str(o.get("name") or ""),
                     "first_buy_date": d, "clear_date": "", "qty": 0,
                     "buy_amount": 0.0, "buy_fee": 0.0, "buy_qty": 0,
                     "sell_amount": 0.0, "sell_fee": 0.0, "sell_tax": 0.0,
                     "sell_qty": 0, "notes": []}
                rounds[sym] = r
            r["buy_amount"] += amount
            r["buy_fee"] += fee
            r["buy_qty"] += qty
            r["qty"] += qty
            if o.get("name"):
                r["name"] = str(o["name"])
        elif side == "sell" and r is not None:
            r["sell_amount"] += amount
            r["sell_fee"] += fee
            r["sell_tax"] += tax
            r["sell_qty"] += qty
            r["qty"] -= qty
        else:
            continue
        if note and note not in r["notes"]:
            r["notes"].append(note)
        if r["qty"] <= 0 and r["buy_qty"] > 0:
            invest = r["buy_amount"] + r["buy_fee"]
            proceeds = r["sell_amount"] - r["sell_fee"] - r["sell_tax"]
            net = proceeds - invest
            done.append({
                "symbol": sym, "name": r["name"], "first_buy_date": r["first_buy_date"],
                "clear_date": d,
                "buy_avg": round(invest / r["buy_qty"], 4) if r["buy_qty"] else 0.0,
                "sell_avg": round(proceeds / r["sell_qty"], 4) if r["sell_qty"] else 0.0,
                "net": round(net, 2), "win": net > 0,
                "note": " / ".join(r["notes"][-3:]),
            })
            rounds[sym] = None

    total = len(done)
    win = sum(1 for x in done if x["win"])
    lose = total - win
    summary = {"total": total, "win": win, "lose": lose,
               "rate": round(win / total * 100, 2) if total else 0.0}
    return sorted(done, key=lambda x: (x["clear_date"], x["symbol"])), summary
