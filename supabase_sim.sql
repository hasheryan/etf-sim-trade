-- ===========================================================================
-- 模拟盘专用建表 SQL（在 Supabase SQL Editor 里整段粘贴后 Run，只需执行一次）
-- 只新建 sim_account / sim_orders / sim_snapshots 三张表，
-- 不修改、不复用第一款工具与筛选器的 etf_state / trade_ledger / account_meta。
-- ===========================================================================

-- 1. 模拟账户：初始资金与现金/已实现盈亏的缓存镜像
create table if not exists public.sim_account (
  id            integer      primary key default 1,
  initial_cash  numeric      not null default 20000,
  cash          numeric      not null default 20000,
  realized_pnl  numeric      not null default 0,
  created_at    timestamptz  not null default now(),
  updated_at    timestamptz  not null default now()
);

-- 2. 订单流水：所有持仓 / 现金 / 已实现盈亏均由本表按时间顺序重放计算
create table if not exists public.sim_orders (
  id              text         primary key,
  trade_datetime  timestamptz  not null,
  trade_date      date         not null,
  symbol          text         not null,
  name            text         not null default '',
  side            text         not null check (side in ('buy','sell')),
  price           numeric      not null,
  qty             integer      not null,
  fee             numeric      not null default 0,
  tax             numeric      not null default 0,
  amount          numeric      not null,
  note            text         not null default '',
  created_at      timestamptz  not null default now()
);
create index if not exists sim_orders_trade_datetime_idx on public.sim_orders (trade_datetime);
create index if not exists sim_orders_symbol_idx on public.sim_orders (symbol);

-- 3. 每日快照：同一交易日只保留一条（重复刷新覆盖当日）
create table if not exists public.sim_snapshots (
  id               bigint generated always as identity primary key,
  snap_date        date         not null unique,
  total_asset      numeric      not null,
  cash             numeric      not null,
  market_value     numeric      not null,
  total_pnl        numeric      not null,
  total_return_pct numeric      not null,
  created_at       timestamptz  not null default now()
);
create index if not exists sim_snapshots_snap_date_idx on public.sim_snapshots (snap_date);

-- 个人单用户工具：anon key 只在 Streamlit Cloud 服务端使用，不下发到浏览器。
-- 与第一款工具一致，默认关闭 RLS，保证傻瓜式部署可用。
alter table public.sim_account   disable row level security;
alter table public.sim_orders    disable row level security;
alter table public.sim_snapshots disable row level security;

-- 如需加固（可选）：启用 RLS 并只放开必要的 anon 权限
-- alter table public.sim_account   enable row level security;
-- alter table public.sim_orders    enable row level security;
-- alter table public.sim_snapshots enable row level security;
-- create policy "anon_full_sim_account"   on public.sim_account   for all to anon using (true) with check (true);
-- create policy "anon_full_sim_orders"    on public.sim_orders    for all to anon using (true) with check (true);
-- create policy "anon_full_sim_snapshots" on public.sim_snapshots for all to anon using (true) with check (true);
