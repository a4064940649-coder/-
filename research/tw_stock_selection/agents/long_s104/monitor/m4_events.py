#!/usr/bin/env python3
"""MON-25：事件逐日核對（漲停回補順延、跌停空不到、停牌）、價格抽查（面板 vs 原始檔）、營收可得日（前視）、foreign_holding 市值口徑。
python3 -I -B m4_events.py > m4_out.txt"""
import sys, glob, json
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent
AG = H.parent.parent; RAW = AG.parent / 'raw'
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T                       # noqa: E402
P, U = T.panel(); T._set_version('v3')
IDX = P.IDX; ci = P.ci
tr = pd.read_csv(H / 'm1_trades_s0.csv', dtype={'code': str})
FEE = 0.001425 * 0.28


def tick(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def show(code, a, b):
    j = ci[code]; t0 = int(np.searchsorted(IDX.values, np.datetime64(a))); t1 = int(np.searchsorted(IDX.values, np.datetime64(b), side='right'))
    print(f'  {"日期":10s} {"開":>8s} {"收":>8s} {"平盤REF":>8s} {"漲停":>8s} {"跌停":>8s} {"R":>8s}')
    for t in range(t0, t1):
        print(f'  {str(IDX[t].date()):10s} {P.O[t,j]:8.2f} {P.CF[t,j]:8.2f} {P.REF[t,j]:8.2f} {P.LIMUP[t,j]:8.2f} {P.LIMDN[t,j]:8.2f} {P.R[t,j]:8.4f}')


def hand_trade(code, ent, ext, borrow=0.02):
    """手算一筆放空：名目 1；進場成本＝稅 0.3%＋手續費＋0.08%＋(半跳動點/開＋0.3%)；負債 v＝CF/O 起、每日 ×(1+R)；借券費每日 v×2%/252（含進場日、不含回補日）；
    回補 val＝v_前一日×O/REF，付手續費＋滑價。"""
    j = ci[code]; te = int(np.flatnonzero(IDX == pd.Timestamp(ent))[0]); tx = int(np.flatnonzero(IDX == pd.Timestamp(ext))[0])
    o = P.O[te, j]; c0 = FEE + 0.003 + 0.0008 + 0.5 * tick(o) / o + 0.003
    v = P.CF[te, j] / o; bf = v * borrow / 252
    for t in range(te + 1, tx):
        v *= 1 + P.R[t, j]; bf += v * borrow / 252
    ox = P.O[tx, j]; val = v * ox / P.REF[tx, j]; buy = val * (1 + FEE + 0.5 * tick(ox) / ox + 0.003)
    return dict(ret=1 - buy - c0 - bf, gross_price=1 - val, entry_open=o, exit_open=ox, cost_in=c0, borrow=bf)


print('==== 1. 事件逐日 ====')
for code, ent, ext, a, b in (('1732', '2021-04-14', '2021-05-19', '2021-04-12', '2021-05-20'),
                             ('1715', '2009-02-13', None, '2009-03-10', '2009-03-17'),
                             ('6442', None, None, '2017-04-10', '2017-04-17')):
    print(f'-- {code}')
    print(tr[(tr.code == code) & (tr.ent >= (a[:4] + '-01-01')) & (tr.ent <= b)].to_string(index=False))
    show(code, a, b)
r = tr[(tr.code == '1732') & (tr.ent == '2021-04-14')].iloc[0]
print('1732 手算', hand_trade('1732', '2021-04-14', r['exit']), '帳戶', r['ret'])
for code in ('6225', '2027', '2444'):
    x = tr[tr.code == code].sort_values('ret').iloc[0 if code != '2444' else -1]
    print(code, x['ent'], x['exit'], '手算', round(hand_trade(code, x['ent'], x['exit'])['ret'], 6), '帳戶', round(x['ret'], 6))
print('-- 跌停空不到：2014 2008-11-12、2033 2009-04-14')
show('2014', '2008-11-10', '2008-11-13'); show('2033', '2009-04-13', '2009-04-15')
# 1715 / 6442 的交易
for code in ('1715', '6442'):
    print(tr[tr.code == code].to_string(index=False))

print('==== 2. 價格抽查（面板 vs 原始檔）====')
pts = [('1732', '2021-04-14'), ('1732', '2021-05-19'), ('1732', '2021-05-12'), ('6225', '2009-09-14'), ('6225', '2009-10-14'), ('2027', '2009-03-12'),
       ('2444', '2018-04-12'), ('2444', '2018-07-12'), ('3047', '2008-09-12'), ('3576', '2012-01-12'), ('2465', '2022-04-13'), ('8110', '2015-04-14'),
       ('1715', '2009-03-12'), ('2014', '2008-11-12')]
a = pd.read_csv(RAW / 'pre2015' / 'asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'code', 'open', 'close'], dtype={'code': str})
a = a[a.code.isin({c for c, _ in pts})]; a['date'] = a['date'].astype(str)
bs = []
for y in sorted({d[:4] for _, d in pts if d >= '2015'}):
    for f in glob.glob(str(RAW / 'tsd_extra' / 'daily' / y / '*.parquet')):
        d = pd.read_parquet(f, columns=['date', 'code', 'open', 'close']); d = d[d.code.isin({c for c, _ in pts})]; d['date'] = d['date'].astype(str).str[:10]; bs.append(d)
b = pd.concat(bs)
bad = 0
for c, d in pts:
    src = a if d < '2015-07' else b
    x = src[(src.code == c) & (src.date.str.replace('/', '-').str[:10] == d)]
    t = int(np.flatnonzero(IDX == pd.Timestamp(d))[0]); j = ci[c]
    ro, rc = (float(x.open.iloc[0]), float(x.close.iloc[0])) if len(x) else (np.nan, np.nan)
    ok = abs(ro - P.O[t, j]) < 1e-6 and abs(rc - P.C[t, j]) < 1e-6
    bad += not ok
    print(f'  {c} {d} 面板 開 {P.O[t,j]:.2f} 收 {P.C[t,j]:.2f} ｜ 原始 開 {ro:.2f} 收 {rc:.2f} {"相同" if ok else "不同"}')
print('  不同筆數', bad)

print('==== 3. 營收可得日（前視）====')
RT = T.surge_rt('B2'); av = RT['av']; viol = []
for m in RT['S'].index:
    k = av[m]
    if k >= P.T:
        continue
    dl = (m + 1).to_timestamp() + pd.Timedelta(days=9)          # 次月 10 日
    if not IDX[k] > dl:
        viol.append((str(m), str(IDX[k].date())))
sample = [(str(m), str(IDX[av[m]].date())) for m in RT['S'].index if str(m) in ('2008-01', '2009-02', '2013-01', '2021-03', '2026-09')]
print('  可得日 ≤ 次月 10 日的月份數', len(viol), viol[:5], '抽樣', sample)
from s75lib import cslib
print('  cslib.DEADLINE_FIX', cslib.DEADLINE_FIX, 'INS15_MASK', cslib.INS15_MASK)
# 訊號列＝av＋位移，主路徑第一個訊號 2008-02-13：對應月份
k0 = {int(av[m]): str(m) for m in RT['S'].index if av[m] < P.T}
print('  2008-02-13 列對應營收月份', k0.get(int(np.flatnonzero(IDX == pd.Timestamp('2008-02-13'))[0])))
print('  1732 2021-04-14 進場：訊號列 2021-04-13 對應營收月份', k0.get(int(np.flatnonzero(IDX == pd.Timestamp('2021-04-13'))[0])))

print('==== 4. K2 市值股數來源（MON-13）====')
FH = RAW / 'ext_ownership' / 'upstream_tsd' / 'data' / 'meta' / 'foreign_holding'
fh = pd.concat([pd.read_csv(f, usecols=['date', 'market', 'stock_id', 'issued_shares'], dtype={'stock_id': str}) for f in sorted(glob.glob(str(FH / 'foreign_holding_20*.csv.gz')))
                if 2007 <= int(Path(f).name[16:20]) <= 2013])
print('  foreign_holding 2007～2013 日期（應為月底）', sorted(fh.date.unique())[:3], '…', len(fh.date.unique()), '個日期')
sf = pd.read_parquet(AG / 'o_lc_sector_rotation_pit' / 'data' / 'shares_full.parquet')
for code, d in (('2330', '2010-06-30'), ('1732', '2012-06-29'), ('2002', '2009-12-31'), ('1101', '2011-03-31')):
    x = fh[(fh.stock_id == code) & (fh.date == d) & (fh.market == 'twse')]
    print(f'  {code} {d} foreign_holding 股數 {int(x.issued_shares.iloc[0]) if len(x) else None}  shares_full {sf.loc[d, code] if code in sf.columns else None}')
# shares_full 2013 前是否回填（跟 FH 差異比例）
m = fh[fh.market == 'twse'].copy(); m['date'] = pd.to_datetime(m['date'])
diffs = []
for d in pd.to_datetime(['2008-06-30', '2010-06-30', '2012-06-29']):
    row = sf.loc[sf.index[sf.index <= d][-1]]
    x = m[m.date == d].set_index('stock_id')['issued_shares']
    c = x.index.intersection(row.index)
    rel = (row[c].astype(float) / x[c].astype(float) - 1).abs()
    diffs.append((str(d.date()), int(len(c)), float((rel > 0.01).mean())))
print('  shares_full 對 foreign_holding 差 > 1% 的比例（2013 前，若高則 shares_full 非 PIT）', diffs)
