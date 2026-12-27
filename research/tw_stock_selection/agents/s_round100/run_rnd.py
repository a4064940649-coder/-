#!/usr/bin/env python3
"""S-ROUND100 執行：python3 -I -B run_rnd.py [--dry｜--checks]。--checks＝真實資料只跑開跑前檢查與對照組。
正式執行須有總監的執行決策列（唯一一列含「放行執行：S-ROUND100」與 CODE.sha256 檔雜湊前 12 碼），登記、程式都已 commit 且雜湊相符。
--dry＝合成資料，只試流程，不讀真實面板、不印任何結果數字。輸出 results.json（中途停下寫 UNFINISHED.txt）。"""
import sys, json, re, hashlib, subprocess, os, time, traceback, resource
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import rndlib as K
L = K.L; stlib = L.stlib; RS = HERE.parent.parent
BANDS = (0, 50, 100, 200, 300, 500, float('inf'))
FIXED_ADOPTED = True                                        # 登記第九節「固定規模」：D-471 採用


class Refuse(SystemExit):
    pass


sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def committed(p):
    e = dict(os.environ, GIT_NO_LAZY_FETCH='1'); g = ['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(Path(p).parent)]
    return all(subprocess.run(g + a + ['--', str(p)], capture_output=True, env=e).returncode == 0 for a in (['ls-files', '--error-unmatch'], ['diff', '--quiet', 'HEAD']))


def gate(here=HERE, rs=RS):
    if FIXED_ADOPTED not in (True, False):
        raise Refuse('固定規模一組還沒有裁定')
    lock = here / 'CODE.sha256'; dec = rs / 'governance' / 'DECISIONS.md'
    if not lock.exists():
        raise Refuse('沒有 CODE.sha256')
    names = []
    for ln in lock.read_text().splitlines():
        h, n = ln.split(); names.append(Path(n).name); p = (here / n).resolve()
        if sha(p) != h or not committed(p):
            raise Refuse(f'{n} 雜湊不符或未 commit')
    if not {'PREREG.txt', 'rndlib.py', 'run_rnd.py', 's108lib.py', 's10lib.py', 'cslib.py', 'stlib.py'} <= set(names):
        raise Refuse('CODE.sha256 名單不齊')
    if not committed(lock) or not committed(dec):
        raise Refuse('CODE.sha256 或 DECISIONS.md 未 commit')
    k = sha(lock)[:12]
    rows = [x for x in dec.read_text(encoding='utf-8').splitlines() if k in x and re.search(r'(?:^|[。；|①-⑳])\s*放行執行：S-ROUND100(?![A-Za-z0-9_])', x)]
    if len(rows) != 1:
        raise Refuse(f'沒有唯一的執行決策列（須含「放行執行：S-ROUND100」與 {k}）')
    if (here / 'results.json').exists() or (here / 'UNFINISHED.txt').exists() or (here / 'STARTED.txt').exists():
        raise Refuse('已跑過或曾中途停下；重跑須另記決策')
    return rows[0].split('|')[2].strip()


def path_metrics(nav, st, d0, d1):
    tw = st['twr']; w = st['wmax'].dropna()
    return dict(cagr=stlib.cagr(tw, d0, d1), maxdd=stlib.maxdd(tw, d0, d1), wmax=float(w.max()) if len(w) else 0.0)


def summary(paths):
    assert len(paths) == 20
    g = lambda k: np.array([p[k] for p in paths], dtype=float)
    assert np.isfinite(g('cagr')).all() and np.isfinite(g('maxdd')).all()
    return dict(cagr=float(np.median(g('cagr'))), dd_med=float(np.median(g('maxdd'))), dd_worst=float(g('maxdd').min()), wmax=float(g('wmax').max()))


COL = ['t', 'j', 's0', 'sh', 'why', 'pc', 'o', 'c0', 'c1', 'cash0', 'eq']


def extra_0050(rl):
    """每個有買進的日子多賣的 0050 ÷ 買進前帳戶總值。"""
    if not rl:
        return []
    d = pd.DataFrame(rl, columns=COL); g = d.groupby('t').agg(c0=('c0', 'sum'), c1=('c1', 'sum'), cash0=('cash0', 'first'), eq=('eq', 'first'))
    return (((g['c1'] - g['cash0']).clip(lower=0) - (g['c0'] - g['cash0']).clip(lower=0)) / g['eq']).tolist()


def counts(rl):
    d = pd.DataFrame(rl, columns=COL); out = {}
    for a, b in zip(BANDS[:-1], BANDS[1:]):
        x = d[(d['pc'] > a) & (d['pc'] <= b)]
        out[f'{a}~{b}'] = dict(buys=len(x), changed=int((x['sh'] != x['s0']).sum()), cut=int(x['why'].isin(['cut', 'back']).sum()))
    return out


def run_all(P, U, sig, wins, end, modes, check=None):
    """wins＝{名稱:(起跑列號, 起跑日)}；check(win, 位移, 倍數, 路徑數字)＝對照組逐條核對。"""
    paths = {}; ex = {}; big = {}; cnt = {}
    cells = [(None, False)] + [(v, fx) for fx in modes for v in K.VARIANTS]
    for vf in cells:                                        # 對照組先全部跑完並核對，才跑湊法
        for s in L.SHIFTS:
            S = sig(s)
            for w, (st_t, d0) in wins.items():
                for m in L.MULTS:
                    nav, lg, st = K.sim(P, S, U, 1e6 * m, vf[0], st_t, fixed=vf[1])
                    pm = path_metrics(nav, st, d0, end); key = (w, vf[0] or '對照', '固定' if vf[1] else '滾大')
                    if vf[0] is None:
                        if check:
                            check(w, s, m, pm)
                    else:
                        ex.setdefault(key, []).extend(extra_0050(st['rlog']))
                        big[key] = max([big.get(key, 0.0)] + [(r[8] - r[7]) / r[10] for r in st['rlog']])
                        if s == 0 and m == 1.0:
                            cnt[key] = counts(st['rlog'])
                    paths.setdefault(key, []).append(pm)
    out = {}; inb = {v: True for v in K.VARIANTS}
    for w in wins:
        c = summary(paths[(w, '對照', '滾大')]); out[f'{w}|對照'] = c
        for fx in modes:
            for v in K.VARIANTS:
                key = (w, v, '固定' if fx else '滾大'); x = summary(paths[key]); d, ok = K.judge(x, c)
                inb[v] &= all(ok.values()); e = ex[key]
                out['|'.join(key)] = dict(x, diff=d, ok=ok, extra0050_median=float(np.median(e)) if e else 0.0, extra0050_max=float(np.max(e)) if e else 0.0,
                                          max_extra_per_buy=big[key], counts=cnt[key])
    return dict(cells=out, within=inb, recommend=K.recommend(inb), paths={'|'.join(k): v for k, v in paths.items()})


N_BUY21 = 256
MISSING = {('2023-04-14', '2731'): 169.0}                    # D-473：events.csv 只准缺這一筆，引擎開盤價須等於官方日 K


def price_check(buys, ev):
    """登記第八節第 2 點 (c)、D-473：從標準路徑的買進逐筆找 events.csv 同日同檔的買進列（不分晚幾天）；有的須開盤價相同，沒有的只准 MISSING。"""
    ref = {}
    for r in ev[ev['side'] == 'B'].itertuples():
        ref.setdefault((r.date, r.code), []).append(float(r.whole_open))
    absent = {}
    for d, c, o in buys:
        if (d, c) in ref:
            if not all(abs(x - o) <= 1e-9 for x in ref[(d, c)]):
                raise Refuse(f'開盤價和證交所盤後檔不同：{d} {c}')
        else:
            absent[(d, c)] = o
    if set(absent) != set(MISSING) or not all(abs(absent[k] - v) <= 1e-9 for k, v in MISSING.items()):
        raise Refuse(f'events.csv 缺的買進和 D-473 准許的不同：{sorted(absent)}')


def real_checks(P, U, sig, wins, end):
    """登記第八節第 2 點 (a)(b)(c)。回傳對照組逐條核對用的函式。"""
    S = sig(0); T = L.TARGET; t19, d19 = wins['2019']; d15 = wins['2015'][1]
    nav, lg, st = L.sim_official(P, S, U)
    a = dict(since2019=stlib.cagr(nav, d19, end), full=stlib.cagr(nav, d15, end), maxdd=stlib.maxdd(nav, d15, end), n=int((lg['why'] != 'open_end').sum()))
    if not (abs(a['since2019'] - T['since2019']) < 1e-9 and abs(a['full'] - T['full']) < 1e-9 and abs(a['maxdd'] - T['maxdd']) < 1e-9 and a['n'] == T['n_closed']):
        raise Refuse(f'正式基準不符 {a}')
    for w, (st_t, _) in wins.items():
        n1 = L.sim(P, S, U, 1e6, 'Z0', st_t)[0]; n2 = K.sim(P, S, U, 1e6, None, st_t)[0]
        if not np.array_equal(n1.to_numpy(), n2.to_numpy()):
            raise Refuse('對照組和 S108 引擎不同')
    ev = pd.read_csv(HERE.parent / 's155_intraday_oddlot' / 'events.csv', dtype={'code': str})
    k21 = int(np.searchsorted(P.IDX.values, np.datetime64('2021-01-01')))
    if int((lg['ent_t'] >= k21).sum()) != N_BUY21:
        raise Refuse('標準路徑 2021 年起買進筆數不是 256')
    price_check([(str(P.IDX[int(r.ent_t)].date()), str(P.COLS[int(r.j)]), float(P.O[int(r.ent_t), int(r.j)])) for r in lg.itertuples() if r.ent_t >= k21], ev)
    ref = json.loads((HERE.parent / 's108_whole_lot_flex' / 'results.json').read_text())['cells']

    def check(w, s, m, pm):
        r = ref[('2019' if w == '2019' else 'full') + '|Z0|100萬']['paths'][f'x{m}|+{s}']
        if abs(r['cagr'] - pm['cagr']) > 1e-9 or abs(r['maxdd'] - pm['maxdd']) > 1e-9 or abs(r['wmax_max'] - pm['wmax']) > 1e-9:
            raise Refuse(f'對照組和 S108 已存的 Z0 不同：{w} {s} {m}')
    return check


def load_real():
    P, U, RT = L.load(); end = P.IDX[-1]; d19 = P.IDX[P.IDX < pd.Timestamp('2019-01-01')][-1]; d15 = P.IDX[P.t0]
    assert (str(d19.date()), str(d15.date()), str(end.date())) == ('2018-12-28', '2015-07-01', '2026-10-22')
    wins = {'2019': (int(np.searchsorted(P.IDX.values, np.datetime64(d19))), d19), '2015': (int(P.t0), d15)}; cache = {}

    def sig(s):
        if s not in cache:
            cache[s] = L.signal(P, U, RT, s)
        return cache[s]
    return P, U, sig, wins, end


def checks_only():
    """真實資料只跑開跑前檢查與對照組 40 條；不跑任何湊法、不印報酬。輸出 CHECKS.json。"""
    names = {Path(x.split()[1]).name: x.split()[0] for x in (HERE / 'CODE.sha256').read_text().splitlines()}
    if any(sha(HERE / n) != names[n] for n in ('PREREG.txt', 'rndlib.py', 'run_rnd.py')):
        raise Refuse('CODE.sha256 不符')
    P, U, sig, wins, end = load_real(); chk = real_checks(P, U, sig, wins, end); n = 0
    for s in L.SHIFTS:
        for w, (st_t, d0) in wins.items():
            for m in L.MULTS:
                nav, lg, st = K.sim(P, sig(s), U, 1e6 * m, None, st_t); chk(w, s, m, path_metrics(nav, st, d0, end)); n += 1
    out = dict(ok=True, n_control_paths=n, n_buys_2021=N_BUY21, missing=[' '.join(k) for k in MISSING], code=sha(HERE / 'CODE.sha256'))
    (HERE / 'CHECKS.json').write_text(json.dumps(out, ensure_ascii=False, indent=1))
    print('檢查 (a)(b)(c) 全過；對照組', n, '條和 S108 相同；', resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, 'MB')


def main():
    if '--dry' in sys.argv:
        import test_rnd as X
        P, U, sig = X.synth(); w = {'2019': (40, P.IDX[40]), '2015': (P.t0, P.IDX[P.t0])}
        r = run_all(P, U, sig, w, P.IDX[-1], (False, True))
        assert len(r['cells']) == 2 * 17 and set(r['within']) == set(K.VARIANTS)
        json.dumps(r, ensure_ascii=False); print('dry ok：流程走完（合成資料，不印結果）'); return
    if '--checks' in sys.argv:
        checks_only(); return
    dec = gate(); t0 = time.time()
    (HERE / 'STARTED.txt').write_text(f'{dec} 開始執行 {time.strftime("%F %T")} UTC\n')
    try:
        P, U, sig, wins, end = load_real()
        chk = real_checks(P, U, sig, wins, end)
        r = run_all(P, U, sig, wins, end, (False, True) if FIXED_ADOPTED else (False,), chk)
        r['meta'] = dict(decision=dec, prereg=sha(HERE / 'PREREG.txt'), code=sha(HERE / 'CODE.sha256'), secs=round(time.time() - t0),
                         mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
        (HERE / 'results.json').write_text(json.dumps(r, ensure_ascii=False, indent=1)); print('完成', r['recommend'])
    except BaseException:
        (HERE / 'UNFINISHED.txt').write_text(traceback.format_exc()); raise


if __name__ == '__main__':
    main()
