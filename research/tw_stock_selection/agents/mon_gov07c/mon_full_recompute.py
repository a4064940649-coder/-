#!/usr/bin/env python3
"""MON R2008 全期版第 10 步獨立重算（寫於執行之前）。
引擎與 B-VOL 建構沿用鎖定的 r2008lib.run_cell、benchlib；以下統計全部自寫，不 import full.py、不用 r2008lib 的 s_stat、select、neighbors、cell_summary、mdd、cagr，也不用 mtlib.pbo_cscv、longlib.dsr：
  s、分段 s、σ* 對應的 B-VOL 對數報酬、最大回撤與日期、年化兩口徑、Sharpe、逐年、三段、鄰格、s̃、Q1～Q5、選格、HAC 標準誤、PBO（CSCV）、DSR。
標準誤 LW 拔靴（種子 275、10,000 次）呼叫 r2008lib.sharpe_diff：只對 G13、G14、G01 對 B-VOL，另加 G14 對 G01、G14 對 G18（事前登記 5.1 要求的「與第二名、與現行的差」）。
比對：part 檔三份逐欄、FULL_TABLE、FULL_RESULTS、FULL_SENS；日報酬序列三份；截到 2018-12-28 的日報酬對 r2008_redo/series/dev_U1_r.csv.gz。
輸出 mon_full_recompute_result.json（本資料夾）。用法：先 `mon_full_recompute.py N0`（另開程序；引擎不准同一程序換除權息版本），再 `mon_full_recompute.py main`（U1、MASK 與全部彙整）。
第一次執行（v1，commit 651b3f64）U1 全部相符後，在切換 N0 時被引擎擋下、沒有寫出結果；v2 只改執行順序與分程序，計算式一字未改。"""
import sys, json, gc, math, time, csv, re, pickle
from itertools import combinations
from statistics import NormalDist
from pathlib import Path
import numpy as np, pandas as pd
H = Path(__file__).resolve().parent; AG = H.parent; FD = AG / 'r2008_full'; RD = AG / 'r2008_redo'
MODE = sys.argv[1]; assert MODE in ('N0', 'main')
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon_score_table/n0.pkl')
OUT = H / 'mon_full_recompute_result.json'
assert not OUT.exists(), '結果檔已存在'
sys.path.insert(0, str(FD))
import fulllib as F
R = F.R
F.check_r2008_lock(); B = R.benchlib()
S0, S1 = pd.Timestamp('2008-01-02'), pd.Timestamp('2026-10-22')
A_, B_, C_, D_ = ('A1', 'A2', 'A3'), ('B1', 'B2'), ('C3', 'C2', 'C1'), ('D1', 'D2')
CELLS = [f'{a}-{b}-{c}-{d}' for a in A_ for b in B_ for c in C_ for d in D_]        # 格表順序：C3、C2、C1；D1、D2
assert CELLS == list(R.CELLS)
GID = {c: f'G{i + 1:02d}' for i, c in enumerate(CELLS)}
CAPS, SH = (1000000., 1500000., 2000000., 3000000., 5000000.), (0, 1, 2, 3)
ALL = [(c, s) for s in SH for c in CAPS]; J12 = [(c, s) for c, s in ALL if c >= 2e6]
key = lambda c, s: f'{int(c // 10000)}萬|+{s}'
Y = math.sqrt(245.0)


def lr(n):
    v = np.log(n.to_numpy(float)); return pd.Series(v[1:] - v[:-1], index=n.index[1:])


def ir(d):
    d = np.asarray(d, float); m = d.sum() / len(d); return m / math.sqrt(((d - m) ** 2).sum() / (len(d) - 1)) * Y


def ddx(n):
    v = n.to_numpy(float); pk = np.maximum.accumulate(v); x = v / pk - 1; i = int(np.argmin(x)); p = int(np.argmax(v[:i + 1]))
    rec = [k for k in range(i, len(v)) if v[k] >= v[p]]
    return float(x[i]), dict(mdd=float(x[i]), peak=str(n.index[p].date()), trough=str(n.index[i].date()), recovered=(str(n.index[rec[0]].date()) if rec else None))


a245 = lambda n: float((n.iloc[-1] / n.iloc[0]) ** (245.0 / (len(n) - 1)) - 1)
acal = lambda n: float((n.iloc[-1] / n.iloc[0]) ** (365.25 / (n.index[-1] - n.index[0]).days) - 1)


def yrs(n):
    o, prev = {}, float(n.iloc[0])
    for y in range(2008, 2027):
        e = float(n[n.index.year == y].iloc[-1]); o[str(y)] = e / prev - 1; prev = e
    return o


def seg3(n):
    o = {}
    for k, a, b in (('y2008_2012', 2008, 2012), ('y2013_2018', 2013, 2018), ('y2019_2026', 2019, 2026)):
        i = [t for t, y in enumerate(n.index.year) if a <= y <= b]; st = max(i[0] - 1, 0); o[k] = a245(n.iloc[st:i[-1] + 1])
    return o


def hac_s(d, q=5):
    d = np.asarray(d, float); T = len(d); e = d - d.mean(); v = (e @ e) / T
    for L in range(1, q + 1):
        v += 2 * (1 - L / (q + 1)) * (e[L:] @ e[:-L]) / T
    return math.sqrt(v / T) / d.std(ddof=1) * Y


def bvol(nm, zero=False):
    sg, nd = B.sigma_star_from_returns((nm / nm.shift(1) - 1).dropna(), '2008-01-02', '2026-10-22')
    D = B._truncate_data(B.Data(start=S0), S1)
    if zero:
        D.rf = np.zeros_like(np.asarray(D.rf, float))
    n = B.b_vol(D, sg)['nav']; n = n.reindex(n.index.union(nm.index)).ffill().reindex(nm.index); assert np.isfinite(n).all()
    return float(sg), int(nd), n


def nbr(c):
    a, b, k, d = c.split('-'); o = [f'{x}-{b}-{k}-{d}' for x in A_ if x != a] + [f'{a}-{x}-{k}-{d}' for x in B_ if x != b] + [f'{a}-{b}-{k}-{x}' for x in D_ if x != d]
    return o + [f'{a}-{b}-{x}-{d}' for x in ('C1', 'C2', 'C3') if abs(int(x[1]) - int(k[1])) == 1]


def pick(S, N, Q3, Q4, Q5):
    t = {}
    for c in CELLS:
        q = [S[x] for x in nbr(c)]
        t[c] = dict(s=S[c], n_pos=N[c], s_tilde=0.5 * S[c] + 0.5 * float(np.median(q)), Q1=S[c] > 0 and N[c] >= 9, Q2=sum(x > 0 for x in q) * 2 >= len(q), Q3=Q3[c], Q4=Q4[c], Q5=Q5[c])
        t[c]['ok'] = bool(all(t[c][f'Q{i}'] for i in range(1, 6)))
    r = sorted((c for c in CELLS if t[c]['ok']), key=lambda c: (-t[c]['s_tilde'], -t[c]['s'], CELLS.index(c)))
    return t, r


res = dict(mismatch=[], compared=0, maxabs={}, series={}); t00 = time.time()


def eq(tag, a, b, tol=1e-10):
    res['compared'] += 1; g = tag.split('|')[0]
    if isinstance(a, (bool, np.bool_)) or isinstance(b, (bool, str)) or a is None or b is None:
        if a != b:
            res['mismatch'].append([tag, str(a), str(b)])
        return
    d = abs(float(a) - float(b)); res['maxabs'][g] = max(res['maxabs'].get(g, 0.0), d)
    if not d <= tol:
        res['mismatch'].append([tag, float(a), float(b)])


KEEP = {}; SEL = {}
CAPQ = {c: not v['capacity_unexecutable'] for c, v in json.loads((FD / 'CAPCHECK_FULL.json').read_text())['cells'].items()}
R.set_div('N0' if MODE == 'N0' else 'U1'); T = R.engine(); F.check_odd_engine()
for tag, rule in ((('N0', 'B2'),) if MODE == 'N0' else (('U1', 'B2'), ('MASK', 'MASK'))):
    P, U = T.panel(); assert P.IDX[P.t0] == S0 and P.IDX[-1] == S1
    Z, _x = R.scores(P, rule); del _x; gc.collect()
    X = json.loads((FD / 'series' / f'full_part_{tag}.json').read_text())['cells']
    rr = pd.read_csv(FD / 'series' / f'full_{tag}_r.csv.gz', index_col=0, parse_dates=True); dd = pd.read_csv(FD / 'series' / f'full_{tag}_d.csv.gz', index_col=0, parse_dates=True)
    e50 = pd.Series(np.asarray(P.E50, float), index=P.IDX).loc[S0:S1]; e_c = a245(e50); Sd, Nd, q3, q4 = {}, {}, {}, {}; MR, MD = {}, {}; mr = md = 0.0
    for c in CELLS:
        run = lambda cap, s: R.run_cell(T, P, U, Z, c, cap, s).nav.loc[S0:S1].astype(float)
        nm = run(2e6, 0); sg, nd, bn = bvol(nm); rb = lr(bn); rm = lr(nm); W = X[c]
        rb0 = lr(bvol(nm, True)[2]) if tag == 'U1' else None
        s_, seg, s0 = {}, {}, {}; half = len(rm) // 2
        for cap, s in (ALL if tag == 'U1' else J12):
            n = nm if (cap, s) == (2e6, 0) else run(cap, s); r = lr(n); d = (r - rb).to_numpy(); k = key(cap, s); w = W['paths'][k]
            s_[k] = ir(d); seg[k] = (ir(d[:half]), ir(d[half:]))
            if rb0 is not None:
                s0[k] = ir((r - rb0).to_numpy())
            for z, v in (('s', s_[k]), ('cagr', a245(n)), ('cagr_cal', acal(n)), ('mdd', ddx(n)[0]), ('sharpe', ir(r)), ('ex_cagr_vs_0050', a245(n) - e_c), ('ex_cagr_vs_bvol', a245(n) - a245(bn))):
                eq(f'{tag}.path|{c}|{k}|{z}', v, w[z])
            eq(f'{tag}.path|{c}|{k}|seg1', seg[k][0], w['s_seg'][0]); eq(f'{tag}.path|{c}|{k}|seg2', seg[k][1], w['s_seg'][1])
        js = [s_[key(*x)] for x in J12]; Sd[c] = float(np.median(js)); Nd[c] = sum(x > 0 for x in js)
        sm = [float(np.median([seg[key(*x)][i] for x in J12])) for i in (0, 1)]; q4[c] = sm[0] > 0 and sm[1] > 0
        m1, dts = ddx(nm); m2 = ddx(bn)[0]; q3[c] = m1 >= m2 - 0.05
        for z, v in (('s_median', Sd[c]), ('n_pos', Nd[c]), ('Q3', q3[c]), ('Q4', q4[c]), ('sigma_star', sg), ('sigma_days', nd), ('mdd_main', m1), ('mdd_bvol', m2), ('s_nw_se_main', hac_s((rm - rb).to_numpy()))):
            eq(f'{tag}.cell|{c}|{z}', v, W[z])
        for i in (0, 1):
            eq(f'{tag}.cell|{c}|segmed{i}', sm[i], W['seg_s_median'][i])
        for z in ('peak', 'trough', 'recovered'):
            eq(f'{tag}.cell|{c}|{z}', dts[z], W['drawdown_main'][z])
        if rb0 is not None:
            eq(f'{tag}.cell|{c}|rate0', float(np.median([s0[key(*x)] for x in J12])), W['rate0']['s_median'])
        M = W['main']
        for z, v in (('cagr', a245(nm)), ('cagr_cal', acal(nm)), ('sharpe', ir(rm)), ('bvol_cagr', a245(bn)), ('bvol_cagr_cal', acal(bn)), ('bvol_sharpe', ir(rb)), ('bvol_mdd', m2)):
            eq(f'{tag}.main|{c}|{z}', v, M[z])
        for nn, a, b in ((nm, 'yearly', 'seg3_cagr'), (bn, 'bvol_yearly', 'bvol_seg3_cagr')):
            for y, v in yrs(nn).items():
                eq(f'{tag}.main|{c}|{a}{y}', v, M[a][y])
            for y, v in seg3(nn).items():
                eq(f'{tag}.main|{c}|{b}{y}', v, M[b][y])
        assert (rr.index == rm.index).all(); mr = max(mr, float((rm - rr[c]).abs().max())); md = max(md, float((rm - rb - dd[c]).abs().max())); MR[c], MD[c] = rm, rm - rb
        gc.collect()
    res['series'][tag] = dict(max_abs_r=mr, max_abs_d=md, n=len(rr)); t, rk = pick(Sd, Nd, q3, q4, CAPQ); SEL[tag] = (t, rk); KEEP[tag] = (MR, MD, nm, bn)
    if tag == 'U1':
        n50 = e50
    print(tag, f'{time.time() - t00:.0f}s', rk[:1], len(res['mismatch']), flush=True); del Z; gc.collect()
if MODE == 'N0':
    pickle.dump(dict(SEL=SEL, res=res), open(TMP, 'wb')); print('N0 done', res['compared'], len(res['mismatch']), res['maxabs'], res['series']); sys.exit(0)
_n = pickle.load(open(TMP, 'rb')); SEL['N0'] = _n['SEL']['N0']; res['series']['N0'] = _n['res']['series']['N0']; res['compared'] += _n['res']['compared']; res['mismatch'] += _n['res']['mismatch']; res['maxabs'].update(_n['res']['maxabs'])
# ---- 選格、表、敏感度
FR = json.loads((FD / 'FULL_RESULTS.json').read_text()); FS = json.loads((FD / 'FULL_SENS.json').read_text()); t, rk = SEL['U1']
eq('sel|top', rk[0], FR['top']); eq('sel|ranking', ','.join(rk), ','.join(FR['ranking'])); order = sorted(CELLS, key=lambda c: (-t[c]['s_tilde'], -t[c]['s'], CELLS.index(c)))
eq('sel|order', ','.join(order), ','.join(FR['rank_by_s_tilde']))
for c in CELLS:
    for z in ('s', 'n_pos', 's_tilde', 'Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok'):
        eq(f'sel|{c}|{z}', t[c][z], FR['table'][c][z])
for tag in ('N0', 'MASK'):
    eq(f'sens|{tag}', SEL[tag][1][0] if SEL[tag][1] else None, FS[tag]['top'])
    for c in CELLS:
        eq(f'sens|{tag}|{c}|s', SEL[tag][0][c]['s'], FS[tag]['cells'][c]['s_median']); eq(f'sens|{tag}|{c}|Q3', SEL[tag][0][c]['Q3'], FS[tag]['cells'][c]['Q3']); eq(f'sens|{tag}|{c}|Q4', SEL[tag][0][c]['Q4'], FS[tag]['cells'][c]['Q4'])
eq('sens|weak_mask_s', SEL['MASK'][0][rk[0]]['s'], FS['top_weaknesses']['v_mask_s'])
TB = pd.read_csv(FD / 'FULL_TABLE.csv'); XU = json.loads((FD / 'series' / 'full_part_U1.json').read_text())
for i, c in enumerate(order):
    w = TB.iloc[i]; eq(f'table|{c}|row', c + ('（現行）' if c == CELLS[0] else ''), w['row']); m = XU['cells'][c]['main']
    for z, v in (('cagr', m['cagr']), ('cagr_cal', m['cagr_cal']), ('mdd', m['mdd']), ('sharpe', m['sharpe']), ('ex_cagr_vs_0050', m['ex_cagr_vs_0050']), ('ex_cagr_vs_bvol', m['ex_cagr_vs_bvol']), ('bvol_cagr', m['bvol_cagr']), ('bvol_mdd', m['bvol_mdd']), ('s', t[c]['s']), ('s_tilde', t[c]['s_tilde']), ('n_pos', t[c]['n_pos'])):
        eq(f'table|{c}|{z}', v, w[z], 6e-7)
    for y in range(2008, 2027):
        eq(f'table|{c}|y{y}', m['yearly'][str(y)], w[f'y{y}'], 6e-7)
    for z in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok'):
        eq(f'table|{c}|{z}', str(bool(t[c][z])), str(w[z]))
w = TB.iloc[36]; m50, d50 = ddx(n50)
for z, v in (('cagr', a245(n50)), ('cagr_cal', acal(n50)), ('mdd', m50), ('sharpe', ir(lr(n50)))):
    eq(f'table|0050|{z}', v, w[z], 6e-7)
# ---- PBO（自寫 CSCV）
MR, MD, _, _ = KEEP['U1']; M = np.column_stack([MD[c].to_numpy() for c in CELLS]); Tn = len(M) // 16; M = M[len(M) - 16 * Tn:]; bl = [M[i * Tn:(i + 1) * Tn] for i in range(16)]
s1 = np.array([b.sum(0) for b in bl]); s2 = np.array([(b * b).sum(0) for b in bl]); neg = tot = 0; allb = set(range(16)); picks = {}
for cb in combinations(range(16), 8):
    oo = sorted(allb - set(cb)); pf = []
    for ix in (list(cb), oo):
        n = Tn * 8; mu = s1[ix].sum(0) / n; pf.append(mu / np.sqrt((s2[ix].sum(0) - n * mu * mu) / (n - 1)))
    j = int(np.argmax(pf[0])); rank = 1 + (pf[1] < pf[1][j]).sum(); picks[GID[CELLS[j]]] = picks.get(GID[CELLS[j]], 0) + 1; neg += rank / 37.0 <= 0.5; tot += 1
eq('pbo|pbo', neg / tot, FR['PBO']['pbo']); eq('pbo|n', tot, FR['PBO']['n_combos'])
# ---- DSR（自寫；SR 變異數取 longlib 的常數 SRV）
src = (AG / 'long_base_v3' / 'longlib.py').read_text(encoding='utf-8'); SRV = float(re.search(r'^SRV\s*=\s*([0-9.eE+-]+)', src, re.M).group(1)) if re.search(r'^SRV\s*=\s*([0-9.eE+-]+)', src, re.M) else None
rows = list(csv.DictReader(open(AG.parent / 'governance' / 'trial_registry.csv', encoding='utf-8')))
row = [r for r in rows if r['序'] == '434'][0]; N1 = int(row['累計N'].replace(',', '')); N2 = int(re.search(r'N_upper：\s*[\d,]+\s*→\s*([\d,]+)', row['對帳備註']).group(1).replace(',', ''))
ND = NormalDist(); res['DSR'] = dict(N=N1, N_upper=N2, SRV=SRV)


def dsr(r, n):
    r = r.to_numpy(float); T = len(r); e = r - r.mean(); sr = r.mean() / r.std(ddof=1); m2, m3, m4 = (e ** 2).mean(), (e ** 3).mean(), (e ** 4).mean()
    sk = m3 / m2 ** 1.5 * math.sqrt(T * (T - 1)) / (T - 2); g2 = m4 / m2 ** 2 - 3; ku = ((T + 1) * g2 + 6) * (T - 1) / ((T - 2) * (T - 3)) + 3
    ex = math.sqrt(SRV / 245) * ((1 - 0.5772156649) * ND.inv_cdf(1 - 1 / n) + 0.5772156649 * ND.inv_cdf(1 - 1 / (n * math.e)))
    return ND.cdf((sr - ex) * math.sqrt(T - 1) / math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr * sr))


if SRV:
    for c in (rk[0], CELLS[0]):
        for z, n in (('DSR_full', N1), ('DSR_upper', N2)):
            v = dsr(MR[c], n); eq(f'dsr|{GID[c]}|{z}', v, FR['DSR']['cells'][c][z]); res['DSR'][f'{GID[c]}|{z}'] = v
eq('dsr|N', N1, FR['DSR']['N_full']); eq('dsr|N_upper', N2, FR['DSR']['N_upper'])
# ---- 事前預期 F3：排名相關（s̃）
rho = lambda a, b: float(pd.Series([SEL[a][0][c]['s_tilde'] for c in CELLS]).corr(pd.Series([SEL[b][0][c]['s_tilde'] for c in CELLS]), method='spearman'))
res['rank_corr'] = {'U1_N0': rho('U1', 'N0'), 'U1_MASK': rho('U1', 'MASK')}
# ---- 開發窗前綴
dv = pd.read_csv(RD / 'series' / 'dev_U1_r.csv.gz', index_col=0, parse_dates=True)
res['dev_prefix'] = dict(n=len(dv), last=str(dv.index[-1].date()), max_abs=max(float((MR[c].reindex(dv.index) - dv[c]).abs().max()) for c in CELLS))
# ---- 現行格對保留窗（保留窗另行縮放資金，不預期逐位相同；只量差距）
hn = pd.read_csv(RD / 'HOLDOUT_NAVS.csv.gz', index_col=0, parse_dates=True)[f'{CELLS[0]}|200萬|+0']; a = lr(hn); b = MR[CELLS[0]].reindex(a.index); q = (a - b).abs()
res['holdout_G01'] = dict(n=len(a), n_identical=int((q < 1e-7).sum()), max_abs_daily=float(q.max()), cum_ratio=float(math.exp((b - a).sum()) - 1), cagr_full=float(math.exp(b.sum() * 245 / len(b)) - 1), cagr_holdout=float(math.exp(a.sum() * 245 / len(a)) - 1))
wn = pd.read_csv(RD / 'WF_NAVS.csv.gz', index_col=0, parse_dates=True)['E0|200萬|+0']; a = lr(wn); b = MR[CELLS[0]].reindex(a.index); q = (a - b).abs()
res['wf_G01'] = dict(n=len(a), n_identical=int((q < 1e-7).sum()), max_abs_daily=float(q.max()), cagr_full=float(math.exp(b.sum() * 245 / len(b)) - 1), cagr_wf=float(math.exp(a.sum() * 245 / len(a)) - 1))
# ---- 顯著性（與第二名、與現行；PREREG 5.1）
G = {v: k for k, v in GID.items()}; res['sig'] = {}
for a in ('G13', 'G14', 'G01'):
    c = G[a]; z = R.sharpe_diff(MR[c].to_numpy(), (MR[c] - MD[c]).to_numpy(), nboot=10000); res['sig'][f'{a} 對 B-VOL'] = z
    for k in ('diff', 'se_lw_hac', 'se_boot'):
        eq(f'sig|{a}|{k}', z[k], FR['report_cells'][c]['sharpe_vs_bvol_main'][k], 1e-9)
for a, b in (('G14', 'G01'), ('G14', 'G18'), ('G14', 'G26'), ('G14', 'G13')):
    res['sig'][f'{a} 對 {b}'] = R.sharpe_diff(MR[G[a]].to_numpy(), MR[G[b]].to_numpy(), nboot=10000)
res['summary'] = dict(compared=res['compared'], n_mismatch=len(res['mismatch']), top={k: (GID[v[1][0]] if v[1] else None) for k, v in SEL.items()}, eligible={k: [GID[c] for c in v[1]] for k, v in SEL.items()},
                      stilde_top5=[(GID[c], round(t[c]['s_tilde'], 4), t[c]['Q3']) for c in order[:5]], pbo=neg / tot, pbo_is_best_share={k: round(v / tot, 3) for k, v in sorted(picks.items(), key=lambda x: -x[1])[:6]}, runtime_s=round(time.time() - t00))
OUT.write_text(json.dumps(res, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, 'item') else str(o)), encoding='utf-8')
print(json.dumps({k: res[k] for k in ('summary', 'rank_corr', 'maxabs', 'series', 'dev_prefix', 'holdout_G01', 'wf_G01', 'DSR')}, ensure_ascii=False, indent=1, default=str)); print(res['mismatch'][:15])
