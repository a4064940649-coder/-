#!/usr/bin/env python3
"""S132 描述統計（只用 2016-02～2021-12；不看任何選股或組合的報酬）。
用法：python3 -I -B describe_2016_2021.py → describe_2016_2021.json
內容：
 D1 訊號覆蓋率：每個 SURGE 月訊號列，在「股池內且 SURGE 有值」的股票中，各訊號有值的比例（平均）。
 D2 訊號間橫斷面 Spearman 相關矩陣（每月算、再平均；另報正值月份比例）：
    (a) 全股池（股池內且 SURGE 有值）；(b) SURGE 候選區（站上季線且 SURGE 排名前 50）。
 D3 名單重疊：SURGE 正式名單（每月最多 10 檔）與「SURGE＋單一訊號等權 z 合成（zsum）」及「SURGE 前 20 名內用該訊號重排（rerank）」名單的平均重疊檔數比例。
 D4 部位日報酬相關（2016-10-06～2021-12-30）：SURGE、0050、TX 買進持有、TX 20 日線濾網（收盤／開盤成交）、0050＋跌破 20 日線放空 TX。
    這些部位的訓練期報酬在各自研究（S119 等）已被看過；這裡只報相關係數，不報報酬。
"""
import json, sys, time, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import combo_engine as CE
import signals as SG

END = '2021-12-31'
t0 = time.time()
rss = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
ctx = CE.setup_official()
P = ctx.P
M, desc = SG.build_all(ctx, end=END)
print('signals', list(M), round(time.time() - t0), 's', rss(), 'MB', flush=True)
names = ['SURGE'] + list(M)
rows = [(m, k) for m, k in CE.signal_rows(ctx, 'monthly') if P.IDX[k] <= pd.Timestamp(END)]


def spearman(X):
    R = pd.DataFrame(X).rank().to_numpy()
    return pd.DataFrame(R).corr().to_numpy()


cov = {n: [] for n in names}
C_all = []; C_top = []; nmonths = 0
for m, k in rows:
    s = ctx.cslib.ins15_mask_row(P, m, k, ctx.S.loc[m].to_numpy())
    fin = ctx.U[k] & np.isfinite(s)
    V = np.column_stack([s] + [np.asarray(M[n][k], float) for n in M])
    for j, n in enumerate(names):
        cov[n].append(float(np.isfinite(V[fin, j]).mean()))
    sub = V[fin]
    # 兩兩配對（各自有值的股票）
    def pair_corr(sub):
        n_ = sub.shape[1]; C = np.full((n_, n_), np.nan)
        for a in range(n_):
            for b in range(a, n_):
                ok = np.isfinite(sub[:, a]) & np.isfinite(sub[:, b])
                if ok.sum() >= 15:
                    c = spearman(sub[ok][:, [a, b]])[0, 1]
                    C[a, b] = C[b, a] = c
        return C
    C_all.append(pair_corr(sub))
    ok_ma = fin & P.F_MA60[k]
    o = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')][:50]
    C_top.append(pair_corr(V[o]))
    nmonths += 1


def summarize(Cs):
    A = np.array(Cs)
    mean = np.nanmean(A, axis=0); pos = np.nanmean(A > 0, axis=0)
    nn = np.sum(np.isfinite(A), axis=0)
    return {'mean': pd.DataFrame(mean, index=names, columns=names).round(3).to_dict(),
            'frac_months_positive': pd.DataFrame(pos, index=names, columns=names).round(2).to_dict(),
            'n_months': pd.DataFrame(nn, index=names, columns=names).to_dict()}


out = dict(period=f'{P.IDX[rows[0][1]].date()}～{P.IDX[rows[-1][1]].date()}', n_signal_months=nmonths, signal_desc=desc,
           D1_coverage={n: round(float(np.mean(v)), 3) for n, v in cov.items()},
           D1_coverage_2019H2_on={n: round(float(np.mean([c for (m, k), c in zip(rows, v) if P.IDX[k] >= pd.Timestamp('2019-08-01')])), 3) for n, v in cov.items()},
           D2a_spearman_universe=summarize(C_all), D2b_spearman_surge_top50=summarize(C_top))
print('D2 done', round(time.time() - t0), 's', flush=True)

# D3 名單重疊
base = CE.make_signal_combo(ctx, end=END)
bt = {x['k']: set(x['targets']) for x in base['info']}
ov = {}
for n in M:
    r = {}
    for mode in ('zsum', 'rerank'):
        Sg = CE.make_signal_combo(ctx, extra={n: M[n]}, mode=mode, end=END)
        xs = []
        for x in Sg['info']:
            b = bt.get(x['k'], set()); t = set(x['targets'])
            if b or t:
                xs.append(len(b & t) / max(len(b), len(t), 1))
        r[mode] = round(float(np.mean(xs)), 3)
        r[mode + '_avg_n'] = round(float(np.mean([x['n_tgt'] for x in Sg['info']])), 2)
    ov[n] = r
out['D3_list_overlap_vs_surge'] = dict(surge_avg_n=round(float(np.mean([x['n_tgt'] for x in base['info']])), 2), by_signal=ov,
                                       note='重疊＝|交集|÷max(兩份名單檔數)，逐訊號列平均；只看名單、不看報酬')
print('D3 done', round(time.time() - t0), 's', flush=True)

# D4 部位相關
R = CE.component_returns(['SURGE', '0050', 'TXBH', 'TXMA20_close', 'TXMA20_open', 'E50HEDGE_open'], end=END).dropna()
mret = (1 + R).groupby(R.index.to_period('M')).prod() - 1
out['D4_component_corr'] = dict(period=f'{R.index[0].date()}～{R.index[-1].date()}', n_days=int(len(R)),
                                daily=R.corr().round(3).to_dict(), monthly=mret.corr().round(3).to_dict(),
                                note='只報相關；各部位訓練期報酬已在 S119 等研究看過，這裡不報')
out['code_sha256'] = {f: CE.sha(HERE / f) for f in ('combo_engine.py', 'signals.py', 'describe_2016_2021.py')}
out['peak_mb'] = rss(); out['secs'] = round(time.time() - t0)
(HERE / 'describe_2016_2021.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print('done', out['secs'], 's', out['peak_mb'], 'MB')
