"""R2008 K8 獨立版：每月選股名單產生器（只產名單，不算任何報酬）。

獨立複核研究員自寫；沒有看 agents/r2008_redo/r2008lib.py、dev.py。
規則來源（只讀文件）：R2008 PREREG 第四節；governance/GOV07c_RULES_TEXT_DRAFT.txt 第 2～6、15 節（面板衍生欄、股池、SURGE、A10、E0）；
agents/long_s17/PREREG.txt 第三節（STD／NOMU／SM3、MASK、B2 一般化）；agents/s71_ifrs_bridge_oos/SPEC.json（B2 公式）；
MON_R2008_CODE.txt 六 (6)（C1 的續抱名單＝季線上前 20 名）。

用法：
  python3 -I -B k8_lists.py <research 目錄> <panel_cs.npz> <innov.npz> <exright 目錄> <輸出 csv> [--bridge B2|MASK] [--months 2008-01:2018-11] [--shifts 0,1,2,3]
  exright 目錄：raw/twt49u/twse-exright（DIV-N0）或 agents/data_ops/dataver/DIV-U1/twse-exright（DIV-U1，R2008 主口徑）。
輸出欄：month,shift,k,sig_date,A,B,C,valid,n_pool,n_buy,buy,hold20
  buy＝買進名單（依名次，空白分隔）；hold20＝E0 續抱集合（季線上前 20 名，各 C 相同）。valid＝0 表示該月不換股。
"""
import sys, os, glob, json, argparse
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('rs'); ap.add_argument('panel'); ap.add_argument('innov'); ap.add_argument('exdir'); ap.add_argument('out')
ap.add_argument('--bridge', default='B2'); ap.add_argument('--months', default='2008-01:2018-11'); ap.add_argument('--shifts', default='0,1,2,3')
ap.add_argument('--end', default='2026-10-22')
a = ap.parse_args()
RS = a.rs

# ---------------- 面板 ----------------
z = np.load(a.panel, allow_pickle=True)
IDX = pd.DatetimeIndex(z['IDX']); COLS = np.array([str(c) for c in z['COLS']])
T = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(a.end)), 'right'))
IDX = IDX[:T]
C = z['C'][:T].astype(float); CHG = z['CHG'][:T].astype(float).copy(); AMT = z['AMT'][:T].astype(float); MK = z['MK'][:T]
zi = np.load(a.innov, allow_pickle=True)
assert list(map(str, zi['COLS'])) == list(COLS) and len(zi['IDX']) >= T
INNOV = zi['A'][:T]
has = np.isfinite(C) & (C > 0)
N = len(COLS)
# 前一成交收盤
CF = pd.DataFrame(np.where(has, C, np.nan)).ffill().to_numpy()
prevtrade = np.vstack([np.full(N, np.nan), CF[:-1]])
prevday_has = np.vstack([np.zeros(N, bool), has[:-1]])
dstr = IDX.strftime('%Y-%m-%d').to_numpy()
didx = {d: i for i, d in enumerate(dstr)}; cidx = {c: j for j, c in enumerate(COLS)}

# 15.2 EXRIGHT_FIX
ev = []
for f in sorted(glob.glob(os.path.join(a.exdir, '*', '*.csv.gz'))):
    ev.append(pd.read_csv(f, dtype=str))
ev = pd.concat(ev, ignore_index=True)
inEX = np.zeros((T, N), bool); refEX = np.full((T, N), np.nan)
for d, c, r in zip(ev['date'], ev['code'], ev['ref_price']):
    i = didx.get(d); j = cidx.get(c)
    if i is None or j is None: continue
    inEX[i, j] = True; refEX[i, j] = float(r)
listed_sii = MK == 1
chg0 = ~np.isfinite(CHG) | (CHG == 0)
ma = listed_sii & has & inEX & chg0
ref_a = refEX.copy()
ratio = C / ref_a
bad = ma & ~((ratio >= 0.899) & (ratio <= 1.101))
ref_a = np.where(bad, prevtrade, ref_a)
CHG = np.where(ma, C - ref_a, CHG)
mb = listed_sii & has & ~inEX & chg0 & (C != prevtrade) & ~prevday_has & np.isfinite(prevtrade) & (np.abs(C / prevtrade - 1) <= 0.105)
CHG = np.where(mb, C - prevtrade, CHG)
# 15.3 REDUCE_FIX（同日同代號留最後一筆）
rd = pd.read_csv(os.path.join(RS, 'raw/twse_reduce/twse_reduce_events.csv'), dtype=str)
rd = rd.drop_duplicates(['date', 'code'], keep='last')
for d, c, r in zip(rd['date'], rd['code'], rd['ref_price']):
    i = didx.get(d); j = cidx.get(c)
    if i is None or j is None or not (float(r) > 0): continue
    if MK[i, j] == 1 and has[i, j]:
        CHG[i, j] = C[i, j] - float(r)
# 2.4～2.6
REF = C - CHG
prevCF = np.vstack([np.full(N, np.nan), CF[:-1]])
REF = np.where(np.isfinite(REF) & (REF > 0), REF, prevCF)
R = C / REF - 1
alt = C / prevtrade - 1
R = np.where(np.isfinite(R) & (np.abs(R) > 0.5), np.where(has, alt, np.nan), R)
R = np.where(np.isfinite(R), R, 0.0)
G = np.cumprod(1 + R, axis=0)
Gdf = pd.DataFrame(G)
FMA = (G > Gdf.rolling(60, min_periods=60).mean().to_numpy())
RET20 = G / np.vstack([np.full((20, N), np.nan), G[:-20]]) - 1
amt = np.where(MK > 0, np.nan_to_num(AMT, nan=0.0), np.nan)
V60 = pd.DataFrame(amt).rolling(60, min_periods=60).mean().to_numpy()
okcode = np.array([c.isdigit() and len(c) == 4 and c[0] != '0' and not c.startswith('91') for c in COLS])
U = listed_sii & (V60 >= 1e7) & has & (C >= 10) & okcode[None, :] & ~INNOV

# ---------------- 營收與 SURGE ----------------
rv = pd.read_csv(os.path.join(RS, 'raw/revenue_strategy/tw_revenue_ae3126d.csv.gz'), dtype={'code': str})
rv['m'] = rv['month'].str[:7]
rv = rv.sort_values('market', ascending=False).drop_duplicates(['m', 'code'])   # 同月同代號：上市優先
rv = rv[rv.code.isin(set(COLS))]
months_all = [p.strftime('%Y-%m') for p in pd.period_range('2005-01', rv.m.max(), freq='M')]
midx = {m: i for i, m in enumerate(months_all)}
REV = np.full((len(months_all), N), np.nan)
for m, c, v in zip(rv.m, rv.code, rv.revenue_k_twd):
    REV[midx[m], cidx[c]] = v
REV = np.where(REV > 0, REV, np.nan)

def zrow(Dser, mi, W=24):
    """Dser：(月, N) 的 D；回傳第 mi 月的 (z, nomu)。"""
    if mi - W < 0: return np.full(N, np.nan), np.full(N, np.nan)
    win = Dser[mi - W:mi]
    full = np.isfinite(win).all(axis=0)
    mu = np.where(full, win.mean(axis=0), np.nan)
    sd = np.where(full, win.std(axis=0, ddof=1), np.nan)
    tiny = sd <= 1e-9 * (np.abs(win).mean(axis=0) + 1e-12)
    d = Dser[mi]
    ok = full & ~tiny & np.isfinite(d)
    return np.where(ok, (d - mu) / sd, np.nan), np.where(ok, d / sd, np.nan)

def Dseries(rev, sm3=False):
    D = np.full_like(rev, np.nan); D[12:] = rev[12:] - rev[:-12]
    if not sm3: return D
    D3 = np.full_like(rev, np.nan); D3[2:] = D[2:] + D[1:-1] + D[:-2]
    return D3

i13 = midx['2013-01']; i12 = midx['2012-12']
D_std = Dseries(REV); D_sm3 = Dseries(REV, True)
# MASK：單月定義 2013 年 D 缺值；SM3 2013-01～2014-02 缺值
D_std_m = D_std.copy(); D_std_m[i13:i13 + 12] = np.nan
D_sm3_m = D_sm3.copy(); D_sm3_m[i13:i13 + 14] = np.nan
# B2：k_n
def kn(n):
    def j(y):
        cur = [midx[f'{y}-{mm:02d}'] for mm in range(1, n + 1)]
        prv = [midx[f'{y-1}-{mm:02d}'] for mm in range(13 - n, 13)]
        a_ = np.where(np.isfinite(REV[cur]).all(axis=0), REV[cur].sum(axis=0), np.nan)
        b_ = np.where(np.isfinite(REV[prv]).all(axis=0), REV[prv].sum(axis=0), np.nan)
        return np.log(a_ / b_)
    j13 = j(2013)
    hist = np.vstack([j(y) for y in range(2008, 2013)])
    cnt = np.isfinite(hist).sum(axis=0)
    med = np.where(cnt >= 3, np.nanmedian(np.where(np.isfinite(hist), hist, np.nan), axis=0), np.nan)
    an = j13 - med
    return np.where(np.isfinite(an), np.maximum(1.0, np.exp(an)), np.nan)
import warnings; warnings.filterwarnings('ignore')
K = {n: kn(n) for n in (1, 2, 3)}

def score(Adef, mi):
    """營收月 mi 的分數（A1 STD、A2 NOMU、A3 SM3），含 IFRS 斷點處理（--bridge MASK 或 B2）。"""
    sm3 = Adef == 'A3'
    last_cross = midx['2016-02'] if sm3 else midx['2015-12']   # 視窗或 D 本身碰到 2012-12 以前營收的最後一個營收月
    cross = i13 <= mi <= last_cross
    if a.bridge == 'MASK' or not cross:
        Dm = (D_sm3_m if sm3 else D_std_m) if a.bridge == 'MASK' else (D_sm3 if sm3 else D_std)
        z_, nomu = zrow(Dm, mi)
        return nomu if Adef == 'A2' else z_
    n = 1 if mi == i13 else (2 if mi == i13 + 1 else 3)
    k = K[n]
    rev2 = REV.copy(); rev2[:i12 + 1] = rev2[:i12 + 1] * k[None, :]
    z_, nomu = zrow(Dseries(rev2, sm3), mi)
    out = nomu if Adef == 'A2' else z_
    return np.where(np.isfinite(k), out, np.nan)

# ---------------- 訊號日（A10） ----------------
dex = pd.read_csv(os.path.join(RS, 'raw/rev_deadline_exceptions/deadline_exceptions.csv'), dtype=str)
dex = {r: ad for r, ad, ap_ in zip(dex['rev_month'], dex['actual_deadline'], dex['apply']) if ap_ == '1'}
def sig_row(m):
    p = pd.Period(m, 'M') + 1
    dl = f'{p.year:04d}-{p.month:02d}-10'
    if m in dex: dl = max(dl, dex[m])
    i = int(np.searchsorted(dstr, dl, 'left'))
    return i + 1 if i + 1 < T else None

m0, m1 = a.months.split(':')
months = [p.strftime('%Y-%m') for p in pd.period_range(m0, m1, freq='M')]
shifts = [int(x) for x in a.shifts.split(',')]
rows = []
for m in months:
    k0 = sig_row(m)
    mi = midx[m]
    S = {A: score(A, mi) for A in ('A1', 'A2', 'A3')}
    for sh in shifts:
        k = None if k0 is None else k0 + sh
        for A in ('A1', 'A2', 'A3'):
            s = S[A]
            valid = (k0 is not None) and (k is not None) and (k < T) and (k0 >= 61) and int((U[k0] & np.isfinite(s)).sum()) >= 50
            if valid:
                base = U[k] & np.isfinite(s)
                ordma = [j for j in np.argsort(-np.where(base & FMA[k], s, -np.inf), kind='stable') if base[j] & FMA[k][j]]
                hold20 = [COLS[j] for j in ordma[:20]]
            for B, topn in (('B1', 10), ('B2', 20)):
                for Cl, need_ma, thr in (('C3', True, 0.10), ('C2', True, 0.0), ('C1', False, 0.0)):
                    if not valid:
                        rows.append((m, sh, k if k is not None else -1, '' if k is None or k >= T else dstr[k], A, B, Cl, 0, 0, 0, '', '')); continue
                    pool = base & (FMA[k] if need_ma else True)
                    order = [j for j in np.argsort(-np.where(pool, s, -np.inf), kind='stable') if pool[j]]
                    top = order[:topn]
                    buy = [COLS[j] for j in top if RET20[k, j] > thr][:10]
                    rows.append((m, sh, k, dstr[k], A, B, Cl, 1, len(order), len(buy), ' '.join(buy), ' '.join(hold20)))
out = pd.DataFrame(rows, columns=['month', 'shift', 'k', 'sig_date', 'A', 'B', 'C', 'valid', 'n_pool', 'n_buy', 'buy', 'hold20'])
out.to_csv(a.out, index=False)
print('ok', len(out))
