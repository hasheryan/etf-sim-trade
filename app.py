# -*- coding: utf-8 -*-
"""ETF / 股票模拟交易与收益跟踪工具 —— Streamlit Community Cloud 版。

自上而下：账户总览 → 下单 → 当前持仓 → 收益跟踪 → 交易记录 → 极简胜率。
状态全部由 sim_orders 重放得到；Supabase 未配置时明确提示"数据仅本次会话有效"。
"""
from __future__ import annotations

import datetime as dt
import html

import streamlit as st

import config
import engine
import quotes
import store

st.set_page_config(page_title="模拟盘 · ETF/股票收益跟踪", page_icon="◈",
                   layout="wide", initial_sidebar_state="collapsed")

CFG = config.load_config()

CSS = """
<style>
:root{
  --bg:#08090C; --panel:#111319; --panel2:#151820; --line:#232833;
  --txt:#EDEFF4; --muted:#767E90; --gold:#E9B44C;
  --up:#f87171; --down:#34d399; --blue:#60a5fa;
}
html,body,[data-testid="stAppViewContainer"]{background:var(--bg)!important;}
.main .block-container{padding:14px 16px 64px;max-width:1280px;}
#MainMenu,footer,header,[data-testid="stToolbar"]{visibility:hidden;height:0;}
div[data-testid="stMarkdownContainer"] p{color:var(--txt);margin:0;}
.stButton>button{background:var(--panel2)!important;color:var(--txt)!important;
  border:1px solid var(--line)!important;border-radius:10px!important;
  font-weight:600!important;min-height:44px!important;transition:.18s ease;width:100%;}
.stButton>button:hover{border-color:var(--gold)!important;color:var(--gold)!important;transform:translateY(-1px);}
div[data-baseweb="input"] input,div[data-baseweb="input"],div[data-baseweb="select"]>div{
  background:var(--panel)!important;color:var(--txt)!important;
  border-color:var(--line)!important;border-radius:10px!important;}
label,[data-testid="stWidgetLabel"] p{color:var(--muted)!important;font-size:12px!important;}
div[data-testid="stRadio"] label{color:var(--txt)!important;}
hr{border-color:var(--line)!important;}
.brand{display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:8px 0 16px;border-bottom:1px solid var(--line);margin-bottom:16px;flex-wrap:wrap;}
.brand-left{display:flex;align-items:baseline;gap:12px;flex-wrap:wrap;}
.mark{color:var(--gold);font-size:19px;letter-spacing:.24em;font-weight:700;}
.title{font-size:20px;font-weight:650;letter-spacing:-.01em;color:var(--txt);}
.mode{color:var(--muted);font-size:11px;letter-spacing:.14em;font-family:ui-monospace,monospace;}
.meta-badges{display:flex;gap:8px;flex-wrap:wrap;}
.meta-badge{font-size:11px;color:var(--muted);border:1px solid var(--line);
  border-radius:999px;padding:5px 11px;white-space:nowrap;background:var(--panel);}
.meta-badge b{color:var(--txt);font-weight:600;font-variant-numeric:tabular-nums;}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;
  padding:16px 18px;margin-bottom:14px;}
.sec{font-size:11px;letter-spacing:.22em;color:var(--muted);text-transform:uppercase;
  margin:22px 0 10px;font-weight:600;}
.sub{font-size:11.5px;color:var(--muted);margin:0 0 12px;line-height:1.7;}
.notice{display:flex;align-items:center;gap:8px;padding:9px 14px;border-radius:11px;
  font-size:12.5px;line-height:1.5;letter-spacing:.01em;margin:0 0 12px;}
.notice.ok{background:rgba(16,185,129,.12);color:#d1fae5;border:1px solid rgba(52,211,153,.35);}
.notice.err{background:rgba(239,68,68,.12);color:#fecaca;border:1px solid rgba(248,113,113,.45);}
.notice.warn{background:rgba(233,180,76,.10);color:#e9c983;border:1px solid rgba(233,180,76,.42);}
.mgrid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin-bottom:14px;}
.mgrid.g3{grid-template-columns:repeat(3,minmax(0,1fr));}
.mcell{background:var(--panel2);border:1px solid var(--line);border-radius:12px;
  padding:12px 14px;min-width:0;}
.mcell .k{font-size:10.5px;color:var(--muted);letter-spacing:.03em;white-space:nowrap;
  overflow:hidden;text-overflow:ellipsis;margin-bottom:6px;}
.mcell .v{font-size:17px;font-weight:650;color:var(--txt);line-height:1.2;
  font-variant-numeric:tabular-nums;overflow-wrap:anywhere;}
.mcell .v small{font-size:11px;color:var(--muted);font-weight:500;margin-left:3px;}
.up{color:var(--up)!important;} .down{color:var(--down)!important;} .gold{color:var(--gold)!important;}
.divider{height:1px;background:var(--line);margin:14px 0;}
.pill{display:inline-block;border-radius:999px;padding:3px 10px;font-size:11px;
  font-weight:700;letter-spacing:.03em;}
.pill.buy{background:rgba(248,113,113,.14);color:#fca5a5;border:1px solid rgba(248,113,113,.42);}
.pill.sell{background:rgba(52,211,153,.14);color:#6ee7b7;border:1px solid rgba(52,211,153,.42);}
.pill.gray{background:rgba(148,163,184,.12);color:#cbd5e1;border:1px solid rgba(148,163,184,.35);}
.pill.gold{background:rgba(233,180,76,.12);color:#e9c983;border:1px solid rgba(233,180,76,.40);}
.qhead{display:flex;align-items:baseline;justify-content:space-between;gap:10px;
  flex-wrap:wrap;margin-bottom:12px;}
.qname{font-size:16px;font-weight:650;color:var(--txt);}
.qcode{font-family:ui-monospace,monospace;font-size:12px;color:var(--muted);margin-left:8px;}
.qprice{font-size:22px;font-weight:700;font-variant-numeric:tabular-nums;}
.qmeta{font-size:11px;color:var(--muted);margin-top:4px;line-height:1.7;}
.kv{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:10px 0;}
.kv .k{font-size:10.5px;color:var(--muted);margin-bottom:4px;}
.kv .v{font-size:14px;font-weight:600;color:var(--txt);font-variant-numeric:tabular-nums;}
.hold{background:linear-gradient(180deg,#111827,#0f172a);
  border:1px solid rgba(148,163,184,.18);border-radius:14px;padding:14px 16px;margin-bottom:12px;}
.hold-top{display:flex;align-items:baseline;justify-content:space-between;gap:10px;
  flex-wrap:wrap;padding-bottom:10px;margin-bottom:11px;
  border-bottom:1px solid rgba(148,163,184,.12);}
.hold-code{font-family:ui-monospace,monospace;font-size:13px;font-weight:700;
  letter-spacing:.06em;color:#e2e8f0;}
.hold-name{font-size:14px;font-weight:600;color:var(--txt);margin-left:9px;}
.hold-note{font-size:11px;color:var(--muted);margin-top:9px;line-height:1.7;overflow-wrap:anywhere;}
.row{display:flex;align-items:center;justify-content:space-between;gap:12px;
  flex-wrap:wrap;background:var(--panel2);border:1px solid var(--line);
  border-radius:12px;padding:11px 14px;margin-bottom:8px;}
.row-main{display:flex;align-items:center;gap:10px;flex-wrap:wrap;min-width:0;}
.row-code{font-family:ui-monospace,monospace;font-size:12.5px;color:#e2e8f0;font-weight:700;}
.row-name{font-size:12.5px;color:var(--txt);}
.row-num{font-size:11.5px;color:var(--muted);font-variant-numeric:tabular-nums;}
.row-num b{color:var(--txt);font-weight:600;}
.row-note{font-size:11px;color:var(--muted);margin-top:5px;overflow-wrap:anywhere;}
.empty{background:var(--panel);border:1px solid var(--line);border-radius:14px;
  padding:24px 20px;text-align:center;color:var(--muted);font-size:12.5px;line-height:1.8;}
.legend{display:flex;gap:16px;flex-wrap:wrap;font-size:11px;color:var(--muted);margin:4px 0 12px;}
.legend i{display:inline-block;width:14px;height:3px;border-radius:2px;vertical-align:middle;margin-right:5px;}
.chart{background:var(--panel2);border:1px solid var(--line);border-radius:14px;
  padding:10px 8px 4px;margin-bottom:12px;}
.chart svg{width:100%;height:auto;display:block;}
.receipt{background:rgba(233,180,76,.07);border:1px solid rgba(233,180,76,.38);
  border-radius:12px;padding:12px 14px;margin-top:12px;font-size:12.5px;line-height:1.9;color:var(--txt);}
.receipt b{color:var(--gold);}
@media (max-width:720px){
  .title{font-size:17px;} .mark{font-size:16px;}
  .main .block-container{padding:12px 10px 48px;}
  .mgrid,.mgrid.g3,.kv{grid-template-columns:repeat(2,minmax(0,1fr));}
  .card,.hold{padding:13px 14px;}
  .mcell .v{font-size:15px;}
}
</style>
"""
st.markdown(CSS, unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# 启动日志 / 单例
# ---------------------------------------------------------------------------
@st.cache_resource
def startup_probe() -> str:
    line = quotes.probe_sources()
    print("[启动] " + line)
    return line


PROBE_LINE = startup_probe()


@st.cache_resource
def get_store():
    s = store.SimStore(CFG)
    print(f"[启动] 持久化状态: {s.status}")
    return s


ST = get_store()


@st.cache_data(ttl=CFG["quote_ttl"], show_spinner=False)
def cached_quote(symbol: str) -> dict:
    return quotes.get_quote(symbol)


# ---------------------------------------------------------------------------
# 小工具
# ---------------------------------------------------------------------------
def esc(v) -> str:
    return html.escape(str(v if v is not None else ""))


def f2(v) -> str:
    return "—" if v is None else f"{float(v):,.2f}"


def f3(v) -> str:
    return "—" if v is None else f"{float(v):.3f}"


def p2(v) -> str:
    return "—" if v is None else f"{float(v):+.2f}%"


def cls(v) -> str:
    try:
        return "up" if float(v) > 0 else "down" if float(v) < 0 else ""
    except (TypeError, ValueError):
        return ""


def flash(kind: str, text: str) -> None:
    st.session_state["flash"] = (kind, text)


def render_flash() -> None:
    x = st.session_state.pop("flash", None)
    if x:
        ico = {"ok": "✓", "err": "✕", "warn": "!"}.get(x[0], "")
        st.markdown(f'<div class="notice {x[0]}"><span>{ico}</span><span>{esc(x[1])}</span></div>',
                    unsafe_allow_html=True)


def mcell(k: str, v: str, klass: str = "", unit: str = "") -> str:
    u = f"<small>{esc(unit)}</small>" if unit else ""
    return (f'<div class="mcell"><div class="k">{esc(k)}</div>'
            f'<div class="v {klass}">{v}{u}</div></div>')


def section(title: str, sub: str = "") -> None:
    st.markdown(f'<div class="sec">{esc(title)}</div>', unsafe_allow_html=True)
    if sub:
        st.markdown(f'<div class="sub">{esc(sub)}</div>', unsafe_allow_html=True)


# ---------------------------------------------------------------------------
# 数据与动作
# ---------------------------------------------------------------------------
def fetch_quote_map(symbols) -> dict:
    cached_quote.clear()
    return {s: quotes.get_quote(s) for s in symbols}


def record_snapshot(state) -> tuple[bool, str]:
    """按当日唯一口径写入/覆盖快照；行情缺失时拒绝写入。"""
    pv = engine.position_view(state, st.session_state.get("quote_map", {}))
    t = engine.totals(state, pv)
    if not t["valid"]:
        return False, "行情获取失败，未记录快照"
    row = {
        "snap_date": quotes.today_str(),
        "total_asset": t["total_asset"], "cash": t["cash"],
        "market_value": t["market_value"], "total_pnl": t["total_pnl"],
        "total_return_pct": t["total_return_pct"],
        "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }
    ST.upsert_snapshot(row)
    ST.save_account(state["initial_cash"], state["cash"], state["realized_pnl"])
    return True, f"已记录/覆盖今日快照 {row['snap_date']}（总资产 {f2(row['total_asset'])} 元）"


def sync_account(state) -> None:
    ST.save_account(state["initial_cash"], state["cash"], state["realized_pnl"])
    record_snapshot(state)


def refresh_map(state) -> dict:
    """强制拉一次全部持仓行情（不走缓存），写入会话并更新刷新时间。"""
    qmap = fetch_quote_map(list(state["positions"].keys()))
    st.session_state["quote_map"] = qmap
    st.session_state["quote_time"] = quotes.now_cn().strftime("%Y-%m-%d %H:%M:%S")
    return qmap


def do_refresh(state, auto: bool = False) -> None:
    qmap = refresh_map(state)
    bad = [s for s, v in qmap.items() if not v.get("ok")]
    ok, msg = record_snapshot(state)
    if bad:
        flash("err", f"行情获取失败：{', '.join(bad)}；" + msg)
    elif ok:
        flash("ok", ("打开页面已自动刷新行情，" if auto else "行情已刷新，") + msg)
    else:
        flash("err", msg)
    st.rerun()


# ---------------------------------------------------------------------------
# 载入状态
# ---------------------------------------------------------------------------
try:
    ACC, ORDERS, SNAPS = ST.fetch_all()
except RuntimeError as exc:
    st.markdown(f'<div class="notice err">✕ {esc(exc)}</div>', unsafe_allow_html=True)
    st.stop()

INITIAL_CASH = float(ACC.get("initial_cash") or CFG["initial_cash"])
STATE = engine.replay(ORDERS, CFG, INITIAL_CASH)
POSITIONS = engine.position_view(STATE, st.session_state.get("quote_map", {}))
TOTALS = engine.totals(STATE, POSITIONS)
TRADES, WIN_SUMMARY = engine.completed_trades(ORDERS, CFG)

if "auto_done" not in st.session_state:
    st.session_state["auto_done"] = True
    do_refresh(STATE, auto=True)

render_flash()

# ---------------------------------------------------------------------------
# 顶部
# ---------------------------------------------------------------------------
qtime = st.session_state.get("quote_time", "未刷新")
snap_date = SNAPS[-1]["snap_date"] if SNAPS else "—"
cloud_txt = "已连接云端（Supabase）" if ST.cloud else "未连接云端，数据仅本次会话有效"
st.markdown(
    f'<div class="brand"><div class="brand-left">'
    f'<span class="mark">◈</span><span class="title">ETF / 股票模拟交易与收益跟踪</span>'
    f'<span class="mode">SIM · CLOUD</span></div>'
    f'<div class="meta-badges">'
    f'<span class="meta-badge">行情刷新时间 <b>{esc(qtime)}</b></span>'
    f'<span class="meta-badge">快照日期 <b>{esc(snap_date)}</b></span>'
    f'<span class="meta-badge">{esc(cloud_txt)}</span>'
    f'</div></div>', unsafe_allow_html=True,
)
if not ST.cloud:
    st.markdown('<div class="notice warn"><span>!</span><span>未连接云端，数据仅本次会话有效；'
                '请配置 SUPABASE_URL / SUPABASE_KEY 并执行 supabase_sim.sql。</span></div>',
                unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# 1. 账户总览
# ---------------------------------------------------------------------------
section("账户总览", "总资产 = 可用现金 + 持仓市值；已实现盈亏 = 已经卖出落袋的赚/亏。金额单位：元。")
if TOTALS.get("valid"):
    cards = [
        mcell("总资产", f2(TOTALS["total_asset"]), "gold"),
        mcell("可用现金", f2(TOTALS["cash"])),
        mcell("持仓市值", f2(TOTALS["market_value"])),
        mcell("累计已实现盈亏", f2(TOTALS["realized_pnl"]), cls(TOTALS["realized_pnl"])),
        mcell("当前浮动盈亏", f2(TOTALS["float_pnl"]), cls(TOTALS["float_pnl"])),
        mcell("总收益率", p2(TOTALS["total_return_pct"]), cls(TOTALS["total_return_pct"])),
        mcell("初始资金", f2(TOTALS["initial_cash"])),
        mcell("数据口径", "按最新行情" if st.session_state.get("quote_time") else "待刷新", "", ""),
    ]
else:
    cards = [
        mcell("总资产", "—", "gold"), mcell("可用现金", f2(STATE["cash"])),
        mcell("持仓市值", "—"), mcell("累计已实现盈亏", f2(STATE["realized_pnl"]), cls(STATE["realized_pnl"])),
        mcell("当前浮动盈亏", "—"), mcell("总收益率", "—"),
        mcell("初始资金", f2(INITIAL_CASH)), mcell("数据口径", "行情获取失败"),
    ]
st.markdown(f'<div class="card"><div class="mgrid">{"".join(cards)}</div></div>', unsafe_allow_html=True)

b1, b2, b3 = st.columns(3)
with b1:
    if st.button("刷新行情", use_container_width=True):
        do_refresh(STATE)
with b2:
    if st.button("记录今日快照", use_container_width=True):
        try:
            ok, msg = record_snapshot(STATE)
            flash("ok" if ok else "err", msg)
        except RuntimeError as exc:
            flash("err", str(exc))
        st.rerun()
with b3:
    if st.button("重置模拟账户", use_container_width=True):
        st.session_state["reset_confirm"] = True

if st.session_state.get("reset_confirm"):
    st.markdown('<div class="notice warn"><span>!</span><span>二次确认：将清空全部订单与快照，'
                '现金恢复为初始资金，不可撤销。</span></div>', unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    with c1:
        if st.button("确认清空", use_container_width=True):
            try:
                ST.reset(INITIAL_CASH)
                st.session_state["reset_confirm"] = False
                st.session_state.pop("receipt", None)
                st.session_state.pop("quote_map", None)
                cached_quote.clear()
                flash("ok", "模拟账户已重置")
            except RuntimeError as exc:
                flash("err", str(exc))
            st.rerun()
    with c2:
        if st.button("取消", use_container_width=True):
            st.session_state["reset_confirm"] = False
            st.rerun()

c1, c2 = st.columns([2, 1])
with c1:
    st.number_input("初始资金（元，可修改）", min_value=0.0, value=float(INITIAL_CASH),
                    step=1000.0, key="init_cash_input")
with c2:
    st.markdown('<div style="height:26px"></div>', unsafe_allow_html=True)
    if st.button("应用初始资金", use_container_width=True):
        new_ic = float(st.session_state["init_cash_input"])
        try:
            st2 = engine.replay(ORDERS, CFG, new_ic)
            ST.save_account(new_ic, st2["cash"], st2["realized_pnl"])
            flash("ok", f"初始资金已改为 {f2(new_ic)} 元，现金与收益率按此重算")
        except RuntimeError as exc:
            flash("err", str(exc))
        st.rerun()

# ---------------------------------------------------------------------------
# 2. 下单
# ---------------------------------------------------------------------------
section("模拟下单", "输入6位代码自动获取名称与最新价；数量必须为100的整数倍；当日买入当日不可卖。")
code = str(st.text_input("6位代码", value="", max_chars=6, key="code_input",
                         placeholder="如 159516 / 512480 / 600000 / 000001 / 300750")).strip()
quote = None
if code:
    quote = cached_quote(code) if len(code) == 6 and code.isdigit() else {"ok": False, "reason": "请输入6位代码"}
    if quote.get("ok"):
        qc = quote
        st.markdown(
            f'<div class="card"><div class="qhead"><div><span class="qname">{esc(qc["name"])}</span>'
            f'<span class="qcode">{esc(code)} · {"ETF" if quotes.is_etf(code) else "股票"}</span></div>'
            f'<div class="qprice {cls(qc["pct"])}">{f3(qc["price"])} '
            f'<span style="font-size:13px">{p2(qc["pct"])}</span></div></div>'
            f'<div class="qmeta">行情时间 {esc(qc["quote_time"])}　｜　行情源 {esc(qc["source"])}　｜　'
            f'{"交易时段 · 实时价" if qc["is_trading"] else "非交易时段 · 按最新收盘价模拟"}</div></div>',
            unsafe_allow_html=True)
        if qc.get("close_price_mode"):
            st.markdown('<div class="notice warn"><span>!</span><span>按最新收盘价模拟，并显示行情时间，非实时成交价。</span></div>',
                        unsafe_allow_html=True)
    else:
        st.markdown(f'<div class="card"><div class="notice err"><span>✕</span>'
                    f'<span>{esc(quote.get("reason"))}，不得写入订单。</span></div></div>',
                    unsafe_allow_html=True)

side_cn = st.radio("方向", ["买入", "卖出"], horizontal=True, key="side_radio")
side = "buy" if side_cn == "买入" else "sell"
qty = int(st.number_input("数量（100的整数倍）", min_value=0, value=100, step=100, key="qty_input"))
note = str(st.text_input("备注（可选）", value="", key="note_input",
                         placeholder="如 筛选器：回撤74% / 缩量3天 / 4绿标"))

fee = tax = amount = 0.0
cash_change = 0.0
if quote and quote.get("ok"):
    fee, tax, amount = engine.fees_for(code, side, quote["price"], qty, CFG)
    cash_change = -(amount + fee) if side == "buy" else (amount - fee - tax)
    st.markdown(
        '<div class="card"><div class="kv">'
        + mcell("预计成交金额", f2(amount), "", "元")
        + mcell("手续费", f2(fee), "", "元")
        + mcell("印花税" + ("（股票卖出）" if side == "sell" else ""), f2(tax), "", "元")
        + mcell("预计现金变化", f"{cash_change:+,.2f}", cls(cash_change), "元")
        + '</div></div>', unsafe_allow_html=True)
    if amount > 0 and fee / amount > CFG["commission_warn_ratio"]:
        st.markdown('<div class="notice warn"><span>!</span><span>佣金占比偏高，仍可模拟成交。</span></div>',
                    unsafe_allow_html=True)
else:
    st.markdown('<div class="card"><div class="kv">' + mcell("预计成交金额", "—")
                + mcell("手续费", "—") + mcell("印花税", "—")
                + mcell("预计现金变化", "—") + '</div></div>', unsafe_allow_html=True)

if st.button("模拟下单", use_container_width=True):
    ok, msg = engine.validate_order(side, qty, quote, STATE, code, CFG)
    if not ok:
        flash("err", msg)
    else:
        try:
            o = engine.make_order(code, quote["name"], side, quote["price"], qty,
                                  fee, tax, amount, note)
            ST.insert_order(o)
            acc2, orders2, _ = ST.fetch_all()
            st2 = engine.replay(orders2, CFG, INITIAL_CASH)
            refresh_map(st2)
            sync_account(st2)
            st.session_state["receipt"] = {
                "name": quote["name"], "symbol": code, "side": side_cn,
                "price": quote["price"], "qty": qty, "amount": amount,
                "fee": fee, "tax": tax, "cash_change": cash_change,
                "time": o["trade_datetime"], "close_mode": quote.get("close_price_mode"),
                "quote_time": quote["quote_time"],
            }
            flash("ok", f"成交回执已生成：{side_cn} {code} {quote['name']} {qty} @ {f3(quote['price'])}")
        except RuntimeError as exc:
            flash("err", str(exc))
    st.rerun()

receipt = st.session_state.get("receipt")
if receipt:
    st.markdown(
        f'<div class="receipt"><b>成交回执</b>　{esc(receipt["time"])}<br>'
        f'{esc(receipt["side"])} {esc(receipt["symbol"])} {esc(receipt["name"])}　'
        f'{receipt["qty"]} × {f3(receipt["price"])}　成交金额 {f2(receipt["amount"])} 元　'
        f'手续费 {f2(receipt["fee"])} 元　印花税 {f2(receipt["tax"])} 元　'
        f'现金变化 {receipt["cash_change"]:+,.2f} 元<br>'
        + ('按最新收盘价模拟（行情时间 ' + esc(receipt["quote_time"]) + '）' if receipt["close_mode"]
           else '交易时段实时行情') + '</div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# 3. 当前持仓
# ---------------------------------------------------------------------------
section("当前持仓", "总持仓 = 可用数量 + 今日买入冻结数量；卖出回款当日可继续买入。")
if not POSITIONS:
    st.markdown('<div class="empty">暂无持仓。用上方代码模拟买入后，这里会显示持仓卡片。</div>',
                unsafe_allow_html=True)
for p in POSITIONS:
    st.markdown(
        f'<div class="hold"><div class="hold-top"><div>'
        f'<span class="hold-code">{esc(p["symbol"])}</span><span class="hold-name">{esc(p["name"])}</span>'
        f'</div><div><span class="pill {"buy" if p["float_pnl"] and p["float_pnl"] > 0 else "sell" if p["float_pnl"] and p["float_pnl"] < 0 else "gray"}">'
        f'浮动盈亏 {f2(p["float_pnl"])} 元 / {p2(p["float_pnl_pct"])}</span></div></div>'
        f'<div class="mgrid">'
        + mcell("总持仓", str(p["qty"]), "", "份/股")
        + mcell("可用数量", str(p["available_qty"]), "", "份/股")
        + mcell("今日买入冻结", str(p["frozen_qty"]), "", "份/股")
        + mcell("成本价", f3(p["unit_cost"]))
        + mcell("现价", f3(p["price"]))
        + mcell("市值", f2(p["market_value"]), "", "元")
        + mcell("浮动盈亏", f2(p["float_pnl"]), cls(p["float_pnl"]), "元")
        + mcell("浮动盈亏%", p2(p["float_pnl_pct"]), cls(p["float_pnl_pct"]))
        + '</div>'
        f'<div class="hold-note">首次买入日期 {esc(p["first_buy_date"])}　｜　'
        f'备注：{esc(p["note"] or "—")}</div></div>', unsafe_allow_html=True)
    with st.expander(f"查看 {p['symbol']} 的模拟买卖记录"):
        rows = [o for o in engine.ordered(ORDERS) if str(o.get("symbol")) == p["symbol"]]
        if not rows:
            st.markdown('<div class="empty">暂无记录</div>', unsafe_allow_html=True)
        for o in reversed(rows):
            st.markdown(
                f'<div class="row"><div class="row-main">'
                f'<span class="pill {"buy" if o["side"] == "buy" else "sell"}">{"买入" if o["side"] == "buy" else "卖出"}</span>'
                f'<span class="row-num">{esc(o["trade_datetime"])}</span>'
                f'<span class="row-num">价格 <b>{f3(o["price"])}</b></span>'
                f'<span class="row-num">数量 <b>{o["qty"]}</b></span>'
                f'<span class="row-num">金额 <b>{f2(o["amount"])}</b></span>'
                f'<span class="row-num">手续费 <b>{f2(o["fee"])}</b> / 印花税 <b>{f2(o["tax"])}</b></span>'
                f'</div></div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# 4. 收益跟踪
# ---------------------------------------------------------------------------
section("收益跟踪", "每日快照同一天只保留一条，刷新行情时覆盖当日；最多展示最近60个交易日。")
recent = SNAPS[-60:]
if len(recent) <= 1:
    st.markdown('<div class="notice warn"><span>!</span><span>需要后续交易日刷新后形成收益曲线。</span></div>',
                unsafe_allow_html=True)
else:
    st.markdown('<div class="legend"><span><i style="background:#E9B44C"></i>总资产</span>'
                '<span><i style="background:#767E90"></i>现金</span>'
                '<span><i style="background:#60a5fa"></i>市值</span></div>', unsafe_allow_html=True)
    W, H, PL, PR, PT, PB = 900, 240, 64, 16, 14, 30
    series = [(float(s["total_asset"]), "#E9B44C") for s in recent]
    cash_s = [(float(s["cash"]), "#767E90") for s in recent]
    mv_s = [(float(s["market_value"]), "#60a5fa") for s in recent]
    vals = [v for v, _ in series + cash_s + mv_s]
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or max(1.0, hi * 0.02)
    lo, hi = lo - span * 0.12, hi + span * 0.12
    n = len(recent)

    def xy(i, v):
        x = PL + i * (W - PL - PR) / max(1, n - 1)
        y = PT + (1 - (v - lo) / (hi - lo)) * (H - PT - PB)
        return round(x, 1), round(y, 1)

    def poly(seq):
        return " ".join(f"{xy(i, v)[0]},{xy(i, v)[1]}" for i, (v, _) in enumerate(seq))

    grid = ""
    for k in range(4):
        v = lo + (hi - lo) * k / 3
        _, y = xy(0, v)
        grid += (f'<line x1="{PL}" y1="{y}" x2="{W - PR}" y2="{y}" stroke="#232833" stroke-width="1"/>'
                 f'<text x="{PL - 8}" y="{y + 4}" fill="#767E90" font-size="10" '
                 f'text-anchor="end">{v:,.0f}</text>')
    idxs = sorted(set([0, n // 2, n - 1]))
    xlabels = "".join(
        f'<text x="{xy(i, lo)[0]}" y="{H - 8}" fill="#767E90" font-size="10" '
        f'text-anchor="{"start" if i == 0 else "end" if i == n - 1 else "middle"}">'
        f'{esc(str(recent[i]["snap_date"])[5:])}</text>' for i in idxs)
    svg = (f'<svg viewBox="0 0 {W} {H}" xmlns="http://www.w3.org/2000/svg">'
           + grid
           + f'<polyline points="{poly(cash_s)}" fill="none" stroke="#767E90" stroke-width="1.6" opacity="0.75"/>'
           + f'<polyline points="{poly(mv_s)}" fill="none" stroke="#60a5fa" stroke-width="1.6" opacity="0.8"/>'
           + f'<polyline points="{poly(series)}" fill="none" stroke="#E9B44C" stroke-width="2.4"/>'
           + xlabels + '</svg>')
    st.markdown(f'<div class="chart">{svg}</div>', unsafe_allow_html=True)

for s in reversed(recent):
    rp = float(s.get("total_return_pct") or 0)
    st.markdown(
        f'<div class="row"><div class="row-main">'
        f'<span class="row-code">{esc(s["snap_date"])}</span>'
        f'<span class="row-num">总资产 <b class="gold">{f2(s["total_asset"])}</b></span>'
        f'<span class="row-num">现金 <b>{f2(s["cash"])}</b></span>'
        f'<span class="row-num">市值 <b>{f2(s["market_value"])}</b></span>'
        f'<span class="row-num">累计收益率 <b class="{cls(rp)}">{p2(rp)}</b></span>'
        f'</div></div>', unsafe_allow_html=True)

# ---------------------------------------------------------------------------
# 5. 交易记录
# ---------------------------------------------------------------------------
section("交易记录", "撤销错误记录后，会重新计算持仓、现金与已实现盈亏，并覆盖当日快照。")
if not ORDERS:
    st.markdown('<div class="empty">暂无交易记录。</div>', unsafe_allow_html=True)
for o in reversed(engine.ordered(ORDERS)):
    c1, c2 = st.columns([9, 1])
    with c1:
        st.markdown(
            f'<div class="row"><div style="width:100%"><div class="row-main">'
            f'<span class="pill {"buy" if o["side"] == "buy" else "sell"}">{"买入" if o["side"] == "buy" else "卖出"}</span>'
            f'<span class="row-code">{esc(o["symbol"])}</span><span class="row-name">{esc(o["name"])}</span>'
            f'<span class="row-num">{esc(o["trade_datetime"])}</span>'
            f'<span class="row-num">价格 <b>{f3(o["price"])}</b></span>'
            f'<span class="row-num">数量 <b>{o["qty"]}</b></span>'
            f'<span class="row-num">手续费 <b>{f2(o["fee"])}</b></span>'
            f'<span class="row-num">印花税 <b>{f2(o["tax"])}</b></span>'
            f'<span class="row-num">金额 <b>{f2(o["amount"])}</b></span>'
            f'</div><div class="row-note">备注：{esc(o.get("note") or "—")}</div></div></div>',
            unsafe_allow_html=True)
    with c2:
        if st.button("撤销", key="del_" + str(o["id"]), use_container_width=True):
            try:
                ST.delete_order(str(o["id"]))
                _, orders2, _ = ST.fetch_all()
                st2 = engine.replay(orders2, CFG, INITIAL_CASH)
                refresh_map(st2)
                sync_account(st2)
                flash("ok", f"已撤销 {o['symbol']} {o['qty']} 的记录并重算")
            except RuntimeError as exc:
                flash("err", str(exc))
            st.rerun()

# ---------------------------------------------------------------------------
# 6. 极简胜率
# ---------------------------------------------------------------------------
section("极简胜率", "同一标的从首次买入到全部卖出清仓，算完成1笔交易；分批买卖合并算，赚了算成功，没赚算失败。未清仓不计入。")
if WIN_SUMMARY["total"] == 0:
    st.markdown('<div class="notice warn"><span>!</span><span>暂无已完成交易，无法计算胜率。</span></div>',
                unsafe_allow_html=True)
else:
    st.markdown('<div class="card"><div class="mgrid">'
        + mcell("已完成交易笔数", str(WIN_SUMMARY["total"]))
        + mcell("成功次数（赚）", str(WIN_SUMMARY["win"]), "up")
        + mcell("失败次数（没赚）", str(WIN_SUMMARY["lose"]), "down")
        + mcell("胜率", f'{WIN_SUMMARY["rate"]:.2f}', "gold", "%")
        + '</div></div>', unsafe_allow_html=True)
for t in TRADES:
    st.markdown(
        f'<div class="row"><div style="width:100%"><div class="row-main">'
        f'<span class="row-code">{esc(t["symbol"])}</span><span class="row-name">{esc(t["name"])}</span>'
        f'<span class="pill {"buy" if t["win"] else "sell"}">{"赚了 · 成功" if t["win"] else "没赚 · 失败"}</span>'
        f'<span class="row-num">首次买入 <b>{esc(t["first_buy_date"])}</b></span>'
        f'<span class="row-num">清仓 <b>{esc(t["clear_date"])}</b></span>'
        f'<span class="row-num">买入均价 <b>{f3(t["buy_avg"])}</b></span>'
        f'<span class="row-num">卖出均价 <b>{f3(t["sell_avg"])}</b></span>'
        f'<span class="row-num">净盈亏 <b class="{cls(t["net"])}">{f2(t["net"])} 元</b></span>'
        f'</div><div class="row-note">备注：{esc(t["note"] or "—")}</div></div></div>', unsafe_allow_html=True)

st.markdown('<div class="sub" style="margin-top:22px">模拟资金验证工具，不接券商、不自动交易、不预测涨跌。'
            f'启动探测：{esc(PROBE_LINE)}</div>', unsafe_allow_html=True)
