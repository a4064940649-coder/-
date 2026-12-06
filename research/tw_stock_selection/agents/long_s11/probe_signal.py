#!/usr/bin/env python3
"""LONG-S11 資料結構探查（寫 PREREG 之前；只看資料涵蓋、日期、訊號結構，不跑任何帳戶、不算任何報酬）。
一律 python3 -I -B probe_signal.py；輸出印到 stdout（存 probe_log.txt）。
查：(1) 長期面板欄位；(2) fin_long 每季涵蓋；(3) 本益比反推 TTM EPS（raw/tsd_extra/per_twse_early、per_twse）在各季訊號列的涵蓋；
    (4) 2017 起有 fs_quarter 欄時，訊號列上 PER 已換成當季財報的比例（檢查「訊號列快照＝當季 TTM」的假設）；
    (5) 2014Q1～2016Q4 本益比反推的 D（TTM_q − TTM_{q−1}）對 XBRL 的 D（EPS_q − EPS_{q−4}）的一致性；
    (6) 財報上傳日（raw/tsd_extra/filing_dates）≤ 訊號日的比例、與 o_pead 可得日 A 的差異；
    (7) 混合口徑 SUE、REVSUE 第一個有值的季與每季可選家數（不算分數的報酬）。"""
import sys, glob, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
RAW = ROOT / 'raw' / 'tsd_extra'
print('probe start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                                            # noqa: E402
P, U = T.panel()
print('panel', P.T, len(P.COLS), str(P.IDX[P.t0].date()), str(P.IDX[-1].date()))
print('attrs', [a for a in ('C', 'O', 'G', 'GO', 'RET20', 'F_MA60', 'AMT', 'E50', 'E50O') if hasattr(P, a)])
iv = P.IDX.values


def deadline(y, q):
    return {1: pd.Timestamp(y, 5, 15), 2: pd.Timestamp(y, 8, 14), 3: pd.Timestamp(y, 11, 14), 4: pd.Timestamp(y + 1, 3, 31)}[q]


def sigrow(kq):
    y, q = kq // 4, kq % 4 + 1
    k = int(np.searchsorted(iv, np.datetime64(deadline(y, q)), side='left'))
    return k + 1


# (2) fin_long
f = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention' / 'data' / 'fin_long.parquet', columns=['code', 'y', 'q', 'industry', 'eps_s', 'rev_s'])
f = f[f['code'].str.fullmatch(r'[1-9]\d{3}') & ~f['code'].str.startswith('91')].copy()
f['kq'] = f['y'] * 4 + f['q'] - 1
print('fin_long kq range', f['kq'].min() // 4, f['kq'].min() % 4 + 1, '->', f['kq'].max() // 4, f['kq'].max() % 4 + 1)
W = f.pivot(index='code', columns='kq', values='eps_s')
DX = W - W.shift(4, axis=1)

# (3) PER
per = []
for sub in ('per_twse_early', 'per_twse'):
    for fp in sorted(glob.glob(str(RAW / sub / '*' / '*.parquet'))):
        y = int(Path(fp).parent.name)
        if y > 2018:
            continue
        x = pd.read_parquet(fp, columns=['date', 'code', 'per', 'fs_quarter'])
        per.append(x)
per = pd.concat(per, ignore_index=True)
per['date'] = pd.to_datetime(per['date'])
per['per'] = per['per'].astype(float).round(2)
print('per rows', len(per), per['date'].min().date(), per['date'].max().date())
pmap = {d: g for d, g in per.groupby('date')}
C = pd.DataFrame(P.C, index=P.IDX, columns=P.COLS)


def ttm_at(row):
    d = P.IDX[row]
    g = pmap.get(d)
    if g is None:
        return None
    g = g.drop_duplicates('code').set_index('code')
    pe = g['per'].reindex(P.COLS)
    c = C.loc[d]
    t = c / pe
    return t.where(pe > 0)


first_day = per['date'].min()
TTM = {}
for kq in range(2011 * 4 + 2, 2017 * 4):
    r = sigrow(kq)
    if P.IDX[r] < first_day:
        if kq == 2011 * 4 + 2:
            r = int(np.searchsorted(iv, np.datetime64(first_day), side='left'))
        else:
            continue
    TTM[kq] = ttm_at(r)
    nn = int(TTM[kq].notna().sum()) if TTM[kq] is not None else 0
    print('TTM snapshot', f'{kq // 4}Q{kq % 4 + 1}', 'row date', str(P.IDX[r].date()), 'n>0', nn)

# (4) fs_quarter at signal rows 2017-2018
for kq in range(2017 * 4, 2019 * 4):
    r = sigrow(kq); d = P.IDX[r]; g = pmap.get(d)
    if g is None:
        continue
    y, q = kq // 4, kq % 4 + 1
    want = f'{y - 1911}/{q}'
    s = g['fs_quarter'].astype(str)
    print('fs_quarter at signal row', f'{y}Q{q}', str(d.date()), 'share == quarter', round(float((s == want).mean()), 4), 'n', len(s))

# (5) D_PE vs D_XB
for kq in range(2014 * 4, 2017 * 4):
    if kq not in TTM or kq - 1 not in TTM:
        continue
    dpe = (TTM[kq] - TTM[kq - 1])
    dxb = DX[kq].reindex(P.COLS) if kq in DX.columns else None
    z = pd.concat([dpe.rename('pe'), dxb.rename('xb')], axis=1).dropna()
    z = z[np.isfinite(z).all(axis=1)]
    if len(z) < 20:
        continue
    sp = z.rank().corr().iloc[0, 1]
    sg = float((np.sign(z['pe']) == np.sign(z['xb'])).mean())
    mad = float((z['pe'] - z['xb']).abs().median())
    print('D_PE vs D_XB', f'{kq // 4}Q{kq % 4 + 1}', 'n', len(z), 'spearman', round(float(sp), 3), 'sign agree', round(sg, 3), 'median |diff|', round(mad, 4),
          'share |diff|<0.02', round(float(((z['pe'] - z['xb']).abs() < 0.02).mean()), 3))

# (6) filing dates
fd = []
for fp in sorted(glob.glob(str(RAW / 'filing_dates' / '*' / '*.parquet'))):
    fd.append(pd.read_parquet(fp, columns=['code', 'year', 'season', 'uploaded_at']))
fd = pd.concat(fd, ignore_index=True)
fd['uploaded_at'] = pd.to_datetime(fd['uploaded_at'])
fd['kq'] = fd['year'] * 4 + fd['season'] - 1
up = fd.groupby(['code', 'kq'])['uploaded_at'].min()
print('filing_dates kq range', fd['kq'].min() // 4, '->', fd['kq'].max() // 4, 'rows', len(fd))
a = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention' / 'data' / 'avail_dates.parquet', columns=['code', 'y', 'q', 'A'])
a['kq'] = a['y'] * 4 + a['q'] - 1
A = a.set_index(['code', 'kq'])['A']
inU = set()
for kq in range(2013 * 4 + 1, 2026 * 4 + 2):
    r = sigrow(kq)
    if r >= P.T:
        continue
    d = P.IDX[r]
    codes = [c for c, j in P.ci.items() if U[r, j] and kq in W.columns and np.isfinite(W.at[c, kq]) if c in W.index]
    if not codes:
        continue
    u = np.array([up.get((c, kq), pd.NaT) for c in codes])
    has = np.array([pd.notna(x) for x in u])
    ok = np.array([pd.notna(x) and x.normalize() <= d for x in u])
    ao = np.array([(A.get((c, kq), pd.NaT)) for c in codes])
    a_ok = np.array([pd.isna(x) or pd.Timestamp(x) <= d for x in ao])
    if kq % 4 == 0 or kq < 2016 * 4:
        print('filing', f'{kq // 4}Q{kq % 4 + 1}', 'sig', str(d.date()), 'n_univ_with_eps', len(codes), 'has_upload', int(has.sum()), 'upload<=sig', int(ok.sum()),
              'A<=sig(or A missing)', int(a_ok.sum()), 'upload_late_but_A_ok', int((has & ~ok & a_ok).sum()))
print('probe end', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))


# (8) 探查 2：快照是否已更新（同一檔 TTM 與上一季快照完全相同的比例；快照後 25 個交易日內 TTM 再變動的比例）。只看 EPS 水準，不是報酬。
print('probe2 start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
for kq in range(2011 * 4 + 3, 2016 * 4):
    if kq not in TTM or kq - 1 not in TTM:
        continue
    a0, a1 = TTM[kq - 1], TTM[kq]
    z = pd.concat([a0, a1], axis=1).dropna()
    same = float((np.abs(z.iloc[:, 1] / z.iloc[:, 0] - 1) < 2e-3).mean())
    r = sigrow(kq) if not (kq == 2011 * 4 + 2) else None
    later = ttm_at(min(r + 25, P.T - 1))
    z2 = pd.concat([a1, later], axis=1).dropna()
    chg = float((np.abs(z2.iloc[:, 1] / z2.iloc[:, 0] - 1) >= 2e-3).mean())
    print('snapshot', f'{kq // 4}Q{kq % 4 + 1}', 'same_as_prev', round(same, 3), 'changes_within_25d', round(chg, 3), 'n', len(z))
print('probe2 end', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))


# (9) 探查 3：每季 PER 隱含 TTM 的「變動日」分布（法定期限列前後 −40～+40 個交易日內，相對上一季快照第一次變動的日子）。只看 EPS 水準。
print('probe3 start', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
PE = per.pivot_table(index='date', columns='code', values='per', aggfunc='first').reindex(index=P.IDX, columns=P.COLS)
TT = (C / PE).where(PE > 0)
for kq in range(2011 * 4 + 3, 2016 * 4):
    r = sigrow(kq) - 1
    lo, hi = r - 40, min(r + 40, P.T - 1)
    blk = TT.iloc[lo:hi + 1]
    base = blk.iloc[0]
    chg = (np.abs(blk / base - 1) >= 2e-3)
    first = chg.idxmax().where(chg.any())
    fr = first.dropna().map(lambda d: int(P.IDX.get_loc(d)) - r)
    q = np.percentile(fr, [10, 50, 90]) if len(fr) else [np.nan] * 3
    print('change day vs deadline row', f'{kq // 4}Q{kq % 4 + 1}', 'n', len(fr), 'p10/p50/p90', [int(x) for x in q], 'share changed by deadline+1', round(float((fr <= 1).mean()), 3),
          'by +12', round(float((fr <= 12).mean()), 3))
print('probe3 end', time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()))
