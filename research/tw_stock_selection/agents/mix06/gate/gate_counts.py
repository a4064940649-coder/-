#!/usr/bin/env python3
"""MIX-06 C2 CB-MOM 第零階段可行性關卡：只數「可得性」，不算任何策略報酬（不計試驗，N 維持 4,766）。
執行：python3 -I -B agents/mix06/gate/gate_counts.py
只讀本機既有公開資料；不連網、不呼叫 git；只寫 agents/mix06/gate/。
CB 資料層沿用 agents/new01/cblib.py 的 read_cb_raw／build_panel／finish_panel（只 import、不改；不呼叫任何回測函式）。
定義（全部寫在 FEASIBILITY.txt 第二節）：
  月底＝CB 交易日曆（cb_daily 日期聯集，MON-37 證實與證交所日曆雙向差 0）每月最後一日，2008-07～2026-10。
  掛牌＝當日在「等價」表有列且在生命段內；有效價＝估值價 P（生命段內最後一筆成交收盤，cblib 口徑）有值；
  價格帶 B1＝100≤P≤120、B2＝100≤P≤130（MIX-06-SEL C2 原文「價格帶 B1 100～120、B2 100～130」）；
  交換債＝名稱含「E+數字」（本機名稱寫法，如 遠紡E1；SEL 原文「名稱含『交換』」在本機名稱中 0 筆）；
  流動性＝NEW-01：近 20 交易日有成交 ≥8 日、成交單位合計 ≥100；
  標的對照＝債券代號前 4 碼在標的股價來源於「月底當日往前 10 個交易日內（含當日）」有有效收盤（PIT）；
    口徑 A（任務字面）：panel_v2 close_raw ∪ raw/tsd_extra/daily；口徑 B（SEL 字面）：A ∪ raw/ext_tpex_hist/tables/daily（上櫃 2007-07～2014）。
  250 日歷史＝標的第一筆有效收盤至月底 ≥250 個交易日（h250）；嚴格版＝截至月底有效收盤日數 ≥250（h250s）。
"""
import sys, glob, json
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
OUT = RS / 'agents' / 'mix06' / 'gate'
sys.path.insert(0, str(RS / 'agents' / 'new01'))
import cblib as CL  # noqa: E402

END = pd.Timestamp('2026-10-31')
M0, M1 = '2008-07', '2026-10'
TRAIN = ('2008-07', '2021-12'); VALID = ('2022-01', '2026-10')
MATCH_WIN = 10

# ---------------------------------------------------------------- CB
d = CL.read_cb_raw()
D = CL.finish_panel(CL.build_panel(d, end=END))
IDX = D['IDX']; T, M = D['C'].shape
names = {}
for f in sorted(glob.glob(str(CL.CB_DIR / 'cb_daily_*.csv.gz'))):
    x = pd.read_csv(f, dtype={'cb_id': str}, usecols=['cb_id', 'name', 'trade_type'])
    x = x[x['trade_type'] == '等價'].drop_duplicates('cb_id', keep='last')
    names.update(dict(zip(x['cb_id'], x['name'].astype(str))))
CBID = D['CBID']
NAME = np.array([names.get(c, '') for c in CBID])
IS_EB = pd.Series(NAME).str.contains(r'E\d', regex=True).to_numpy()
UND = np.array([c[:4] for c in CBID])
del d

# ---------------------------------------------------------------- 標的股價（有效收盤遮罩，對齊 CB 日曆）
codes = sorted(set(UND))
cpos = {c: k for k, c in enumerate(codes)}
tpos = pd.Series(np.arange(T), index=IDX)
VP = np.zeros((T, len(codes)), bool); VT = VP.copy(); VH = VP.copy()
src_rng = {}

pv = pd.read_parquet(RS / 'data_panel/panel_v2/close_raw.parquet')
pv.index = pd.DatetimeIndex(pv.index).astype('datetime64[ns]')
src_rng['panel_v2'] = (str(pv.index.min().date()), str(pv.index.max().date()))
cc = [c for c in pv.columns if c in cpos]
pvr = pv[cc].reindex(IDX)
VP[:, [cpos[c] for c in cc]] = (pvr.notna() & (pvr > 0)).to_numpy()
del pv, pvr


def load_daily(root, label, mask):
    fs = sorted(glob.glob(str(root / '*' / '*.parquet')))
    lo, hi, bad = None, None, []
    for f in fs:
        try:
            x = pd.read_parquet(f, columns=['date', 'code', 'close'])
        except Exception as e:  # noqa: BLE001
            bad.append(f'{f}: {type(e).__name__}'); continue
        x = x[x['code'].isin(cpos.keys()) & x['close'].notna() & (x['close'] > 0)]
        if not len(x):
            continue
        dt = pd.to_datetime(x['date'])
        lo = dt.min() if lo is None else min(lo, dt.min()); hi = dt.max() if hi is None else max(hi, dt.max())
        ti = tpos.reindex(dt).to_numpy()
        ok = np.isfinite(ti)
        mask[ti[ok].astype(int), x['code'].map(cpos).to_numpy()[ok]] = True
    src_rng[label] = (str(lo.date()) if lo is not None else None, str(hi.date()) if hi is not None else None, bad)


load_daily(RS / 'raw/tsd_extra/daily', 'tsd_extra_daily', VT)
load_daily(RS / 'raw/ext_tpex_hist/tables/daily', 'ext_tpex_hist', VH)


def und_feats(V):
    """回傳 (matched[T,ncode], h250[T,ncode], h250s[T,ncode])"""
    cnt = pd.DataFrame(V.astype(np.int32)).rolling(MATCH_WIN, min_periods=1).sum().to_numpy() > 0
    tt = np.arange(T)[:, None]
    anyv = V.any(0)
    first = np.where(anyv, V.argmax(0), T + 10)
    h250 = (tt - first[None, :] + 1) >= 250
    h250s = np.cumsum(V, 0) >= 250
    return cnt, h250, h250s


FA = und_feats(VP | VT)
FB = und_feats(VP | VT | VH)
FPan = und_feats(VP)
uj = np.array([cpos[u] for u in UND])

# ---------------------------------------------------------------- 月底
s = pd.Series(np.arange(T), index=IDX)
me = s.groupby(IDX.to_period('M')).max()
me = me[(me.index >= pd.Period(M0)) & (me.index <= pd.Period(M1))]

C, P, ROW, U = D['C'], D['P'], D['ROW'], D['U']
alive = D['alive']; NTR20, U20, AGE = D['NTR20'], D['U20'], D['AGE']
# 估值價連續不變天數（以生命段估值價 P 為準；無成交日 P 不變）
same = np.zeros((T, M), np.int32)
eq = np.isfinite(P[1:]) & (P[1:] == P[:-1])
for t in range(1, T):
    same[t] = np.where(eq[t - 1], same[t - 1] + 1, 0)
run = same + 1  # 含當日、同價連續天數
# 距最後成交交易日數
lasttr = pd.DataFrame(np.where(D['TR'], np.arange(T)[:, None], np.nan)).ffill().to_numpy()

rows = []
for per, t in me.items():
    lst = ROW[t] & alive[t]
    pr = lst & np.isfinite(P[t])
    nb = pr & ~IS_EB
    b1 = nb & (P[t] >= 100) & (P[t] <= 120)
    b2 = nb & (P[t] >= 100) & (P[t] <= 130)
    liq = (NTR20[t] >= CL.LIQ_DAYS) & (U20[t] >= CL.LIQ_UNITS)
    mA, hA, hsA = (F[t][uj] for F in FA)
    mB, hB, hsB = (F[t][uj] for F in FB)
    mP = FPan[0][t][uj]
    zv = U[t] <= 0
    stale5 = run[t] >= 5
    gap5 = (t - lasttr[t]) >= 5
    zv20 = U20[t] <= 0
    r = dict(month=str(per), date=str(IDX[t].date()), n_listed=int(lst.sum()), n_price=int(pr.sum()),
             n_traded_today=int((lst & D['TR'][t]).sum()), n_eb=int((pr & IS_EB).sum()))
    for bn, b in (('B1', b1), ('B2', b2)):
        r[f'{bn}_n'] = int(b.sum())
        r[f'{bn}_matchA'] = int((b & mA).sum()); r[f'{bn}_matchB'] = int((b & mB).sum()); r[f'{bn}_matchPanelOnly'] = int((b & mP).sum())
        r[f'{bn}_liq'] = int((b & liq).sum())
        r[f'{bn}_eligA'] = int((b & liq & mA & hA).sum())
        r[f'{bn}_eligB'] = int((b & liq & mB & hB).sum())
        r[f'{bn}_eligB_strict'] = int((b & liq & mB & hsB).sum())
        r[f'{bn}_eligB_age20'] = int((b & liq & mB & hB & (AGE[t] >= CL.AGE_MIN)).sum())
        r[f'{bn}_zerovol'] = int((b & zv).sum()); r[f'{bn}_stale5'] = int((b & stale5).sum())
        r[f'{bn}_lasttrade_ge5d'] = int((b & gap5).sum()); r[f'{bn}_zerovol20'] = int((b & zv20).sum())
        el = b & liq & mB & hB
        r[f'{bn}_elig_zerovol'] = int((el & zv).sum()); r[f'{bn}_elig_stale5'] = int((el & stale5).sum())
    rows.append(r)

df = pd.DataFrame(rows)
df.to_csv(OUT / 'monthly_counts.csv', index=False)

# ---------------------------------------------------------------- 彙總
df['year'] = df['month'].str[:4]
agg_cols = ['n_listed', 'n_price', 'B1_n', 'B2_n', 'B1_liq', 'B1_eligA', 'B1_eligB', 'B1_eligB_strict', 'B1_eligB_age20', 'B2_eligB']
yr = df.groupby('year').agg(**{f'{c}_med': (c, 'median') for c in agg_cols},
                            B1_eligB_min=('B1_eligB', 'min'), B1_eligA_min=('B1_eligA', 'min'), B2_eligB_min=('B2_eligB', 'min'),
                            months=('month', 'size'))
for bn in ('B1', 'B2'):
    g = df.groupby('year')
    yr[f'{bn}_matchA_rate'] = g[f'{bn}_matchA'].sum() / g[f'{bn}_n'].sum()
    yr[f'{bn}_matchB_rate'] = g[f'{bn}_matchB'].sum() / g[f'{bn}_n'].sum()
    yr[f'{bn}_zerovol_share'] = g[f'{bn}_zerovol'].sum() / g[f'{bn}_n'].sum()
    yr[f'{bn}_stale5_share'] = g[f'{bn}_stale5'].sum() / g[f'{bn}_n'].sum()
yr.to_csv(OUT / 'yearly_counts.csv')


def seg(a, b):
    x = df[(df['month'] >= a) & (df['month'] <= b)]
    o = {'months': len(x)}
    for bn in ('B1', 'B2'):
        n = x[f'{bn}_n'].sum()
        o[bn] = dict(
            band_median=float(x[f'{bn}_n'].median()), liq_median=float(x[f'{bn}_liq'].median()),
            eligA_median=float(x[f'{bn}_eligA'].median()), eligB_median=float(x[f'{bn}_eligB'].median()),
            eligB_strict_median=float(x[f'{bn}_eligB_strict'].median()), eligB_age20_median=float(x[f'{bn}_eligB_age20'].median()),
            eligB_min=int(x[f'{bn}_eligB'].min()), eligB_min_month=str(x.loc[x[f'{bn}_eligB'].idxmin(), 'month']),
            eligA_min=int(x[f'{bn}_eligA'].min()),
            months_eligB_lt40=int((x[f'{bn}_eligB'] < 40).sum()), months_eligB_lt20=int((x[f'{bn}_eligB'] < 20).sum()),
            matchA_rate=float(x[f'{bn}_matchA'].sum() / n), matchB_rate=float(x[f'{bn}_matchB'].sum() / n),
            matchPanelOnly_rate=float(x[f'{bn}_matchPanelOnly'].sum() / n),
            zerovol_share=float(x[f'{bn}_zerovol'].sum() / n), stale5_share=float(x[f'{bn}_stale5'].sum() / n),
            lasttrade_ge5d_share=float(x[f'{bn}_lasttrade_ge5d'].sum() / n), zerovol20_share=float(x[f'{bn}_zerovol20'].sum() / n),
            elig_zerovol_share=float(x[f'{bn}_elig_zerovol'].sum() / max(1, x[f'{bn}_eligB'].sum())),
            elig_stale5_share=float(x[f'{bn}_elig_stale5'].sum() / max(1, x[f'{bn}_eligB'].sum())),
            cb_months=int(n))
    o['n_price_median'] = float(x['n_price'].median()); o['n_listed_median'] = float(x['n_listed'].median())
    return o


# 未對照到的標的代號（口徑 B，訓練段，B1）
miss = {}
for per, t in me.items():
    if not (TRAIN[0] <= str(per) <= TRAIN[1]):
        continue
    b = ROW[t] & alive[t] & np.isfinite(P[t]) & ~IS_EB & (P[t] >= 100) & (P[t] <= 120)
    mB = FB[0][t][uj]
    for j in np.where(b & ~mB)[0]:
        miss.setdefault(UND[j], []).append(str(per))
missA = {}
for per, t in me.items():
    b = ROW[t] & alive[t] & np.isfinite(P[t]) & ~IS_EB & (P[t] >= 100) & (P[t] <= 120)
    for j in np.where(b & ~FA[0][t][uj])[0]:
        missA.setdefault(str(per)[:4], set()).add(UND[j])

summary = dict(train=seg(*TRAIN), valid=seg(*VALID), full=seg(M0, M1), sources=src_rng,
               n_cb_lives=int(M), n_eb_lives=int(IS_EB.sum()), eb_names=sorted(set(NAME[IS_EB].tolist())),
               unmatchedB_train_codes={k: [len(v), v[0], v[-1]] for k, v in sorted(miss.items())},
               unmatchedA_codes_by_year={k: len(v) for k, v in sorted(missA.items())},
               cb_calendar=(str(IDX.min().date()), str(IDX.max().date()), int(T)))
(OUT / 'gate_summary.json').write_text(json.dumps(summary, ensure_ascii=False, indent=1))
print(json.dumps({k: summary[k] for k in ('train', 'valid', 'full', 'sources', 'n_eb_lives', 'cb_calendar')}, ensure_ascii=False, indent=1))
print(yr[['months', 'n_price_med', 'B1_n_med', 'B1_liq_med', 'B1_eligA_med', 'B1_eligB_med', 'B1_eligB_min', 'B2_eligB_med',
          'B1_matchA_rate', 'B1_matchB_rate', 'B1_zerovol_share', 'B1_stale5_share']].to_string())
print('unmatchedB train', summary['unmatchedB_train_codes'])
