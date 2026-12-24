#!/usr/bin/env python3
"""R2008-FULL 全期容量檢核的獨立抽核（CAP_SPOTCHECK_PLAN.md；獨立複核研究員）。
不讀 agents/r2008_full/capcheck_full.py、fulllib.py；不讀研究員的容量結果（比對另由 compare 模式在提交後做）。
引擎：已登記的 R2008 引擎 r2008lib.run_cell（longtool v3、W10、嚴成本、DIV-U1、B2 營收銜接），全期 2008-01-02～2026-10-22。
我自己只加被動掛勾：size 掛勾原樣回傳引擎的 u；account 掛勾回傳 None；第一條路徑另跑一次不掛勾，比對淨值與交易逐位相同（被動性驗證）。
定義照 agents/r2008_full/PREREG.txt 3.6 與 agents/r2008_redo/capcheck.py 檔頭（#3、#4 兩口徑、#9、#6、0050 接近 0；整股／零股兩時代與三段分段）。
只輸出比例、次數、日期序號；不輸出報酬、淨值、代號、名單。
用法：python3 -I -B cap_spotcheck.py run <out.json> <格,格,...> <路徑,路徑,...>     路徑寫法 200:0
"""
import sys, os, json, time, gc, resource, hashlib
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / 'agents' / 'r2008_redo'))
import r2008lib as R                                               # noqa: E402

START, END = pd.Timestamp('2008-01-02'), pd.Timestamp('2026-10-22')
ODD = pd.Timestamp('2020-10-26')
SEG3 = (('2008～2012', '2008-01-01', '2012-12-31'), ('2013～2018', '2013-01-01', '2018-12-31'), ('2019～2026', '2019-01-01', '2026-12-31'))
E50_EARLY = ROOT / 'agents' / 'r2008_redo' / 'series' / 'capcheck_e50raw.csv'   # R2008 已稽核的 0050 原始收盤（≤2018-12-28；dcf0722dbb57…）
E50_EARLY_SHA = 'dcf0722dbb57'
GID2DEF = {v: k for k, v in R.GID.items()}


def rss_gb():
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e6


def summ(x, th=None):
    x = np.asarray([v for v in x if np.isfinite(v)], float)
    if not len(x):
        return dict(n=0, median=None, min=None, share_ge=None, mean=None)
    o = dict(n=int(len(x)), median=float(np.median(x)), min=float(x.min()), mean=float(x.mean()))
    if th is not None:
        o['share_ge'] = float((x >= th - 1e-12).mean())
    return o


def by_parts(dates, vals, th):
    d = pd.DatetimeIndex(dates); v = np.asarray(vals, float)
    out = {'all': summ(v, th), 'whole_lot_era': summ(v[d < ODD], th), 'odd_lot_era': summ(v[d >= ODD], th)}
    for name, a, b in SEG3:
        m = (d >= pd.Timestamp(a)) & (d <= pd.Timestamp(b)); out[name] = summ(v[m], th)
    return out


def run_path(T, P, U, Z, cell_def, cap, shift, e50raw, passive_check=False):
    SZ = []; AC = {}

    def size(ctx):
        cat = None                                                                              # 排除類別自寫（照 capcheck.py 檔頭 MON C1）
        free = ctx.free; o = P.O[ctx.t, ctx.j]
        if free <= 0:
            cat = 'noslot'
        elif not (np.isfinite(o) and o > 0):
            cat = 'noopen'
        elif o >= P.LIMUP[ctx.t, ctx.j] - 1e-9:
            cat = 'limup'
        SZ.append((int(ctx.t), int(ctx.j), float(ctx.u), cat))
        return ctx.u

    def account(ctx):
        AC[int(ctx.t)] = float(ctx.v50)                                                         # 前一天收盤的 v50
        return None

    r = R.run_cell(T, P, U, Z, cell_def, cap, shift, hooks=dict(size=size, account=account))
    passive = None
    if passive_check:
        r0 = R.run_cell(T, P, U, Z, cell_def, cap, shift)
        kc = ['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'shares', 'why']
        passive = bool(np.array_equal(r0.nav.to_numpy(), r.nav.to_numpy(), equal_nan=True) and len(r0.lg) == len(r.lg)
                       and r0.lg[kc].reset_index(drop=True).equals(r.lg[kc].reset_index(drop=True)))
        del r0
    nav = r.nav; lg = r.lg; st = r.st; info = r.S2['info']
    idx = P.IDX
    # 買進成交：lg 的 ent_t、j、shares；成交參考價取 st['fills'] 的 (t, j, 'B', 價)
    fills = {}
    for f in st['fills']:
        if f[2] == 'B':
            fills[(int(f[0]), int(f[1]))] = float(f[3])
    bought = {}; bought_cost = {}
    for e, j, sh, cst in zip(lg['ent_t'].to_numpy(int), lg['j'].to_numpy(int), lg['shares'].to_numpy(float), lg['cost'].to_numpy(float)):
        bought[(int(e), int(j))] = bought.get((int(e), int(j)), 0.0) + sh * fills.get((int(e), int(j)), np.nan)   # 不含成本：股數 × 原始開盤價
        bought_cost[(int(e), int(j))] = bought_cost.get((int(e), int(j)), 0.0) + cst                               # 含成本：引擎入帳的買進金額（D-399）
    sz = pd.DataFrame(SZ, columns=['t', 'j', 'u', 'cat'])
    sz = sz[(idx[sz['t']] >= START) & (idx[sz['t']] <= END)]
    excl = sz['cat'].value_counts().to_dict()
    inc = sz[sz['cat'].isna()]

    def fill_stats(bmap):
        r3, d3 = [], []
        tot_buy = 0.0; over1 = over034 = 0.0; nf = {}
        for t, g in inc.groupby('t'):
            tgt = float(g['u'].sum()); act = 0.0
            for j in g['j']:
                a = bmap.get((int(t), int(j)), 0.0)
                if not np.isfinite(a):
                    a = 0.0
                act += a
                if a <= 0:
                    nf[int(t)] = nf.get(int(t), 0) + 1
                else:
                    amt = P.AMT[t, j]; tot_buy += a
                    if np.isfinite(amt) and amt > 0:
                        over1 += a if a > 0.01 * amt else 0.0; over034 += a if a > 0.0034 * amt else 0.0
            if tgt > 0:
                r3.append(act / tgt); d3.append(idx[t])
        return r3, d3, nf, {'share_amt_over_1pct': over1 / tot_buy if tot_buy else None, 'share_amt_over_0_34pct': over034 / tot_buy if tot_buy else None}

    r3, d3, n_fail, six = fill_stats(bought)
    r3c, d3c, n_fail_c, six_c = fill_stats(bought_cost)
    assert n_fail == n_fail_c
    # #4 兩口徑（自寫，照定義：執行日 t＝k＋1；持有 e ≤ t < x，期末未平倉到最後一天）
    e = lg['ent_t'].to_numpy(int); jj = lg['j'].to_numpy(int)
    x = np.where(lg['why'].to_numpy() == 'open_end', P.T, lg['exit_t'].to_numpy(int))
    ha, hb, hd = [], [], []
    for v in info:
        t, n = int(v['k']) + 1, int(v['n_tgt'])
        if t > P.T - 1 or n <= 0 or idx[t] < START or idx[t] > END:
            continue
        held = set(jj[(e <= t) & (x > t)].tolist()); L = {int(P.ci[c]) for c in v['targets']}
        hin = len(held & L); nom = min(10 - len(held - L), hin + n_fail.get(t, 0))
        ha.append(len(held) / min(10, n)); hb.append(hin / nom if nom > 0 else np.nan); hd.append(idx[t])
    # #9（D1）：執行日 < 2020-10-26，B ≥ 一張 0050（原始收盤 ×1000）
    B = pd.Series(st['B'].to_numpy(), index=st['B'].index)
    ex_days = sorted(set(int(v['k']) + 1 for v in info if int(v['k']) + 1 <= P.T - 1))
    ex_days = [t for t in ex_days if START <= idx[t] <= END]
    n9 = []
    for t in ex_days:
        if idx[t] >= ODD:
            continue
        px = e50raw.get(idx[t])
        if px is None or not np.isfinite(px):
            continue
        n9.append(float(B.loc[idx[t]] >= px * 1000.0))
    # 0050 接近 0：執行日收盤 v50（＝次一交易日 account 掛勾的前一天收盤 v50）< 淨值 1%
    z = []; zd = []
    for t in ex_days:
        if t + 1 in AC:
            z.append(float(AC[t + 1] < 0.01 * float(nav.loc[idx[t]]))); zd.append(idx[t])
    hold_ok_a = bool(len(ha) and np.median(ha) >= 0.8)
    hbf = [v for v in hb if np.isfinite(v)]
    hold_ok_b = bool(len(hbf) and np.median(hbf) >= 0.8)
    def p3(s):
        return bool(s['n'] and s['median'] >= 0.6 and s['share_ge'] >= 2 / 3)

    def p4(a, b):
        return bool(a['n'] and b['n'] and a['median'] >= 0.8 and b['median'] >= 0.8)

    b4a, b4b = by_parts(hd, ha, None), by_parts(hd, hb, None)
    out = {'passive_identical': passive,
           '#3_excluded': {k: int(v) for k, v in excl.items()}, '#3_n_candidates_in': int(len(inc)),
           '#4A': b4a, '#4B': b4b, '#4B_n_nan': int(sum(1 for v in hb if not np.isfinite(v))),
           '#4A_pass': hold_ok_a, '#4B_pass': hold_ok_b,
           'e50_near_zero': by_parts(zd, z, None), 'n_exec_days': len(ex_days)}
    for tag, rr, dd, sx in (('', r3, d3, six), ('_cost', r3c, d3c, six_c)):                       # ''＝不含成本；_cost＝含成本
        b3 = by_parts(dd, rr, 0.6)
        out['#3' + tag] = b3; out['#3_pass' + tag] = p3(b3['all']); out['#6' + tag] = sx
        out['era_alone' + tag] = {era: {'#3': p3(b3[era]), '#4': p4(b4a[era], b4b[era])} for era in ('whole_lot_era', 'odd_lot_era')}
    if cell_def.endswith('D1'):
        out['#9'] = {'share': float(np.mean(n9)) if n9 else None, 'n_days': len(n9)}
        out['#9_pass'] = bool(n9 and np.mean(n9) >= 2 / 3)
    del r; gc.collect()
    return out


def main(out, cells, paths):
    os.nice(19)
    t0 = time.time()
    raw = E50_EARLY.read_bytes(); assert hashlib.sha256(raw).hexdigest().startswith(E50_EARLY_SHA), '0050 早期序列雜湊不符'
    R.set_div('U1')
    T = R.engine()
    P0, U0 = T.panel()
    P, U = (R.truncate(P0, U0, str(END.date())) if P0.IDX[-1] > END else (P0, U0))
    assert P.IDX[-1] == END
    Z, _F = R.scores(P0, 'B2'); del _F; gc.collect()
    early = pd.read_csv(E50_EARLY, index_col=0, parse_dates=True)['close']
    late = pd.Series(np.asarray(getattr(P, 'E50C_raw', np.full(P.T, np.nan)), float), index=P.IDX)
    res_note = None if hasattr(P, 'E50C_raw') else '面板沒有 E50C_raw：2018-12-28 以後的 #9 無價格'
    ov = early.index.intersection(late.index[np.isfinite(late.to_numpy())])
    e50_overlap_maxdiff = float(np.nanmax(np.abs(early.loc[ov].to_numpy() - late.loc[ov].to_numpy()))) if len(ov) else None
    e50raw = {**{d: float(v) for d, v in late.items() if np.isfinite(v)}, **{d: float(v) for d, v in early.items()}}
    res = {'program_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(), 'cells': {}, 'e50_overlap_maxdiff': e50_overlap_maxdiff,
           'odd_date_matches_cslib': None, 'e50_note': res_note}
    try:
        from longtool import cslib
        res['odd_date_matches_cslib'] = bool(pd.Timestamp(cslib.ODD_DATE) == ODD)
    except Exception as ex:                                                                   # noqa: BLE001
        res['odd_date_matches_cslib'] = f'未能核對：{ex}'
    first = True
    for g in cells:
        cd = GID2DEF[g]; res['cells'][g] = {'def': cd, 'paths': {}}
        for p in paths:
            cap, s = p.split(':')
            o = run_path(T, P, U, Z, cd, float(cap) * 1e4, int(s), e50raw, passive_check=first)
            first = False
            res['cells'][g]['paths'][f'{cap}萬|+{s}'] = o
            print(f'{g} {cap}萬|+{s} {time.time()-t0:.0f}s rss {rss_gb():.2f}GB', flush=True)
            assert rss_gb() < 3.0, '記憶體超過 3GB'
            json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1, default=str)
    res['runtime_s'] = time.time() - t0; res['maxrss_gb'] = rss_gb()
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1, default=str)


if __name__ == '__main__':
    assert sys.argv[1] == 'run'
    main(sys.argv[2], sys.argv[3].split(','), sys.argv[4].split(','))
