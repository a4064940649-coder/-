"""R2008 K8 獨立版：開發窗統計量與選格（只吃淨值序列；本身不算任何策略，也不讀面板）。

獨立複核研究員自寫；沒有看 agents/r2008_redo/r2008lib.py、dev.py 的實作。
規則來源：R2008 PREREG（efcd68e60819…）3.3、四（36 格表）、五（5.1～5.4）；PERIODS.txt（放行版，核對 sha256）；
MON_R2008_CODE.txt 六 (3)、(5)；D-330 ③④。B-VOL 與 σ* 用 benchmark/benchlib.py（MON 允許）。

用法：
  python3 -I -B k8_stats.py run  <research 目錄> <navs.csv(.gz)> <capflags.json> <輸出 json> [--boot 10000]
  python3 -I -B k8_stats.py selftest <research 目錄> <輸出目錄>      # 用固定種子亂數淨值自測（種子 20261224）

輸入：
  navs.csv：長表，欄 cell,cap,shift,date,nav。
    cell＝G01～G36；cap＝100／150／200／300／500（萬元）；shift＝0～3；date＝YYYY-MM-DD；nav＝帳戶收盤淨值（扣成本）。
    每條路徑須含 DEV_START 當日與開發窗內每個交易日。
  capflags.json：{"G01": false, ...}；true＝該格標「容量不可執行」（Q5 不過）。
輸出 json：每格 sigma_star、各路徑 s、s 中位數（12 條判定路徑）、s>0 條數、Q4 兩段中位數、鄰格、s̃、Q1～Q5、合格、凍結格；
  主跑 s 的 NW 標準誤；主跑 Sharpe 差與 LW-HAC、拔靴、Memmel-JK 標準誤與「統計上不顯著」旗標；凍結格對第二名、對 G01 的 Sharpe 差。
"""
import sys, os, json, math, hashlib, argparse
import numpy as np, pandas as pd

ANN_S = 245
NW_LAG = 5
JUDGE = [(c, sh) for c in (200, 300, 500) for sh in (0, 1, 2, 3)]
MAIN = (200, 0)
ALLP = [(c, sh) for c in (100, 150, 200, 300, 500) for sh in (0, 1, 2, 3)]

# ---------- 36 格表（PREREG 第四節：A1、A2、A3 × B1、B2 × C3、C2、C1 × D1、D2）----------
CELLS = {}
g = 0
for A in ('A1', 'A2', 'A3'):
    for B in ('B1', 'B2'):
        for C in ('C3', 'C2', 'C1'):
            for D in ('D1', 'D2'):
                g += 1
                CELLS[f'G{g:02d}'] = (A, B, C, D)
CODE = {v: k for k, v in CELLS.items()}
C_ORDER = ['C1', 'C2', 'C3']

def neighbors(cell):
    A, B, C, D = CELLS[cell]
    out = []
    for A2 in ('A1', 'A2', 'A3'):
        if A2 != A: out.append(CODE[(A2, B, C, D)])
    out.append(CODE[(A, 'B2' if B == 'B1' else 'B1', C, D)])
    i = C_ORDER.index(C)
    for j in (i - 1, i + 1):
        if 0 <= j < 3: out.append(CODE[(A, B, C_ORDER[j], D)])
    out.append(CODE[(A, B, C, 'D2' if D == 'D1' else 'D1')])
    return sorted(out, key=lambda x: int(x[1:]))

# ---------- 統計 ----------
def info_ratio(d):
    d = np.asarray(d, float)
    return float(d.mean() / d.std(ddof=1) * math.sqrt(ANN_S))

def nw_var_of_mean(x, L=NW_LAG):
    """Newey–West（Bartlett 權重 1−j/(L+1)）長期變異數 ÷ T：樣本平均的變異數。分母用 T。"""
    x = np.asarray(x, float); T = len(x); e = x - x.mean()
    s = e @ e / T
    for j in range(1, L + 1):
        s += 2 * (1 - j / (L + 1)) * (e[j:] @ e[:-j]) / T
    return s / T

def se_s_nw(d):
    """s 的 HAC 標準誤（定義寫死）：√245 × NW_SE(平均 d) ÷ std(d, ddof=1)。"""
    d = np.asarray(d, float)
    return float(math.sqrt(nw_var_of_mean(d)) / d.std(ddof=1) * math.sqrt(ANN_S))

def sharpe(x):
    x = np.asarray(x, float); return float(x.mean() / x.std(ddof=1) * math.sqrt(ANN_S))

def hac_cov(Y, L=NW_LAG):
    Y = np.asarray(Y, float); T = Y.shape[0]; E = Y - Y.mean(axis=0)
    S = E.T @ E / T
    for j in range(1, L + 1):
        G = E[j:].T @ E[:-j] / T
        S += (1 - j / (L + 1)) * (G + G.T)
    return S

def se_sharpe_diff_lw(a, b, L=NW_LAG):
    """Ledoit–Wolf（2008）HAC（delta 法；Bartlett 落後 L）；二階動差口徑（分母 T），年化 √245。"""
    a = np.asarray(a, float); b = np.asarray(b, float); T = len(a)
    mu_a, mu_b = a.mean(), b.mean(); ga, gb = (a * a).mean(), (b * b).mean()
    va, vb = ga - mu_a ** 2, gb - mu_b ** 2
    grad = np.array([ga / va ** 1.5, -gb / vb ** 1.5, -mu_a / (2 * va ** 1.5), mu_b / (2 * vb ** 1.5)])
    Y = np.column_stack([a - mu_a, b - mu_b, a * a - ga, b * b - gb])
    Psi = hac_cov(Y, L)
    return float(math.sqrt(grad @ Psi @ grad / T) * math.sqrt(ANN_S))

def se_sharpe_diff_jk_memmel(a, b):
    """Jobson–Korkie 經 Memmel（2003）修正：Var＝[2−2ρ＋½(Sa²＋Sb²−2SaSbρ²)]÷T（日 Sharpe，ddof＝1），年化 √245。"""
    a = np.asarray(a, float); b = np.asarray(b, float); T = len(a)
    sa = a.mean() / a.std(ddof=1); sb = b.mean() / b.std(ddof=1); rho = np.corrcoef(a, b)[0, 1]
    v = (2 - 2 * rho + 0.5 * (sa * sa + sb * sb - 2 * sa * sb * rho * rho)) / T
    return float(math.sqrt(v) * math.sqrt(ANN_S))

def se_sharpe_diff_boot(a, b, B=10000, block=5, seed=275):
    """循環區塊拔靴（成對重抽；區塊長 5；種子 275；numpy default_rng）：B 次 Sharpe 差的樣本標準差（ddof＝1）。
    實作細節不要求與研究員相同（MON 六 (5)：只比量級）。"""
    a = np.asarray(a, float); b = np.asarray(b, float); T = len(a)
    rng = np.random.default_rng(seed); nb = int(math.ceil(T / block))
    out = np.empty(B)
    for i in range(B):
        st = rng.integers(0, T, nb)
        ix = ((st[:, None] + np.arange(block)[None, :]) % T).ravel()[:T]
        out[i] = sharpe(a[ix]) - sharpe(b[ix])
    return float(out.std(ddof=1))

def mdd(nav):
    nav = np.asarray(nav, float); peak = np.maximum.accumulate(nav)
    return float((nav / peak - 1).min())

# ---------- PERIODS ----------
def read_periods(rs):
    p = os.path.join(rs, 'agents/r2008_redo/PERIODS.txt')
    sha_doc = open(os.path.join(rs, 'agents/r2008_redo/PERIODS.sha256')).read().split()[0]
    h = hashlib.sha256(open(p, 'rb').read()).hexdigest()
    assert h == sha_doc, 'PERIODS.txt 雜湊不符'
    kv = {}
    for line in open(p, encoding='utf-8'):
        line = line.strip()
        if '=' in line and line.split('=')[0].isupper():
            k, v = line.split('=', 1); kv[k] = v
    return kv, h

# ---------- 主流程 ----------
def evaluate(rs, navs, capflags, boot=10000, bvol_fn=None):
    kv, psha = read_periods(rs)
    ds, de = kv['DEV_START'], kv['DEV_END']
    s1a, s1b, s2a, s2b = kv['Q4_SEG1_START'], kv['Q4_SEG1_END'], kv['Q4_SEG2_START'], kv['Q4_SEG2_END']
    navs = navs.copy(); navs['date'] = pd.to_datetime(navs['date'])
    ser = {}
    for (cell, cap, sh), g in navs.groupby(['cell', 'cap', 'shift']):
        s_ = g.set_index('date')['nav'].sort_index()
        s_ = s_[(s_.index >= ds) & (s_.index <= de)]
        ser[(cell, int(cap), int(sh))] = s_
    if bvol_fn is None:
        sys.path.insert(0, os.path.join(rs, 'benchmark')); import benchlib as BL
        Dat = BL.Data(start=ds)
        def bvol_fn(sig):
            out = BL.b_vol(Dat, sig); return out['nav'], out['ret']
        def sigma_fn(r):
            v, n = BL.sigma_star_from_returns(r, ds, de); return v, n
    else:
        def sigma_fn(r):
            x = np.log1p(r[(r.index > pd.Timestamp(ds)) & (r.index <= pd.Timestamp(de))].to_numpy()); return float(np.std(x, ddof=1) * math.sqrt(252)), len(x)
    res = {'periods_sha256': psha, 'dev': [ds, de], 'q4': [[s1a, s1b], [s2a, s2b]], 'cells': {}}
    Sbar = {}; tmp = {}
    for cell in CELLS:
        main = ser[(cell,) + MAIN]
        r_main = main.pct_change().dropna()
        sig, nsig = sigma_fn(r_main)
        bnav, bret = bvol_fn(sig)
        bnav = bnav[(bnav.index >= ds) & (bnav.index <= de)]
        pdates = main.index
        cal_only_bench = int(len(bnav.index.difference(pdates))); cal_only_panel = int(len(pdates.difference(bnav.index)))
        bnav = bnav.reindex(pdates, method='ffill')          # B-VOL 淨值取在面板交易日；兩日曆不同時，報酬在面板日之間連乘
        rb = np.log(bnav / bnav.shift(1)).dropna()
        paths = {}
        for (cap, sh) in ALLP:
            nv = ser[(cell, cap, sh)]
            r = np.log(nv / nv.shift(1)).dropna()
            assert r.index.equals(rb.index), f'{cell} {cap} {sh}：日期與 B-VOL 不一致'
            d = r - rb
            seg1 = d[(d.index >= s1a) & (d.index <= s1b)]; seg2 = d[(d.index >= s2a) & (d.index <= s2b)]
            paths[f'{cap}_{sh}'] = {'s': info_ratio(d), 's_seg1': info_ratio(seg1), 's_seg2': info_ratio(seg2), 'n': len(d)}
        js = [paths[f'{c}_{h}']['s'] for c, h in JUDGE]
        s_med = float(np.median(js)); npos = int(sum(x > 0 for x in js))
        q4a = float(np.median([paths[f'{c}_{h}']['s_seg1'] for c, h in JUDGE]))
        q4b = float(np.median([paths[f'{c}_{h}']['s_seg2'] for c, h in JUDGE]))
        rm = np.log(main / main.shift(1)).dropna()
        d_main = rm - rb
        mdd_c, mdd_b = mdd(main.to_numpy()), mdd(bnav.to_numpy())
        tmp[cell] = dict(rm=rm.to_numpy(), rb=rb.to_numpy())
        Sbar[cell] = s_med
        res['cells'][cell] = {
            'def': '-'.join(CELLS[cell]), 'sigma_star': sig, 'sigma_days': nsig, 'paths': paths,
            'calendar_days_only_bench': cal_only_bench, 'calendar_days_only_panel': cal_only_panel,
            's': s_med, 'n_pos_judge': npos, 'q4_seg1': q4a, 'q4_seg2': q4b,
            'mdd_main': mdd_c, 'mdd_bvol_main': mdd_b,
            's_main': info_ratio(d_main), 'se_s_main_nw': se_s_nw(d_main.to_numpy()),
            'sharpe_main': sharpe(rm), 'sharpe_bvol': sharpe(rb),
            'sharpe_diff': sharpe(rm) - sharpe(rb),
            'se_diff_lw_hac': se_sharpe_diff_lw(rm.to_numpy(), rb.to_numpy()),
            'se_diff_jk_memmel': se_sharpe_diff_jk_memmel(rm.to_numpy(), rb.to_numpy()),
            'se_diff_boot': se_sharpe_diff_boot(rm.to_numpy(), rb.to_numpy(), B=boot) if boot else None,
        }
    for cell in CELLS:
        c = res['cells'][cell]
        nb = neighbors(cell); ns = [Sbar[x] for x in nb]
        c['neighbors'] = nb
        c['s_tilde'] = 0.5 * c['s'] + 0.5 * float(np.median(ns))
        c['Q1'] = bool(c['s'] > 0 and c['n_pos_judge'] >= 9)
        c['Q2'] = bool(sum(x > 0 for x in ns) / len(ns) >= 0.5)
        c['Q3'] = bool(c['mdd_main'] >= c['mdd_bvol_main'] - 0.05)
        c['Q4'] = bool(c['q4_seg1'] > 0 and c['q4_seg2'] > 0)
        c['Q5'] = not bool(capflags.get(cell, False))
        c['qualified'] = all(c[q] for q in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5'))
        se_big = max(x for x in (c['se_diff_lw_hac'], c['se_diff_boot']) if x is not None)
        c['not_significant'] = bool(abs(c['sharpe_diff']) < 2 * se_big)
    q = [x for x in CELLS if res['cells'][x]['qualified']]
    q.sort(key=lambda x: (-res['cells'][x]['s_tilde'], -res['cells'][x]['s'], int(x[1:])))
    res['qualified'] = q
    res['frozen'] = q[0] if q else '無'
    def pair(x, y):
        a_, b_ = tmp[x]['rm'], tmp[y]['rm']
        d = {'diff': sharpe(a_) - sharpe(b_), 'se_lw_hac': se_sharpe_diff_lw(a_, b_), 'se_jk_memmel': se_sharpe_diff_jk_memmel(a_, b_),
             'se_boot': se_sharpe_diff_boot(a_, b_, B=boot) if boot else None}
        big = max(v for v in (d['se_lw_hac'], d['se_boot']) if v is not None)
        d['not_significant'] = bool(abs(d['diff']) < 2 * big); return d
    if q:
        f = q[0]
        res['frozen_vs_second'] = {'second': q[1], **pair(f, q[1])} if len(q) > 1 else None
        res['frozen_vs_G01'] = pair(f, 'G01') if f != 'G01' else None
    return res

def selftest(rs, outdir, boot=200):
    os.makedirs(outdir, exist_ok=True)
    # 1. 已知答案
    rng = np.random.default_rng(1)
    x = rng.normal(0.001, 0.01, 2000)
    assert abs(info_ratio(x) - x.mean() / x.std(ddof=1) * math.sqrt(245)) < 1e-15
    e = x - x.mean(); manual = (e @ e + 2 * sum((1 - j / 6) * (e[j:] @ e[:-j]) for j in range(1, 6))) / len(x) / len(x)
    assert abs(nw_var_of_mean(x) - manual) < 1e-18
    y = rng.normal(0.0005, 0.012, 2000)
    # LW 在 L＝0 時與 iid delta 法相同（檢查實作一致性）
    lw0 = se_sharpe_diff_lw(x, y, L=0); assert np.isfinite(lw0)
    ji = se_sharpe_diff_jk_memmel(x, y); assert 0.5 < lw0 / ji < 2.0
    # 鄰格表
    assert all(5 <= len(neighbors(c)) <= 6 for c in CELLS) and neighbors('G01') == ['G02', 'G03', 'G07', 'G13', 'G25']
    # 2. 亂數淨值（固定種子）＋假容量旗標，跑完整流程
    kv, _ = read_periods(rs)
    sys.path.insert(0, os.path.join(rs, 'benchmark')); import benchlib as BL
    Dat = BL.Data(start=kv['DEV_START'])
    idx = Dat.IDX[(Dat.IDX >= kv['DEV_START']) & (Dat.IDX <= kv['DEV_END'])]
    rng = np.random.default_rng(20261224)
    rows = []
    for cell in CELLS:
        drift = rng.normal(0.0004, 0.0002)
        for cap, sh in ALLP:
            r = rng.normal(drift, 0.015, len(idx)); r[0] = 0.0
            nav = 1e4 * cap * np.cumprod(1 + r)
            rows.append(pd.DataFrame({'cell': cell, 'cap': cap, 'shift': sh, 'date': idx.strftime('%Y-%m-%d'), 'nav': nav}))
    navs = pd.concat(rows, ignore_index=True)
    caps = {c: bool(rng.random() < 0.1) for c in CELLS}
    navs.to_csv(os.path.join(outdir, 'selftest_navs.csv.gz'), index=False)
    json.dump(caps, open(os.path.join(outdir, 'selftest_capflags.json'), 'w'))
    res = evaluate(rs, navs, caps, boot=boot)
    json.dump(res, open(os.path.join(outdir, 'selftest_result.json'), 'w'), ensure_ascii=False, indent=1)
    print('selftest ok；凍結格', res['frozen'], '；合格', len(res['qualified']))

if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mode'); ap.add_argument('rs'); ap.add_argument('rest', nargs='*'); ap.add_argument('--boot', type=int, default=10000)
    a = ap.parse_args()
    if a.mode == 'selftest':
        selftest(a.rs, a.rest[0], boot=min(a.boot, 200))
    else:
        navs_f, cap_f, out_f = a.rest
        navs = pd.read_csv(navs_f, dtype={'cell': str})
        caps = json.load(open(cap_f))
        res = evaluate(a.rs, navs, caps, boot=a.boot)
        json.dump(res, open(out_f, 'w'), ensure_ascii=False, indent=1)
        print('ok；凍結格', res['frozen'])
