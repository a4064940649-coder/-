#!/usr/bin/env python3
"""MON-53 任務 5：窗末停牌被凍結引擎當「下市結清」的效應（只描述）。python3 -I -B -W ignore mon53_endeffect.py
做法：對 2009～2025 每個年底 Y（證交所該年最後交易日 tE，取自面板日曆），
  (a) 截斷：載入層 END＝tE（＝forward_eval_v2 的做法），凍結引擎從窗起點全現金起算；
  (b) 完整：END＝2026-10-22（歷史面板最後一日），同一起點；
  比較兩者在 tE 的淨值。差異只來自「資料截在 tE」：凍結引擎的 last_has＝資料內最後有價日，tE 前已停牌、tE 後才復牌的持股，
  在截斷版於停牌次日開盤以停牌前價格結清（扣手續費＋證交稅）、之後為子帳戶現金；完整版則繼續持有（停牌期間以前收估值）。
  窗：1 年（Y−1 年底→Y 年底）與 2 年（Y−2 年底→Y 年底；同前推主評估長度）。格：M3、M4、C_SEL（嚴成本）與 M3／M4 ×2 成本。
只 import 凍結程式（mix05lib → mix04lib_copy → mix02_mixlib_copy → swinglib）；只改 SL.END／MX.END（同 loader_v2）。不寫 agents/mix05。
輸出：endeffect_windows.csv、endeffect_liquidations.csv、endeffect_stdout.txt（tee）。"""
import sys, gc
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
OUT = RS / 'agents/data_monitor/mon53'
sys.path.insert(0, str(RS / 'agents/mix05'))
import mix05lib as M  # noqa: E402
L = M.L; MX = M.MX; SL = MX.SL
ANN = 245
CELLS = [('M3', M.CELLS['M3'], 1.0), ('M4', M.CELLS['M4'], 1.0), ('C_SEL', M.C_SEL, 1.0), ('M3x2', M.CELLS['M3'], 2.0), ('M4x2', M.CELLS['M4'], 2.0)]


def st(nav):
    r = nav.pct_change().dropna(); n = len(r)
    return dict(ret=float(nav.iloc[-1] / nav.iloc[0] - 1), cagr=float((nav.iloc[-1] / nav.iloc[0]) ** (ANN / n) - 1),
                mdd=float((nav / nav.cummax() - 1).min()), sharpe=float(r.mean() / r.std() * np.sqrt(ANN)))


CACHE0 = Path(SL.CACHE)
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon53_endcache')


def cache_for(end):
    """凍結 swinglib.load_prices 只把 panel_cs 截到 END、innov.npz 不截（assert 形狀相同）；
    為了能在 END＜innov 最後一日時載入，於 scratchpad 建一個資料夾：panel_cs.npz、e50_ohlc.csv 以符號連結指向原檔，innov.npz 截到 END（內容不改）。"""
    d = SCR / str(pd.Timestamp(end).date()); d.mkdir(parents=True, exist_ok=True)
    for f in ('panel_cs.npz', 'e50_ohlc.csv'):
        if not (d / f).exists():
            (d / f).symlink_to(CACHE0 / f)
    if not (d / 'innov.npz').exists():
        with np.load(CACHE0 / 'innov.npz', allow_pickle=False) as z:
            k = int(np.searchsorted(z['IDX'], np.datetime64(pd.Timestamp(end)), side='right'))
            np.savez_compressed(d / 'innov.npz', A=z['A'][:k], IDX=z['IDX'][:k], COLS=z['COLS'], codes=z['codes'], names=z['names'])
    return d


def load(end):
    SL.CACHE = CACHE0 if pd.Timestamp(end) >= pd.Timestamp('2026-10-22') else cache_for(end)
    SL.END = MX.END = pd.Timestamp(end)
    D = L.load_real()
    P = MX.prepare(D); SC = L.sel_scores(P)
    g = L.regime_daily(D['E50C'])
    h = M.held_regime(g, M.complete_month_end_pos(D['IDX'], 0))
    return D, P, SC, h


def lh(has):
    out = np.full(has.shape[1], -1)
    hh = np.where(has.any(0))[0]
    out[hh] = has.shape[0] - 1 - np.argmax(has[::-1, hh], axis=0)
    return out


# 完整版
Df, Pf, SCf, hf = load('2026-10-22')
IDXf = Df['IDX']
ye = pd.Series(IDXf, index=IDXf).groupby(IDXf.year).max()
lh_full = lh(Df['has'])
has_full = Df['has'].copy()
COLS = Df['COLS']
E50 = pd.Series(Df['E50C'], index=IDXf)
starts = sorted({ye[y] for y in range(2007, 2025)})
full_runs = {}
for s in starts:
    for nm, W, ck in CELLS:
        full_runs[(s, nm)] = M.simulate_from(Df, Pf, SCf, W, hf, start=s, cost_k=ck)['nav']
print('完整版（END 2026-10-22）模擬完成', flush=True)
del Df, Pf, SCf; gc.collect()

rows, liq = [], []
for Y in range(2009, 2026):
    tE = ye[Y]
    D, P, SC, h = load(tE)
    assert D['IDX'][-1] == tE
    lh_tr = lh(D['has'])
    for wy in (1, 2):
        s = ye[Y - wy]
        eb = E50.loc[s:tE] / E50.loc[s]
        sb = st(eb)
        for nm, W, ck in CELLS:
            r = M.simulate_from(D, P, SC, W, h, start=s, cost_k=ck)
            nt = r['nav'].loc[s:tE]; nf = full_runs[(s, nm)].loc[s:tE]
            a, b = st(nt), st(nf)
            tr = r['trades']
            # 窗末效應結清：截斷版 t_out＝last_has_tr+1、且完整資料中該股 tE 後仍有價（非真下市）
            tp = tr[tr['closed']]
            m = [(int(row.t_out) == lh_tr[int(row.j)] + 1) and (lh_full[int(row.j)] > lh_tr[int(row.j)]) for row in tp.itertuples()]
            ee = tp[np.array(m, bool)] if len(tp) else tp
            ee = ee[ee['t_out'] > int(np.searchsorted(D['IDX'].values, np.datetime64(s)))]
            kt = dict(K1=a['sharpe'] > sb['sharpe'], K2=a['mdd'] >= sb['mdd'] + 0.10, K3=a['cagr'] >= sb['cagr'] - 0.05)
            kf = dict(K1=b['sharpe'] > sb['sharpe'], K2=b['mdd'] >= sb['mdd'] + 0.10, K3=b['cagr'] >= sb['cagr'] - 0.05)
            rows.append(dict(year=Y, window_years=wy, start=str(s.date()), end=str(tE.date()), cell=nm,
                             nav_end_trunc=float(nt.iloc[-1]), nav_end_full=float(nf.iloc[-1]),
                             d_ret_pp=(a['ret'] - b['ret']) * 100, d_cagr_pp=(a['cagr'] - b['cagr']) * 100,
                             d_mdd_pp=(a['mdd'] - b['mdd']) * 100, d_sharpe=a['sharpe'] - b['sharpe'],
                             n_end_liquidations=int(len(ee)), liq_value=float(ee['proceeds'].sum()) if len(ee) else 0.0,
                             first_diff_date=str(nt.index[np.argmax((nt - nf).abs().to_numpy() > 1e-6)].date()) if ((nt - nf).abs() > 1e-6).any() else '',
                             K_trunc=''.join(k for k, v in kt.items() if v), K_full=''.join(k for k, v in kf.items() if v)))
            if wy == 1 and ck == 1.0:
                for row in ee.itertuples():
                    j = int(row.j)
                    liq.append(dict(year=Y, cell=nm, code=str(COLS[j]), last_trade_in_window=str(D['IDX'][lh_tr[j]].date()),
                                    liquidated_on=str(D['IDX'][int(row.t_out)].date()), resumed_on=str(IDXf[lh_tr[j] + 1 + int(np.argmax(has_full[lh_tr[j] + 1:, j]))].date()),
                                    trading_days_before_end=int(len(D['IDX']) - 1 - lh_tr[j]), proceeds=float(row.proceeds)))
    print(f'{Y} 窗末 {tE.date()} 完成；停牌（tE 無價、之後有價）上市股數 {int(((lh_tr < len(D["IDX"]) - 1) & (lh_full > lh_tr)).sum())}', flush=True)
    del D, P, SC; gc.collect()

df = pd.DataFrame(rows)
df.to_csv(OUT / 'endeffect_windows.csv', index=False, float_format='%.6g')
lq = pd.DataFrame(liq)
lq.to_csv(OUT / 'endeffect_liquidations.csv', index=False)
pd.set_option('display.width', 250)
for wy in (1, 2):
    x = df[df.window_years == wy]
    print(f'\n=== {wy} 年窗：截斷（END＝年底）減完整 ===')
    pv = x.pivot(index='year', columns='cell', values='d_ret_pp').round(3)
    pv['n_liq_M3'] = x[x.cell == 'M3'].set_index('year')['n_end_liquidations']
    pv['n_liq_CSEL'] = x[x.cell == 'C_SEL'].set_index('year')['n_end_liquidations']
    print('窗報酬差（百分點）：'); print(pv.to_string())
    for c in ('M3', 'M4', 'C_SEL'):
        y = x[x.cell == c]
        print(f'  {c}：報酬差 平均 {y.d_ret_pp.mean():+.3f}、最小 {y.d_ret_pp.min():+.3f}、最大 {y.d_ret_pp.max():+.3f} pp；年化差最大絕對 {y.d_cagr_pp.abs().max():.3f} pp；'
              f'MDD 差最大絕對 {y.d_mdd_pp.abs().max():.3f} pp；Sharpe 差最大絕對 {y.d_sharpe.abs().max():.4f}；有差異年數 {(y.d_ret_pp.abs() > 1e-9).sum()}/{len(y)}；'
              f'K 結果翻轉 {(y.K_trunc != y.K_full).sum()} 年')
print(f'\n1 年窗嚴成本 M3／M4／C_SEL 窗末效應結清筆數合計 {len(lq)}；明細 endeffect_liquidations.csv')
if len(lq):
    print(lq.to_string(index=False))
