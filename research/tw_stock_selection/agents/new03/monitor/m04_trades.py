#!/usr/bin/env python3
"""MON-38 m04：逐筆抽查 NDX_K5 交易（研究員 trades_main.csv.gz）≥15 筆＋全體檢查。
 進場＝訊號日次一交易日開盤、開盤 < 漲停、股數為整數（2020-10-26 前為千股）、≤ 當日成交值 5%、成本＝股數×開盤×(1+滑價)＋max(20, 手續費)；
 續抱：由訊號矩陣自行推算出場排程（未掛單且當天在名單 → 鐘從明日重算 20 日），與實際出場日、n_extend 比對；延後賣的每一天都是開盤 ≤ 跌停或無開盤；
 全體：處置（公告日～迄日）與全額交割（t、t+1）名單直接讀原始檔，訊號日落在排除期間的交易數；續抱比例、中位持有。python3 -I -B m04_trades.py"""
import sys, json, glob
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np, pandas as pd
import mlib38 as M

H = Path(__file__).resolve().parent; NEW = H.parent
P = M.load_price(); IDX = P['IDX']; ci = P['ci']
z = np.load(H / 'm02_cache.npz'); S = z['S_NDX5']
O, AMT, LU, LD, REF, MK = P['O'], P['AMT'], P['LU'], P['LD'], P['REF'], P['MK']
tr = pd.read_csv(NEW / 'trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date', 'sig_date'])
tr = tr[tr['cell'] == 'NDX_K5'].reset_index(drop=True)
tr['j'] = tr['code'].map(ci)
oddt = int(np.searchsorted(IDX.values, np.datetime64('2020-10-26')))


def schedule(j, e, T):
    """回傳（排定出場日＝旗標隔日、續抱次數）。"""
    ec = e; nx = 0
    for d in range(e, T):
        if S[d, j]:
            ec = d + 1; nx += 1
        if d - ec + 1 >= 20:
            return d + 1, nx
    return None, nx


rows = []
T = len(IDX)
for r in tr.itertuples():
    j, e, x = int(r.j), int(r.ent_t), int(r.exit_t)
    o = O[e, j]; sl = 0.5 * float(M.tick(o)) / o + M.XS; px = o * (1 + sl)
    sh_f = r.cost / (px * (1 + M.FEE)); sh_min = (r.cost - 20) / px
    sh = round(sh_f) if abs(sh_f - round(sh_f)) < 1e-6 else (round(sh_min) if abs(sh_min - round(sh_min)) < 1e-6 else np.nan)
    sched, nx = schedule(j, e, T)
    defer_ok = True
    if sched is not None and x > sched and r.why != 'open_end':
        for d in range(sched, x):
            oo = O[d, j]
            defer_ok &= (not (oo > 0)) or (oo <= LD[d, j] + 1e-9) or (np.isfinite(AMT[d, j]) and True)   # 部分賣出也會延後；下面另算
    rows.append(dict(code=r.code, sig=str(r.sig_date.date()), ent=str(r.ent_date.date()), exit=str(r.exit_date.date()), why=r.why,
                     ent_next=bool(e == r.sig_t + 1), open_ok=bool(o > 0 and o < LU[e, j] - 1e-9), shares=sh,
                     lot_ok=bool(np.isfinite(sh) and (e >= oddt or sh % 1000 == 0)), cap_ok=bool(np.isfinite(sh) and sh <= 0.05 * AMT[e, j] / o + 1e-9),
                     sched_exit=(str(IDX[sched].date()) if sched is not None and sched < T else 'none'), exit_match=bool((sched == x) or r.why == 'open_end'),
                     next_calc=nx, n_extend=int(r.n_extend), hold=int(r.hold_days)))
df = pd.DataFrame(rows)
mis = df[~df['exit_match']]
# 不符者：檢查延後理由（開盤 ≤ 跌停、無開盤、或前一日部分賣出）
why_defer = []
for r in mis.itertuples():
    j = ci[r.code]; s0 = int(np.where(IDX == pd.Timestamp(r.sched_exit))[0][0]) if r.sched_exit != 'none' else None
    x = int(np.where(IDX == pd.Timestamp(r.exit))[0][0])
    reasons = []
    for d in range(s0, x + 1):
        oo = O[d, j]
        if not (oo > 0):
            reasons.append('無開盤')
        elif oo <= LD[d, j] + 1e-9:
            reasons.append('跌停')
        else:
            reasons.append('部分賣出' if d < x else '賣')
    why_defer.append((r.code, r.sched_exit, r.exit, r.why, '、'.join(reasons)))
summ = dict(n=len(df), ent_next=int(df['ent_next'].sum()), open_ok=int(df['open_ok'].sum()), shares_integer=int(df['shares'].notna().sum()),
            lot_ok=int(df['lot_ok'].sum()), cap_ok=int(df['cap_ok'].sum()), exit_match=int(df['exit_match'].sum()),
            next_match=int((df['next_calc'] == df['n_extend']).sum()), share_extended=float((df['n_extend'] > 0).mean()), median_hold=float(df['hold'].median()),
            mean_hold=float(df['hold'].mean()), why=df['why'].value_counts().to_dict())
print('全體 NDX_K5', summ)
print('排定出場≠實際的', len(why_defer), '筆（理由逐日）：')
for w in why_defer[:40]:
    print('  ', w)
# 抽 18 筆列出明細
smp = df.sample(18, random_state=3838).sort_values('ent')
pd.set_option('display.width', 250); pd.set_option('display.max_columns', 30)
print(smp.to_string(index=False))
smp.to_csv(H / 'm04_trade_sample.csv', index=False)
# 處置與全額交割（直接讀原始檔）
d = pd.read_csv(M.RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
d = d[d['market'] == 'twse'].dropna(subset=['announce_date', 'end_date'])
bad_disp = 0; ex_disp = []
for r in tr.itertuples():
    q = d[(d['stock_id'] == r.code) & (pd.to_datetime(d['announce_date']) <= r.sig_date) & (pd.to_datetime(d['end_date']) >= r.sig_date)]
    if len(q):
        bad_disp += 1; ex_disp.append((r.code, str(r.sig_date.date())))
fd = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in sorted(glob.glob(str(M.RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet')))])
fd['date'] = pd.to_datetime(fd['date']); fd['code'] = fd['code'].astype(str)
fds = set(zip(fd['code'], fd['date']))
bad_fd = sum(1 for r in tr.itertuples() if (r.code, r.sig_date) in fds or (r.code, r.ent_date) in fds)
pre = tr[tr['sig_date'] < '2010-12-13']; pre_fd = tr[tr['sig_date'] < '2015-01-05']
# 早年無名單的期間，事後看有沒有買到處置股（只描述，L3）
summ.update(disposal_hits=bad_disp, disposal_examples=ex_disp[:5], fulldelivery_hits=bad_fd, trades_before_disp_data=len(pre), trades_before_fd_data=len(pre_fd))
print('處置期間內訊號的交易', bad_disp, ex_disp[:5], '；全額交割 t/t+1 命中', bad_fd, '；處置資料前交易', len(pre), '全額交割資料前交易', len(pre_fd))
# 同日賣出同日買回？
rb = tr.merge(tr, left_on=['code', 'exit_t'], right_on=['code', 'ent_t'])
summ['same_day_rebuy'] = len(rb)
print('同日賣出同日買回', len(rb))
(H / 'm04_out.json').write_text(json.dumps(dict(summary=summ, defer=why_defer), ensure_ascii=False, indent=1, default=str))
