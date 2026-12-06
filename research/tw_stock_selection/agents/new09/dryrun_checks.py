#!/usr/bin/env python3
"""NEW-09 乾跑不變式：只用 pplib.make_synth 合成資料（不讀任何真實價格、0050、SURGE）。
執行：cd agents/new09 && python3 -I -B dryrun_checks.py 2>&1 | tee -a dry/dryrun_checks_log.txt"""
import sys, hashlib, time
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import pplib as PL  # noqa: E402
import talib_orig_copy as TL  # noqa: E402

ok = []
def chk(name, cond):
    ok.append(bool(cond)); print(('PASS ' if cond else 'FAIL ') + name)

print('== dryrun_checks', time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()), 'UTC（合成資料）')
h1 = hashlib.sha256((HERE / 'talib_orig_copy.py').read_bytes()).hexdigest()
h0 = hashlib.sha256((HERE.parent / 'new05/talib.py').read_bytes()).hexdigest()
chk('引擎檔與 new05/talib.py 逐位相同', h0 == h1)
chk('pplib.simulate_ta 就是 talib 原函式', PL.simulate_ta is TL.simulate_ta and PL.win is TL.win and PL.trade_stats is TL.trade_stats)
D, EV = PL.make_synth()
T, N = D['C'].shape
K = PL.event_index(D, EV)
chk('事件對到面板', len(K) > 100)
ev_av = {f'{r.stock_id}_{r.date}': pd.Timestamp(r.avail_date) for r in EV.itertuples()}
chk('進場日＝可得日起第一個交易日', all(D['IDX'][r.te] >= ev_av[r.case_id] and D['IDX'][r.te - 1] < ev_av[r.case_id] for r in K.itertuples()))
# 股池
P = D['POOL']
chk('股池：無成交日不在池', not (P & ~D['has']).any())
chk('股池：處置遮罩', not P[1000:1100, 10].any())
chk('股池：全額交割遮罩', not P[2000:2200, 11].any())
chk('股池：成交值不足（100 萬）的股票不在池', not P[:, 7].any())
chk('股池：前 60 列不在池', not P[:59].any())
tv = pd.DataFrame(np.nan_to_num(D['AMT'], nan=0.0) * D['has']).rolling(60, min_periods=60).mean().to_numpy()
chk('60 日均成交值：無成交記 0（手算）', np.allclose(np.nan_to_num(tv), np.nan_to_num(D['TV60'])))
res = {}
for cell in PL.CELLS:
    E = PL.make_entries(K, D, cell)
    flag, H = PL.CELLS[cell]
    chk(f'{cell}：進場清單都在訊號日股池內', all(P[r.t_a - 1, r.j] for r in E.itertuples()))
    chk(f'{cell}：被遮罩事件不進清單', not any((r.j == 10 and r.t_a == 1050) or (r.j == 11 and r.t_a == 2100) or r.j == 7 for r in E.itertuples()))
    chk(f'{cell}：旗標子集合', set(E.case_id) <= set(K.case_id[K[flag]]))
    nav, lg, st = PL.simulate_ta(D, E, slots=PL.SLOTS, idle='e50')
    res[cell] = (nav, lg, st, E)
    chk(f'{cell}：淨值有限', np.isfinite(nav.values).all())
    tm = lg[lg.why == 'time']
    chk(f'{cell}：時間出場持有 ≥ H', (tm.exit_t - tm.ent_t >= H).all())
    chk(f'{cell}：進場只在進場日', set(zip(lg.case_id, lg.ent_t)) <= set(zip(E.case_id, E.t_a)))
    o = D['O'][lg.ent_t.to_numpy(), lg.j.to_numpy()]; lu = D['LIMUP'][lg.ent_t.to_numpy(), lg.j.to_numpy()]
    chk(f'{cell}：進場開盤 < 漲停價', (o < lu - 1e-9).all())
    cnt = np.zeros(T)
    for r in lg.itertuples():
        cnt[r.ent_t:r.exit_t] += 1
    chk(f'{cell}：同時持股 ≤ 10', cnt.max() <= PL.SLOTS)
E = res['ALL_H60'][3]
a = PL.win(PL.simulate_ta(D, E, cost='zero', slots=PL.SLOTS, idle='e50')[0], *PL.VALID)['CAGR']
b = PL.win(PL.simulate_ta(D, E, cost='strict', slots=PL.SLOTS, idle='e50')[0], *PL.VALID)['CAGR']
c = PL.win(PL.simulate_ta(D, E, cost='x2', slots=PL.SLOTS, idle='e50')[0], *PL.VALID)['CAGR']
chk('成本單調：零 ≥ 嚴 ≥ ×2', a >= b >= c)
n0, l0, s0 = PL.simulate_ta(D, E.iloc[:0], slots=PL.SLOTS, idle='e50')
e = PL.e50_nav(D)
chk('無事件＝0050 含息淨值（閒置 0050）', np.allclose(n0.values, e.reindex(n0.index).values, rtol=1e-12))
nd0 = PL.simulate_ta(D, E.iloc[:0], slots=PL.SLOTS, idle='dep')[0]
chk('無事件＝定存淨值（閒置定存）', np.allclose(nd0.values, PL.cash_nav(D).reindex(nd0.index).values, rtol=1e-10))
lg = res['ALL_H60'][1]
top = lg.sort_values('pnl', ascending=False).head(5)
ban = {(int(r.j), t) for r in top.itertuples() for t in range(int(r.ent_t), int(r.exit_t) + 1)}
nb, lb, sb = PL.simulate_ta(D, E, slots=PL.SLOTS, idle='e50', ban=ban)
chk('D4：禁買期間沒有買進被禁股', not any((int(r.j), int(r.ent_t)) in ban for r in lb.itertuples()))
chk('D4：禁買後淨值改變', not np.allclose(nb.values, res['ALL_H60'][0].values))
# 前視：改 t* 之後價格，t* 以前淨值不變
ts = 3000
D2 = dict(D); C2 = D['C'].copy(); C2[ts:] *= 1.3; O2 = D['O'].copy(); O2[ts:] *= 1.3
D2 = PL.finish(dict(IDX=D['IDX'], COLS=D['COLS'], O=O2, C=C2, REF0=D['REF0'], AMT=D['AMT'], MK=D['MK'], ROW=D['ROW']))
for k in ('E50C', 'E50O', 'E50O_raw', 'RATE', 'X', 'FDX', 'POOL', 'TV60'):
    D2[k] = D[k]
n2 = PL.simulate_ta(D2, E, slots=PL.SLOTS, idle='e50')[0]
chk('前視：t* 以前淨值相同', np.allclose(n2.values[:ts - 300], res['ALL_H60'][0].values[:ts - 300]))
chk('前視鑑別力：t* 之後改變', not np.allclose(n2.values[ts - 2:], res['ALL_H60'][0].values[ts - 2:]))
# 同池對照手算
S = PL.same_pool(D, E, 60)
r0 = E.iloc[0]; t_a = int(r0.t_a); j = int(r0.j)
cum = np.prod(1 + D['R'][t_a:t_a + 60], axis=0) - 1
man = cum[j] - cum[D['POOL'][t_a - 1]].mean()
chk('同池對照＝手算', abs(S.iloc[0].excess - man) < 1e-9)
ct = PL.cluster_t(S)
chk('叢集 t 有限', np.isfinite(ct['t_month']))
# 零成本財富恆等式：零成本、0 利率閒置、單一交易 → 終值＝本金×(1+交易報酬)
E1 = E.iloc[:1]
nz, lz, sz = PL.simulate_ta(D, E1, cost='zero', slots=PL.SLOTS, idle='zero')
chk('零成本財富恆等式', abs(nz.iloc[-1] - (1e7 + lz.pnl.sum())) < 1e-3)
print(f'合計 {sum(ok)}／{len(ok)} 通過')
