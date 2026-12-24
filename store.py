# -*- coding: utf-8 -*-
"""持久化：Supabase REST 独立表优先；未配置 / 不可用时降级为本次会话内存。

只操作 sim_account / sim_orders / sim_snapshots 三张新建表，
不读写第一款工具的 etf_state / trade_ledger / account_meta，也不改动它们。
"""
from __future__ import annotations

import datetime as dt
import logging

import requests

from quotes import UA

LOG = logging.getLogger("sim_store")

T_ACCOUNT = "sim_account"
T_ORDERS = "sim_orders"
T_SNAPSHOTS = "sim_snapshots"

_FALLBACK: dict = {}


def _session_bucket() -> dict:
    """优先 st.session_state（真正的「本次会话」），无 Streamlit 时用模块级字典。"""
    try:
        import streamlit as st

        if "sim_fallback_data" not in st.session_state:
            st.session_state["sim_fallback_data"] = {
                "account": {}, "orders": [], "snapshots": [],
            }
        return st.session_state["sim_fallback_data"]
    except Exception:
        return _FALLBACK.setdefault("data", {"account": {}, "orders": [], "snapshots": []})


class SimStore:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.url = str(cfg.get("supabase_url") or "").rstrip("/")
        self.key = str(cfg.get("supabase_key") or "")
        self.initial_cash = float(cfg.get("initial_cash") or 20000.0)
        self.backend = "session"
        self.status = ""
        self._probe()

    # ------------------------------------------------------------------
    def _hdr(self, prefer: str | None = None) -> dict:
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key,
             "Content-Type": "application/json", **UA}
        if prefer:
            h["Prefer"] = prefer
        return h

    def _url(self, table: str) -> str:
        return f"{self.url}/rest/v1/{table}"

    def _probe(self) -> None:
        if not (self.url and self.key):
            self.backend = "session"
            self.status = "未连接云端，数据仅本次会话有效（未配置 SUPABASE_URL / SUPABASE_KEY）"
            LOG.info("[Supabase] %s", self.status)
            print("[Supabase] " + self.status)
            return
        try:
            r = requests.get(self._url(T_ACCOUNT), params={"select": "id", "limit": 1},
                             headers=self._hdr(), timeout=6)
            if r.status_code in (200, 206):
                self.backend = "supabase"
                self.status = f"Supabase 已连接（{self.url}），模拟盘三张独立表可读写"
            else:
                self.status = (f"Supabase 不可写（HTTP {r.status_code}），未连接云端，数据仅本次会话有效；"
                               f"请确认已执行 supabase_sim.sql 且 RLS 已关闭。{r.text[:100]}")
            LOG.info("[Supabase] %s", self.status)
            print("[Supabase] " + self.status)
        except Exception as exc:
            self.status = f"Supabase 探测失败（{str(exc)[:80]}），未连接云端，数据仅本次会话有效"
            LOG.warning("[Supabase] %s", self.status)
            print("[Supabase] " + self.status)

    @property
    def cloud(self) -> bool:
        return self.backend == "supabase"

    # ------------------------------------------------------------------
    def fetch_all(self):
        """返回 (account, orders, snapshots)。account 含 initial_cash / cash / realized_pnl。"""
        if not self.cloud:
            b = _session_bucket()
            acc = dict(b["account"]) or {
                "id": 1, "initial_cash": self.initial_cash,
                "cash": self.initial_cash, "realized_pnl": 0.0,
            }
            return acc, [dict(o) for o in b["orders"]], [dict(s) for s in b["snapshots"]]
        try:
            h = self._hdr()
            ra = requests.get(self._url(T_ACCOUNT), params={"select": "*", "id": "eq.1"},
                              headers=h, timeout=8)
            ra.raise_for_status()
            rows = ra.json() or []
            acc = dict(rows[0]) if rows else {}
            if not acc:
                acc = self._create_account()
            ro = requests.get(self._url(T_ORDERS),
                              params={"select": "*", "order": "trade_datetime.asc"},
                              headers=h, timeout=10)
            ro.raise_for_status()
            rs = requests.get(self._url(T_SNAPSHOTS),
                              params={"select": "*", "order": "snap_date.asc"},
                              headers=h, timeout=10)
            rs.raise_for_status()
            return acc, [dict(x) for x in (ro.json() or [])], [dict(x) for x in (rs.json() or [])]
        except Exception as exc:
            raise RuntimeError(f"云端读取失败：{str(exc)[:120]}") from exc

    def _create_account(self) -> dict:
        body = {"id": 1, "initial_cash": self.initial_cash, "cash": self.initial_cash,
                "realized_pnl": 0.0,
                "updated_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        r = requests.post(self._url(T_ACCOUNT),
                          headers=self._hdr("resolution=merge-duplicates,return=representation"),
                          json=body, timeout=8)
        r.raise_for_status()
        data = r.json()
        return dict(data[0]) if isinstance(data, list) and data else body

    # ------------------------------------------------------------------
    def insert_order(self, order: dict) -> None:
        if not self.cloud:
            _session_bucket()["orders"].append(dict(order))
            return
        r = requests.post(self._url(T_ORDERS),
                          headers=self._hdr("resolution=merge-duplicates,return=minimal"),
                          json=dict(order), timeout=10)
        if r.status_code >= 300:
            raise RuntimeError(f"云端写入订单失败（HTTP {r.status_code}）：{r.text[:120]}")

    def delete_order(self, order_id: str) -> None:
        if not self.cloud:
            b = _session_bucket()
            b["orders"] = [o for o in b["orders"] if str(o.get("id")) != str(order_id)]
            return
        r = requests.delete(self._url(T_ORDERS), params={"id": "eq." + str(order_id)},
                            headers=self._hdr(), timeout=10)
        if r.status_code >= 300:
            raise RuntimeError(f"云端删除订单失败（HTTP {r.status_code}）：{r.text[:120]}")

    def upsert_snapshot(self, row: dict) -> None:
        if not self.cloud:
            b = _session_bucket()
            b["snapshots"] = [s for s in b["snapshots"]
                              if str(s.get("snap_date")) != str(row["snap_date"])]
            b["snapshots"].append(dict(row))
            b["snapshots"].sort(key=lambda x: str(x.get("snap_date")))
            return
        r = requests.post(self._url(T_SNAPSHOTS) + "?on_conflict=snap_date",
                          headers=self._hdr("resolution=merge-duplicates,return=minimal"),
                          json=dict(row), timeout=10)
        if r.status_code >= 300:
            raise RuntimeError(f"云端写入快照失败（HTTP {r.status_code}）：{r.text[:120]}")

    def save_account(self, initial_cash: float, cash: float, realized_pnl: float) -> None:
        if not self.cloud:
            b = _session_bucket()
            b["account"] = {"id": 1, "initial_cash": float(initial_cash),
                            "cash": float(cash), "realized_pnl": float(realized_pnl)}
            return
        body = {"id": 1, "initial_cash": float(initial_cash), "cash": float(cash),
                "realized_pnl": float(realized_pnl),
                "updated_at": dt.datetime.now(dt.timezone.utc).isoformat()}
        r = requests.post(self._url(T_ACCOUNT) + "?on_conflict=id",
                          headers=self._hdr("resolution=merge-duplicates,return=minimal"),
                          json=body, timeout=10)
        if r.status_code >= 300:
            raise RuntimeError(f"云端更新账户失败（HTTP {r.status_code}）：{r.text[:120]}")

    def reset(self, initial_cash: float | None = None) -> None:
        ic = float(initial_cash if initial_cash is not None else self.initial_cash)
        if not self.cloud:
            b = _session_bucket()
            b["orders"], b["snapshots"] = [], []
            b["account"] = {"id": 1, "initial_cash": ic, "cash": ic, "realized_pnl": 0.0}
            return
        h = self._hdr()
        # PostgREST 的 DELETE 必须带过滤条件；neq 一个不可能存在的 id 即清空全表
        for table, flt in ((T_ORDERS, {"id": "neq.__reset_sentinel__"}),
                           (T_SNAPSHOTS, {"snap_date": "neq.1900-01-01"})):
            r = requests.delete(self._url(table), params=flt, headers=h, timeout=10)
            if r.status_code >= 300:
                raise RuntimeError(f"云端清空 {table} 失败（HTTP {r.status_code}）：{r.text[:120]}")
        self.save_account(ic, ic, 0.0)
