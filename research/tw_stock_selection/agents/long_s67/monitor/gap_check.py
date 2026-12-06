"""MON-17：DATA-05 缺口（2008-01～2010-02 訊號月少約 40 檔轉上市股）對 LONG-S67 的影響評估（描述；只 import longtool）。
(1) 從 nav_paths_v3 重算：把訓練段改成 2010-03～2018-12（避開缺口期）時的 C1 選擇條件、T0；以及 2008-01～2010-02 的配對差。
(2) 現行主跑第 0 步：2008-01～2015-06 少檔月（≤2）已平倉交易中，進場在缺口期（訊號列 ≤ 2010-02-22）的筆數、超額、損益占比。
(3) DATA-05 impact_month_level.csv（V_MASK＝V_BRIDGE 在 2013 前相同）：缺口期的少檔月中，有缺口股排進前 10、期望進場 > 0 的月份
    （這些月的名單檔數可能從 ≤2 變成 ≥3，C1／C2／C3 是否動作會跟著變）。輸出 gap_check.json。"""
import sys, json
from pathlib import Path
import numpy as np, pandas as pd
MON = Path(__file__).resolve().parent; D = MON.parent; AG = D.parent
NP = pd.read_csv(D / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
CAPS = ['60萬', '80萬', '100萬', '150萬', '200萬']; KEYS = [f'{c}|+{s}' for s in range(4) for c in CAPS]


def cagr(nav, a, b):
    m = (nav.index >= a) & (nav.index <= b); i0 = np.flatnonzero(m)[0]; i1 = np.flatnonzero(m)[-1]
    s = nav.iloc[max(i0 - 1, 0):i1 + 1].to_numpy(float); return (s[-1] / s[0]) ** (245 / (len(s) - 1)) - 1


out = {}
for nm, (a, b) in {'gap_2008-01_2010-02': ('2008-01-01', '2010-02-28'), 'train_ex_gap_2010-03_2018-12': ('2010-03-01', '2018-12-31'),
                   'p1_ex_gap_2010-03_2015-06': ('2010-03-01', '2015-06-30')}.items():
    o = {}
    cur = np.array([cagr(NP[f'CUR|{p}'], a, b) for p in KEYS])
    for c in ('C1_double', 'C2_skip', 'C3_fill3'):
        x = np.array([cagr(NP[f'{c}|{p}'], a, b) for p in KEYS]); d = (x - cur) * 100
        o[c] = dict(median_minus_cur=float((np.median(x) - np.median(cur)) * 100), paired_median=float(np.median(d)),
                    n_pos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()))
    out[nm] = o
sys.path.insert(0, str(AG / 'long_tool'))
import longtool as T  # noqa: E402
P, U = T.panel()
rec = {}
def sel(c):
    rec[int(c.k)] = len(c.default_targets); return None
r = T.run(selector=sel)
E = r.daily['e50O']
ct = r.trades_j.copy(); ct = ct[ct['why'] != 'open_end'].copy()
ct['n'] = ct['sig_t'].map(rec); ct['ent_date'] = pd.to_datetime(ct['ent_date']); ct['exit_date'] = pd.to_datetime(ct['exit_date'])
ct['ex'] = ct['ret'] - (E.reindex(ct['exit_date']).to_numpy() / E.reindex(ct['ent_date']).to_numpy() - 1)
p1 = ct[(ct['ent_date'] >= '2008-01-01') & (ct['ent_date'] <= '2015-06-30')]
few = p1[p1['n'] <= 2]; tot = p1['pnl'].sum()
gapm = few['sig_date'].astype(str) <= '2010-02-22'
out['step0_p1_few'] = dict(n=int(len(few)), n_in_gap=int(gapm.sum()), ex_in_gap=float(few.loc[gapm, 'ex'].mean()) if gapm.any() else None,
                           pnl_share_in_gap=float(few.loc[gapm, 'pnl'].sum() / tot), n_ex_gap=int((~gapm).sum()), ex_ex_gap=float(few.loc[~gapm, 'ex'].mean()),
                           pnl_share_ex_gap=float(few.loc[~gapm, 'pnl'].sum() / tot),
                           in_gap_trades=[dict(code=str(y.code), sig=str(y.sig_date), ret=round(float(y.ret), 4), ex=round(float(y.ex), 4)) for y in few[gapm].itertuples()])
# (3) 少檔月 × 缺口股
im = pd.read_csv(AG / 'data05_pre2015_gap' / 'impact_month_level.csv', encoding='utf-8-sig')
im = im[im['version'] == 'V_MASK']
sigdate_n = {str(P.IDX[k].date()): n for k, n in rec.items()}
im['n_tgt_ours'] = im['sig_date'].map(sigdate_n)
fm = im[(im['n_tgt_ours'] <= 2) & (im['sig_date'] <= '2010-02-22')]
out['few_months_in_gap'] = dict(n=int(len(fm)), n_with_gap_top10=int((fm['n_gap_top10'] > 0).sum()), exp_entries_sum=float(fm['exp_entries'].sum()),
                                months=fm[['sig_date', 'n_tgt_ours', 'n_tgt_real', 'n_gap_top10', 'exp_entries']].to_dict('records'))
out['all_months_exp_entries_sum'] = float(im['exp_entries'].sum())
print(json.dumps(out, ensure_ascii=False, indent=1, default=float))
json.dump(out, open(MON / 'gap_check.json', 'w'), ensure_ascii=False, indent=1, default=float)
