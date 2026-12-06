#!/usr/bin/env python3
"""MIX-05 乾跑檢查：只用合成資料（mix04lib_copy.make_synth）與合成 CSV；不讀任何真實價格。python3 -I -B dryrun_checks.py <暫存資料夾>"""
import sys, time, csv
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import mix05lib as M  # noqa: E402
import monthly_check as MC  # noqa: E402
import forward_eval as FE  # noqa: E402
L = M.L; MX = M.MX
tmp = Path(sys.argv[1]) if len(sys.argv) > 1 else HERE / 'dry'
tmp.mkdir(parents=True, exist_ok=True)
res = []


def chk(name, ok, info=''):
    res.append((name, bool(ok)))
    print(('通過 ' if ok else '失敗 ') + name + (f'（{info}）' if info else ''), flush=True)


t_ = time.time()
D = L.make_synth()
IDX = D['IDX']
P = MX.prepare(D); SC = L.sel_scores(P)
g = L.regime_daily(D['E50C'])
t0 = int(np.searchsorted(IDX.values, np.datetime64(MX.T0)))
me = M.complete_month_end_pos(IDX)
h = M.held_regime(g, me)
# 1 判斷日
chk('月底＝每月最後交易日', all(IDX[t].month != IDX[t + 1].month for t in me))
chk('排除資料最後一個未完月', IDX[me[-1]].to_period('M') < IDX[-1].to_period('M'))
chk('h 只在判斷日改變', set((np.where(np.diff(h) != 0)[0] + 1).tolist()) <= set(me.tolist()))
chk('h[月底]＝g[月底]', np.array_equal(h[me], g[me]))
chk('前移 0 ＝ 月底', np.array_equal(M.shifted_pos(IDX, 0), me))
chk('前移 −1 ＝ 月底前一交易日', np.array_equal(M.shifted_pos(IDX, -1), me - 1))
mid = M.midmonth_pos(IDX)
chk('月中判斷日 ≤15 日且為該月 ≤15 日最後交易日', all(IDX[t].day <= 15 and (t + 1 >= len(IDX) or IDX[t + 1].day > 15 or IDX[t + 1].month != IDX[t].month) for t in mid))
# 2 全部日子都是判斷日 ＝ 日判（引擎原樣）
hall = M.held_regime(g, np.arange(len(IDX)))
chk('每日判斷的 held＝日判 g', np.array_equal(hall, g))
r_d = L.simulate(D, P, SC, L.CELLS['B3'], g)
r_a = L.simulate(D, P, SC, M.CELLS['M3'], hall)
chk('M3 權重＋每日判斷 ＝ MIX-04 B3 引擎淨值（逐日差 0）', float((r_d['nav'] - r_a['nav']).abs().max()) == 0.0)
# 3 月底判模擬：切換只在月底次一交易日
r3 = L.simulate(D, P, SC, M.CELLS['M3'], h)
r4 = L.simulate(D, P, SC, M.CELLS['M4'], h)
sw3 = r3['swlog']['t'].to_numpy(); sw4 = r4['swlog']['t'].to_numpy()
chk('M3／M4 切換只發生在月底的次一交易日', set((sw3 - 1).tolist()) <= set(me.tolist()) and set((sw4 - 1).tolist()) <= set(me.tolist()), f'M3 {len(sw3)} 次、M4 {len(sw4)} 次')
chk('M3 非多頭期間（t−1 h 非多頭）收盤股票比例 <1%（扣跌停延賣）', float((r3['frac'][r3['reg'] != 0] > 0.01).mean()) < 0.05)
chk('M3 不持有 0050', float(r3['frac_e'].max()) < 1e-9)
chk('M4 空頭日 0050 比例平均 >0.9', float(r4['frac_e'][r4['reg'] == 2].mean()) > 0.9 if (r4['reg'] == 2).any() else True)
# 4 無前視：截點後擾動，截點前淨值不變
tc = int(np.searchsorted(IDX.values, np.datetime64('2020-03-10')))
D2 = {k: (v.copy() if isinstance(v, np.ndarray) else v) for k, v in D.items()}
rng = np.random.default_rng(1)
for k in ('E50C', 'E50O'):
    D2[k][tc:] = D2[k][tc:] * np.exp(np.cumsum(rng.normal(0, 0.02, len(IDX) - tc)))
for k in ('O', 'C', 'G'):
    if k in D2 and isinstance(D2[k], np.ndarray) and D2[k].ndim == 2:
        D2[k][tc:] = D2[k][tc:] * rng.uniform(0.8, 1.2, D2[k][tc:].shape)
P2 = MX.prepare(D2); SC2 = L.sel_scores(P2); g2 = L.regime_daily(D2['E50C']); h2 = M.held_regime(g2, me)
for c in ('M3', 'M4'):
    a = L.simulate(D, P, SC, M.CELLS[c], h)['nav']; b = L.simulate(D2, P2, SC2, M.CELLS[c], h2)['nav']
    chk(f'無前視 {c}：截點前收盤淨值差 0', float((a.iloc[:tc - t0] - b.iloc[:tc - t0]).abs().max()) == 0.0)
chk('無前視 h：截點前相同', np.array_equal(h[:tc], h2[:tc]))
# 5 成本×2 較差
r3x = L.simulate(D, P, SC, M.CELLS['M3'], h, cost_k=2.0)
chk('M3 成本×2 期末淨值較低', r3x['nav'].iloc[-1] < r3['nav'].iloc[-1])
# 6 落後與遲滯
sw = M.lag_swing_decide(D['E50C'], g, h, me, t0, 0.10)
mset = set(me.tolist())
ok = all((pd.isna(r.m_detect) or (int(r.m_detect) in mset and (pd.isna(r.d_detect) or r.m_detect >= r.d_detect))) for _, r in sw.iterrows())
chk('月底判定日屬於月底且不早於日判', ok, f'{len(sw)} 段')
stl = M.staleness(g, h, t0, len(IDX) - 1)
chk('遲滯統計可算', 0 <= stl['frac_diff'] <= 1 and stl['n_changes'] == stl['n_reflected'] + stl['n_never'], str(stl))
# 7 regime_on_rows＝regime_daily（無停牌）
gr, _, _ = M.regime_on_rows(D['E50C'])
chk('regime_on_rows＝regime_daily', np.array_equal(gr, g))
# 8 前推起點模擬（合成，起點 2023-12-29）
rf = M.simulate_from(D, P, SC, M.CELLS['M4'], h, start='2023-12-29')
chk('simulate_from 起點淨值＝1,000 萬且 MX.T0 已還原', abs(rf['nav'].iloc[0] - 1e7) < 1e-6 and rf['nav'].index[0] == pd.Timestamp('2023-12-29') and MX.T0 == pd.Timestamp('2007-12-31'))
FR = FE.evaluate(D, '2026-10-22', start='2023-12-29', interim=False)
chk('forward_eval.evaluate 合成可跑', FR['cells']['M3']['verdict'] in ('通過', '不通過', '無法評估') and len(FR['picks']) > 0, f"M3 {FR['cells']['M3']['verdict']}、M4 {FR['cells']['M4']['verdict']}、名單 {len(FR['picks'])} 季")
# 9 monthly_check（合成 CSV）
d = pd.bdate_range('2025-06-02', '2027-01-08')
d = d[~d.isin(pd.to_datetime(['2027-01-01']))]
e = 100 * np.exp(np.cumsum(np.random.default_rng(3).normal(0.0005, 0.01, len(d))))
e50p = tmp / 'synth_e50.csv'; ohp = tmp / 'synth_ohlc.csv'; trk = tmp / 'synth_tracker.csv'
for p in (trk,):
    if p.exists():
        p.unlink()
part = d <= pd.Timestamp('2026-12-31')
pd.DataFrame({'date': d[part].strftime('%Y-%m-%d'), 'adj': e[part]}).to_csv(e50p, index=False)
rc1 = MC.run('2026-12', e50p, ohp, trk, assume_last=False)
chk('monthly_check：無下月資料且未 --assume-last → 不寫（回傳 2）', rc1 == 2 and not trk.exists())
rc2 = MC.run('2026-12', e50p, ohp, trk, assume_last=True)
rows = list(csv.DictReader(open(trk, encoding='utf-8')))
gg, _, _ = M.regime_on_rows(e[part])
chk('monthly_check：--assume-last 寫 1 列 decision 且環境＝regime_on_rows', rc2 == 0 and len(rows) == 1 and rows[0]['regime'] == ('bull', 'range', 'bear')[int(gg[-1])]
    and rows[0]['counted'] == 'True' and rows[0]['quarter_end'] == 'True')
pd.DataFrame({'date': d.strftime('%Y-%m-%d'), 'adj': e}).to_csv(e50p, index=False)
pd.DataFrame({'date': d.strftime('%Y-%m-%d'), 'open': e * 0.5 * 1.001, 'high': e * 0.51, 'low': e * 0.49, 'close': e * 0.5}).to_csv(ohp, index=False)
rc3 = MC.run('2026-12', e50p, ohp, trk)
rows = list(csv.DictReader(open(trk, encoding='utf-8')))
ex = [r for r in rows if r['row_type'] == 'execution']
chk('monthly_check：重跑不重寫 decision、補寫 execution（2027-01-04、含息開盤＝開÷收×含息收）', rc3 == 0 and sum(r['row_type'] == 'decision' for r in rows) == 1 and len(ex) == 1
    and ex[0]['exec_date'] == '2027-01-04' and abs(float(ex[0]['e50_tr_open']) - e[d.get_loc(pd.Timestamp('2027-01-04'))] * 1.001) < 1e-6)
rc4 = MC.run('2026-12', e50p, ohp, trk)
chk('monthly_check：第三次不再寫任何列', rc4 == 0 and len(list(csv.DictReader(open(trk, encoding='utf-8')))) == len(rows))
e2 = e.copy(); e2[d.get_loc(pd.Timestamp('2026-12-31'))] *= 0.5
pd.DataFrame({'date': d.strftime('%Y-%m-%d'), 'adj': e2}).to_csv(e50p, index=False)
rc5 = MC.run('2026-12', e50p, ohp, trk)
rows2 = list(csv.DictReader(open(trk, encoding='utf-8')))
chk('monthly_check：資料被改而環境不同 → 寫 mismatch 列、回傳 3、不覆寫原列', rc5 == 3 and rows2[0] == rows[0] and rows2[-1]['row_type'] == 'mismatch')
rc6 = MC.run('2026-11', e50p, ohp, tmp / 'synth_tracker2.csv')
r6 = list(csv.DictReader(open(tmp / 'synth_tracker2.csv', encoding='utf-8')))
chk('monthly_check：定版前月份標記不計入前推', rc6 == 0 and r6[0]['counted'] == 'False')
print(f'合計 {sum(o for _, o in res)}／{len(res)} 通過；{time.time() - t_:.1f} 秒', flush=True)
sys.exit(0 if all(o for _, o in res) else 1)
