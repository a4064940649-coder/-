#!/usr/bin/env python3
"""MON-34：逐筆抽查交易（用原始日 K：raw/tsd_extra/daily（2015 起）、raw/pre2015/asoul（之前）＋TWT49U 原始檔；不用研究員面板）。
檢查：進場日＝訊號日下一交易日、開盤未漲停、時間出場天數／延後原因、停損觸發日、股數整股、成本（手續費最低 20 元、稅 0.3%、滑價）、含息報酬。
python3 -I -B m03_trade_checks.py"""
import glob, json
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; RAW = Path('/home/user/-/research/tw_stock_selection/raw')
FEE, TAX, XS = 0.001425 * 0.28, 0.003, 0.003


def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


tr = pd.read_csv(HERE.parent / 'trades_main.csv.gz', dtype={'code': str}, parse_dates=['sig_date', 'ent_date', 'exit_date'])
rng = np.random.default_rng(34)
pick = []
def take(df, k, tag):
    df = df[~df.index.isin([i for i, _ in pick])]
    for i in (df.sample(min(k, len(df)), random_state=int(rng.integers(1e6))).index if len(df) > k else df.index):
        pick.append((i, tag))
H = {'E_M40': 40, 'E_S10': 10, 'T_S5': 5}
e = tr[tr.cell == 'E_M40']
take(e[e.why == 'time'], 3, '時間出場')
take(e[e.why == 'stop'], 3, '停損')
take(e[(e.why == 'time') & (e.hold_days > 40)], 9, '延後賣')
take(e[e.ent_date >= '2026-01-01'].nlargest(2, 'pnl'), 2, '2026 前10')
s = tr[tr.cell == 'E_S10']
take(s[s.why == 'time'], 2, '時間出場'); take(s[s.why == 'stop'], 2, '停損')
t = tr[tr.cell == 'T_S5']
take(t[t.buyv < 30000], 3, '最低手續費'); take(t[t.why == 'time'], 1, '時間出場')
codes = sorted({tr.loc[i, 'code'] for i, _ in pick})
# 原始日 K
fs = sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet')))
dk = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change', 'volume', 'amount']).query('market=="twse" and (code in @codes or code=="0050")') for f in fs])
dk['date'] = pd.to_datetime(dk['date'])
a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, parse_dates=['date'])
a = a[(a['date'] >= '2014-01-01') & (a['date'] < '2015-01-05') & (a['code'].isin(codes + ['0050']))]
dk = pd.concat([a[['date', 'code', 'open', 'close', 'change', 'volume', 'amount']], dk[['date', 'code', 'open', 'close', 'change', 'volume', 'amount']]]).drop_duplicates(['date', 'code'], keep='last')
# 交易日曆：原始 0050 日 K 在 2025-06-11～06-17 缺 5 天（原始檔缺口），改用原始日 K 全部上市代號出現過的日期
cal = pd.DatetimeIndex(sorted(set(pd.to_datetime(sum([pd.read_parquet(f, columns=['date'])['date'].unique().tolist() for f in fs], []))) | set(a['date'])))
cal = cal[(cal >= '2014-01-01') & (cal <= '2026-10-22')]
ex = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))])
ex['date'] = pd.to_datetime(ex['date']); ex = ex[ex.code.isin(codes)].drop_duplicates(['date', 'code'], keep='last')
rdc = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str}, parse_dates=['date'])
ex = pd.concat([ex, rdc[rdc.code.isin(codes)][['date', 'code', 'prev_close', 'ref_price']].assign(type='減資')]).drop_duplicates(['date', 'code'], keep='last')
rows = []
for i, tag in pick:
    r = tr.loc[i]; c = r.code; Hh = H[r.cell]; stop = 0.15 if Hh > 15 else 0.08
    k = dk[dk.code == c].set_index('date').sort_index()
    k = k[(k['close'] > 0)]
    xe = ex[ex.code == c].set_index('date')
    ie = cal.get_loc(r.ent_date); ix = cal.get_loc(r.exit_date)
    chk = {}
    chk['進場＝訊號次一交易日'] = cal[ie - 1] == r.sig_date
    o_e = k.at[r.ent_date, 'open']
    prev = k[k.index < r.ent_date]['close'].iloc[-1]
    ref = xe.at[r.ent_date, 'ref_price'] if r.ent_date in xe.index else prev
    lim = 0.07 if r.ent_date < pd.Timestamp('2015-06-01') else 0.10
    up = ref * (1 + lim); lu = np.floor(up / tick(up) + 1e-9) * tick(up)
    chk['開盤未漲停'] = o_e < lu - 1e-9
    sh = r.buyv / o_e
    chk['股數為整數'] = abs(sh - round(sh)) < 1e-6
    sh = round(sh)
    if r.ent_date < pd.Timestamp('2020-10-26'):
        chk['整股（1000 股倍數）'] = sh % 1000 == 0
    sl = 0.5 * tick(o_e) / o_e + XS; px = o_e * (1 + sl)
    fee_b = max(20.0, sh * px * FEE)
    chk['買進成本＝股數×開盤×(1+滑價)+max(20,手續費)'] = abs(sh * px + fee_b - r.cost) < 0.01
    # 持有期間含息：價格走勢與除權息因子
    days = cal[ie:ix + 1]
    kk = k.reindex(days)
    fac = 1.0; val = []
    for d in days[1:]:
        if d in xe.index and np.isfinite(kk.at[d, 'close']):
            pc = k[k.index < d]['close'].iloc[-1]
            fac *= pc / xe.at[d, 'ref_price'] if (xe.at[d, 'type'] == '減資' or 0.899 <= kk.at[d, 'close'] / xe.at[d, 'ref_price'] <= 1.101) else 1.0
        val.append((d, fac))
    # 停損／時間：逐日收盤市值（含息）÷買進金額
    trig = None
    lastc = o_e
    for n, d in enumerate(days[:-1]):
        f_d = 1.0 if n == 0 else val[n - 1][1]
        cl = kk.at[d, 'close'] if np.isfinite(kk.at[d, 'close']) else lastc
        lastc = cl
        hold_n = n + 1
        if hold_n >= Hh:
            trig = (d, 'time'); break
        if cl * f_d / o_e <= 1 - stop + 1e-12:
            trig = (d, 'stop'); break
    chk['出場原因一致'] = trig is not None and trig[1] == r.why
    if trig is not None:
        it = cal.get_loc(trig[0])
        # 觸發後次一交易日起，若開盤跌停或無開盤則延後
        j = it + 1; notes = []
        while j < ix:
            d = cal[j]; o = k['open'].get(d, np.nan)
            if not (o > 0):
                notes.append(f'{d.date()} 無開盤'); j += 1; continue
            pc = k[k.index < d]['close'].iloc[-1]; rf = xe.at[d, 'ref_price'] if d in xe.index else pc
            l2 = 0.07 if d < pd.Timestamp('2015-06-01') else 0.10
            dn = rf * (1 - l2); ld = np.ceil(dn / tick(dn) - 1e-9) * tick(dn)
            if o <= ld + 1e-9:
                notes.append(f'{d.date()} 開盤 {o} ≤ 跌停 {ld}'); j += 1; continue
            notes.append(f'{d.date()} 應可賣（開盤 {o}）'); break
        # 成交值 5% 上限：第一個可賣日若部位開盤市值 > 5% 成交值 → 分日賣
        if j < ix and j < len(cal):
            d = cal[j]; amt = k['amount'].get(d, np.nan); vo = sh * val[cal.get_loc(d) - ie - 1][1] * k.at[d, 'open']
            if vo > 0.05 * amt:
                notes.append(f'{d.date()} 部位 {vo:,.0f} > 5% 成交值 {0.05*amt:,.0f} → 分日賣')
                j += 1
        chk['出場日正確（含延後／分日）'] = (j == ix)
        chk_note = '；'.join(notes)
    else:
        chk_note = ''
    o_x = k.at[r.exit_date, 'open']
    sl2 = 0.5 * tick(o_x) / o_x + XS
    fac_x = val[-1][1] if val else 1.0
    gross = sh * fac_x * o_x * (1 - sl2)
    net = gross - max(20.0, gross * FEE) - gross * TAX
    if not any('分日賣' in x for x in chk_note.split('；')):
        chk['賣出淨額（原始價＋TWT49U／減資因子）≈ 紀錄'] = abs(net / r.proceeds - 1) < 2e-3
    nex = sum(1 for d in days[1:] if d in xe.index)
    rows.append(dict(cell=r.cell, tag=tag, code=c, sig=str(r.sig_date.date()), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), why=r.why,
                     hold=int(r.hold_days), shares=sh, open_e=o_e, limup=round(lu, 2), open_x=o_x, ex_events=nex, div_factor=round(fac_x, 5),
                     cost_rec=round(r.cost, 2), proceeds_rec=round(r.proceeds, 2), proceeds_raw=round(net, 2), fee_buy=round(fee_b, 2),
                     note=chk_note, all_ok=all(chk.values()), fails=[k_ for k_, v in chk.items() if not v]))
out = pd.DataFrame(rows)
out.to_csv(HERE / 'out_m03_trades.csv', index=False)
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 80)
print(out[['cell', 'tag', 'code', 'ent', 'exit', 'why', 'hold', 'shares', 'open_e', 'limup', 'ex_events', 'div_factor', 'proceeds_rec', 'proceeds_raw', 'fee_buy', 'all_ok', 'fails']].to_string())
print(out[out.note != ''][['code', 'ent', 'note']].to_string())
print('抽查', len(out), '筆；全部通過', int(out.all_ok.sum()))
