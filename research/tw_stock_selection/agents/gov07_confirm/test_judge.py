#!/usr/bin/env python3
"""GOV07c 確認題　判定程式 fwd_judge.py 的測試（登記文件 11.5：**只用合成資料**；不讀任何回測、前推或歷史淨值）。
做法：在 scratch 造合成的判定序列、兩條對照序列、日曆、利率檔與參數檔，另開行程執行 fwd_judge.py，再以本檔**獨立的純 Python 算式**
（不呼叫 benchlib、mtlib、scipy）重算，逐項比到 1e-12（相對；值 < 1 時為絕對）。
  j1 已知答案：交替序列 a＋b(−1)^t（T 偶數），偏度 0、峰度 1，PSR z＝a(T−1)/(b√T)、HAC t 有封閉解；對照序列平坦、利率 0 → 四條超額序列都等於它。
     一組過門檻（通過）、一組不過（不通過）。
  j2 一般情形：隨機報酬、利率 1.7%、h₀、h_V ≠ 1；四條序列 × 兩個統計量逐項比；第六節 CAGR、夏普獨立重算。
  j3 甲乙（3.4 (d)）：評估日前 2 日 0050 停牌；甲過、乙不過（乙為已知答案）→ 不通過；tail＝0 時乙不啟動。
  j4 拒絕：合成參數用在非合成資料、正式模式評估日前（11.1）、日期缺一日、淨值 ≤ 0、尾端停牌與 BENCH_ENV 不一致、σ* 與對照序列不同、輸出已存在；
     數值例外（5.8）：判定序列＝對照序列（標準差 0）→ 不通過、不當掉；5.3a 並列 k＝10；OPS_LOG 每次一列。
用法：python3 -I -B test_judge.py [--scratch <目錄>] [--keep]"""
import sys, os, csv, gzip, json, math, shutil, random, argparse, subprocess, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
PY = [sys.executable, '-I', '-B']
TOL = 1e-12
RESULTS = []


def sh(*cmd, ok=None):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True)
    if ok is not None and r.returncode != ok:
        raise AssertionError(f'結束碼 {r.returncode}（預期 {ok}）：{r.stdout[-300:]} | {r.stderr[-300:]}')
    return r


def close(x, y, tol=TOL):
    if not (math.isfinite(x) and math.isfinite(y)):
        return x == y or (x != x and y != y)
    return abs(x - y) <= tol * max(1.0, abs(y))


# ---------------------------------------------------------------- 獨立算式（純 Python）
def ind_stats(x):
    T = len(x); m = math.fsum(x) / T; e = [v - m for v in x]
    sd = math.sqrt(math.fsum(v * v for v in e) / (T - 1))
    m2 = math.fsum(v * v for v in e) / T; m3 = math.fsum(v ** 3 for v in e) / T; m4 = math.fsum(v ** 4 for v in e) / T
    sk, ku = m3 / m2 ** 1.5, m4 / m2 ** 2
    sr = m / sd; den = 1 - sk * sr + (ku - 1) / 4 * sr * sr
    z = sr * math.sqrt(T - 1) / math.sqrt(den)
    q = int(math.floor(4 * (T / 100.0) ** (2.0 / 9.0)))
    S = math.fsum(v * v for v in e) / T
    for j in range(1, q + 1):
        S += 2 * (1 - j / (q + 1)) * math.fsum(e[t] * e[t - j] for t in range(j, T)) / T
    return dict(T=T, mean=m, sd=sd, skew=sk, kurt=ku, psr_z=z, hac_t=m / math.sqrt(S / T), nw_lag=q)


def ind_rf(days, R):
    """rf_t＝(1＋R)^(日曆天/365)−1；R 為常數（合成利率檔每月同值）。"""
    D = [dt.date.fromisoformat(d) for d in days]
    return [(1 + R) ** ((D[i] - D[i - 1]).days / 365.0) - 1 for i in range(1, len(D))]


def norm_ppf(p):
    """Φ⁻¹（二分法；只用 math.erf）。"""
    lo, hi = -10.0, 10.0
    for _ in range(200):
        mid = (lo + hi) / 2
        if 0.5 * (1 + math.erf(mid / math.sqrt(2))) < p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2


# ---------------------------------------------------------------- 合成輸入
def weekdays(a, b):
    d, out = dt.date.fromisoformat(a), []
    while d <= dt.date.fromisoformat(b):
        if d.weekday() < 5:
            out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


class Case:
    def __init__(self, S, name, days, rS, rB0, rBV, rate=0.0, h0=1.0, hV=1.0, tail=0, sigma=0.2262, synthetic=True, base=None, end=None):
        self.d = S / name
        if self.d.exists():
            shutil.rmtree(self.d)
        for x in ('surge', 'bench'):
            (self.d / x).mkdir(parents=True)
        self.days, self.base, self.end = days, base or days[0], end or days[-1]
        nav = lambda r, n0: [n0] + [None] * len(r)
        def build(r, n0):
            v = [n0]
            for x in r:
                v.append(v[-1] * (1 + x))
            return v
        self.nS, self.nB0, self.nBV = build(rS, 1e6), build(rB0, 1.0), build(rBV, 1.0)
        tr = ['1'] * (len(days) - tail) + ['0'] * tail
        (self.d / 'surge' / 'nav.csv').write_text('date,nav\n' + ''.join(f'{d},{v!r}\n' for d, v in zip(days, self.nS)), encoding='utf-8')
        (self.d / 'bench' / 'b0050_nav.csv').write_text('date,nav,x,e50_traded\n' + ''.join(f'{d},{v!r},1.0,{t}\n' for d, v, t in zip(days, self.nB0, tr)), encoding='utf-8')
        (self.d / 'bench' / 'bvol_nav.csv').write_text('date,nav,x,vol_est,e50_traded\n' + ''.join(f'{d},{v!r},0.8,0.2,{t}\n' for d, v, t in zip(days, self.nBV, tr)), encoding='utf-8')
        self.env = dict(synthetic_inputs=synthetic, mode='files', sigma_star=sigma, sigma_star_hex=float(sigma).hex(), sigma_star_registered=False,
                        tail_untraded_days=tail, window_A_end=days[-1], window_B_end=days[-1 - tail])
        (self.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(self.env), encoding='utf-8')
        self.par = dict(sigma_star=sigma, h0=h0, h_V=hV, synthetic=synthetic)
        (self.d / 'params.json').write_text(json.dumps(self.par), encoding='utf-8')
        (self.d / 'calendar.csv').write_text('date\n' + ''.join(d + '\n' for d in days), encoding='utf-8')
        with gzip.open(self.d / 'rate.csv.gz', 'wt', encoding='utf-8') as fh:
            fh.write('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{y - 1911}{m:02d},{rate * 100:.3f}\n' for y in range(2024, 2034) for m in range(1, 13)))
        self.n = 0

    def run(self, ok=0, extra=(), synth_args=True):
        self.n += 1; out = self.d / f'out_{self.n}'
        args = ['--test-base', self.base, '--test-eval-date', self.end] if synth_args else []
        r = sh(*PY, HERE / 'fwd_judge.py', '--surge', self.d / 'surge', '--bench', self.d / 'bench', '--params', self.d / 'params.json',
               '--calendar', self.d / 'calendar.csv', '--rate-file', self.d / 'rate.csv.gz', '--ops-log', self.d / 'OPS_LOG.csv', '--out', out,
               *args, *extra, ok=ok)
        return (json.loads((out / 'JUDGE.json').read_text(encoding='utf-8')) if ok == 0 else None), r, out

    def returns(self):
        ret = lambda v: [v[i] / v[i - 1] - 1.0 for i in range(1, len(v))]
        return ret(self.nS), ret(self.nB0), ret(self.nBV)


def check_series(J, win, exp):
    for k, e in exp.items():
        g = J[win]['series'][k]
        for f in ('T', 'nw_lag'):
            assert g[f] == e[f], (win, k, f, g[f], e[f])
        for f in ('mean', 'sd', 'skew', 'kurt', 'psr_z', 'hac_t'):
            assert close(g[f], e[f]), (win, k, f, g[f], e[f], abs(g[f] - e[f]))


def expected(rS, rB0, rBV, rf, h0, hV, zk):
    d = dict(d0=[a - b for a, b in zip(rS, rB0)], dV=[a - b for a, b in zip(rS, rBV)],
             dt0=[(a - f) - h0 * (b - f) for a, b, f in zip(rS, rB0, rf)], dtV=[(a - f) - hV * (b - f) for a, b, f in zip(rS, rBV, rf)])
    ex = {k: ind_stats(v) for k, v in d.items()}
    return ex, all(e['psr_z'] >= zk and e['hac_t'] >= zk for e in ex.values())


def test(fn):
    try:
        RESULTS.append((fn.__name__, 'PASS', fn() or ''))
    except Exception as e:                                   # noqa: BLE001
        RESULTS.append((fn.__name__, 'FAIL', f'{type(e).__name__}: {e}'))
    print(RESULTS[-1][1], RESULTS[-1][0], RESULTS[-1][2], flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--scratch', default='/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/gov07_synth/test_judge')
    ap.add_argument('--keep', action='store_true')
    a = ap.parse_args()
    S = Path(a.scratch)
    if S.exists():
        shutil.rmtree(S)
    S.mkdir(parents=True)
    zk = norm_ppf(1 - 0.05 / 7)
    cal = weekdays('2027-01-29', '2028-03-31')          # 合成日曆：基期 2027-01-29（星期五）起的平日
    days = cal[:201]                                     # T＝200（偶數）

    def alt(a_, b_, T):
        return [a_ + b_ * (1 if t % 2 == 0 else -1) for t in range(T)]

    def analytic(a_, b_, T):
        q = int(math.floor(4 * (T / 100.0) ** (2.0 / 9.0)))
        S_ = b_ * b_ * (1 + 2 * sum((1 - j / (q + 1)) * (-1) ** j * (T - j) / T for j in range(1, q + 1)))
        return a_ * (T - 1) / (b_ * math.sqrt(T)), a_ / math.sqrt(S_ / T)

    def j1_known_answer():
        out = []
        for name, ab, want in (('pass', (2.0 ** -10, 2.0 ** -7 * 0.6), '通過'), ('fail', (2.0 ** -10, 2.0 ** -7 * 1.5), '不通過')):
            T = len(days) - 1; d_ = alt(*ab, T)
            C = Case(S, 'j1_' + name, days, d_, [0.0] * T, [0.0] * T)
            J, _, o = C.run()
            z, t = analytic(*ab, T)
            assert close(J['z_k'], zk) and abs(J['z_k'] - 2.450) < 5e-4, J['z_k']
            for k in ('d0', 'dV', 'dt0', 'dtV'):
                g = J['window_A']['series'][k]
                assert close(g['psr_z'], z) and close(g['hac_t'], t), (name, k, g['psr_z'], z, g['hac_t'], t)
                assert close(g['skew'], 0.0) and close(g['kurt'], 1.0)
            assert J['status'] == want and J['window_B'] == dict(activated=False), (name, J['status'])
            assert (o / 'REPORT.txt').read_text(encoding='utf-8').count('\n') == 2
            out.append(f'{name}：PSR z {z:.6f}、HAC t {t:.6f} → {want}')
        return '已知答案（交替序列，封閉解，1e-12）：' + '；'.join(out)

    def j2_general():
        days = cal; rnd = random.Random(20261222); T = len(days) - 1                 # 跨兩個日曆年（2027、2028）
        m0 = [rnd.gauss(0.0004, 0.011) for _ in range(T)]
        rB0 = [x + rnd.gauss(0, 0.002) for x in m0]; rBV = [0.8 * x + rnd.gauss(0, 0.001) for x in m0]
        rS = [1.2 * x + rnd.gauss(0.0012, 0.006) for x in m0]
        C = Case(S, 'j2', days, rS, rB0, rBV, rate=0.017, h0=1.0841, hV=1.2287)
        J, _, _ = C.run()
        a_, b_, c_ = C.returns(); rf = ind_rf(days, 0.017)
        ex, okx = expected(a_, b_, c_, rf, 1.0841, 1.2287, zk)
        check_series(J, 'window_A', ex)
        assert J['status'] == ('通過' if okx else '不通過'), (J['status'], okx)
        g = J['section6']; yrs = (dt.date.fromisoformat(days[-1]) - dt.date.fromisoformat(days[0])).days / 365.25
        cagr = (C.nS[-1] / C.nS[0]) ** (1 / yrs) - 1
        exr = [x - f for x, f in zip(a_, rf)]; me = math.fsum(exr) / T; sd = math.sqrt(math.fsum((v - me) ** 2 for v in exr) / (T - 1))
        assert close(g['metrics']['cagr'], cagr) and close(g['metrics']['sharpe'], me / sd * math.sqrt(252)), (g['metrics']['cagr'], cagr)
        assert g['gates']['S1']['met'] == (cagr >= 0.06) and g['gates']['S5']['met'] == (me / sd * math.sqrt(252) >= 0.8), g['gates']
        assert g['Y'] == 2 and g['gates']['S3']['allowed_loss_years'] == 0, (g['Y'], g['gates']['S3'])
        nav1 = C.nS[max(i for i, d in enumerate(days) if d[:4] == '2027')] / C.nS[0]; y27 = nav1 - 1
        y28 = C.nS[-1] / C.nS[max(i for i, d in enumerate(days) if d[:4] == '2027')] - 1
        assert close(g['gates']['S3']['worst_year'], min(y27, y28)) and g['gates']['S3']['n_loss_years'] == (y27 < 0) + (y28 < 0), (g['gates']['S3'], y27, y28)
        return f'隨機序列 T={T}、rf 1.7%、h₀ 1.0841、h_V 1.2287：四條 × 兩統計量與平均、標準差、偏度、峰度逐項相符（1e-12）；結論 {J["status"]}；第六節 CAGR、夏普相符'

    def j3_tail():
        T = len(days) - 1; tail = 2; n = T - tail
        ab = (2.0 ** -10, 2.0 ** -10 / 0.1709)           # 乙窗（n＝198）PSR z 約 2.39，略低於門檻
        d_ = alt(*ab, n) + [0.01, 0.01]                  # 尾端兩日（0050 停牌）判定序列各漲 1% → 甲的 z 約 2.61
        C = Case(S, 'j3', days, d_, [0.0] * T, [0.0] * T, tail=tail)
        J, _, o = C.run()
        zB, tB = analytic(*ab, n)
        for k in ('d0', 'dtV'):
            g = J['window_B']['series'][k]; assert g['T'] == n and close(g['psr_z'], zB) and close(g['hac_t'], tB), (g, zB, tB)
        a_, b_, c_ = C.returns(); exA, okA = expected(a_, b_, c_, [0.0] * T, 1.0, 1.0, zk)
        check_series(J, 'window_A', exA)
        assert okA and J['window_A']['passed'] and not J['window_B']['passed'] and (zB < zk or tB < zk), (okA, zB, tB)
        assert J['status'] == '不通過' and J['window_B_end'] == days[-3] and '乙 不過' in (o / 'REPORT.txt').read_text(encoding='utf-8')
        return f'評估日 0050 停牌 2 日：甲過（已獨立重算）、乙 PSR z {zB:.6f}／HAC t {tB:.6f}（封閉解）不過 → 不通過'

    def j4_refusals():
        T = len(days) - 1; d_ = alt(2.0 ** -10, 2.0 ** -7 * 0.6, T); z0 = [0.0] * T; out = []
        C = Case(S, 'j4', days, d_, z0, z0)
        J, _, _ = C.run(extra=('--test-k-center', '10'))
        assert J['center_k']['k'] == 10 and close(J['center_k']['z_k'], norm_ppf(1 - 0.005)) and abs(J['center_k']['z_k'] - 2.576) < 5e-4; out.append('5.3a 並列 k＝10（2.576）')
        Cn = Case(S, 'j4_nonsyn', days, d_, z0, z0, synthetic=False)
        r = Cn.run(ok=2)[1]; assert 'test_args_need_synthetic' in r.stdout; out.append('非合成資料給測試參數 → 2')
        F = S / 'j4_forward'; (F / 'inputs' / '_year_2032').mkdir(parents=True)
        sch = weekdays('2032-01-01', '2032-12-31'); (F / 'inputs' / '_year_2032' / 'scheduled_2032.csv').write_text('date\n' + ''.join(x + '\n' for x in sch))
        r = Cn.run(ok=2, extra=('--forward', F), synth_args=False)[1]; assert 'before_evaluation_day' in r.stdout, r.stdout
        r = Cn.run(ok=2, extra=('--forward', F, '--test-now', '2033-06-01T00:00:00'), synth_args=False)[1]; assert 'before_evaluation_day' in r.stdout, r.stdout
        out.append('正式模式評估日（2032-12-31）前 → 2（測試時鐘只能往前撥）')
        for name, fn, code, key in (
                ('日期缺一日', lambda c: (c.d / 'bench' / 'bvol_nav.csv').write_text(''.join(x + '\n' for i, x in enumerate((c.d / 'bench' / 'bvol_nav.csv').read_text().split('\n')[:-1]) if i != 50)), 4, 'dates_mismatch'),
                ('淨值 ≤ 0', lambda c: (c.d / 'surge' / 'nav.csv').write_text((c.d / 'surge' / 'nav.csv').read_text().replace(f'{days[60]},', f'{days[60]},-', 1)), 4, 'nav_not_finite'),
                ('尾端停牌與 BENCH_ENV 不一致', lambda c: [(c.d / 'bench' / f).write_text((c.d / 'bench' / f).read_text()[:-2] + '0\n') for f in ('b0050_nav.csv', 'bvol_nav.csv')], 4, 'tail_untraded'),
                ('σ* 與對照序列不同', lambda c: (c.d / 'params.json').write_text(json.dumps(dict(c.par, sigma_star=0.25))), 3, 'sigma_star_differs'),
                ('參數檔不是對照序列讀的那一個', lambda c: (c.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(dict(c.env, sigma_star_file_sha256='0' * 64))), 3, 'params_file_differs')):
            c = Case(S, 'j4_x', days, d_, z0, z0); fn(c)
            r = c.run(ok=code)[1]; assert key in r.stdout, (name, r.stdout); out.append(f'{name} → {code}')
        c = Case(S, 'j4_x', days, d_, z0, z0); c.run(); c.n -= 1
        r = c.run(ok=2)[1]; assert 'dir_exists' in r.stdout; out.append('輸出已存在 → 2')
        c = Case(S, 'j4_flat', days, [0.001] * T, [0.001] * T, [0.001] * T)
        J, _, _ = c.run()
        assert J['status'] == '不通過' and J['window_A']['series']['d0']['exception'] == 'sd_zero_or_nonfinite' and not J['window_A']['series']['d0']['psr_ok']
        out.append('判定序列＝對照序列（標準差 0，5.8）→ 不通過、結束碼 0')
        ops = list(csv.DictReader(open(C.d / 'OPS_LOG.csv', encoding='utf-8'))) + list(csv.DictReader(open(Cn.d / 'OPS_LOG.csv', encoding='utf-8')))
        assert len(ops) == 4 and [o_['exit_code'] for o_ in ops] == ['0', '2', '2', '2']; out.append('OPS_LOG 每次一列（含被拒絕的）')
        return '；'.join(out)

    for fn in (j1_known_answer, j2_general, j3_tail, j4_refusals):
        test(fn)
    nfail = sum(1 for r in RESULTS if r[1] == 'FAIL')
    print(f'\n彙總：{len(RESULTS) - nfail} PASS、{nfail} FAIL')
    if not a.keep:
        shutil.rmtree(S)
    sys.exit(1 if nfail else 0)


if __name__ == '__main__':
    main()
