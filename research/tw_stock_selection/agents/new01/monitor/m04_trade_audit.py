#!/usr/bin/env python3
"""MON-37：逐筆抽查 NEW-01 選中格 trades_main（直接對原始 cb_daily 等價列，不用任何面板）。python3 -I -B m04_trade_audit.py
輸出 stdout（tee -a m04_out.txt）、m04_trade_checks.csv。"""
import glob, math
import numpy as np, pandas as pd
RS = '/home/user/-/research/tw_stock_selection'; N01 = RS + '/agents/new01'
d = pd.concat([pd.read_csv(f, dtype={'cb_id': str}) for f in sorted(glob.glob(RS + '/raw/ext_cb/cb_daily/cb_daily_*.csv.gz'))], ignore_index=True)
d = d[d.trade_type == '等價'].copy(); d['date'] = pd.to_datetime(d['date'])
cal = pd.DatetimeIndex(sorted(d['date'].unique()))
tm = pd.read_csv(N01 + '/trades_main.csv.gz', parse_dates=['sig_date', 'ent_date', 'exit_date'])
tm['cb'] = tm['code'].str.split('#').str[0]
FEE, XS = 0.001425 * 0.28, 0.005
def tick(p): return 0.05 if p < 150 else (1 if p < 1000 else 5)
def traded(r): return pd.notna(r['close']) and r['close'] > 0 and pd.notna(r['open']) and r['open'] > 0
rng = np.random.default_rng(37)
pick = []
for why, k in (('stop', 9), ('tp', 8), ('settle', 10), ('open_end', 3)):
    ids = tm.index[tm.why == why].to_numpy(); pick += list(rng.choice(ids, size=min(k, len(ids)), replace=False))
pick += list(tm.index[tm.ent_date == pd.Timestamp('2007-12-31')][:3])
pick = sorted(set(pick))
rows = []
for i in pick:
    t = tm.loc[i]; g = d[d.cb_id == t.cb].sort_values('date').set_index('date')
    # 生命段：在 g 中取包含 ent_date 的連續段（相隔 >10 交易日切）
    ti = cal.get_indexer(g.index); seg = np.r_[0, np.cumsum(np.diff(ti) > 10)]
    s = seg[g.index.get_loc(t.ent_date)]; g = g[seg == s]
    rs = g.loc[t.sig_date]; re = g.loc[t.ent_date]
    prev = g[g.index < t.ent_date].iloc[-1]
    nxt_td = cal[cal.get_loc(t.sig_date) + 1]
    chk = dict(code=t.code, why=t.why, sig=str(t.sig_date.date()), ent=str(t.ent_date.date()), exit=str(t.exit_date.date()), units=int(t.units),
               sig_close=rs.close, sig_traded=traded(rs), sig_in_band=bool(95 <= rs.close <= 101),
               ent_is_next_td=bool(t.ent_date == nxt_td), ent_traded=traded(re), ent_open_raw=re.open, ent_px=t.ent_px, ent_px_eq_open=bool(abs(re.open - t.ent_px) < 1e-9),
               ent_units_day=re.units, cap_ok=bool(t.units <= math.floor(0.2 * re.units + 1e-9)), below_limup=bool(re.open < prev.next_limit_up),
               age_rows=int((g.index <= t.sig_date).sum()))
    sl = 0.5 * tick(t.ent_px) / t.ent_px + XS; px = t.ent_px * (1 + sl); val = t.units * px * 1000
    chk['buy_cost_recalc'] = round(val + max(20, val * FEE), 2); chk['buy_cost_file'] = round(t.cost, 2)
    after = g[g.index > t.ent_date]
    if t.why in ('tp', 'stop'):
        tr_after = after[after.apply(traded, axis=1)]
        cond = tr_after.close >= 120 - 1e-9 if t.why == 'tp' else tr_after.close < 80 - 1e-9
        # 停利停損判斷：第一個觸發日（以入場當日收盤也算：入場日收盤後即檢查）
        tr_inc = g[(g.index >= t.ent_date)]; tr_inc = tr_inc[tr_inc.apply(traded, axis=1)]
        c2 = tr_inc.close >= 120 - 1e-9 if t.why == 'tp' else tr_inc.close < 80 - 1e-9
        fd = tr_inc.index[c2.to_numpy()][0]
        chk['trigger_date'] = str(fd.date()); chk['trigger_close'] = float(tr_inc.loc[fd, 'close'])
        ex = g.loc[t.exit_date]
        chk['exit_traded'] = traded(ex); chk['exit_open_raw'] = ex.open; chk['exit_px_file'] = t.exit_px
        chk['exit_px_eq_open'] = bool(abs(ex.open - t.exit_px) < 1e-6)
        chk['days_trigger_to_exit'] = int(cal.get_loc(t.exit_date) - cal.get_loc(fd))
        # 中間有無「有成交但沒賣」的日子
        mid = g[(g.index > fd) & (g.index < t.exit_date)]
        chk['traded_days_between_unsold'] = int(mid.apply(traded, axis=1).sum())
    elif t.why == 'settle':
        lastrow = g.index[-1]; trd = g[g.apply(traded, axis=1)]; lt = trd.index[-1]
        chk['last_row'] = str(lastrow.date()); chk['last_trade'] = str(lt.date()); chk['last_trade_close'] = float(trd.close.iloc[-1])
        chk['exit_px_file'] = t.exit_px; chk['exit_eq_last_trade'] = bool(abs(trd.close.iloc[-1] - t.exit_px) < 1e-9)
        chk['stale_td'] = int(cal.get_loc(lastrow) - cal.get_loc(lt)); chk['exit_is_day_after_last_row'] = bool(t.exit_date == cal[cal.get_loc(lastrow) + 1])
        chk['last_row_next_ref'] = float(g.next_ref.iloc[-1]); chk['last_row_avg'] = float(g.avg_price.iloc[-1])
    rows.append(chk)
R = pd.DataFrame(rows)
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 60)
print('抽查筆數', len(R))
print(R.to_string(index=False))
flags = ['sig_traded', 'sig_in_band', 'ent_is_next_td', 'ent_traded', 'ent_px_eq_open', 'cap_ok', 'below_limup']
print('通用檢查全過：', {f: bool(R[f].all()) for f in flags}, '；年齡≥20列', bool((R.age_rows >= 20).all()), '；買進成本手算最大差（元）', float((R.buy_cost_recalc - R.buy_cost_file).abs().max()))
x = R[R.why.isin(['tp', 'stop'])]
print('停利停損：出場價＝出場日原始開盤', bool(x.exit_px_eq_open.all()), '；出場日有成交', bool(x.exit_traded.all()))
y = R[R.why == 'settle']
print('結清：出場價＝最後成交收盤', bool(y.exit_eq_last_trade.all()), '；結清日＝最後一列次一交易日', bool(y.exit_is_day_after_last_row.all()))
R.to_csv(N01 + '/monitor/m04_trade_checks.csv', index=False)

# ---------- 全部 126 筆結清：最後成交價距下櫃的天數、價格分布、與 next_ref/avg_price 的關係
print('\n=== 全部結清交易')
out = []
for i, t in tm[tm.why == 'settle'].iterrows():
    g = d[d.cb_id == t.cb].sort_values('date').set_index('date')
    ti = cal.get_indexer(g.index); seg = np.r_[0, np.cumsum(np.diff(ti) > 10)]
    g = g[seg == seg[g.index.get_loc(t.ent_date)]]
    trd = g[g.apply(traded, axis=1)]
    out.append(dict(code=t.code, exit_px=t.exit_px, stale_td=int(cal.get_loc(g.index[-1]) - cal.get_loc(trd.index[-1])), last_ref=float(g.next_ref.iloc[-1]),
                    last_avg=float(g.avg_price.iloc[-1]), ret=t.ret, hold=int(t.hold_days), last_row=str(g.index[-1].date())))
S = pd.DataFrame(out)
print('結清 n', len(S), '；最後成交到最後一列的交易日數 分位', S.stale_td.quantile([0, .25, .5, .75, .9, 1]).to_dict())
print('  stale > 20 交易日筆數', int((S.stale_td > 20).sum()), '；> 60', int((S.stale_td > 60).sum()))
print('  結清價分布', S.exit_px.describe().round(3).to_dict())
print('  結清價 >101 的筆數', int((S.exit_px > 101).sum()), '；其中 >110', int((S.exit_px > 110).sum()))
print('  結清價 95～101 的筆數', int(((S.exit_px >= 95) & (S.exit_px <= 101)).sum()), '；最後一列參考價中位', S.last_ref.median())
print('  結清價 >110 明細：'); print(S[S.exit_px > 110].sort_values('exit_px').to_string(index=False))
print('  stale 最大 8 筆：'); print(S.sort_values('stale_td').tail(8).to_string(index=False))
S.to_csv(N01 + '/monitor/m04_settles.csv', index=False)
# 交易成本合理性：嚴成本單邊成本（價格 100）
p = 100.0; sl = 0.5 * tick(p) / p + XS
print('\n價格 100 時單邊：滑價', round(sl * 100, 4), '%，手續費', round(FEE * 100, 4), '%，賣出證交稅 0.1% → 來回約', round((2 * sl + 2 * FEE + 0.001) * 100, 3), '%')
