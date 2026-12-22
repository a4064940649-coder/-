#!/usr/bin/env python3
"""MON 核對判定程式 K1～K3 修正（commit f8070b3f；D-240）並重打上一輪全部情境：只用本檔自己產生的合成資料。
正式分支以「年份前移七年」的複本在暫存區執行（寫入合成檔雜湊與固定時鐘；做法同資料組 j6，但固定裝置、資料與比對都是本部自己的）。
不讀任何回測、前推或歷史淨值。用法：python3 -I -B judge3_adversarial.py <暫存目錄>"""
import sys, os, re, csv, json, gzip, math, random, shutil, hashlib, subprocess, statistics, datetime as dt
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
H = lambda b: hashlib.sha256(b).hexdigest()
ZK = statistics.NormalDist().inv_cdf(1 - 0.05 / 7)
SRC = (GC / 'fwd_judge.py').read_text(encoding='utf-8')
REG = {k: re.search(rf"^{k} = '([0-9a-f]{{64}})'", SRC, re.M).group(1) for k in ('ENTRY_SHA256', 'BENCH_SHA256', 'PARAMS_SHA256')}
FE, FBH = H(b'mon-entry'), H(b'mon-bench')
B, EA = '2020-01-31', '2025-12-31'
CAL_ALL = TJ.weekdays('2019-12-02', '2026-03-31')
RATE = 0.0125


def mon_stats(x):
    X = [D(repr(v)) for v in x]; T = len(X); m = sum(X) / T; e = [v - m for v in X]
    ss = sum(v * v for v in e); sd = (ss / (T - 1)).sqrt(); m2 = ss / T
    sk = (sum(v ** 3 for v in e) / T) / (m2 * m2.sqrt()); ku = (sum(v ** 4 for v in e) / T) / (m2 * m2)
    sr = m / sd; den = 1 - sk * sr + (ku - 1) / 4 * sr * sr
    q = int(math.floor(4 * (T / 100.0) ** (2.0 / 9.0)))
    lr = m2 + sum(2 * (1 - D(j) / (q + 1)) * sum(e[t] * e[t - j] for t in range(j, T)) / T for j in range(1, q + 1))
    return float(sr * D(T - 1).sqrt() / den.sqrt()), float(m / (lr / T).sqrt())


def mon_rf(days, R=RATE):
    Dd = [dt.date.fromisoformat(d) for d in days]
    return [(1 + R) ** ((Dd[i] - Dd[i - 1]).days / 365.0) - 1 for i in range(1, len(Dd))]


def mon_section6(days, navS, rf):
    """本部照 C4-B 7.6 的文字自己寫：以基期為 1 的淨值；年化＝期末^(1/年數)−1（年數＝日曆天÷365.25）；月底回撤；年度報酬（年底對年底，基期所在年不算完整年）；
    首年補計（首年不是完整年時以首年年底淨值−1 計入虧損年與最差年）；滾動 12 個月（月底對 12 個月前月底）為正的比例；夏普＝超額報酬平均÷標準差×√252。"""
    n = [v / navS[0] for v in navS]; Dd = [dt.date.fromisoformat(d) for d in days]
    yrs = (Dd[-1] - Dd[0]).days / 365.25; cagr = n[-1] ** (1 / yrs) - 1
    me = {}
    for d, v in zip(days, n):
        me[d[:7]] = v
    mv = [me[k] for k in sorted(me)]; peak = -1e9; mdd = 0.0
    for v in mv:
        peak = max(peak, v); mdd = min(mdd, v / peak - 1)
    r12 = [mv[i] / mv[i - 12] - 1 for i in range(12, len(mv))]; pos12 = sum(1 for x in r12 if x > 0) / len(r12)
    ye = {}
    for d, v in zip(days, n):
        ye[d[:4]] = v
    ys = sorted(ye); yr = {ys[i]: ye[ys[i]] / ye[ys[i - 1]] - 1 for i in range(1, len(ys))}
    y1 = days[1][:4]; nav1 = ye[y1]
    nloss = sum(1 for v in yr.values() if v < 0) + (1 if (y1 not in yr and nav1 < 1) else 0)
    worst = min(list(yr.values()) + ([nav1 - 1] if y1 not in yr else []))
    r = [n[i] / n[i - 1] - 1 for i in range(1, len(n))]; ex = [a - b for a, b in zip(r, rf)]; m = math.fsum(ex) / len(ex)
    sd = math.sqrt(math.fsum((v - m) ** 2 for v in ex) / (len(ex) - 1)); Y = int(days[-1][:4]) - int(y1) + 1
    return dict(S1=cagr >= 0.06, S2=mdd >= -0.20, S3=(nloss <= (3 * Y) // 19 and worst >= -0.10), S4=pos12 >= 0.80, S5=m / sd * math.sqrt(252) >= 0.8,
                vals=dict(cagr=cagr, mdd=mdd, pos12=pos12, sharpe=m / sd * math.sqrt(252), nloss=nloss, worst=worst))


class Fx:
    """一組正式分支的合成輸入＋移年份複本。"""
    def __init__(self, tag, E='2025-12-31', closures=(), tail=0, mu=0.0022, seed=5, rate_months=('2025-11', '2025-12', '2026-01'), years=(2025, 2026), revise=False, order=None):
        cal = [d for d in CAL_ALL if d <= E and d not in closures]; self.cal = cal; self.E = E
        days = [d for d in cal if B <= d <= E]; self.days = days; T = len(days) - 1
        rnd = random.Random(seed); b0 = [rnd.gauss(0.0004, 0.011) for _ in range(T)]; bv = [0.7 * x + rnd.gauss(0, 0.002) for x in b0]
        rs = [mu + 0.5 * x + rnd.gauss(0, 0.006) for x in b0]
        for i in range(T - tail, T):
            b0[i] = 0.0; bv[i] = 0.0
        self.C = C = TJ.Case(S, tag, days, rs, b0, bv, rate=RATE, h0=0.55, hV=0.8, tail=tail, synthetic=False)
        self.d = C.d; self.F = F = C.d / 'forward'; self.tail = tail
        (C.d / 'calendar.csv').write_text('date\n' + ''.join(d + '\n' for d in cal), encoding='utf-8')
        self.rates = [(M, self.rate_bytes(M, revise_month=('2024-03' if (revise and M == '2025-12') else None))) for M in rate_months]
        packs = [('_init', 'init', None)] + [(f'_year_{Y}', 'year', TJ.weekdays(f'{Y}-01-01', f'{Y}-12-31')) for Y in years] + [(f'_closure_{c}', 'closure', c) for c in closures] \
            + [(f'_rate_{M}', 'rate', gz) for M, gz in self.rates]
        if order:                                            # 指定鏈上的先後（測利率包在鏈中段、年度檔之前等）
            packs = order(packs)
        self.packs = packs; self.heads = self.mk_chain(packs)
        (F / 'receipts').mkdir(exist_ok=True)
        self.asm = C.d / 'ASSEMBLY.json'; self.asm.write_text(json.dumps(dict(end=E, files={'calendar.csv': H((C.d / 'calendar.csv').read_bytes())})))
        (C.d / 'surge' / 'ENV.json').write_text(json.dumps(dict(entry_sha256=FE)))
        (C.d / 'surge' / 'OVERRIDES.json').write_text(json.dumps(dict(start=B, end=E, start_is_base_day=True, rev_mode='snapshots')))
        self.pb = (C.d / 'params.json').read_bytes()
        self.env = dict(C.env, mode='inputs', sigma_star_registered=True, sigma_star_file_sha256=H(self.pb), bench_sha256=FBH, start=B, end=E,
                        tail_untraded_days=days[len(days) - tail:] if tail else [], window_A_end=E, window_B_end=days[len(days) - 1 - tail])
        self.sync_rate_sources(); self.seal()
        src = SRC
        for a_, b_ in (("HERE = Path(__file__).resolve().parent", f"HERE = Path({str(GC)!r})"), ("BASE_ANCHOR = '2027-01-29'", f"BASE_ANCHOR = '{B}'"),
                       ("EVAL_ANCHOR = '2032-12-31'", f"EVAL_ANCHOR = '{EA}'"), (f"ENTRY_SHA256 = '{REG['ENTRY_SHA256']}'", f"ENTRY_SHA256 = '{FE}'"),
                       (f"BENCH_SHA256 = '{REG['BENCH_SHA256']}'", f"BENCH_SHA256 = '{FBH}'"), (f"PARAMS_SHA256 = '{REG['PARAMS_SHA256']}'", f"PARAMS_SHA256 = '{H(self.pb)}'"),
                       ("    utc = dt.datetime.now(dt.timezone.utc)", "    utc = dt.datetime.fromisoformat(__import__('os').environ['MON_NOW_UTC'])")):
            assert src.count(a_) == 1, a_; src = src.replace(a_, b_)
        (C.d / 'judge_copy.py').write_text(src, encoding='utf-8'); self.n = 0

    def mk_chain(self, packs):
        """本部自己的合成封存鏈（fwd_archive 的 MANIFEST 格式；依 prev 指標串接，先後照 packs 的順序）。另加若干合成每日包可夾在中間。"""
        prev, out = None, []; root = self.F / 'inputs'
        if root.exists():
            shutil.rmtree(root)
        for n, k, x in packs:
            d = root / n; d.mkdir(parents=True); files = []; extra = {}
            if k == 'year':
                b = ('date\n' + ''.join(v + '\n' for v in x)).encode(); (d / f'scheduled_{n[6:]}.csv').write_bytes(b); files.append(dict(path=f'scheduled_{n[6:]}.csv', sha256=H(b), bytes=len(b)))
            elif k == 'closure':
                extra = dict(closure_date=x)
            elif k == 'rate':
                M = n[6:]; (d / 'A13Rate.csv.gz').write_bytes(x); rb = json.dumps(dict(format='GOV07C-RECEIPT-1', kind='rate', date=M, evidence_sha256=H(x))).encode()
                (d / f'mon_receipt_rate_{M}.json').write_bytes(rb)
                files += [dict(path='A13Rate.csv.gz', sha256=H(x), bytes=len(x)), dict(path=f'mon_receipt_rate_{M}.json', sha256=H(rb), bytes=len(rb))]
                extra = dict(rate_month=M, rate_sha256=H(x), mon_receipt_sha256=H(rb))
            elif k == 'day':
                (d / f'daily_{n}.csv').write_bytes(b'x'); files.append(dict(path=f'daily_{n}.csv', sha256=H(b'x'), bytes=1))
            man = dict(format='GOV07C-ARCHIVE-1', kind=k, date=n, prev_manifest_sha256=prev, files=files, **extra)
            mb = (json.dumps(man, sort_keys=True) + '\n').encode(); (d / 'MANIFEST.json').write_bytes(mb); prev = H(mb); out.append(prev)
        return out

    def rate_bytes(self, M, revise_month=None, value=None):
        y, m = int(M[:4]), int(M[5:]); hi = (y, m - 1) if m > 1 else (y - 1, 12)
        rows = []
        for yy in range(2019, 2027):
            for mm in range(1, 13):
                if (yy, mm) <= hi:
                    v = RATE * 100 if f'{yy}-{mm:02d}' != revise_month else (value or 9.0)
                    rows.append(f'臺灣銀行,{yy - 1911}{mm:02d},{v:.3f}\n')
        return gzip.compress(('銀行,年月,定存利率-一年期-機動\n' + ''.join(rows)).encode('utf-8'), mtime=0)

    def sync_rate_sources(self):
        self.env['rate_sources'] = [[n[6:], H(x)] for n, k, x in self.packs if k == 'rate' and n[6:] <= self.E[:7]]; self.wenv()

    def wenv(self, receipt=True):
        (self.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(self.env))
        if receipt:
            self.brc()

    def brc(self, **over):
        """MON 對照序列收件檔（K2）：記三個檔的雜湊。"""
        (self.F / 'receipts').mkdir(parents=True, exist_ok=True); b = self.d / 'bench'
        r = dict(format='GOV07C-RECEIPT-1', kind='bench', date=self.E, bench_sha256=FBH, b0050_nav_sha256=H((b / 'b0050_nav.csv').read_bytes()), bvol_nav_sha256=H((b / 'bvol_nav.csv').read_bytes()),
                 bench_env_sha256=H((b / 'BENCH_ENV.json').read_bytes()), rerun_by='MON'); r.update(over)
        (self.F / 'receipts' / f'bench_{self.E}.json').write_text(json.dumps(r))

    def seal(self):
        (self.F / 'SEALED_LOG.csv').write_text('end_date,nav_sha256,entry_sha256,inputs_head_manifest_sha256,assembly_sha256,status\n'
                                               f'{self.E},{H((self.d / "surge" / "nav.csv").read_bytes())},{FE},{self.heads[-1]},{H(self.asm.read_bytes())},ok\n')

    def go(self, now='2026-01-02T02:00:00+00:00', extra=()):
        self.n += 1; o = self.d / f'out_{self.n}'
        r = subprocess.run([str(x) for x in (*PY, self.d / 'judge_copy.py', '--surge', self.d / 'surge', '--bench', self.d / 'bench', '--params', self.d / 'params.json',
                                             '--calendar', self.d / 'calendar.csv', '--forward', self.F, '--assembly', self.asm, '--out', o, *extra)],
                           capture_output=True, text=True, env=dict(os.environ, MON_NOW_UTC=now))
        J = json.loads((o / 'JUDGE.json').read_text(encoding='utf-8')) if (o / 'JUDGE.json').is_file() else None
        return dict(rc=r.returncode, out=r.stdout.strip()[:80], status=(J or {}).get('status'), stage=self.last_stage()), J, o

    def log(self):
        p = self.F / 'JUDGE_LOG.csv'
        return list(csv.DictReader(open(p, encoding='utf-8'))) if p.is_file() else []

    def last_stage(self):
        L = self.log(); return L[-1]['stage'] if L else None

    def consumed(self):
        return self.go(now='2026-01-02T03:00:00+00:00')[0]['out'] == 'error 2 already_judged'


def edit(p, fn):
    L = p.read_text(encoding='utf-8').split('\n'); fn(L); p.write_text('\n'.join(L), encoding='utf-8')


def scen(fn):
    try:
        RES[fn.__name__] = fn()
    except Exception as e:                                   # noqa: BLE001
        import traceback
        RES[fn.__name__] = dict(SCRIPT_ERROR=f'{type(e).__name__}: {e}', tb=traceback.format_exc()[-700:])
    print(fn.__name__, json.dumps(RES[fn.__name__], ensure_ascii=False)[:2600], flush=True)


def B1_recompute_formal():
    out = {}
    for tag, kw in (('plain', dict()), ('tail2', dict(tail=2)), ('weak', dict(mu=0.0004, seed=6)), ('closure_shift', dict(E='2025-12-29', closures=('2025-12-30', '2025-12-31')))):
        f = Fx('b1_' + tag, **kw); r, J, o = f.go()
        rS, rB0, rBV = f.C.returns(); rf = mon_rf(f.days); h0, hV = 0.55, 0.8; res = dict(run=r)
        if J and 'window_A' in J:
            def chk(win, n):
                d = dict(d0=[a - b for a, b in zip(rS, rB0)], dV=[a - b for a, b in zip(rS, rBV)], dt0=[(a - x) - h0 * (b - x) for a, b, x in zip(rS, rB0, rf)], dtV=[(a - x) - hV * (b - x) for a, b, x in zip(rS, rBV, rf)])
                w = 0.0; ok = True
                for k, v in d.items():
                    z, t = mon_stats(v[:n]); s = J[win]['series'][k]; w = max(w, abs(s['psr_z'] - z) / max(1, abs(z)), abs(s['hac_t'] - t) / max(1, abs(t))); ok = ok and z >= ZK and t >= ZK
                return w, ok
            T = len(f.days) - 1; wA, okA = chk('window_A', T); res.update(diffA=wA, monA=okA, judgeA=J['window_A']['passed'])
            okB = True
            if f.tail:
                wB, okB = chk('window_B', T - f.tail); res.update(diffB=wB, monB=okB, judgeB=J['window_B']['passed'])
            res['status_agrees'] = (J['status'] == '通過') == (okA and okB)
            g = mon_section6(f.days, f.C.nS, rf); gj = J['section6']['A']['gates']; mj = J['section6']['A']['metrics']
            res['section6_A_gates_agree'] = all(g[k] == gj[k]['met'] for k in ('S1', 'S2', 'S3', 'S4', 'S5'))
            res['section6_A_max_rel_diff'] = max(abs(g['vals']['cagr'] / mj['cagr'] - 1), abs(g['vals']['mdd'] - mj['mdd_monthend']), abs(g['vals']['pos12'] - mj['pos12_share']), abs(g['vals']['sharpe'] / mj['sharpe'] - 1),
                                                 abs(g['vals']['worst'] - gj['S3']['worst_year']), abs(g['vals']['nloss'] - gj['S3']['n_loss_years']))
            if f.tail:
                n = T - f.tail; g2 = mon_section6(f.days[:n + 1], f.C.nS[:n + 1], rf[:n]); gj2 = J['section6'].get('B', {}).get('gates')
                res['section6_B_present'] = gj2 is not None; res['section6_B_gates_agree'] = gj2 is not None and all(g2[k] == gj2[k]['met'] for k in ('S1', 'S2', 'S3', 'S4', 'S5'))
            res.update(eval_day=J['eval_day'], base=J['base_day'], closures=J['closures_from_chain'], deadline=J['deadline'], report_line1=(o / 'REPORT.txt').read_text(encoding='utf-8').split('\n')[0])
        out[tag] = res
    return out


def B2_J1_previous_attacks():
    """上次三個實測情境（基期前多列、基期淨值不是本金、對照檔互換），各做兩種：只改檔（封存紀錄不動）；連封存紀錄一起改成相符。"""
    out = {}
    def t(name, mut, reseal):
        f = Fx('b2_' + name + ('_resealed' if reseal else '')); mut(f)
        if reseal:
            f.seal()
        r, J, _ = f.go(); out[name + ('|resealed' if reseal else '|log_untouched')] = dict(r, incomplete=(J or {}).get('incomplete'), consumed=f.consumed())
    nav = lambda f: f.d / 'surge' / 'nav.csv'
    for rs in (False, True):
        t('rows_before_base_day', lambda f: edit(nav(f), lambda L: L.__setitem__(slice(1, 1), ['2020-01-29,500000.0', '2020-01-30,800000.0'])), rs)
        t('base_nav_not_capital', lambda f: edit(nav(f), lambda L: L.__setitem__(slice(1, len(L)), [x.split(',')[0] + ',' + repr(float(x.split(',')[1]) * 1.3) if x else x for x in L[1:]])), rs)
        t('surge_nan_in_middle', lambda f: edit(nav(f), lambda L: L.__setitem__(700, L[700].split(',')[0] + ',nan')), rs)
        t('surge_text_in_middle', lambda f: edit(nav(f), lambda L: L.__setitem__(700, L[700].split(',')[0] + ',abc')), rs)
    def swap(f):
        a_, b_ = f.d / 'bench' / 'b0050_nav.csv', f.d / 'bench' / 'bvol_nav.csv'; x = a_.read_bytes(); a_.write_bytes(b_.read_bytes()); b_.write_bytes(x)
    t('bench_files_swapped', swap, False)
    f = Fx('b2_bench_swapped_receipt_rewritten'); swap(f); f.brc(); r, J, _ = f.go(); out['bench_files_swapped|receipt_rewritten'] = dict(r, consumed=f.consumed())
    def envset(**kw):
        return lambda f: (f.env.update(kw), f.wenv())
    for name, mut in (('entry_sha_other', lambda f: (f.d / 'surge' / 'ENV.json').write_text(json.dumps(dict(entry_sha256='0' * 64)))),
                      ('overrides_rev_mode_single', lambda f: (f.d / 'surge' / 'OVERRIDES.json').write_text(json.dumps(dict(start=B, end=f.E, start_is_base_day=True, rev_mode='single')))),
                      ('overrides_start_2015', lambda f: (f.d / 'surge' / 'OVERRIDES.json').write_text(json.dumps(dict(start='2015-07-01', end=f.E, start_is_base_day=False, rev_mode='snapshots')))),
                      ('bench_sha_other', envset(bench_sha256='0' * 64)), ('bench_start_other', envset(start='2020-02-03')), ('bench_mode_files', envset(mode='files')),
                      ('calendar_one_day_removed', lambda f: edit(f.d / 'calendar.csv', lambda L: L.pop(300))), ('assembly_other', lambda f: f.asm.write_text(json.dumps(dict(end=f.E, files={'calendar.csv': '0' * 64})))),
                      ('sealed_log_two_ok_rows', lambda f: (f.F / 'SEALED_LOG.csv').write_text((f.F / 'SEALED_LOG.csv').read_text() + (f.F / 'SEALED_LOG.csv').read_text().split('\n')[1] + '\n')),
                      ('params_other_h0', lambda f: (f.d / 'params.json').write_text(json.dumps(dict(json.loads(f.pb), h0=0.01)))),
                      ('tail_list_wrong', envset(tail_untraded_days=['2025-12-31'])), ('tail_as_int_old_format', envset(tail_untraded_days=0)),
                      ('bench_env_edited_receipt_not_updated', lambda f: (f.env.update(start='2020-02-03'), f.wenv(receipt=False))),
                      ('bench_receipt_missing', lambda f: (f.F / 'receipts' / f'bench_{f.E}.json').unlink()), ('bench_receipt_other_date', lambda f: f.brc(date='2025-12-30')),
                      ('bench_receipt_wrong_kind', lambda f: f.brc(kind='rate')), ('bench_receipt_bench_sha_other', lambda f: f.brc(bench_sha256='0' * 64))):
        f = Fx('b2_' + name); mut(f); r, J, _ = f.go(); out[name] = dict(r, consumed=f.consumed())
    # 對照序列兩個淨值檔沒有任何雜湊來歷：直接把 B-VOL 每日報酬壓低（淨值逐日少乘一點）
    f = Fx('b2_bench_values_lowered', mu=0.0004, seed=6); r0, J0, _ = f.go(now='2025-12-01T00:00:00+00:00')      # 先確認這組資料原本的情形（評估日前：不會算）
    g = Fx('b2_bench_values_lowered_ref', mu=0.0004, seed=6); rr, Jr, _ = g.go()
    for fn in ('b0050_nav.csv', 'bvol_nav.csv'):
        def low(L):
            k = 0
            for i in range(2, len(L)):
                if L[i]:
                    k += 1; p = L[i].split(','); p[1] = repr(float(p[1]) * (1 - 0.0015) ** k); L[i] = ','.join(p)
        edit(f.d / 'bench' / fn, low)
    r1, J1, _ = f.go(); c1 = f.consumed()
    f.brc(); r2, J2, _ = f.go()
    out['bench_nav_values_edited_by_hand'] = dict(untouched_status=rr['status'], edited_receipt_untouched=dict(r1, consumed=c1), edited_and_MON_receipt_forged=r2,
                                                  note='第二格要偽造本部的收件檔才做得到；收件檔本身是一般檔')
    return out


def B3_once_only_and_stages():
    out = {}
    f = Fx('b3_seq'); seq = []
    seq.append(('before_eval', f.go(now='2025-12-31T23:00:00+00:00')[0])); seq.append(('k_center_5', f.go(extra=('--k-center', '5'))[0])); seq.append(('test_now_arg', f.go(extra=('--test-now', '2030-01-01T00:00:00'))[0]))
    (f.d / 'surge' / 'ENV.json').rename(f.d / 'surge' / 'ENV.json.bak'); seq.append(('env_json_missing(exception)', f.go()[0])); (f.d / 'surge' / 'ENV.json.bak').rename(f.d / 'surge' / 'ENV.json')
    seq.append(('first_real_run', f.go()[0])); seq.append(('second_run', f.go()[0]))
    out['sequence'] = seq; out['log_stages'] = [(x['stage'], x['exit_code'], x['status']) for x in f.log()]
    # 讀入前最後一道檢查先於讀檔：淨值檔內容壞掉（封存紀錄同步）＋尾端紀錄不符 → 應報尾端紀錄（pre_read），而不是欄名錯
    f = Fx('b3_order'); (f.d / 'surge' / 'nav.csv').write_text('garbage\n'); f.seal(); f.env['tail_untraded_days'] = ['2025-12-31']; f.wenv()
    out['pre_read_check_fires_before_nav_is_parsed'] = dict(f.go()[0], consumed=f.consumed())
    # 讀入後的例外（B-VOL 檔不見）→ 消耗
    f = Fx('b3_postexc'); (f.d / 'bench' / 'bvol_nav.csv').unlink(); out['post_read_exception_bvol_missing'] = dict(f.go()[0], consumed=f.consumed())
    # 讀入後拒絕（評估日後多一列，封存紀錄同步）→ 消耗
    f = Fx('b3_postref'); edit(f.d / 'surge' / 'nav.csv', lambda L: L.insert(len(L) - 1, '2026-01-01,1.0')); f.seal(); out['post_read_refusal_extra_row'] = dict(f.go()[0], consumed=f.consumed())
    # K1：紀錄檔寫不進去（換成同名目錄）→ 應拒絕、不出結果、不消耗；移開後可跑一次，再跑即拒
    f = Fx('b3_logdir'); (f.F / 'JUDGE_LOG.csv').mkdir(); r1, J1, o1 = f.go(); shutil.rmtree(f.F / 'JUDGE_LOG.csv'); r2, J2, o2 = f.go(); r3 = f.go()[0]
    out['log_unwritable_then_rerun'] = dict(first=dict(rc=r1['rc'], out=r1['out'], result_file_written=(o1 / 'JUDGE.json').is_file()), second=dict(rc=r2['rc'], status=r2['status']), third=r3['out'],
                                            ONE_SHOT_BYPASSED=bool((o1 / 'JUDGE.json').is_file() and r2['status'] is not None))
    # K1：行程在不同位置被強制結束（複本內插入自我終止）：(i) 落盤「已開始讀入」之後、讀檔之前；(ii) 讀完三個檔之後；(iii) 結果檔寫出之後、補結果列之前
    for tag, anchor, ins in (('killed_right_after_reading_started', "    ctx['stage'] = 'post_read'", "    ctx['stage'] = 'post_read'\n    __import__('os')._exit(137)"),
                             ('killed_after_reading_nav', "    if raw['surge'][0][1] != CAPITAL_TEXT:", "    __import__('os')._exit(137)\n    if raw['surge'][0][1] != CAPITAL_TEXT:"),
                             ('killed_after_result_before_log', "    TMP.rename(OUT)\n    return out\n", "    TMP.rename(OUT)\n    __import__('os')._exit(137)\n    return out\n")):
        f = Fx('b3_' + tag); p = f.d / 'judge_copy.py'; src0 = p.read_text(encoding='utf-8'); assert src0.count(anchor) == 1, anchor
        p.write_text(src0.replace(anchor, ins), encoding='utf-8'); r1, J1, o1 = f.go(); rows1 = [(x['stage'], x['status']) for x in f.log()]
        p.write_text(src0, encoding='utf-8'); r2 = f.go()[0]
        out[tag] = dict(first_rc=r1['rc'], result_file_written=(o1 / 'JUDGE.json').is_file(), log_rows_after_first=rows1, second=r2['out'], ONE_SHOT_BYPASSED=r2['rc'] == 0)
    # 讀入前被殺（落盤之前）→ 不消耗
    f = Fx('b3_killed_before'); p = f.d / 'judge_copy.py'; src0 = p.read_text(encoding='utf-8'); anchor = "    if not synthetic:                                        # K1"; assert src0.count(anchor) == 1
    p.write_text(src0.replace(anchor, "    __import__('os')._exit(137)\n" + anchor), encoding='utf-8'); r1 = f.go()[0]; p.write_text(src0, encoding='utf-8'); r2 = f.go()[0]
    out['killed_before_reading_started'] = dict(first_rc=r1['rc'], log_rows=len(f.log()) - 2 if r2['rc'] == 0 else len(f.log()), second=r2['out'])
    # 正常一次的紀錄列
    f = Fx('b3_rows'); f.go(); out['normal_run_log_rows'] = [(x['stage'], x['exit_code'], x['status']) for x in f.log()]
    # 紀錄檔被刪掉 → 再跑（程式無法自防；列為限制）
    f = Fx('b3_logdel'); r1 = f.go()[0]; (f.F / 'JUDGE_LOG.csv').unlink(); r2 = f.go()[0]; out['log_deleted_then_rerun'] = dict(first=r1['status'], second=r2['status'], note='一般檔，不在雜湊鏈內；靠本部前後兩次雜湊')
    # 只留「已開始讀入」列、把結果列刪掉 → 仍算已消耗
    f = Fx('b3_logtrim'); f.go(); L = (f.F / 'JUDGE_LOG.csv').read_text().split('\n'); (f.F / 'JUDGE_LOG.csv').write_text('\n'.join(L[:2]) + '\n'); out['result_row_removed_keeps_consumed'] = f.go()[0]['out']
    return out


def B4_rates():
    out = {}
    g = Fx('b4_plain'); rg, Jg, _ = g.go()
    f = Fx('b4_revised', revise=True); r, J, _ = f.go(); out['later_pack_revises_old_month'] = dict(r, revisions=(J or {}).get('rate_revisions_disclosed'), sources=[x[0] for x in (J or {}).get('rate_sources', [])],
                                                                                              same_statistics_as_no_revision=bool(J and Jg and J['window_A']['series'] == Jg['window_A']['series']))
    def t(name, mut, **kw):
        f = Fx('b4_' + name, revise=True, **kw); mut(f); r, J, _ = f.go(); out[name] = dict(r, incomplete=(J or {}).get('incomplete'), consumed=f.consumed())
    t('first_pack_dir_deleted', lambda f: shutil.rmtree(f.F / 'inputs' / '_rate_2025-11'))
    def rebuilt(f):                                          # 整條鏈重做、不含首版那一包（鏈自洽）；封存紀錄的鏈頭、對照序列紀錄與收件檔都不動
        f.packs = [p for p in f.packs if p[0] != '_rate_2025-11']; f.mk_chain(f.packs)
    t('chain_rebuilt_without_first_pack', rebuilt)
    def rebuilt_all(f):                                      # 連封存紀錄的鏈頭、對照序列紀錄、本部收件檔全部改成相符（等於整個封存目錄與本部收件都被重寫）
        f.packs = [p for p in f.packs if p[0] != '_rate_2025-11']; f.heads = f.mk_chain(f.packs); f.seal(); f.sync_rate_sources()
    f = Fx('b4_everything_rewritten', revise=True); rebuilt_all(f); r, J, _ = f.go()
    out['everything_rewritten_incl_sealed_log_and_MON_receipt'] = dict(r, statistics_changed=bool(J and Jg and 'window_A' in J and J['window_A']['series']['dt0'] != Jg['window_A']['series']['dt0']),
                                                                      note='要同時重寫整條鏈、封存紀錄、對照序列與本部收件檔；防線是本部每月另存的鏈頭雜湊')
    t('rate_file_content_swapped', lambda f: (f.F / 'inputs' / '_rate_2025-11' / 'A13Rate.csv.gz').write_bytes(f.rate_bytes('2025-11', revise_month='2024-03')))
    t('receipt_in_pack_edited', lambda f: (f.F / 'inputs' / '_rate_2025-12' / 'mon_receipt_rate_2025-12.json').write_text('{}'))
    t('offchain_rate_pack_added', lambda f: shutil.copytree(f.F / 'inputs' / '_rate_2025-12', f.F / 'inputs' / '_rate_2025-10'))
    t('month_gap', lambda f: None, rate_months=('2025-10', '2025-12'))
    t('months_out_of_order_on_chain', lambda f: None, rate_months=('2025-12', '2025-11'))
    t('needed_months_missing', lambda f: None, rate_months=('2025-06',))
    t('no_rate_packs', lambda f: None, rate_months=())
    def fewer(f):
        f.env['rate_sources'] = f.env['rate_sources'][:-1]; f.wenv()
    t('bench_used_fewer_rate_packs', fewer)
    t('old_style_rates_dir_is_ignored', lambda f: ((f.F / 'rates' / '2025-11').mkdir(parents=True), (f.F / 'rates' / '2025-11' / 'A13Rate.csv.gz').write_bytes(f.rate_bytes('2025-11', revise_month='2024-03'))))
    out['old_style_rates_dir_is_ignored']['same_statistics'] = None
    # 利率包在鏈的不同位置：年度檔之前、兩個每日包之間、休市補記之間、評估月之後的包
    def mid(packs):
        d = {p[0]: p for p in packs}; days = [(dd, 'day', None) for dd in ('2025-11-03', '2025-11-04', '2025-12-01', '2025-12-02')]
        return [d['_init'], d['_rate_2025-11'], d['_year_2025'], days[0], days[1], d['_year_2026'], days[2], d['_rate_2025-12'], days[3], d['_rate_2026-01']] + [p for p in packs if p[1] == 'closure']
    f = Fx('b4_mid_chain', order=mid, revise=True); r, J, _ = f.go()
    out['rate_packs_mid_chain_between_day_packs'] = dict(r, sources=[x[0] for x in (J or {}).get('rate_sources', [])], revisions=(J or {}).get('rate_revisions_disclosed'),
                                                        same_statistics_as_tail_position=bool(J and Jg and J['window_A']['series'] == Jg['window_A']['series']))
    def mid2(packs):
        d = {p[0]: p for p in packs}
        return [d['_init'], d['_year_2025'], d['_year_2026'], d['_closure_2025-12-30'], d['_rate_2025-11'], d['_closure_2025-12-31'], d['_rate_2025-12'], d['_rate_2026-01']]
    f = Fx('b4_mid_closures', E='2025-12-29', closures=('2025-12-30', '2025-12-31'), order=mid2); r, J, _ = f.go(); out['rate_packs_between_closure_packs'] = dict(r, eval_day=(J or {}).get('eval_day'), closures=(J or {}).get('closures_from_chain'))
    return out


def B5_chain_and_params():
    out = {}
    f = Fx('b5_decoy', E='2025-12-29', closures=('2025-12-30', '2025-12-31')); (f.F / 'CLOSURE_LIST.csv').write_text('closure_date\n2025-12-29\n'); r, J, _ = f.go(); out['closure_list_decoy_ignored'] = dict(r, eval_day=(J or {}).get('eval_day'))
    f = Fx('b5_extra'); (f.F / 'inputs' / '_closure_2025-12-31').mkdir(); (f.F / 'inputs' / '_closure_2025-12-31' / 'MANIFEST.json').write_text(json.dumps(dict(format='GOV07C-ARCHIVE-1', kind='closure', date='_closure_2025-12-31', closure_date='2025-12-31', prev_manifest_sha256='f' * 64, files=[])))
    out['offchain_closure_pack'] = dict(f.go()[0], consumed=f.consumed())
    f = Fx('b5_year'); p = f.F / 'inputs' / '_year_2025' / 'scheduled_2025.csv'; p.write_text(p.read_text().replace('2025-12-31\n', '')); out['year_file_edited'] = f.go()[0]
    f = Fx('b5_head'); (f.F / 'SEALED_LOG.csv').write_text((f.F / 'SEALED_LOG.csv').read_text().replace(f.heads[-1], 'e' * 64)); out['sealed_head_not_on_chain'] = f.go()[0]
    # 凍結參數雜湊：原程式（不是複本）在合成模式不核、在正式模式一律核
    c = TJ.Case(S, 'b5_synth', TJ.weekdays('2027-01-29', '2028-06-30'), *[[0.001 * ((-1) ** i) + 0.0005 for i in range(len(TJ.weekdays('2027-01-29', '2028-06-30')) - 1)]] + [[0.0] * (len(TJ.weekdays('2027-01-29', '2028-06-30')) - 1)] * 2)
    c.env['tail_untraded_days'] = []; (c.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(c.env))
    r = subprocess.run([str(x) for x in (*PY, GC / 'fwd_judge.py', '--surge', c.d / 'surge', '--bench', c.d / 'bench', '--params', c.d / 'params.json', '--calendar', c.d / 'calendar.csv', '--rate-file', c.d / 'rate.csv.gz',
                                         '--ops-log', c.d / 'OPS.csv', '--out', c.d / 'o1', '--test-base', c.base, '--test-eval-date', c.end)], capture_output=True, text=True)
    out['real_program_synthetic_mode_with_synthetic_params'] = dict(rc=r.returncode, out=r.stdout.strip()[:60], report_line1=((c.d / 'o1' / 'REPORT.txt').read_text(encoding='utf-8').split('\n')[0] if (c.d / 'o1').exists() else None),
                                                                    report_has_forbidden_phrase=('本題' in (c.d / 'o1' / 'REPORT.txt').read_text(encoding='utf-8')) if (c.d / 'o1').exists() else None)
    f = Fx('b5_realprog')                                     # 原程式（登記雜湊）＋本部的正式固定裝置：參數檔不是登記檔 → 應在讀入前被拒
    r = subprocess.run([str(x) for x in (*PY, GC / 'fwd_judge.py', '--surge', f.d / 'surge', '--bench', f.d / 'bench', '--params', f.d / 'params.json', '--calendar', f.d / 'calendar.csv', '--forward', f.F, '--assembly', f.asm, '--out', f.d / 'oz')],
                       capture_output=True, text=True)
    out['real_program_formal_mode_on_fixture'] = dict(rc=r.returncode, out=r.stdout.strip()[:80], stage=f.last_stage())
    return out


for fn in (B1_recompute_formal, B2_J1_previous_attacks, B3_once_only_and_stages, B4_rates, B5_chain_and_params):
    scen(fn)
(HERE / 'judge3_adversarial_output.json').write_text(re.sub(r'/tmp/[^"\s]*scratchpad[^"\s/]*', '<暫存根目錄>', json.dumps(RES, ensure_ascii=False, indent=1)) + '\n', encoding='utf-8')
