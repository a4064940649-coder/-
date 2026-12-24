"""R2008 全期版 獨立重算程式（獨立複核研究員）。準則照 agents/r2008_redo/PREREG.txt 5.1～5.4（全期版 PREREG 定版後，期間與 Q4 分段由參數給）。
不看研究員（r2008lib、dev）與稽核部的統計程式；共用的只有自寫的 agents/indep_verify/r2008_k8/k8_stats.py 的算式與 benchmark/benchlib.py（B-VOL、σ*）。

兩種模式：
  navs：全期版正式用。輸入各格各路徑淨值長表（cell,cap,shift,date,nav；cell 可寫 G01～G36 或 A1-B1-C3-D1）、容量旗標 json，
        自建 B-VOL（benchlib，σ* 取主跑 200 萬、位移 0 的整段日報酬），算每條路徑的 s、年化（245 日）、最大回撤、Sharpe，
        格分數＝12 條判定路徑 s 的中位數，Q1～Q5、s̃、選格，36 格排名（依 s̃、s、格號）。
     python3 -I -B recheck.py navs <research> <navs.csv(.gz)> <capflags.json> <out.json> --start YYYY-MM-DD --end YYYY-MM-DD [--q4 A:B,C:D] [--boot 0]
  devjson：用切窗版已提交的開發窗輸出自測。輸入 dev_part_<tag>.json（各路徑 s、s_seg1、s_seg2）、series/dev_<tag>_r.csv.gz 與 _d.csv.gz（主跑日對數報酬與對 B-VOL 差）、CAPCHECK.json。
        主跑的 s、回撤、Sharpe 差由序列自己重算；格層級的中位數、條數、Q1～Q5、s̃、選格由路徑 s 自己重算；再與 DEV_RESULTS.json 逐格比。
     python3 -I -B recheck.py devjson <research> <tag> <out.json>
"""
import sys, os, json, math, argparse, importlib.util
import numpy as np, pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location('k8', os.path.join(HERE, '..', 'r2008_k8', 'k8_stats.py'))
K8 = importlib.util.module_from_spec(spec); spec.loader.exec_module(K8)
CELLS, CODE = K8.CELLS, K8.CODE
DEF = {k: '-'.join(v) for k, v in CELLS.items()}
UNDEF = {v: k for k, v in DEF.items()}
JUDGE = [(c, s) for c in (200, 300, 500) for s in (0, 1, 2, 3)]
ALLP = [(c, s) for c in (100, 150, 200, 300, 500) for s in (0, 1, 2, 3)]
pk = lambda c, s: f'{c}萬|+{s}'

def cagr245(nav):
    nav = np.asarray(nav, float); return float((nav[-1] / nav[0]) ** (245 / (len(nav) - 1)) - 1)

def gate(cells_s, path_s, seg1, seg2, mdd_main, mdd_bvol, capflag):
    """cells_s 不用；path_s[cell][pk]：路徑 s；seg1／seg2 同；回傳每格 Q1～Q5、s̃ 與選格（PREREG 5.1～5.4）。"""
    T = {}
    for cell in CELLS:
        js = [path_s[cell][pk(c, h)] for c, h in JUDGE]
        T[cell] = {'s': float(np.median(js)), 'n_pos': int(sum(x > 0 for x in js))}
        if seg1 is not None:
            T[cell]['q4a'] = float(np.median([seg1[cell][pk(c, h)] for c, h in JUDGE]))
            T[cell]['q4b'] = float(np.median([seg2[cell][pk(c, h)] for c, h in JUDGE]))
    for cell in CELLS:
        t = T[cell]; nb = K8.neighbors(cell); ns = [T[x]['s'] for x in nb]
        t['neighbors'] = nb
        t['s_tilde'] = 0.5 * t['s'] + 0.5 * float(np.median(ns))
        t['Q1'] = bool(t['s'] > 0 and t['n_pos'] >= 9)
        t['Q2'] = bool(sum(x > 0 for x in ns) / len(ns) >= 0.5)
        t['Q3'] = bool(mdd_main[cell] >= mdd_bvol[cell] - 0.05)
        t['Q4'] = bool(t['q4a'] > 0 and t['q4b'] > 0) if seg1 is not None else None
        t['Q5'] = not bool(capflag.get(cell, False))
        t['ok'] = all(t[q] for q in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5') if t[q] is not None)
    order = sorted(CELLS, key=lambda x: (-T[x]['s_tilde'], -T[x]['s'], int(x[1:])))
    q = [x for x in order if T[x]['ok']]
    return T, q, order

def mode_devjson(rs, tag, out):
    R = os.path.join(rs, 'agents/r2008_redo')
    dp = json.load(open(os.path.join(R, f'series/dev_part_{tag}.json')))
    r = pd.read_csv(os.path.join(R, f'series/dev_{tag}_r.csv.gz'), index_col=0, parse_dates=True)
    d = pd.read_csv(os.path.join(R, f'series/dev_{tag}_d.csv.gz'), index_col=0, parse_dates=True)
    cap = json.load(open(os.path.join(R, 'CAPCHECK.json')))
    capflag = {UNDEF[k]: bool(v.get('capacity_unexecutable')) for k, v in cap['cells'].items()}
    path_s, seg1, seg2, mm, mb, chk = {}, {}, {}, {}, {}, {}
    for dn, c in dp['cells'].items():
        g = UNDEF[dn]
        path_s[g] = {k: v['s'] for k, v in c['paths'].items()}
        seg1[g] = {k: v['s_seg1'] for k, v in c['paths'].items()}
        seg2[g] = {k: v['s_seg2'] for k, v in c['paths'].items()}
        rc = r[dn].to_numpy(); dc = d[dn].to_numpy(); rb = rc - dc
        nav = np.exp(np.r_[0, np.cumsum(rc)]); navb = np.exp(np.r_[0, np.cumsum(rb)])
        mm[g] = K8.mdd(nav); mb[g] = K8.mdd(navb)
        s_main = K8.info_ratio(dc)
        sv = c['sharpe_vs_bvol_main']
        chk[g] = {'s_main_from_series': s_main, 's_main_json': c['paths']['200萬|+0']['s'], 's_main_rel': abs(s_main - c['paths']['200萬|+0']['s']) / max(abs(s_main), 1e-300),
                  'mdd_main': mm[g], 'mdd_main_json': c['mdd_main'], 'mdd_bvol': mb[g], 'mdd_bvol_json': c['mdd_bvol'],
                  'sharpe_diff': K8.sharpe(rc) - K8.sharpe(rb), 'sharpe_diff_json': sv['diff'],
                  'se_lw': K8.se_sharpe_diff_lw(rc, rb), 'se_lw_json': sv['se_lw_hac'],
                  'nw_se_s': K8.se_s_nw(dc), 'nw_se_s_json': c['s_nw_se_main'],
                  'cagr245_main': cagr245(nav), 'cagr245_main_json': c['paths']['200萬|+0']['cagr']}
    T, q, order = gate(None, path_s, seg1, seg2, mm, mb, capflag)
    DR = json.load(open(os.path.join(R, 'DEV_RESULTS.json'))) if tag == 'U1' else None
    res = {'tag': tag, 'cells': T, 'qualified': q, 'frozen': q[0] if q else '無', 'ranking_all36': order, 'series_checks': chk,
           'counts': {k: sum(1 for t in T.values() if t[k]) for k in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok')}}
    def mx(a, b):
        return max(abs(chk[g][a] - chk[g][b]) / max(abs(chk[g][b]), 1e-300) for g in chk)
    res['series_max_rel'] = {k: mx(k, k + '_json') for k in ('mdd_main', 'mdd_bvol', 'sharpe_diff', 'se_lw', 'nw_se_s', 'cagr245_main')}
    res['series_max_rel']['s_main'] = max(chk[g]['s_main_rel'] for g in chk)
    if DR:
        mis = []
        for dn, t in DR['table'].items():
            g = UNDEF[dn]
            for k in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok'):
                if bool(t[k]) != bool(T[g][k]): mis.append((g, k, t[k], T[g][k]))
            if int(t['n_pos']) != T[g]['n_pos']: mis.append((g, 'n_pos', t['n_pos'], T[g]['n_pos']))
            for k in ('s', 's_tilde'):
                if abs(t[k] - T[g][k]) > 1e-12 * max(1, abs(t[k])): mis.append((g, k, t[k], T[g][k]))
            if sorted(UNDEF[x] for x in t['neighbors']) != sorted(T[g]['neighbors']): mis.append((g, 'neighbors'))
        res['vs_DEV_RESULTS'] = {'mismatches': mis, 'frozen_ref': DR['frozen'], 'ranking_ref': DR['ranking'],
                                 'counts_ref': {k: sum(1 for v in DR['table'].values() if v.get(k)) for k in ('Q1', 'Q2', 'Q3', 'Q4', 'Q5', 'ok')},
                                 'frozen_equal': (DR['frozen'] is None and not q) or (DR['frozen'] == (DEF[q[0]] if q else None)),
                                 'ranking_equal': [DEF[x] for x in q] == DR['ranking']}
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1, default=str)
    return res

def mode_navs(rs, navs_f, cap_f, out, start, end, q4=None, boot=0):
    sys.path.insert(0, os.path.join(rs, 'benchmark')); import benchlib as BL
    navs = pd.read_csv(navs_f, dtype={'cell': str}); navs['date'] = pd.to_datetime(navs['date'])
    navs['cell'] = navs['cell'].map(lambda x: UNDEF.get(x, x))
    capflag = {UNDEF.get(k, k): bool(v) for k, v in json.load(open(cap_f)).items()}
    ser = {(c, int(a), int(s)): g.set_index('date')['nav'].sort_index().loc[start:end] for (c, a, s), g in navs.groupby(['cell', 'cap', 'shift'])}
    D = BL.Data(start=start)
    path_s, seg1, seg2, mm, mb, rep = {}, ({} if q4 else None), ({} if q4 else None), {}, {}, {}
    for cell in CELLS:
        main = ser[(cell, 200, 0)]
        sig, nd = BL.sigma_star_from_returns(main.pct_change().dropna(), start, end)
        bv = BL.b_vol(D, sig); bn = bv['nav'].loc[start:end].reindex(main.index, method='ffill')
        rb = np.log(bn / bn.shift(1)).dropna()
        path_s[cell] = {}; rep[cell] = {'sigma_star': sig, 'sigma_days': nd, 'paths': {}}
        if q4: seg1[cell] = {}; seg2[cell] = {}
        for c, h in ALLP:
            nv = ser[(cell, c, h)]; r = np.log(nv / nv.shift(1)).dropna(); dd = (r - rb.reindex(r.index)).dropna()
            path_s[cell][pk(c, h)] = K8.info_ratio(dd)
            if q4:
                (a1, b1), (a2, b2) = q4
                seg1[cell][pk(c, h)] = K8.info_ratio(dd.loc[a1:b1]); seg2[cell][pk(c, h)] = K8.info_ratio(dd.loc[a2:b2])
            rep[cell]['paths'][pk(c, h)] = {'s': path_s[cell][pk(c, h)], 'cagr245': cagr245(nv.to_numpy()), 'mdd': K8.mdd(nv.to_numpy()), 'sharpe245': K8.sharpe(r)}
        mm[cell] = K8.mdd(main.to_numpy()); mb[cell] = K8.mdd(bn.to_numpy())
        rm = np.log(main / main.shift(1)).dropna()
        rep[cell].update({'mdd_main': mm[cell], 'mdd_bvol': mb[cell], 'sharpe_diff_main': K8.sharpe(rm) - K8.sharpe(rb), 'se_lw_hac': K8.se_sharpe_diff_lw(rm.to_numpy(), rb.to_numpy()),
                          'se_boot': K8.se_sharpe_diff_boot(rm.to_numpy(), rb.to_numpy(), B=boot) if boot else None, 'nw_se_s_main': K8.se_s_nw((rm - rb).to_numpy())})
    T, q, order = gate(None, path_s, seg1, seg2, mm, mb, capflag)
    res = {'start': start, 'end': end, 'q4': q4, 'cells': T, 'report': rep, 'qualified': q, 'frozen': q[0] if q else '無', 'ranking_all36': order,
           'counts': {k: sum(1 for t in T.values() if t[k]) for k in ('Q1', 'Q2', 'Q3', 'Q5', 'ok')}}
    json.dump(res, open(out, 'w'), ensure_ascii=False, indent=1, default=str)
    return res

if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('mode'); ap.add_argument('rs'); ap.add_argument('rest', nargs='*')
    ap.add_argument('--start'); ap.add_argument('--end'); ap.add_argument('--q4', default=None); ap.add_argument('--boot', type=int, default=0)
    a = ap.parse_args()
    if a.mode == 'devjson':
        r = mode_devjson(a.rs, a.rest[0], a.rest[1])
        print('ok', r['counts'], r['frozen'], r.get('vs_DEV_RESULTS', {}).get('mismatches', '')[:5] if r.get('vs_DEV_RESULTS') else '')
    else:
        q4 = [tuple(x.split(':')) for x in a.q4.split(',')] if a.q4 else None
        r = mode_navs(a.rs, a.rest[0], a.rest[1], a.rest[2], a.start, a.end, q4, a.boot)
        print('ok', r['counts'], r['frozen'])
