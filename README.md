# ETF / 股票模拟交易与收益跟踪工具

用模拟资金验证从筛选器选出的 ETF / 股票，在接下来几天 / 几周的真实收益表现。
暗黑极简卡片界面，手机 / 电脑自适应，可直接部署到 Streamlit Community Cloud。

## 文件结构

```
app.py                 页面与交互（六个区块）
config.py              配置加载：Streamlit Secrets > 环境变量 > config.json > 内置默认
config.json            非敏感默认值（初始资金、费用、佣金提示阈值、行情缓存秒数）
quotes.py              行情：腾讯 -> 新浪 -> 东方财富 -> akshare（兜底）
engine.py              订单重放、T+1、费用、持仓、快照口径、极简胜率
store.py               Supabase REST 持久化 + 会话内降级
requirements.txt       云端依赖
.streamlit/config.toml 暗黑主题
supabase_sim.sql       需要执行的建表 SQL
README.md              本说明
```

不含 localhost、本地绝对路径、.bat、本地缓存文件；不读写第一款工具与筛选器的表。

## 依赖安装（本地运行）

```bash
pip install -r requirements.txt
streamlit run app.py
```

依赖：`streamlit>=1.37`、`requests>=2.31`、`akshare>=1.14`（akshare 只是行情兜底，
装不上也不会让页面崩溃，会自动跳过该兜底源）。

## 一、建表（只需一次）

在 Supabase 控制台 → **SQL Editor** → 粘贴 `supabase_sim.sql` 全文 → **Run**。

新建三张独立表：

| 表 | 用途 |
| --- | --- |
| `sim_account` | id、initial_cash、cash、realized_pnl、created_at、updated_at |
| `sim_orders` | id、trade_datetime、trade_date、symbol、name、side、price、qty、fee、tax、amount、note、created_at |
| `sim_snapshots` | id、snap_date(唯一)、total_asset、cash、market_value、total_pnl、total_return_pct、created_at |

现金 / 持仓 / 已实现盈亏全部由 `sim_orders` 按时间顺序重放计算，`sim_account` 只是初始资金
与缓存镜像。撤销订单、一键重置后都会重新重放，不会状态不一致。

## 二、配置密钥

复用第一款工具的 Supabase 密钥方式：**st.secrets 优先，其次环境变量，其次 config.json**。

Streamlit Community Cloud → 应用 → **Settings → Secrets**，填：

```toml
SUPABASE_URL = "https://<项目ID>.supabase.co"
SUPABASE_KEY = "sb_publishable_... 或旧版 anon JWT"
```

也兼容 `SUPABASE_ANON_KEY` 或分组写法：

```toml
[supabase]
url = "https://<项目ID>.supabase.co"
key = "..."
```

本地调试可用环境变量 `SUPABASE_URL` / `SUPABASE_KEY`。
`config.json` 只放非敏感默认值，**不要**把密钥写进去。

未配置或 Supabase 不可用时，页面顶部明确显示「未连接云端，数据仅本次会话有效」，
并在启动日志里输出连接状态，不会让用户误以为已保存。

## 三、部署到 Streamlit Community Cloud

1. 把本目录全部文件推到 GitHub 仓库（含 `.streamlit/config.toml`、`requirements.txt`）。
2. 打开 [share.streamlit.io](https://share.streamlit.io) → **New app** → 选仓库 / 分支 / `app.py`。
3. 在 **Advanced settings / Secrets** 中填入上面的 `SUPABASE_URL` / `SUPABASE_KEY`。
4. 点 **Deploy**。首次启动会安装依赖（akshare 稍慢，约数分钟）。
5. 在应用日志里确认两行：`[启动] 行情源探测: ...` 与 `[启动] 持久化状态: Supabase 已连接 ...`。

## 四、首次使用说明

1. **设置初始资金**：默认 20000 元，在账户总览下方改数字 → 点「应用初始资金」。
2. **输入代码**：在下单卡片填 6 位代码（如 159516 / 512480 / 600000 / 000001 / 300750），
   自动显示名称、最新价、涨跌幅、行情时间、是否交易时段。代码不存在显示「未找到该代码」，
   行情全失败显示「行情获取失败，无法下单」，两种情况都不会写入订单。
3. **模拟下单**：选买入 / 卖出，填 100 整数倍数量，看预计成交金额 / 手续费 / 印花税 /
   预计现金变化，可填备注（如「筛选器：回撤74%/缩量3天/4绿标」）→ 点「模拟下单」→ 立即显示成交回执。
   非交易时段下单会标注「按最新收盘价模拟」并显示行情时间。
4. **次日刷新看收益**：打开页面会自动刷新一次行情并写入 / 覆盖当日快照；也可点「刷新行情」
   或「记录今日快照」。收益跟踪区显示总资产 / 现金 / 市值折线与每日快照列表（最多最近 60 个交易日）。
5. **查看胜率**：全部卖出清仓后，该标的算「完成 1 笔交易」，赚了算成功、没赚算失败，
   底部展示已完成笔数、成功 / 失败次数、胜率% 与已完成交易列表。

需要撤销错误记录：在「交易记录」点该行「撤销」，会自动重算持仓、现金、已实现盈亏并覆盖当日快照。
需要清空重来：点「重置模拟账户」→ 二次确认「确认清空」。

## 五、口径速查

- 数量：必须为 100 的整数倍；卖出不得超过可用数量（当日买入冻结不可卖，下一交易日解冻；卖出回款当日可继续买入）。
- 费用（可在 `config.json` / Secrets / 环境变量配置）：
  ETF 买卖手续费各 6 元、免印花税；股票买卖手续费各 6 元，卖出加印花税 0.05%。
  买入成本含买入手续费；卖出净回款 = 成交价×数量 − 卖出手续费 − 印花税。
  手续费 / 成交金额 > 0.5% 时提示「佣金占比偏高」，不阻止模拟成交。
- 单位成本 = (原持仓总成本 + 成交价×数量 + 买入手续费) / 买入后总数量；卖出后剩余持仓单位成本不变。
- 已实现盈亏 = 卖出净回款 − 卖出数量×卖出前单位成本；清仓后保留。
- 当前浮动盈亏 = 持仓数量 × (现价 − 单位成本)；总资产 = 可用现金 + 持仓市值；
  总收益率 = (总资产 − 初始资金) / 初始资金 × 100%。
- 胜率口径：同一标的从首次买入到全部卖出清仓算完成 1 笔交易；分批买卖合并，
  总投入 = 所有买入金额 + 买入手续费，总回款 = 所有卖出金额 − 卖出手续费 − 印花税，
  净盈亏 > 0 算成功，≤ 0 算失败。未清仓不计入胜率，只显示浮动盈亏。
- 金额、盈亏保留 2 位小数（元）；百分比保留 2 位；ETF / 股票报价保留 3 位小数以匹配真实报价精度。
- 每日快照同一日期唯一，刷新行情时覆盖当日；只有 1 天数据时提示「需要后续交易日刷新后形成收益曲线」。

## 六、行情源与容错

优先腾讯 `qt.gtimg.cn`，其次新浪 `hq.sinajs.cn`、东方财富 `push2`，akshare 兜底；
所有源都拿不到有效名称与价格时拒绝下单。非交易时段用最新收盘价，明确标注行情时间，不冒充实时。
行情刷新时间、快照日期、云端连接状态都显示在页面顶部。

可配置键（`config.json` / 环境变量 / Secrets）：`INITIAL_CASH`、`FEE_BUY_ETF`、`FEE_SELL_ETF`、
`FEE_BUY_STOCK`、`FEE_SELL_STOCK`、`STAMP_TAX_RATE`、`COMMISSION_WARN_RATIO`、`QUOTE_TTL`、
`SUPABASE_URL`、`SUPABASE_KEY`。

## 七、边界

不自动交易、不接券商、不做微信推送、不做买卖点预测、不做新闻情绪、不做主力资金流、
不做复杂技术指标、不做红绿灯、不导出 CSV、不做胜率以外的统计。只是模拟资金的收益验证工具。
