# -*- coding: utf-8 -*-
"""配置加载：内置默认 < config.json < 环境变量 < Streamlit Secrets。

复用第一款工具 / 筛选器的密钥约定：
  SUPABASE_URL / SUPABASE_KEY（兼容 SUPABASE_ANON_KEY），
  也兼容 Secrets 分组写法 [supabase] url / key。
费用与初始资金同样可配置，但不在界面上新增设置面板。
云端部署不含任何绝对路径 / localhost / 本地缓存文件。
"""
from __future__ import annotations

import json
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent

DEFAULTS = {
    "supabase_url": "https://pavrosqvuhcawklkfyfa.supabase.co",
    "supabase_key": "sb_publishable_O33LV55gBPfstwGDG8zHCw_6vKTJn8D",
    "initial_cash": 20000.0,
    "fee_buy_etf": 6.0,
    "fee_sell_etf": 6.0,
    "fee_buy_stock": 6.0,
    "fee_sell_stock": 6.0,
    "stamp_tax_rate": 0.0005,      # 股票卖出印花税 0.05%
    "commission_warn_ratio": 0.005,  # 手续费 / 成交金额 超过 0.5% 提示佣金占比偏高
    "quote_ttl": 60,               # 行情缓存秒数
}

_KEY_ALIASES = {
    "supabase_url": ("SUPABASE_URL",),
    "supabase_key": ("SUPABASE_KEY", "SUPABASE_ANON_KEY"),
    "initial_cash": ("INITIAL_CASH", "SIM_INITIAL_CASH"),
    "fee_buy_etf": ("FEE_BUY_ETF", "SIM_FEE_BUY_ETF"),
    "fee_sell_etf": ("FEE_SELL_ETF", "SIM_FEE_SELL_ETF"),
    "fee_buy_stock": ("FEE_BUY_STOCK", "SIM_FEE_BUY_STOCK"),
    "fee_sell_stock": ("FEE_SELL_STOCK", "SIM_FEE_SELL_STOCK"),
    "stamp_tax_rate": ("STAMP_TAX_RATE", "SIM_STAMP_TAX_RATE"),
    "commission_warn_ratio": ("COMMISSION_WARN_RATIO",),
    "quote_ttl": ("QUOTE_TTL",),
}

_NUM_KEYS = tuple(k for k in DEFAULTS if k not in ("supabase_url", "supabase_key"))


def _read_json_file() -> dict:
    try:
        p = BASE_DIR / "config.json"
        if p.exists():
            data = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {k: v for k, v in data.items() if k in DEFAULTS and not str(k).startswith("_")}
    except Exception as exc:
        print(f"[配置] config.json 读取失败，忽略：{exc}")
    return {}


def _read_env() -> dict:
    out: dict = {}
    for key, names in _KEY_ALIASES.items():
        for n in names:
            v = os.environ.get(n)
            if v not in (None, ""):
                out[key] = str(v).strip()
                break
    return out


def _read_secrets() -> dict:
    """st.secrets 优先于环境变量与配置文件；缺 secrets 文件时静默跳过。"""
    try:
        import streamlit as st

        sec = st.secrets
    except Exception:
        return {}
    out: dict = {}
    for key, names in _KEY_ALIASES.items():
        for n in names:
            try:
                if n in sec and sec[n]:
                    out[key] = str(sec[n]).strip()
                    break
                if n.lower() in sec and sec[n.lower()]:
                    out[key] = str(sec[n.lower()]).strip()
                    break
            except Exception:
                continue
    # 兼容分组写法：[supabase] url = "..." / key = "..."
    try:
        grp = dict(sec["supabase"])
        if grp.get("url"):
            out["supabase_url"] = str(grp["url"]).strip()
        if grp.get("key"):
            out["supabase_key"] = str(grp["key"]).strip()
        if grp.get("anon_key"):
            out.setdefault("supabase_key", str(grp["anon_key"]).strip())
    except Exception:
        pass
    return out


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    for src in (_read_json_file(), _read_env(), _read_secrets()):
        try:
            cfg.update(src)
        except Exception as exc:
            print(f"[配置] 配置源合并失败（跳过）：{exc}")
    for k in _NUM_KEYS:
        try:
            cfg[k] = float(cfg[k])
        except (TypeError, ValueError):
            cfg[k] = DEFAULTS[k]
    cfg["initial_cash"] = max(0.0, cfg["initial_cash"])
    for k in ("fee_buy_etf", "fee_sell_etf", "fee_buy_stock", "fee_sell_stock",
              "stamp_tax_rate", "commission_warn_ratio"):
        cfg[k] = max(0.0, cfg[k])
    cfg["quote_ttl"] = max(10, int(cfg["quote_ttl"]))
    cfg["supabase_url"] = str(cfg["supabase_url"] or "").strip().rstrip("/")
    cfg["supabase_key"] = str(cfg["supabase_key"] or "").strip()
    return cfg
