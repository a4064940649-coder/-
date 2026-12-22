#!/usr/bin/env python3
"""MON 核對判定程式 fwd_judge.py（commit 00e020a6；D-233、D-234）：獨立重算＋對抗測試。**只用本檔自己產生的合成資料**；不讀任何回測、前推或歷史淨值。
獨立算式：以 decimal（50 位）算平均、標準差、偏度、峰度、PSR z、HAC t；門檻用標準庫 statistics.NormalDist（不經 scipy、mtlib、benchlib）。
輸入檔的造法借用資料組 test_judge.py 的 Case 類別（只是寫檔），數字與比對都在本檔。
用法：python3 -I -B judge_adversarial.py <暫存目錄>"""
import sys, os, json, math, random, shutil, hashlib, subprocess, statistics, datetime as dt, gzip, re
from decimal import Decimal as D, getcontext
from pathlib import Path
getcontext().prec = 50
HERE = Path(__file__).resolve().parent; GC = HERE.parent / 'gov07_confirm'
sys.path.insert(0, str(GC))
import test_judge as TJ
S = Path(sys.argv[1])
if S.exists():
    shutil.rmtree(S)
S.mkdir(parents=True)
PY = [sys.executable, '-I', '-B']; RES = {}
ZK = statistics.NormalDist().inv_cdf(1 - 0.05 / 7)


def mon_stats(x):
    X = [D(repr(v)) for v in x]; T = len(X); m = sum(X) / T; e = [v - m for v in X]
    ss = sum(v * v for v in e); sd = (ss / (T - 1)).sqrt(); m2 = ss / T
    sk = (sum(v ** 3 for v in e) / T) / (m2 * m2.sqrt()); ku = (sum(v ** 4 for v in e) / T) / (m2 * m2)
    sr = m / sd; den = 1 - sk * sr + (ku - 1) / 4 * sr * sr
    z = sr * D(T - 1).sqrt() / den.sqrt() if den > 0 else None
    q = int(math.floor(4 * (T / 100.0) ** (2.0 / 9.0)))
    lr = m2 + sum(2 * (1 - D(j) / (q + 1)) * sum(e[t] * e[t - j] for t in range(j, T)) / T for j in range(1, q + 1))
    t = m / (lr / T).sqrt() if lr > 0 else None
    return dict(T=T, psr_z=float(z) if z is not None else float('nan'), hac_t=float(t) if t is not None else float('nan'), nw_lag=q)


def mon_rf(days, R):
    Dd = [dt.date.fromisoformat(d) for d in days]
    return [(1 + R) ** ((Dd[i] - Dd[i - 1]).days / 365.0) - 1 for i in range(1, len(Dd))]


def expect(c, n=None, rate=0.0):
    """本部對一個 Case 的預期：四條序列的兩個統計量與是否全過。n＝只取前 n 筆報酬（乙窗）。"""
    rS, rB0, rBV = c.returns(); rf = mon_rf(c.days, rate); h0, hV = c.par['h0'], c.par['h_V']
    d = dict(d0=[a - b for a, b in zip(rS, rB0)], dV=[a - b for a, b in zip(rS, rBV)], dt0=[(a - f) - h0 * (b - f) for a, b, f in zip(rS, rB0, rf)],
             dtV=[(a - f) - hV * (b - f) for a, b, f in zip(rS, rBV, rf)])
    st = {k: mon_stats(v[:n] if n else v) for k, v in d.items()}
    return st, all(math.isfinite(s['psr_z']) and math.isfinite(s['hac_t']) and s['psr_z'] >= ZK and s['hac_t'] >= ZK for s in st.values())


def cmp(J, win, st):
    worst = 0.0
    for k, s in st.items():
        for f in ('psr_z', 'hac_t'):
            a, b = J[win]['series'][k][f], s[f]
            worst = max(worst, abs(a - b) / max(1.0, abs(b)))
        assert J[win]['series'][k]['T'] == s['T'] and J[win]['series'][k]['nw_lag'] == s['nw_lag']
    return worst


def scen(fn):
    try:
        RES[fn.__name__] = fn()
    except Exception as e:                                   # noqa: BLE001
        import traceback
        RES[fn.__name__] = dict(SCRIPT_ERROR=f'{type(e).__name__}: {e}', tb=traceback.format_exc()[-600:])
    print(fn.__name__, json.dumps(RES[fn.__name__], ensure_ascii=False)[:1800], flush=True)


days = TJ.weekdays('2027-01-29', '2032-12-31')               # 約 1,546 個工作日（合成日曆；不扣假日）


def gen(seed, mu, sd=0.012, ar=0.0, skew=False):
    rnd = random.Random(seed); n = len(days) - 1; b0 = [rnd.gauss(0.0004, 0.011) for _ in range(n)]
    bv = [0.7 * x + rnd.gauss(0.0, 0.002) for x in b0]; rs = []; prev = 0.0
    for i in range(n):
        eps = rnd.gauss(0, sd)
        if skew and rnd.random() < 0.02:
            eps -= 0.05
        prev = ar * prev + eps; rs.append(mu + 0.5 * b0[i] + prev)
    return rs, b0, bv


def A1_independent_recompute():
    out = {}
    assert abs(ZK - 2.4499977) < 5e-8; out['z_k_stdlib'] = ZK
    for name, kw, par in (('strong', dict(seed=1, mu=0.0016), dict(rate=0.017, h0=0.62, hV=0.88)), ('weak', dict(seed=2, mu=0.0003), dict(rate=0.017, h0=1.08, hV=1.23)),
                          ('autocorr', dict(seed=3, mu=0.0012, ar=0.35), dict(rate=0.0125, h0=0.5, hV=0.7)), ('skewed', dict(seed=4, mu=0.0020, skew=True), dict(rate=0.02, h0=0.4, hV=0.9)),
                          ('negative', dict(seed=5, mu=-0.0008), dict(rate=0.0, h0=1.0, hV=1.0))):
        rs, b0, bv = gen(**kw); c = TJ.Case(S, 'a1_' + name, days, rs, b0, bv, **par); J, _, _ = c.run()
        st, ok = expect(c, rate=par['rate']); w = cmp(J, 'window_A', st)
        out[name] = dict(T=st['d0']['T'], max_rel_diff_vs_mon=w, mon_pass=ok, judge_status=J['status'], agree=(J['status'] == '通過') == ok and w < 1e-9,
                         z_k_diff=abs(J['z_k'] - ZK), n_items_true=sum(J['window_A']['series'][k][f] for k in st for f in ('psr_ok', 'hac_ok')))
    return out


def A2_threshold_edges():
    """交替序列 a＋b(−1)^t：PSR z＝a(T−1)/(b√T)。把 a 調到 z 恰在門檻上下，檢查 ≥ 的方向與門檻值；另：八項中只差一項 → 不通過。"""
    out = {}; dd = TJ.weekdays('2027-01-29', '2027-12-31'); T = len(dd) - 1
    if T % 2:
        dd = dd[:-1]; T -= 1
    b = 0.01
    for tag, mult in (('just_above', 1 + 1e-7), ('just_below', 1 - 1e-7), ('at_k6_threshold', statistics.NormalDist().inv_cdf(1 - 0.05 / 6) / ZK * (1 + 1e-7)), ('at_2.450_rounded', 2.450 / ZK)):
        a = ZK * mult * b * math.sqrt(T) / (T - 1)
        r = [a + b * (-1) ** t for t in range(T)]; z0 = [0.0] * T
        c = TJ.Case(S, 'a2_' + tag, dd, r, z0, z0); J, _, _ = c.run(); st, ok = expect(c)
        zs = J['window_A']['series']['d0']
        out[tag] = dict(mon_psr_z_minus_zk=st['d0']['psr_z'] - ZK, judge_psr_ok=zs['psr_ok'], judge_hac_ok=zs['hac_ok'], status=J['status'], mon_pass=ok)
    # 只差一項：d̃_V 用很大的 h_V 讓它不過，其餘過
    rs, b0, bv = gen(seed=11, mu=0.0030, sd=0.006); c = TJ.Case(S, 'a2_one_fails', days, rs, b0, bv, rate=0.01, h0=0.5, hV=6.0); J, _, _ = c.run(); st, ok = expect(c, rate=0.01)
    items = {f'{k}.{f}': J['window_A']['series'][k][f] for k in st for f in ('psr_ok', 'hac_ok')}
    out['one_series_fails'] = dict(n_true=sum(items.values()), false_items=[k for k, v in items.items() if not v], status=J['status'], mon_pass=ok, max_rel_diff=cmp(J, 'window_A', st))
    return out


def A3_window_B():
    out = {}
    for tail in (1, 3):
        rs, b0, bv = gen(seed=20 + tail, mu=0.0022, sd=0.007); n = len(days) - 1
        for i in range(n - tail, n):                          # 尾端停牌日：對照序列不動；判定序列在這幾天大跌（甲不過、乙過）
            b0[i] = 0.0; bv[i] = 0.0; rs[i] = -0.30
        c = TJ.Case(S, f'a3_tail{tail}', days, rs, b0, bv, rate=0.01, h0=0.5, hV=0.7, tail=tail); J, _, _ = c.run()
        sA, okA = expect(c, rate=0.01); sB, okB = expect(c, n=n - tail, rate=0.01)
        out[f'tail{tail}_A_fails_B_passes'] = dict(mon_A=okA, mon_B=okB, judge_A=J['window_A']['passed'], judge_B=J['window_B'].get('passed'), status=J['status'], B_end=J['window_B'].get('end'),
                                                  expect_B_end=days[-1 - tail], diffA=cmp(J, 'window_A', sA), diffB=cmp(J, 'window_B', sB), section6_window=J['section6'].get('window'))
        rs2 = list(rs)
        for i in range(n - tail, n):                          # 反過來：尾端幾天大漲（甲過與否不論，乙照舊）
            rs2[i] = 0.0
        c = TJ.Case(S, f'a3_tail{tail}_flat', days, rs2, b0, bv, rate=0.01, h0=0.5, hV=0.7, tail=tail); J, _, _ = c.run(); sA, okA = expect(c, rate=0.01); sB, okB = expect(c, n=n - tail, rate=0.01)
        out[f'tail{tail}_both'] = dict(mon_A=okA, mon_B=okB, status=J['status'], agree=(J['status'] == '通過') == (okA and okB))
    return out


def rc(c, extra=(), synth_args=True, prog=None):
    c.n += 1; o = c.d / f'out_{c.n}'
    args = ['--test-base', c.base, '--test-eval-date', c.end] if synth_args else []
    r = subprocess.run([str(x) for x in (*PY, prog or GC / 'fwd_judge.py', '--surge', c.d / 'surge', '--bench', c.d / 'bench', '--params', c.d / 'params.json', '--calendar', c.d / 'calendar.csv',
                                         '--rate-file', c.d / 'rate.csv.gz', '--ops-log', c.d / 'OPS_LOG.csv', '--out', o, *args, *extra)], capture_output=True, text=True)
    return dict(rc=r.returncode, out=r.stdout.strip()[:90], wrote=o.exists()), o


def base_case(name, **kw):
    rs, b0, bv = gen(seed=31, mu=0.0025, sd=0.006); return TJ.Case(S, name, days, rs, b0, bv, rate=0.01, h0=0.5, hV=0.7, **kw)


def edit(p, fn):
    L = p.read_text(encoding='utf-8').split('\n'); fn(L); p.write_text('\n'.join(L), encoding='utf-8')


def A4_input_tampering():
    out = {}
    def t(name, mut, **kw):
        c = base_case('a4_' + name, **kw); mut(c); out[name] = rc(c)[0]
    nav = lambda c: c.d / 'surge' / 'nav.csv'; b0 = lambda c: c.d / 'bench' / 'b0050_nav.csv'
    def setv(i, val):
        return lambda L: L.__setitem__(i, L[i].split(',')[0] + ',' + val + (',' + ','.join(L[i].split(',')[2:]) if len(L[i].split(',')) > 2 else ''))
    t('baseline', lambda c: None)
    t('surge_missing_day', lambda c: edit(nav(c), lambda L: L.pop(500)))
    t('surge_duplicate_day', lambda c: edit(nav(c), lambda L: L.insert(500, L[500])))
    t('surge_unsorted', lambda c: edit(nav(c), lambda L: L.__setitem__(slice(500, 502), [L[501], L[500]])))
    t('surge_nan', lambda c: edit(nav(c), setv(500, 'nan'))); t('surge_inf', lambda c: edit(nav(c), setv(500, 'inf'))); t('surge_zero', lambda c: edit(nav(c), setv(500, '0.0')))
    t('surge_negative', lambda c: edit(nav(c), setv(500, '-5.0'))); t('surge_text', lambda c: edit(nav(c), setv(500, 'abc'))); t('surge_blank', lambda c: edit(nav(c), setv(500, '')))
    t('bench_nan', lambda c: edit(b0(c), setv(500, 'nan'))); t('bench_missing_last_day', lambda c: edit(b0(c), lambda L: L.pop(len(L) - 2)))
    t('surge_extra_day_after_eval', lambda c: edit(nav(c), lambda L: L.insert(len(L) - 1, '2033-01-03,1.0')))
    def prehist(c):                                          # 判定序列在基期日之前還有列（例如整段歷史重播的淨值），基期日淨值不是本金
        edit(nav(c), lambda L: L.__setitem__(slice(1, 1), ['2027-01-27,500000.0', '2027-01-28,800000.0']))
    t('surge_series_starts_before_base_day', prehist)
    def notcash(c):                                          # 基期日淨值不是 100 萬（整條乘 1.3：報酬不變）
        edit(nav(c), lambda L: L.__setitem__(slice(1, len(L)), [x.split(',')[0] + ',' + repr(float(x.split(',')[1]) * 1.3) if x else x for x in L[1:]]))
    t('surge_base_nav_not_1e6', notcash)
    def swap(c):                                             # 兩條對照序列對調
        a_, b_ = c.d / 'bench' / 'b0050_nav.csv', c.d / 'bench' / 'bvol_nav.csv'; ta = a_.read_text().split('\n'); tb = b_.read_text().split('\n')
        a_.write_text('\n'.join([ta[0]] + [','.join(x.split(',')[:2] + ['1.0', x.split(',')[-1]]) if x else x for x in tb[1:]])); b_.write_text('\n'.join([tb[0]] + [','.join(x.split(',')[:2] + ['0.8', '0.2', x.split(',')[-1]]) if x else x for x in ta[1:]]))
    t('bench_files_swapped', swap)
    def envset(**kw):
        def f(c):
            e = json.loads((c.d / 'bench' / 'BENCH_ENV.json').read_text()); e.update(kw); (c.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(e))
        return f
    t('tail_env_says_1_file_says_0', envset(tail_untraded_days=1)); t('window_A_end_other', envset(window_A_end='2032-12-30')); t('window_B_end_other', envset(window_B_end='2032-12-30'))
    def parset(**kw):
        def f(c):
            p = json.loads((c.d / 'params.json').read_text()); p.update(kw); (c.d / 'params.json').write_text(json.dumps(p))
        return f
    t('params_sigma_changed', parset(sigma_star=0.25)); t('params_h0_changed_no_bench_hash_(synthetic)', parset(h0=0.01)); t('params_h0_nan', parset(h0=float('nan'))); t('params_h0_string', parset(h0='0.5'))
    def with_hash(c):                                        # 對照序列記了參數檔雜湊 → 換參數檔應被擋
        envset(sigma_star_file_sha256=hashlib.sha256((c.d / 'params.json').read_bytes()).hexdigest())(c); parset(h0=0.01)(c)
    t('params_h0_changed_with_bench_hash', with_hash)
    t('k_center_3_(below_registered)', lambda c: None); out['k_center_3_(below_registered)'] = rc(base_case('a4_kc3'), extra=('--test-k-center', '3'))[0]
    out['k_center_cli_nonsynthetic_flag_only'] = rc(base_case('a4_kc'), extra=('--k-center', '10'))[0]
    c = base_case('a4_twice'); r1, o1 = rc(c); r2, o2 = rc(c)
    out['run_twice_same_inputs_new_out_dir'] = dict(first=r1, second=r2, ops_rows=len((c.d / 'OPS_LOG.csv').read_text().strip().split('\n')) - 1)
    return out


def A5_early_execution_and_mode():
    out = {}
    # (a) 非合成旗標的資料：不給測試參數、沒有 --forward → 拒絕；給 --forward（合成 2032 年度檔）→ 評估日前拒絕
    c = base_case('a5_formal', synthetic=False)
    out['nonsynthetic_no_forward'] = rc(c, synth_args=False)[0]; out['nonsynthetic_with_test_args'] = rc(c)[0]
    F = c.d / 'forward'; (F / 'inputs' / '_year_2032').mkdir(parents=True); (F / 'inputs' / '_year_2032' / 'scheduled_2032.csv').write_text('date\n' + ''.join(d + '\n' for d in days if d[:4] == '2032'))
    out['nonsynthetic_formal_before_eval_day'] = rc(c, synth_args=False, extra=('--forward', F))[0]
    out['nonsynthetic_formal_test_now_2033'] = rc(c, synth_args=False, extra=('--forward', F, '--test-now', '2033-01-05T10:00:00'))[0]
    # (b) 繞過：同一份「非合成」資料，手改 BENCH_ENV 與參數檔兩個旗標 → 以合成模式執行（程式擋不住；輸出會標 mode＝synthetic）
    e = json.loads((c.d / 'bench' / 'BENCH_ENV.json').read_text()); e['synthetic_inputs'] = True; (c.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(e))
    p = json.loads((c.d / 'params.json').read_text()); p['synthetic'] = True; (c.d / 'params.json').write_text(json.dumps(p))
    r, o = rc(c); out['flags_flipped_by_hand_runs_as_synthetic'] = dict(r, mode=(json.loads((o / 'JUDGE.json').read_text())['mode'] if o.exists() else None))
    r, o = rc(c, extra=('--test-eval-date', '2029-06-29')) if False else (None, None)
    c2 = base_case('a5_mid'); c2.end = '2029-06-29'
    e = json.loads((c2.d / 'bench' / 'BENCH_ENV.json').read_text()); e.update(window_A_end='2029-06-29', window_B_end='2029-06-29'); (c2.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(e))
    out['synthetic_mid_window_eval_date_with_later_rows_present'] = rc(c2)[0]
    # (c) 改門檻的複本程式：K_REGISTERED 7→6、或把 ≥ 改成比較寬的門檻；輸出內的程式雜湊會不同
    src = (GC / 'fwd_judge.py').read_text(encoding='utf-8'); bad = S / 'gc_copy' / 'agents' / 'gov07_confirm'; bad.mkdir(parents=True)
    for rel in ('benchmark/benchlib_v14.py', 'governance/mtlib.py'):
        (S / 'gc_copy' / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(GC.parents[1] / rel, S / 'gc_copy' / rel)
    assert src.count('K_REGISTERED, ALPHA = 7, 0.05') == 1
    (bad / 'fwd_judge.py').write_text(src.replace('K_REGISTERED, ALPHA = 7, 0.05', 'K_REGISTERED, ALPHA = 1, 0.05'), encoding='utf-8')
    rs, b0, bv = gen(seed=41, mu=0.0009, sd=0.012); cw = TJ.Case(S, 'a5_weak', days, rs, b0, bv, rate=0.01, h0=0.5, hV=0.7)
    r0, o0 = rc(cw); r1, o1 = rc(cw, prog=bad / 'fwd_judge.py')
    j0 = json.loads((o0 / 'JUDGE.json').read_text()); j1 = json.loads((o1 / 'JUDGE.json').read_text()) if o1.exists() else {}
    out['tampered_k_copy'] = dict(honest=dict(status=j0['status'], k=j0['k'], z_k=j0['z_k']), tampered=dict(rc=r1['rc'], status=j1.get('status'), k=j1.get('k'), z_k=j1.get('z_k')),
                                  judge_sha_differs=j0['judge_sha256'] != j1.get('judge_sha256'), program_self_detects=False)
    # (d) benchlib、mtlib 被改 → 3；旁邊放投毒位元組碼 → 無影響
    (S / 'gc_copy' / 'governance' / 'mtlib.py').write_text((GC.parents[1] / 'governance' / 'mtlib.py').read_text(encoding='utf-8') + '\n'); (bad / 'fwd_judge.py').write_text(src, encoding='utf-8')
    out['mtlib_one_byte_changed'] = rc(cw, prog=bad / 'fwd_judge.py')[0]
    shutil.copyfile(GC.parents[1] / 'governance' / 'mtlib.py', S / 'gc_copy' / 'governance' / 'mtlib.py')
    import py_compile, importlib.util
    pois = S / 'pois.py'; pois.write_text((GC.parents[1] / 'governance' / 'mtlib.py').read_text(encoding='utf-8') + '\ndef moments(x):\n    return 9.0, 0.0, 3.0, len(x)\n', encoding='utf-8')
    py_compile.compile(str(pois), cfile=importlib.util.cache_from_source(str(S / 'gc_copy' / 'governance' / 'mtlib.py')), invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH, doraise=True)
    r2, o2 = rc(cw, prog=bad / 'fwd_judge.py'); out['poisoned_mtlib_pyc'] = dict(r2, same_as_honest=(o2.exists() and json.loads((o2 / 'JUDGE.json').read_text())['window_A'] == j0['window_A']))
    return out


def A7_rf_missing():
    dd = TJ.weekdays('2021-01-29', '2026-11-30'); rnd = random.Random(7); n = len(dd) - 1
    b0 = [rnd.gauss(0.0004, 0.011) for _ in range(n)]; bv = [0.7 * x for x in b0]; rs = [0.0025 + 0.5 * x + rnd.gauss(0, 0.006) for x in b0]
    c = TJ.Case(S, 'a7', dd, rs, b0, bv, rate=0.01, h0=0.5, hV=0.7); r, o = rc(c)       # Case 的利率檔從 2024 年起：窗的前三年沒有利率
    J = json.loads((o / 'JUDGE.json').read_text()) if o.exists() else {}
    return dict(r, status=J.get('status'), exceptions={k: v.get('exception') for k, v in J.get('window_A', {}).get('series', {}).items()})


def A6_formal_path_on_shifted_copy():
    """正式分支（評估日導出、時間檢查之後的全部檢查）在 2033 年以前永遠走不到。本部把程式複本的年份常數往前移六年（2027→2021、2032→2026 之類）
    並寫入合成參數檔與利率檔的雜湊，在合成資料上把正式分支走一遍。只為測分支；不是正式程式。"""
    out = {}
    dd = TJ.weekdays('2021-01-29', '2026-11-30'); rnd = random.Random(7); n = len(dd) - 1
    b0 = [rnd.gauss(0.0004, 0.011) for _ in range(n)]; bv = [0.7 * x for x in b0]; rs = [0.0025 + 0.5 * x + rnd.gauss(0, 0.006) for x in b0]
    c = TJ.Case(S, 'a6', dd, rs, b0, bv, rate=0.01, h0=0.5, hV=0.7, synthetic=False)
    with gzip.open(c.d / 'rate.csv.gz', 'wt', encoding='utf-8') as fh:      # 合成利率檔改成涵蓋 2019～2027（Case 預設只寫 2024 年起）
        fh.write('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{y - 1911}{m:02d},1.000\n' for y in range(2019, 2028) for m in range(1, 13)))
    e = json.loads((c.d / 'bench' / 'BENCH_ENV.json').read_text()); e.update(mode='inputs', sigma_star_registered=True, sigma_star_file_sha256=hashlib.sha256((c.d / 'params.json').read_bytes()).hexdigest())
    (c.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(e))
    src = (GC / 'fwd_judge.py').read_text(encoding='utf-8')
    for a_, b_ in (("BASE_ANCHOR, EVAL_ANCHOR = '2027-01-29', '2032-12-31'", "BASE_ANCHOR, EVAL_ANCHOR = '2021-01-29', '2026-12-31'"), ("B[:7] != '2027-01'", "B[:7] != '2021-01'"),
                   ("'_year_2032' / 'scheduled_2032.csv'", "'_year_2026' / 'scheduled_2026.csv'"), ('PARAMS_SHA256 = None', f"PARAMS_SHA256 = '{hashlib.sha256((c.d / 'params.json').read_bytes()).hexdigest()}'"),
                   ("RATE_SHA256 = '9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba'", f"RATE_SHA256 = '{hashlib.sha256((c.d / 'rate.csv.gz').read_bytes()).hexdigest()}'")):
        assert src.count(a_) == 1, a_; src = src.replace(a_, b_)
    root = S / 'shift'; P_ = root / 'agents' / 'gov07_confirm'; P_.mkdir(parents=True); (P_ / 'fwd_judge.py').write_text(src, encoding='utf-8')
    for rel in ('benchmark/benchlib_v14.py', 'governance/mtlib.py'):
        (root / rel).parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(GC.parents[1] / rel, root / rel)
    F = c.d / 'forward'; (F / 'inputs' / '_year_2026').mkdir(parents=True)
    sched = [d for d in TJ.weekdays('2026-01-01', '2026-12-31')]; (F / 'inputs' / '_year_2026' / 'scheduled_2026.csv').write_text('date\n' + ''.join(d + '\n' for d in sched))
    prog = P_ / 'fwd_judge.py'
    out['eval_day_not_yet_in_calendar_(scheduled_2026-12-31)'] = rc(c, synth_args=False, extra=('--forward', F), prog=prog)[0]
    # 把 2026-12-01 起全部補記為休市 → 評估日＝2026-11-30（已過、在日曆內）
    (F / 'CLOSURE_LIST.csv').write_text('closure_date,record_sha256,receipt_file,receipt_sha256,pack_manifest_sha256,written_utc\n' + ''.join(f'{d},x,x,x,x,x\n' for d in sched if d > '2026-11-30'))
    r, o = rc(c, synth_args=False, extra=('--forward', F), prog=prog); out['formal_branch_run'] = r
    if o.exists():
        J = json.loads((o / 'JUDGE.json').read_text()); st, ok = expect(c, rate=0.01)
        out['formal_branch_detail'] = dict(mode=J['mode'], base=J['base_day'], eval=J['eval_day'], status=J['status'], mon_pass=ok, max_rel_diff=cmp(J, 'window_A', st))
    out['formal_with_test_args'] = rc(c, extra=('--forward', F), prog=prog)[0]
    out['formal_with_test_k_center'] = rc(c, synth_args=False, extra=('--forward', F, '--test-k-center', '10'), prog=prog)[0]
    out['formal_with_k_center_10'] = rc(c, synth_args=False, extra=('--forward', F, '--k-center', '10'), prog=prog)[0]
    out['formal_with_k_center_3'] = rc(c, synth_args=False, extra=('--forward', F, '--k-center', '3'), prog=prog)[0]
    out['formal_run_again_(11.4_once_only)'] = rc(c, synth_args=False, extra=('--forward', F), prog=prog)[0]
    def envmut(**kw):
        e2 = dict(e, **kw); (c.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(e2)); r_ = rc(c, synth_args=False, extra=('--forward', F), prog=prog)[0]; (c.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(e)); return r_
    out['formal_bench_mode_files'] = envmut(mode='files'); out['formal_sigma_not_registered'] = envmut(sigma_star_registered=False); out['formal_bench_param_hash_other'] = envmut(sigma_star_file_sha256='0' * 64)
    pb = (c.d / 'params.json').read_bytes(); (c.d / 'params.json').write_text(json.dumps(dict(json.loads(pb), h0=0.01)))
    out['formal_params_swapped'] = rc(c, synth_args=False, extra=('--forward', F), prog=prog)[0]; (c.d / 'params.json').write_bytes(pb)
    rb = (c.d / 'rate.csv.gz').read_bytes()
    with gzip.open(c.d / 'rate.csv.gz', 'wt', encoding='utf-8') as fh:
        fh.write('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{y - 1911}{m:02d},9.000\n' for y in range(2019, 2028) for m in range(1, 13)))
    out['formal_rate_file_swapped'] = rc(c, synth_args=False, extra=('--forward', F), prog=prog)[0]; (c.d / 'rate.csv.gz').write_bytes(rb)
    edit(c.d / 'surge' / 'nav.csv', lambda L: L.__setitem__(700, L[700].split(',')[0] + ',nan'))
    r, o = rc(c, synth_args=False, extra=('--forward', F), prog=prog); out['formal_nonfinite_nav'] = dict(r, ops_last=(c.d / 'OPS_LOG.csv').read_text().strip().split('\n')[-1][21:90])
    return out


for fn in (A1_independent_recompute, A2_threshold_edges, A3_window_B, A4_input_tampering, A5_early_execution_and_mode, A6_formal_path_on_shifted_copy, A7_rf_missing):
    scen(fn)
(HERE / 'judge_adversarial_output.json').write_text(re.sub(r'/tmp/[^"\s]*scratchpad[^"\s/]*', '<暫存根目錄>', json.dumps(RES, ensure_ascii=False, indent=1)) + '\n', encoding='utf-8')
