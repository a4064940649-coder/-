#!/usr/bin/env python3
"""MON-53 任務 4：acceptance_check 的 PASS 是否足以保證延伸面板接上後歷史一致；FAIL 測試是否有效（黑盒子程序呼叫 acceptance_check.py）。
python3 -I -B -W ignore mon53_accept_test.py → accept_results.csv、accept_stdout.txt（tee）。測試快取與驗收 JSON 一律放 scratchpad/mon53_ac/（JSON 不寫 mon53）。
測試快取的 innov.npz 都截在 2026-10-22（因為凍結 load_prices 不截 innov，見 endcheck2：innov 較長時 acceptance 直接 AssertionError）。
  AC1  面板：一檔「歷史上 8 條模擬都沒持有」的普通股，2026-10-01～10-22 收盤／開盤 ×1.20（≤10-22 的歷史資料被改）→ 預期 PASS（未偵測）；
       另以 END＝2026-11-01（含 10-30 訊號日）比較原始與修改面板的凍結分數：該股排名是否改變、前 10 名是否改變（＝對前推期選股的影響示意）。
  AC2  0050 含息檔：2026-10-23 以後各列 ×0.90（前推區段被改）→ 預期 PASS（驗收不涵蓋前推區段）。
  AC3  面板：一檔 2016-06 持有中股票，單日收盤 ×1.0001 → 預期 FAIL（小擾動也能抓到）。
  AC4  0050 含息檔：2005-03-01 單日 ×1.5（2007-12-31 之前、200 日均線窗之外）→ 預期 PASS（未偵測、也不影響）。"""
import sys, json, shutil, hashlib, subprocess
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
OUT = RS / 'agents/data_monitor/mon53'
MIX5 = RS / 'agents/mix05'
sys.path.insert(0, str(MIX5))
import mix05lib as M  # noqa: E402
L = M.L; MX = M.MX; SL = MX.SL
CACHE0 = Path(SL.CACHE)
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon53_ac')
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
RES = []

# 找測試用股票（凍結引擎、現有輸入）
D = L.load_real(); IDX = D['IDX']; COLS = D['COLS']
P = MX.prepare(D); SC = L.sel_scores(P)
g = L.regime_daily(D['E50C']); h = M.held_regime(g, M.complete_month_end_pos(IDX, 0))
held_ever = set(); held_2016 = None
t16 = int(np.searchsorted(IDX.values, np.datetime64('2016-06-15')))
for nm, W, reg in (('M3', M.CELLS['M3'], h), ('M4', M.CELLS['M4'], h), ('C_SEL', M.C_SEL, h), ('B3', L.CELLS['B3'], g), ('B4', L.CELLS['B4'], g)):
    tr = L.simulate(D, P, SC, W, reg)['trades']
    held_ever |= set(int(j) for j in tr['j'])
    if nm == 'C_SEL':
        cand = [int(x.j) for x in tr.itertuples() if x.t_in < t16 < x.t_out and np.isfinite(D['C'][t16, int(x.j)])]
        held_2016 = cand[0]
t_oct = int(np.searchsorted(IDX.values, np.datetime64('2026-10-01')))
ok_c = [j for j in range(len(COLS)) if j not in held_ever and D['common'][j] and np.isfinite(D['C'][t_oct:, j]).all() and np.nanmean(D['AMT0'][t_oct:, j]) > 5e7]
j_nh = ok_c[0]
print(f'AC1 測試股（8 條模擬從未持有、10 月每日有價、日均成交值 >5 千萬）：{COLS[j_nh]}；AC3 測試股（C_SEL 2016-06-15 持有）：{COLS[held_2016]}')
del D, P, SC


def make_cache(name, mod=None):
    d = SCR / name; d.mkdir()
    (d / 'e50_ohlc.csv').symlink_to(CACHE0 / 'e50_ohlc.csv')
    with np.load(CACHE0 / 'innov.npz', allow_pickle=False) as z:
        np.savez_compressed(d / 'innov.npz', **{k: z[k] for k in z.files})
    if mod is None:
        (d / 'panel_cs.npz').symlink_to(CACHE0 / 'panel_cs.npz')
    else:
        with np.load(CACHE0 / 'panel_cs.npz', allow_pickle=False) as z:
            arr = {k: z[k].copy() for k in z.files}
        mod(arr)
        np.savez_compressed(d / 'panel_cs.npz', **arr)
    return d


def acc(name, cache, e50):
    out = SCR / f'acceptance_{name}.json'
    p = subprocess.run(['python3', '-I', '-B', '-W', 'ignore', 'forward/acceptance_check.py', '--panel-cache', str(cache), '--e50', str(e50), '--out', str(out), '--skip-b'],
                       cwd=MIX5, capture_output=True, text=True)
    R = json.load(open(out, encoding='utf-8')) if out.exists() else {}
    return p.returncode, R, ' ｜ '.join(x for x in (p.stdout + p.stderr).splitlines()[-3:] if x.strip())


def m_ac1(a):
    pidx = pd.DatetimeIndex(a['IDX']); jj = list(a['COLS'].astype(str)).index(str(COLS[j_nh]))
    k = (pidx >= '2026-10-01') & (pidx <= '2026-10-22')
    for f in ('O', 'H', 'L', 'C'):
        a[f][k, jj] *= 1.20
    a['CHG'][k, jj] = np.nan        # 讓漲跌價差改由收盤推算（避免與原價差矛盾）


def m_ac3(a):
    pidx = pd.DatetimeIndex(a['IDX']); jj = list(a['COLS'].astype(str)).index(str(COLS[held_2016]))
    a['C'][pidx == '2016-06-15', jj] *= 1.0001


e = pd.read_csv(E50)
e2 = e.copy(); e2.loc[e2['date'] > '2026-10-22', 'adj'] *= 0.90
p_e2 = SCR / 'e50_fwd_region_x090.csv'; e2.to_csv(p_e2, index=False)
e4 = e.copy(); e4.loc[e4['date'] == '2005-03-01', 'adj'] *= 1.5
p_e4 = SCR / 'e50_2005_x150.csv'; e4.to_csv(p_e4, index=False)
print(f"AC4 2005-03-01 列存在：{(e['date'] == '2005-03-01').any()}；AC2 改動列數 {(e['date'] > '2026-10-22').sum()}")

c0 = make_cache('base')
c1 = make_cache('ac1', m_ac1)
c3 = make_cache('ac3', m_ac3)
for tid, cache, ef, expect, what in (('AC0', c0, E50, 'PASS', '對照：現有輸入'),
                                      ('AC1', c1, E50, 'PASS', f'面板 {COLS[j_nh]} 2026-10-01～10-22 價格 ×1.20（≤10-22 歷史被改；該股歷史上未被持有）'),
                                      ('AC2', c0, p_e2, 'PASS', '0050 含息檔 10-23 以後 ×0.90（前推區段）'),
                                      ('AC3', c3, E50, 'FAIL', f'面板 {COLS[held_2016]}（持有中）2016-06-15 收盤 ×1.0001'),
                                      ('AC4', c0, p_e4, 'PASS', '0050 含息檔 2005-03-01 ×1.5（T0 之前、均線窗外）')):
    rc, R, tail = acc(tid, cache, ef)
    st = R.get('status', '')
    A = R.get('A', {})
    RES.append(dict(id=tid, change=what, expect=expect, status=st, rc=rc, bytes_identical=A.get('bytes_identical'), n_days_diff=A.get('n_days_diff'),
                    first_diff=A.get('first_diff_date'), max_diff=A.get('max_abs_diff_all'), detail=tail[:300]))
    print(f'{tid} {what}：{st}（預期 {expect}）rc {rc}；差異日數 {A.get("n_days_diff")}、第一差異日 {A.get("first_diff_date")}、最大差 {A.get("max_abs_diff_all")}', flush=True)

# AC1 對前推選股的影響示意：END＝2026-11-01（10-30 為訊號日），需 innov 與 panel 等長 → 用 innov 以 False 補到 10-30 的副本
def scores_1030(panel_dir):
    d = SCR / ('sc_' + panel_dir.name); d.mkdir()
    (d / 'e50_ohlc.csv').symlink_to(CACHE0 / 'e50_ohlc.csv')
    (d / 'panel_cs.npz').symlink_to((panel_dir / 'panel_cs.npz').resolve())
    with np.load(d / 'panel_cs.npz', allow_pickle=False) as z:
        n = len(z['IDX'])
    with np.load(CACHE0 / 'innov.npz', allow_pickle=False) as z:
        A = z['A']
        np.savez_compressed(d / 'innov.npz', A=np.vstack([A, np.zeros((n - A.shape[0], A.shape[1]), A.dtype)]), IDX=z['IDX'], COLS=z['COLS'], codes=z['codes'], names=z['names'])
    SL.CACHE = d; SL.END = MX.END = pd.Timestamp('2026-11-01')
    D = L.load_real(); P = MX.prepare(D); SC = L.sel_scores(P)
    k = [i for i, t in enumerate(P['S']) if D['IDX'][t] == pd.Timestamp('2026-10-30')][0]
    sc = SC[k]; okk = np.isfinite(sc)
    order = np.where(okk)[0][np.argsort(-sc[okk], kind='stable')]
    rank = {str(D['COLS'][j]): i + 1 for i, j in enumerate(order)}
    return [str(D['COLS'][j]) for j in order[:10]], rank, int(okk.sum())


top0, rk0, n0 = scores_1030(c0)
top1, rk1, n1 = scores_1030(c1)
code = str(COLS[j_nh])
print(f'AC1 對 10-30 訊號（示意前推期季訊號）的影響：{code} 排名 原 {rk0.get(code)} → 改後 {rk1.get(code)}（有分數 {n0}／{n1} 檔）；前 10 名 原 {top0} 改後 {top1}；相同 {top0 == top1}')
RES.append(dict(id='AC1b', change=f'AC1 修改對 2026-10-30 凍結分數的影響（END＝2026-11-01）', expect='-', status=f'排名 {rk0.get(code)}→{rk1.get(code)}；前 10 名相同 {top0 == top1}',
                rc='', bytes_identical='', n_days_diff='', first_diff='', max_diff='', detail=f'原 {top0}／改 {top1}'))
pd.DataFrame(RES).to_csv(OUT / 'accept_results.csv', index=False)
