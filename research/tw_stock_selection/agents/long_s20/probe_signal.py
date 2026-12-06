#!/usr/bin/env python3
"""LONG-S20 探查（訊號層；沒有任何帳戶模擬、沒有任何報酬）。python3 -I -B probe_signal.py → 印到螢幕（存成 probe_log.txt）。
印出：面板與營收範圍；特徵驗收（B2／MASK 由本題 D、μ、σ 重組的 SURGE＝longtool 原分數；MASK 2016-01 起＝原 s20lib.growth_features 寫法；
B2＝MASK（營收月 ≥ 2016-01）；純 Python 獨立重算）；F1 名單（位移 0）上的特徵涵蓋率、各規則留下比例（原門檻、不重算）、長期訓練段 F1 分位數（只描述）。"""
import sys, time, random
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import s20long as SL                                            # noqa: E402
T = SL.T

t0 = time.time()
print('probe start', time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()), 'UTC')
P, U = SL.setup()
print('panel', P.T, 'rows x', P.N, 'cols;', P.IDX[0].date(), '~', P.IDX[-1].date(), '; t0', P.IDX[P.t0].date())
F = {r: SL.get_feat(r) for r in ('B2', 'MASK')}
Rv = F['B2']['Rv']
print('revenue months', Rv.index[0], '~', Rv.index[-1], '; k_n non-null', {n: int(F['B2']['k'][n].notna().sum()) for n in (1, 2, 3)})

# A5a：用本題的 D、μ、σ 重組 SURGE z，與 longtool 原分數比
for r in ('B2', 'MASK'):
    S = T.surge_rt(r)['S'].to_numpy(float)
    Dm = F[r]['Dm'].to_numpy(float).copy()
    if r == 'B2':
        for n in (1, 2, 3):
            Dn = SL.S71._d_b2(Rv, F['B2']['k'][n]).to_numpy(float)
            rows = np.asarray((Rv.index == pd.Period(f'2013-{n:02d}', 'M')) if n < 3 else (Rv.index >= pd.Period('2013-03', 'M')))
            Dm[rows] = Dn[rows]
    mu = F[r]['mu'].to_numpy(float); sg = F[r]['sigma'].to_numpy(float)
    with np.errstate(invalid='ignore'):
        Z = (Dm - mu) / sg
    fs, fz = np.isfinite(S), np.isfinite(Z)
    both = fs & fz
    rel = np.abs(Z[both] - S[both]) / np.maximum(1, np.abs(S[both]))
    print(f'A5a {r}: SURGE finite {int(fs.sum())}; finite where SURGE finite but z nan {int((fs & ~fz).sum())}; max rel diff {rel.max():.2e}')

# A5b：MASK 2016-01 起＝原 s20lib.growth_features 的寫法（s17lib.rev_family STD）
Fo = SL.s17lib.rev_family(P, defs=['STD'])
Do = Fo['Rv'] - Fo['Rv'].shift(12); Do[Do.index.year == 2013] = np.nan
MU, SG, NP = SL._msnp(Do.to_numpy(float))
ok = np.isfinite(Fo['S']['STD'].to_numpy())
MSo = np.where(ok, MU / SG, np.nan); NPo = np.where(ok, NP, np.nan)
rows = np.asarray(Fo['Rv'].index >= pd.Period('2016-01', 'M'))
assert Fo['Rv'].index.equals(Rv.index)
print('A5b MASK vs original s20lib formula (>=2016-01): MS equal', bool(np.array_equal(MSo[rows], F['MASK']['MS'].to_numpy()[rows], equal_nan=True)),
      '; NPOS12 equal', bool(np.array_equal(NPo[rows], F['MASK']['NPOS12'].to_numpy()[rows], equal_nan=True)))
del Fo, Do, MU, SG, NP, MSo, NPo
r15 = np.asarray(Rv.index >= pd.Period('2016-01', 'M'))
for f in ('MS', 'MU', 'NPOS12'):
    print(f'A5c B2==MASK (>=2016-01) {f}:', bool(np.array_equal(F['B2'][f].to_numpy()[r15], F['MASK'][f].to_numpy()[r15], equal_nan=True)))

# A5d：純 Python 獨立重算（B2、MASK 各：15 格 2013-01～2014-12 有值、15 格全期有值、10 格缺值）
rng = random.Random(20261206)
mi08 = list(Rv.index).index(SL.FIRST_MONTH)
for r in ('B2', 'MASK'):
    msv = F[r]['MS'].to_numpy(); npv = F[r]['NPOS12'].to_numpy(); muv = F[r]['mu'].to_numpy(); sgv = F[r]['sigma'].to_numpy()
    fin = np.argwhere(np.isfinite(msv))
    i13 = list(Rv.index).index(pd.Period('2013-01', 'M'))
    near = fin[(fin[:, 0] >= i13) & (fin[:, 0] < i13 + 24)]
    nan = np.argwhere(~np.isfinite(msv[mi08:])) + [mi08, 0]
    nan = nan[Rv.notna().any().to_numpy()[nan[:, 1]]]
    picks = ([tuple(near[rng.randrange(len(near))]) for _ in range(15)] if len(near) else []) + [tuple(fin[rng.randrange(len(fin))]) for _ in range(15)] + \
            [tuple(nan[rng.randrange(len(nan))]) for _ in range(10)]
    bad = 0; mx = 0.0; nfin = 0
    for i, j in picks:
        code = Rv.columns[j]
        x = SL.indep_feature(Rv, F['B2']['k'], r, int(i), code)
        y_fin = np.isfinite(msv[i, j])
        if x is None:
            # 缺值格：特徵缺值，或 SURGE 缺值（特徵只在 SURGE 有值處給值）
            bad += int(y_fin)
            continue
        if not y_fin:
            # 獨立算有值但特徵缺值：只有當 SURGE 本身缺值（當月 D 缺）才合理
            bad += int(np.isfinite(T.surge_rt(r)['S'].to_numpy()[i, j]))
            continue
        nfin += 1
        mu, s, npos = x
        rel = max(abs(mu - muv[i, j]) / max(1, abs(mu)), abs(s - sgv[i, j]) / max(1, abs(s)))
        mx = max(mx, rel); bad += int(rel > 1e-8 or npos != npv[i, j])
    print(f'A5d independent {r}: picks {len(picks)} (near 2013-14: {min(15, len(near))}), finite compared {nfin}, mismatch {bad}, max rel {mx:.2e}')

# F1 名單（位移 0）
for r in ('B2', 'MASK'):
    sg = SL.get_sig(r, 0)
    rows_ = []
    for x in sg['info']:
        m = pd.Period(x['month'], 'M')
        for c in x['targets']:
            rows_.append((m, x['sig_date'], c, F[r]['MS'].at[m, c], F[r]['MU'].at[m, c], F[r]['NPOS12'].at[m, c]))
    df = pd.DataFrame(rows_, columns=['month', 'sig_date', 'code', 'MS', 'MU', 'NPOS12'])
    tr = df[df['month'] <= SL.TRAIN_LAST_MONTH]; va = df[df['month'] >= SL.VALID_FIRST_MONTH]
    print(f'--- F1 {r} shift0: signal months {len(sg["info"])} ({sg["info"][0]["month"]}..{sg["info"][-1]["month"]}); targets {len(df)}; '
          f'train months {tr["month"].nunique()} targets {len(tr)}; valid months {va["month"].nunique()} targets {len(va)}; '
          f'feature NaN among targets: MS {int(df["MS"].isna().sum())} NPOS12 {int(df["NPOS12"].isna().sum())}')
    print('    first train sig_date', tr['sig_date'].min(), 'last', tr['sig_date'].max(), '; first valid sig_date', va['sig_date'].min(), 'last', va['sig_date'].max())
    n0 = sum(1 for x in sg['info'] if len(x['targets']) == 0)
    print('    months with 0 targets', n0, '; 2013-01..2015-12 signal months', sum(1 for x in sg['info'] if '2013-01' <= x['month'] <= '2015-12'))
    for rid in SL.CAND + ['LOW']:
        ru = SL.RULE[rid]
        kf = lambda d: float(np.mean([SL.keep_value(F[r], ru, m, c) for m, c in zip(d['month'], d['code'])])) if len(d) else float('nan')
        sub = {nm: kf(df[(df['month'] >= pd.Period(a, 'M')) & (df['month'] <= pd.Period(b, 'M'))])
               for nm, (a, b) in (('0801_1212', ('2008-01', '2012-12')), ('1301_1512', ('2013-01', '2015-12')), ('1601_1811', ('2016-01', '2018-11')))}
        print(f'    keep {rid:5s} train {kf(tr):.3f} valid {kf(va):.3f}  sub ' + ' '.join(f'{k} {v:.3f}' for k, v in sub.items()))
    q = np.quantile(tr['MS'].to_numpy(float), [1 / 3, 0.5, 2 / 3])
    qn = np.quantile(tr['NPOS12'].to_numpy(float), [1 / 3, 0.5, 2 / 3])
    print(f'    long-train F1 quantiles (descriptive only, NOT used): MS {np.round(q, 4).tolist()} NPOS12 {qn.tolist()} MU_mean {tr["MU"].mean():.3f}')
    print('    Spearman (train F1): MS~NPOS12 %.3f MS~MU %.3f' % (tr[['MS', 'NPOS12']].corr('spearman').iloc[0, 1], tr[['MS', 'MU']].corr('spearman').iloc[0, 1]))
    # 大贏家代號的特徵（原 S20 BIG）
    for c in ['2408', '3653', '1325', '2603']:
        d = df[df['code'] == c]
        print(f'    {c}: F1 months {len(d)}; MS ' + ' '.join(f'{str(m)}:{v:.2f}' for m, v in list(zip(d['month'], d['MS']))[:12]))
print('probe end', time.strftime('%Y-%m-%d %H:%M:%S', time.gmtime()), 'UTC', f'{time.time()-t0:.0f}s', 'maxrss', T.rss_mb(), 'MB')
