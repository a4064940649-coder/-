#!/usr/bin/env python3
"""GOV07c 確認題　判定程式 fwd_judge.py 的測試（登記文件 11.5：**只用合成資料**；不讀任何回測、前推或歷史淨值）。
做法：在 scratch 造合成的判定序列、兩條對照序列、日曆、利率檔與參數檔，另開行程執行 fwd_judge.py，再以本檔**獨立的純 Python 算式**
（不呼叫 benchlib、mtlib、scipy）重算，逐項比到 1e-12（相對；值 < 1 時為絕對）。
  j1 已知答案：交替序列 a＋b(−1)^t（T 偶數），偏度 0、峰度 1，PSR z＝a(T−1)/(b√T)、HAC t 有封閉解；對照序列平坦、利率 0 → 四條超額序列都等於它。
     一組過門檻（通過）、一組不過（不通過）。
  j2 一般情形：隨機報酬、利率 1.7%、h₀、h_V ≠ 1；四條序列 × 兩個統計量逐項比；第六節 CAGR、夏普獨立重算。
  j3 甲乙（3.4 (d)）：評估日前 2 日 0050 停牌；甲過、乙不過（乙為已知答案）→ 不通過；tail＝0 時乙不啟動。
  （D-239：JUDGE_LOG 每列記 stage；讀入淨值前的拒絕 pre_read 不消耗，讀入後任何結果 post_read 消耗。）
  j4 拒絕：合成參數用在非合成資料、正式模式缺封存目錄、評估日前（11.1）、正式模式 --test-now、--k-center ＜ 7、日期缺一日、尾端停牌與 BENCH_ENV 不一致、σ* 與對照序列不同、輸出已存在；
     數值例外（5.8）：判定序列＝對照序列（標準差 0）→ 不通過、不當掉；5.3a 並列 k＝10；OPS_LOG 每次一列。
  j5 未完成（D-234 ②、D-235 ③④）：淨值為文字、空白、0、負、inf、nan、基期淨值不是本金、評估窗 rf 缺月 → 結果檔狀態未完成、結束碼 0。
  j6 移年份複本（MON_REVIEW_JUDGE 第六節）：在暫存區產生錨點前移 7 年、寫入合成檔雜湊與固定時鐘的複本，走正式分支：評估日推導、時間檢查、
     統計量獨立重算、J1 來歷（基期前多列、SEALED_LOG、進入點與對照序列雜湊、起止日、營收模式、檔互換、日曆與組裝紀錄）、J2 只一次、
     J3 逐月利率包（封存鏈）、⑨ k＜7、⑩ 期限（逾期 → 未完成；無下一年度檔 → unchecked）；D-240 K1 紀錄先落盤（寫不進、寫結果後被殺、讀入前被殺）、
     K2 對照序列收件檔（缺、壓低）、K3 利率包抽換／刪除／跳月。
  j7 fwd_guard 判定程式規則：本檔通過；改 k、z_k 常數、門檻常數、import subprocess／os、取 benchlib 其他函式、模組物件另存、另一處 exec、open 寫入、寫到輸出目錄外 → 全被擋。
  j8 D-237：PARAMS_SHA256＝SIGMA_STAR_SHA256＝治理組凍結檔雜湊；BENCH_SHA256、ENTRY_SHA256＝目前檔案。
用法：python3 -I -B test_judge.py [--scratch <目錄>] [--keep]"""
import sys, os, re, csv, gzip, json, math, shutil, random, argparse, subprocess, datetime as dt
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


def make_chain(F, years, closures=(), rates=(), amends=(), ruleupds=()):
    """合成封存鏈（fwd_archive 的 MANIFEST 格式 GOV07C-ARCHIVE-1，依 prev 指標串接）：_init → 各年度檔 → 各休市補記 → 各逐月利率包 → 各 ruleupd → 各補列包（<D>.amend<n>）。
    回傳各包 MANIFEST sha256（依序）。"""
    import hashlib
    H = lambda b: hashlib.sha256(b).hexdigest(); prev, out = None, []
    packs = [('_init', 'init', {})] + [(f'_year_{Y}', 'year', dict(Y=Y)) for Y in sorted(years)] + [(f'_closure_{d}', 'closure', dict(closure_date=d)) for d in sorted(closures)] \
        + [(f'_rate_{M}', 'rate', dict(M=M, gz=gzb)) for M, gzb in rates] + [(n, 'ruleupd', {}) for n in ruleupds] + [(n, 'amend', {}) for n in amends]
    for n, k, x in packs:
        d = Path(F) / 'inputs' / n; d.mkdir(parents=True); files = []
        if k == 'year':
            b = ('date\n' + ''.join(v + '\n' for v in years[x['Y']])).encode(); (d / f'scheduled_{x["Y"]}.csv').write_bytes(b)
            files.append(dict(path=f'scheduled_{x["Y"]}.csv', sha256=H(b), bytes=len(b)))
        extra = {'closure_date': x['closure_date']} if k == 'closure' else {}
        if k == 'rate':                                   # fwd_archive rate 的包：利率檔＋MON 收件檔（kind rate）
            (d / 'A13Rate.csv.gz').write_bytes(x['gz']); rb = json.dumps(dict(format='GOV07C-RECEIPT-1', kind='rate', date=x['M'], evidence_sha256=H(x['gz']))).encode()
            (d / f'mon_receipt_rate_{x["M"]}.json').write_bytes(rb)
            files += [dict(path='A13Rate.csv.gz', sha256=H(x['gz']), bytes=len(x['gz'])), dict(path=f'mon_receipt_rate_{x["M"]}.json', sha256=H(rb), bytes=len(rb))]
            extra = dict(rate_month=x['M'], rate_sha256=H(x['gz']), mon_receipt_sha256=H(rb))
        man = dict(format='GOV07C-ARCHIVE-1', kind=k, date=n, prev_manifest_sha256=prev, files=files, **extra)
        mb = (json.dumps(man, sort_keys=True) + '\n').encode(); (d / 'MANIFEST.json').write_bytes(mb); prev = H(mb); out.append(prev)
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
                        tail_untraded_days=days[len(days) - tail:] if tail else [], window_A_end=days[-1], window_B_end=days[-1 - tail])     # 與 fwd_bench 相同：日期清單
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
            rp = (o / 'REPORT.txt').read_text(encoding='utf-8')
            assert rp.count('\n') == 3 and rp.startswith('模式：合成資料測試') and '本題通過' not in rp and '本題' not in rp, rp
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
        g = J['section6']['A']; yrs = (dt.date.fromisoformat(days[-1]) - dt.date.fromisoformat(days[0])).days / 365.25
        cagr = (C.nS[-1] / C.nS[0]) ** (1 / yrs) - 1
        exr = [x - f for x, f in zip(a_, rf)]; me = math.fsum(exr) / T; sd = math.sqrt(math.fsum((v - me) ** 2 for v in exr) / (T - 1))
        assert close(g['metrics']['cagr'], cagr) and close(g['metrics']['sharpe'], me / sd * math.sqrt(252)), (g['metrics']['cagr'], cagr)
        assert g['gates']['S1']['met'] == (cagr >= 0.06) and g['gates']['S5']['met'] == (me / sd * math.sqrt(252) >= 0.8), g['gates']
        assert g['Y'] == 2 and g['gates']['S3']['allowed_loss_years'] == 0, (g['Y'], g['gates']['S3'])
        nav1 = C.nS[max(i for i, d in enumerate(days) if d[:4] == '2027')] / C.nS[0]; y27 = nav1 - 1
        y28 = C.nS[-1] / C.nS[max(i for i, d in enumerate(days) if d[:4] == '2027')] - 1
        assert close(g['gates']['S3']['worst_year'], min(y27, y28)) and g['gates']['S3']['n_loss_years'] == (y27 < 0) + (y28 < 0), (g['gates']['S3'], y27, y28)
        nav0 = [v / C.nS[0] for v in C.nS]; me_ = {}
        for d_, v in zip(days, nav0):
            me_[d_[:7]] = v
        mv = list(me_.values()); pk = mv[0]; mdd = 0.0
        for v in mv:
            pk = max(pk, v); mdd = min(mdd, v / pk - 1)
        r12 = [mv[i] / mv[i - 12] - 1 for i in range(12, len(mv))]
        assert close(g['metrics']['mdd_monthend'], mdd) and close(g['metrics']['pos12_share'], sum(x > 0 for x in r12) / len(r12)), (g['metrics'], mdd, r12)
        assert g['gates']['S2']['met'] == (mdd >= -0.20) and g['gates']['S4']['met'] == (sum(x > 0 for x in r12) / len(r12) >= 0.8)
        assert 'B' not in J['section6']
        return f'隨機序列 T={T}、rf 1.7%、h₀ 1.0841、h_V 1.2287：四條 × 兩統計量與平均、標準差、偏度、峰度逐項相符（1e-12）；結論 {J["status"]}；第六節 CAGR、夏普、月底回撤、滾動 12 月正報酬比率、最差年與虧損年數相符'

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
        rp = (o / 'REPORT.txt').read_text(encoding='utf-8')
        assert J['status'] == '不通過' and J['window_B_end'] == days[-3] and '乙 不過' in rp
        s6 = J['section6']                                # D-234 ⑤：第六節甲乙並列
        yrsA = (dt.date.fromisoformat(days[-1]) - dt.date.fromisoformat(days[0])).days / 365.25
        yrsB = (dt.date.fromisoformat(days[-3]) - dt.date.fromisoformat(days[0])).days / 365.25
        assert s6['A']['end'] == days[-1] and s6['B']['end'] == days[-3], s6.keys()
        assert close(s6['A']['metrics']['cagr'], (C.nS[-1] / C.nS[0]) ** (1 / yrsA) - 1) and close(s6['B']['metrics']['cagr'], (C.nS[-3] / C.nS[0]) ** (1 / yrsB) - 1)
        assert '甲窗 S1' in rp and '乙窗 S1' in rp, rp
        return f'評估日 0050 停牌 2 日：甲過（已獨立重算）、乙 PSR z {zB:.6f}／HAC t {tB:.6f}（封閉解）不過 → 不通過；第六節甲乙並列（兩窗 CAGR 相符）'

    def j4_refusals():
        T = len(days) - 1; d_ = alt(2.0 ** -10, 2.0 ** -7 * 0.6, T); z0 = [0.0] * T; out = []
        C = Case(S, 'j4', days, d_, z0, z0)
        J, _, _ = C.run(extra=('--k-center', '10'))
        assert J['center_k']['k'] == 10 and close(J['center_k']['z_k'], norm_ppf(1 - 0.005)) and abs(J['center_k']['z_k'] - 2.576) < 5e-4; out.append('5.3a 並列 k＝10（2.576）')
        r = C.run(ok=2, extra=('--k-center', '3'))[1]; assert 'k_center_below_registered' in r.stdout; out.append('--k-center 3（＜7）→ 2')
        Cn = Case(S, 'j4_nonsyn', days, d_, z0, z0, synthetic=False)
        r = Cn.run(ok=2)[1]; assert 'forward_and_assembly_required' in r.stdout, r.stdout; out.append('正式模式不給封存目錄、組裝紀錄 → 2')
        asm = S / 'j4_asm.json'; asm.write_text('{}'); FF = []
        for i in range(3):
            FF.append(S / f'j4_forward{i}'); make_chain(FF[-1], {2032: weekdays('2032-01-01', '2032-12-31')})
        fx = lambda i: ('--forward', FF[i], '--assembly', asm)
        r = Cn.run(ok=2, extra=fx(0))[1]; assert 'test_args_need_synthetic' in r.stdout, r.stdout; out.append('非合成資料給測試參數 → 2')
        r = Cn.run(ok=2, extra=fx(0), synth_args=False)[1]; assert 'before_evaluation_day' in r.stdout, r.stdout
        out.append('D-239：讀入前的拒絕（pre_read）不消耗，可再跑')
        r = Cn.run(ok=2, extra=fx(2) + ('--test-now', '2033-06-01T00:00:00'), synth_args=False)[1]; assert 'test_args_need_synthetic' in r.stdout, r.stdout
        out.append('正式模式評估日（2032-12-31，由封存鏈年度檔導出）前 → 2；正式模式不准 --test-now')
        jl = list(csv.DictReader(open(FF[0] / 'JUDGE_LOG.csv', encoding='utf-8')))
        assert [x['exit_code'] for x in jl] == ['2', '2'] and all(x['mode'] == 'formal' and x['stage'] == 'pre_read' for x in jl) and not (Cn.d / 'OPS_LOG.csv').exists(), jl
        out.append('正式模式紀錄寫在 <封存目錄>/JUDGE_LOG.csv，不寫命令列給的檔')
        for name, fn, code, key in (
                ('日期缺一日', lambda c: (c.d / 'bench' / 'bvol_nav.csv').write_text(''.join(x + '\n' for i, x in enumerate((c.d / 'bench' / 'bvol_nav.csv').read_text().split('\n')[:-1]) if i != 50)), 4, 'dates_mismatch'),
                ('尾端停牌與 BENCH_ENV 不一致', lambda c: [(c.d / 'bench' / f).write_text((c.d / 'bench' / f).read_text()[:-2] + '0\n') for f in ('b0050_nav.csv', 'bvol_nav.csv')], 4, 'tail_untraded'),
                ('淨值檔某列少一欄', lambda c: (c.d / 'surge' / 'nav.csv').write_text((c.d / 'surge' / 'nav.csv').read_text().replace(f'{days[40]},', f'{days[40]};', 1)), 4, 'row_width_mismatch'),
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
        ops = list(csv.DictReader(open(C.d / 'OPS_LOG.csv', encoding='utf-8')))
        assert [o_['exit_code'] for o_ in ops] == ['0', '2'] and ops[1]['status'] == 'refused'; out.append('OPS_LOG 每次一列（含被拒絕的）')
        return '；'.join(out)

    def j5_incomplete():
        """D-234 ②、D-235 ③④：輸入有缺 → 產生結果、狀態「未完成」（結束碼 0），不算統計量。"""
        T = len(days) - 1; d_ = alt(2.0 ** -10, 2.0 ** -7 * 0.6, T); z0 = [0.0] * T; out = []
        def sub(f, i, new):                               # 第 i 個資料列的淨值欄改成 new
            def m(c):
                L = (c.d / f).read_text().split('\n')
                x = L[i + 1].split(','); x[1] = new; L[i + 1] = ','.join(x)
                (c.d / f).write_text('\n'.join(L))
            return m
        for name, fn, key in (('判定序列淨值為文字', sub('surge/nav.csv', 60, 'abc'), 'surge_nav_not_numeric'),
                              ('B-VOL 淨值空白', sub('bench/bvol_nav.csv', 70, ''), 'bvol_nav_not_numeric'),
                              ('B-0050 淨值為 0', sub('bench/b0050_nav.csv', 80, '0'), 'b0050_nav_not_numeric'),
                              ('判定序列淨值為負', sub('surge/nav.csv', 90, '-5.0'), 'surge_nav_not_numeric'),
                              ('判定序列淨值為 inf', sub('surge/nav.csv', 100, 'inf'), 'surge_nav_not_numeric'),
                              ('判定序列淨值為 nan', sub('surge/nav.csv', 101, 'nan'), 'surge_nav_not_numeric'),
                              ('基期淨值不是本金', sub('surge/nav.csv', 0, '999999.0'), 'surge_base_nav_not_capital')):
            c = Case(S, 'j5_x', days, d_, z0, z0); fn(c)
            J, r, o = c.run()
            rp = (o / 'REPORT.txt').read_text(encoding='utf-8')
            assert J['status'] == '未完成' and any(key in x for x in J['incomplete']) and 'window_A' not in J and '未完成' in rp and '本題' not in rp, (name, J.get('incomplete'), rp)
            ol = list(csv.DictReader(open(c.d / 'OPS_LOG.csv', encoding='utf-8')))
            assert ol[-1]['status'] == '未完成' and ol[-1]['exit_code'] == '0' and key in ol[-1]['detail'], ol
            out.append(name)
        c = Case(S, 'j5_rf', days, d_, z0, z0, rate=0.01)    # 利率檔 2026-12～2027-06；評估窗到 2027-11 → rf 缺 2027-07 起
        with gzip.open(c.d / 'rate.csv.gz', 'wt', encoding='utf-8') as fh:
            fh.write('銀行,年月,定存利率-一年期-機動\n' + '臺灣銀行,11512,1.000\n' + ''.join(f'臺灣銀行,{116}{m:02d},1.000\n' for m in range(1, 7)))
        J, _, _ = c.run()
        miss = [x for x in J['incomplete'] if x.startswith('rf_missing_months:')]
        assert J['status'] == '未完成' and miss and miss[0].split(':')[1].split(',')[0] == '2027-07', J['incomplete']
        out.append('評估窗 rf 缺月（2027-07 起）')
        return '→ 狀態未完成、結束碼 0、紀錄一列：' + '、'.join(out)

    def j6_formal_shifted_copy():
        """MON_REVIEW_JUDGE 第六節：正式分支在 2033 年前走不到 → 在測試暫存區產生「年份前移 7 年」的複本（錨點 2020-01-29／2025-12-31），
        寫入合成檔的雜湊與固定時鐘，走完正式分支：評估日推導（年度檔扣補記）、時間檢查、J1 來歷、J2 一次、J3 逐月利率檔、⑩ 期限。複本只在暫存區。"""
        import hashlib
        H = lambda b: hashlib.sha256(b).hexdigest()
        W = S / 'j6'; W.mkdir()
        REG = {k: re.search(rf"^{k} = '([0-9a-f]{{64}})'", (HERE / 'fwd_judge.py').read_text(encoding='utf-8'), re.M).group(1) for k in ('ENTRY_SHA256', 'BENCH_SHA256', 'PARAMS_SHA256')}
        fake_entry, fake_bench = H(b'synthetic-entry'), H(b'synthetic-bench')
        cal_all = weekdays('2019-12-02', '2026-03-31'); clo = ['2025-12-30', '2025-12-31']                 # 年底兩日補記為休市 → E＝2025-12-29
        cal = [d for d in cal_all if d <= '2025-12-29']
        B = '2020-01-29'; E = '2025-12-29'; days6 = [d for d in cal if B <= d <= E]; T = len(days6) - 1
        rnd = random.Random(7); m0 = [rnd.gauss(0.0003, 0.01) for _ in range(T)]
        rB0 = [x + rnd.gauss(0, 0.002) for x in m0]; rBV = [0.8 * x + rnd.gauss(0, 0.001) for x in m0]; rS = [1.1 * x + rnd.gauss(0.0009, 0.005) for x in m0]

        def rate_gz(M, revise=None):                      # 該月份封存的利率檔：涵蓋到前一個月，年利率 1.5%（revise＝(月, 值) 改一個舊月份）
            hi = (int(M[:4]), int(M[5:]) - 1) if M[5:] != '01' else (int(M[:4]) - 1, 12)
            rows = [(y, m, 9.0 if revise and f'{y}-{m:02d}' == revise else 1.5) for y in range(2019, 2026) for m in range(1, 13) if (y, m) <= hi]
            return gzip.compress(('銀行,年月,定存利率-一年期-機動\n' + ''.join(f'臺灣銀行,{y - 1911}{m:02d},{v:.3f}\n' for y, m, v in rows)).encode('utf-8'), mtime=0)

        def fixture(tag, mutate=None, yrs=(2025, 2026), rates=('2025-11', '2025-12'), revise=None, patch=(), amends=(), asm_amends=None, ruleupds=(), asm_ru=None):
            C = Case(W, tag, days6, rS, rB0, rBV, rate=0.015, h0=1.05, hV=1.2, synthetic=False)
            (C.d / 'calendar.csv').write_text('date\n' + ''.join(d + '\n' for d in cal), encoding='utf-8')
            F = C.d / 'forward'
            shas = make_chain(F, {Y: weekdays(f'{Y}-01-01', f'{Y}-12-31') for Y in yrs}, clo,                 # D-238 ⑥、K3：補記與逐月利率包都在封存鏈上
                              [(M, rate_gz(M, revise if M == '2025-12' else None)) for M in rates], amends, ruleupds)
            (F / 'CLOSURE_LIST.csv').write_text('closure_date\n2025-12-29\n')                # 誘餌：判定程式不讀此檔（若讀，E 會變 12-26）
            am_list = [[n, h, 'E', n[:10]] for n, h in zip(amends, shas[len(shas) - len(amends):]) if n[:10] <= E] if asm_amends is None else asm_amends
            nr = len(shas) - len(amends)
            ru_list = [[n, h, n[9], int(n[11:])] for n, h in zip(ruleupds, shas[nr - len(ruleupds):nr])] if asm_ru is None else asm_ru
            asm = C.d / 'ASSEMBLY.json'; asm.write_text(json.dumps(dict(end=E, files={'calendar.csv': H((C.d / 'calendar.csv').read_bytes())}, amends=am_list,
                                                                        **({'ruleupd': ru_list} if ru_list else {}))))
            (C.d / 'surge' / 'ENV.json').write_text(json.dumps(dict(entry_sha256=fake_entry)))
            (C.d / 'surge' / 'OVERRIDES.json').write_text(json.dumps(dict(start=B, end=E, start_is_base_day=True, rev_mode='snapshots')))
            pb = (C.d / 'params.json').read_bytes()
            C.env.update(mode='inputs', sigma_star_registered=True, sigma_star_file_sha256=H(pb), bench_sha256=fake_bench, start=B, end=E,
                         rate_sources=[[M, H((F / 'inputs' / f'_rate_{M}' / 'A13Rate.csv.gz').read_bytes())] for M in rates])
            C.head = shas[-1]
            (C.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(C.env))
            bench_receipt(C, F)
            (F / 'SEALED_LOG.csv').write_text('end_date,nav_sha256,entry_sha256,inputs_head_manifest_sha256,assembly_sha256,status,amends\n'
                                              f'{E},{H((C.d / "surge" / "nav.csv").read_bytes())},{fake_entry},{C.head},{H(asm.read_bytes())},ok,'
                                              + ' '.join(f'{x[0]}@{x[1]}' for x in am_list + ru_list) + '\n')
            if mutate:
                mutate(C, F, asm)
            src = (HERE / 'fwd_judge.py').read_text(encoding='utf-8')
            for a_, b_ in tuple(patch) + (("HERE = Path(__file__).resolve().parent", f"HERE = Path({str(HERE)!r})"),
                           ("BASE_ANCHOR = '2027-01-29'", "BASE_ANCHOR = '2020-01-29'"), ("EVAL_ANCHOR = '2032-12-31'", "EVAL_ANCHOR = '2025-12-31'"),
                           (f"ENTRY_SHA256 = '{REG['ENTRY_SHA256']}'", f"ENTRY_SHA256 = '{fake_entry}'"),
                           (f"BENCH_SHA256 = '{REG['BENCH_SHA256']}'", f"BENCH_SHA256 = '{fake_bench}'"),
                           (f"PARAMS_SHA256 = '{REG['PARAMS_SHA256']}'", f"PARAMS_SHA256 = '{H(pb)}'"),
                           ("    utc = dt.datetime.now(dt.timezone.utc)", "    utc = dt.datetime.fromisoformat(__import__('os').environ['JUDGE_COPY_NOW_UTC'])")):
                assert src.count(a_) == 1, ('移年份複本：原始碼找不到', a_)
                src = src.replace(a_, b_)
            (C.d / 'judge_copy.py').write_text(src, encoding='utf-8')
            return C, F, asm

        def bench_receipt(C, F):                          # K2：MON 獨立重跑對照序列後的收件檔（三檔 sha256）
            (F / 'receipts').mkdir(exist_ok=True)
            (F / 'receipts' / f'bench_{E}.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1', kind='bench', date=E, bench_sha256=fake_bench,
                b0050_nav_sha256=H((C.d / 'bench' / 'b0050_nav.csv').read_bytes()), bvol_nav_sha256=H((C.d / 'bench' / 'bvol_nav.csv').read_bytes()),
                bench_env_sha256=H((C.d / 'bench' / 'BENCH_ENV.json').read_bytes()))))

        def go(C, F, asm, now_utc, ok, k=None):
            C.n += 1; o = C.d / f'out_{C.n}'
            r = subprocess.run([*PY, C.d / 'judge_copy.py', '--surge', C.d / 'surge', '--bench', C.d / 'bench', '--params', C.d / 'params.json',
                                '--calendar', C.d / 'calendar.csv', '--forward', F, '--assembly', asm, '--out', o] + (['--k-center', str(k)] if k else []),
                               capture_output=True, text=True, env=dict(os.environ, JUDGE_COPY_NOW_UTC=now_utc))
            assert r.returncode == ok, (r.returncode, ok, r.stdout, r.stderr[-400:])
            return (json.loads((o / 'JUDGE.json').read_text(encoding='utf-8')) if ok == 0 else None), r, o

        out = []
        C, F, asm = fixture('early')
        r = go(C, F, asm, '2025-12-30T01:29:00+00:00', 2)[1]; assert 'before_evaluation_day' in r.stdout, r.stdout     # 台北 12-30 09:29
        J, _, _ = go(C, F, asm, '2025-12-30T01:31:00+00:00', 0); assert J['status'] in ('通過', '不通過')
        r = go(C, F, asm, '2025-12-30T02:00:00+00:00', 2)[1]; assert 'already_judged' in r.stdout, r.stdout
        jl = list(csv.DictReader(open(F / 'JUDGE_LOG.csv', encoding='utf-8')))
        assert [(x['stage'], x['status'], x['exit_code']) for x in jl] == [('pre_read', 'refused', '2'), ('post_read', 'reading_started', ''), ('post_read', jl[2]['status'], '0'), ('pre_read', 'refused', '2')], jl
        out.append('D-239：評估日次日 09:30 前 → 2（pre_read，不消耗）→ 時間到再跑得出結果（post_read）→ 再跑 already_judged')
        C, F, asm = fixture('prov', lambda C, F, asm: (C.d / 'surge' / 'ENV.json').write_text(json.dumps(dict(entry_sha256='0' * 64))))
        r = go(C, F, asm, '2025-12-30T02:00:00+00:00', 3)[1]; assert 'entry_sha_not_registered' in r.stdout
        (C.d / 'surge' / 'ENV.json').write_text(json.dumps(dict(entry_sha256=fake_entry)))
        J, _, _ = go(C, F, asm, '2025-12-30T02:01:00+00:00', 0); assert J['status'] in ('通過', '不通過')
        out.append('來歷核對被拒（只算雜湊，pre_read）→ 改正後可再跑')
        C, F, asm = fixture('base')
        J, r, o = go(C, F, asm, '2025-12-30T01:31:00+00:00', 0)
        a_, b_, c_ = C.returns(); rf = ind_rf(days6, 0.015)
        ex, okx = expected(a_, b_, c_, rf, 1.05, 1.2, zk); check_series(J, 'window_A', ex)
        rp = (o / 'REPORT.txt').read_text(encoding='utf-8')
        assert J['mode'] == 'formal' and J['eval_day'] == E and J['base_day'] == B and J['deadline'] == '2026-01-14' and not J.get('overdue'), (J['eval_day'], J['deadline'])
        assert J['status'] == ('通過' if okx else '不通過') and rp.startswith('模式：正式判定') and f'本題{J["status"]}' in rp and [x[0] for x in J['rate_sources']] == ['2025-11', '2025-12'], rp
        assert J['closures_from_chain'] == clo and J['rate_revisions_disclosed'] == [] and J['rate_revised_area'] == [], J['closures_from_chain']
        base_series = J['window_A']['series']
        # D-246 ①：鏈上有補列包（所屬日 ≤ E 兩包、> E 一包）仍能判定，且組裝紀錄須列齊套用了的補列包（判定讀的是套用補列後的輸入）
        AMS = ('2025-12-01.amend1', '2025-12-15.amend1', '2025-12-31.amend1')
        Ca, Fa, asma = fixture('amend', amends=AMS)
        Ja, _, _ = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 0)
        assert Ja['window_A']['series'] == base_series and Ja['status'] == J['status'], 'amend 包在鏈上：判定照常、結果與無補列相同（合成淨值未變）'
        for tag, al in (('amend_missing', lambda L: L[:1]), ('amend_extra', lambda L: L + [['2025-12-31.amend1', '0' * 64, 'E', '2025-12-31']]),
                        ('amend_sha', lambda L: [[L[0][0], '0' * 64] + L[0][2:]] + L[1:])):
            C0, F0, asm0 = fixture('amend_ref', amends=AMS)
            full = json.loads(asm0.read_text())['amends']
            Ca, Fa, asma = fixture('amend_ref', amends=AMS, asm_amends=al(full))
            r = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 3)[1]; assert 'amend_not_applied' in r.stdout, (tag, r.stdout)
            assert list(csv.DictReader(open(Fa / 'JUDGE_LOG.csv', encoding='utf-8')))[-1]['stage'] == 'pre_read'
        def earlier_row(pick):                              # D-247 B3：評估日先封一列 ok（補列包較少、組裝不同），之後追加 ok_amended（現行組裝）
            def m(C, F, asm):
                hdr, row = (F / 'SEALED_LOG.csv').read_text().split('\n')[:2]; f = row.split(',')
                first = f[:4] + ['0' * 64, 'ok', ' '.join(pick(f[6].split(' ')))]
                (F / 'SEALED_LOG.csv').write_text(hdr + '\n' + ','.join(first) + '\n' + ','.join(f[:5] + ['ok_amended', f[6]]) + '\n')
            return m
        Ca, Fa, asma = fixture('amend_late', earlier_row(lambda L: L[:1]), amends=AMS)
        Ja, _, _ = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 0)
        assert Ja['window_A']['series'] == base_series, '評估日後才進鏈的補列包：追加 ok_amended 列後照常判定'
        for tag, pick in (('same', lambda L: L), ('not_subset', lambda L: L[:1] + ['2025-12-01.amend9@' + '0' * 64])):
            Ca, Fa, asma = fixture('amend_late_' + tag, earlier_row(pick), amends=AMS)
            r = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 3)[1]; assert 'surge_not_sealed' in r.stdout, (tag, r.stdout)
        Ca, Fa, asma = fixture('amend_last_old', lambda C, F, asm: (F / 'SEALED_LOG.csv').write_text(
            (F / 'SEALED_LOG.csv').read_text() + ','.join([E, '0' * 64, fake_entry, C.head, '0' * 64, 'ok_amended', 'x@' + '0' * 64]) + '\n'), amends=AMS)
        r = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 3)[1]; assert 'surge_not_sealed' in r.stdout, r.stdout
        PCOLS = 'utc,pending,date,class,event,ref,sha256\n'          # D-248 N1
        def pend(rows_):
            return lambda C, F, asm: (F / 'AMEND_PENDING_LOG.csv').write_text(PCOLS + ''.join(rows_))
        Ca, Fa, asma = fixture('pend_open', pend(['2025-12-20T00:00:00Z,2025-12-29.E.1.json,2025-12-29,E,opened,upstream_rewrite,' + '1' * 64 + '\n',
                                                 '2025-12-20T00:00:00Z,2026-01-05.E.1.json,2026-01-05,E,opened,upstream_rewrite,' + '2' * 64 + '\n']), amends=AMS)
        r = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 3)[1]; assert 'amend_pending_open' in r.stdout, r.stdout
        assert [x['stage'] for x in csv.DictReader(open(Fa / 'JUDGE_LOG.csv', encoding='utf-8'))] == ['pre_read'], '有未結待補列 → 拒絕、不消耗'
        with open(Fa / 'AMEND_PENDING_LOG.csv', 'a') as fh:
            fh.write('2025-12-31T00:00:00Z,2025-12-29.E.1.json,2025-12-29,E,withdrawn,mon,' + '1' * 64 + '\n')
        Ja, _, _ = go(Ca, Fa, asma, '2025-12-30T01:32:00+00:00', 0)
        assert Ja['window_A']['series'] == base_series, '結清（所屬日 > E 的未結紀錄不擋）後可判'
        Ca, Fa, asma = fixture('dl_c', lambda C, F, asm: (F / 'DEADLINE_LOG.csv').write_text(
            'utc,pending,class,date,deadline_trading_day,pending_sha256,outcome\n2025-12-20T00:00:00Z,2025-12-01.C.1.json,C,2025-12-01,2025-12-15,' + '1' * 64 + ',incomplete_close\n'))
        r = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 3)[1]; assert 'incomplete_close' in r.stdout, r.stdout
        assert [x['stage'] for x in csv.DictReader(open(Fa / 'JUDGE_LOG.csv', encoding='utf-8'))] == ['pre_read']
        out.append('D-248 N1：所屬日 ≤ E 有未結待補列 → 3 amend_pending_open（pre_read、不消耗）→ MON 撤回結清後照常判定（所屬日 > E 的未結紀錄不擋）；DEADLINE_LOG 有 C 類列 → 3 incomplete_close')
        RUS = ('_ruleupd_A_1', '_ruleupd_B_1')                # ruleupd（AMEND 規格 v0.3 9.3；評估日後才進鏈者亦同）
        Ca, Fa, asma = fixture('ru', amends=AMS, ruleupds=RUS)
        Ja, _, _ = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 0); assert Ja['window_A']['series'] == base_series, '鏈上有 ruleupd、期末組裝全數套用 → 照常判定'
        for tag, f_ in (('ru_missing', lambda L: L[:1]), ('ru_none', lambda L: [])):
            C0, F0, asm0 = fixture('ru_ref_' + tag, amends=AMS, ruleupds=RUS)
            Ca, Fa, asma = fixture('ru_' + tag, amends=AMS, ruleupds=RUS, asm_ru=f_(json.loads(asm0.read_text())['ruleupd']))
            r = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 3)[1]; assert 'ruleupd_not_applied' in r.stdout, (tag, r.stdout)
            assert [x['stage'] for x in csv.DictReader(open(Fa / 'JUDGE_LOG.csv', encoding='utf-8'))] == ['pre_read']
        Ca, Fa, asma = fixture('ru_late', earlier_row(lambda L: [x for x in L if not x.startswith('_ruleupd_B_1@')]), amends=AMS, ruleupds=RUS)
        Ja, _, _ = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 0)
        assert Ja['window_A']['series'] == base_series, '評估日先封 ok（缺 _ruleupd_B_1）、期末組裝後追加 ok_amended（含之）→ 取最後一列照常判定'
        Ca, Fa, asma = fixture('ru_late_same', earlier_row(lambda L: L), amends=AMS, ruleupds=RUS)
        r = go(Ca, Fa, asma, '2025-12-30T01:31:00+00:00', 3)[1]; assert 'surge_not_sealed' in r.stdout, r.stdout
        out.append('ruleupd：鏈上兩包、組裝記齊 → 照常判定；組裝漏一包或沒有 ruleupd 欄 → 3 ruleupd_not_applied（pre_read）；'
                   '評估日先 ok（缺評估日後才封的 ruleupd）再追加 ok_amended → 照常判定；前列與末列相同 → 3')
        out.append('D-247 B3：評估日先封 ok（少一包）再追加 ok_amended（現行組裝）→ 取最後一列照常判定；前列補列包與末列相同、不是子集 → 3 surge_not_sealed；'
                   '組裝雜湊不是最後一列 → 3')
        out.append('D-246 ①：鏈上有補列包（含所屬日晚於 E 的一包）照常判定；組裝紀錄少列、多列或雜湊不符的補列包 → 3 amend_not_applied（pre_read，不消耗）')
        out.append(f'E＝{E}（封存鏈年度檔扣鏈上補記；CLOSURE_LIST.csv 誘餌不讀）、mode＝formal、統計量獨立重算相符（1e-12）、結論 {J["status"]}、期限 {J["deadline"]}')
        r = go(C, F, asm, '2025-12-30T02:00:00+00:00', 2)[1]; assert 'already_judged' in r.stdout, r.stdout
        jl = list(csv.DictReader(open(F / 'JUDGE_LOG.csv', encoding='utf-8'))); assert [x['exit_code'] for x in jl] == ['', '0', '2'] and jl[0]['status'] == 'reading_started', jl
        out.append('第二次正式判定 → 2（JUDGE_LOG 固定在封存目錄）')
        C, F, asm = fixture('late')
        J, _, o = go(C, F, asm, '2026-01-15T02:00:00+00:00', 0)
        rp = (o / 'REPORT.txt').read_text(encoding='utf-8')
        assert J['status'] == '未完成' and J['overdue'] and J['result_computed'] in ('通過', '不通過') and '逾期' in rp and '等同不通過' in rp, J['status']
        out.append('評估日後第 10 個交易日之後 → 照算、狀態未完成並揭露')
        C, F, asm = fixture('noyr', yrs=(2025,))
        J, _, _ = go(C, F, asm, '2026-02-01T02:00:00+00:00', 0); assert J['deadline'] == 'unchecked' and J['status'] in ('通過', '不通過'), J['deadline']
        out.append('沒有下一年度檔 → deadline＝unchecked（揭露）')
        C, F, asm = fixture('kc'); r = go(C, F, asm, '2025-12-30T02:00:00+00:00', 2, k=5)[1]; assert 'k_center_below_registered' in r.stdout
        out.append('正式分支 --k-center 5 → 2')
        def nav_edit(fn):
            def m(C, F, asm):
                p = C.d / 'surge' / 'nav.csv'; p.write_text(fn(p.read_text()))
                (F / 'SEALED_LOG.csv').write_text((F / 'SEALED_LOG.csv').read_text().split('\n')[0] + '\n' +
                                                  f'{E},{H(p.read_bytes())},{fake_entry},{C.head},{H(asm.read_bytes())},ok\n')
            return m
        refusals = (
            ('判定序列在基期前多一列', nav_edit(lambda t: t.replace('date,nav\n', 'date,nav\n2020-01-28,1000000.0\n')), 4, 'dates_mismatch'),
            ('淨值檔雜湊≠SEALED_LOG（改最後一列未重封）', lambda C, F, asm: (C.d / 'surge' / 'nav.csv').write_text((C.d / 'surge' / 'nav.csv').read_text()[:-2] + '1\n'), 3, 'surge_not_sealed'),
            ('SEALED_LOG 沒有評估日列', lambda C, F, asm: (F / 'SEALED_LOG.csv').write_text((F / 'SEALED_LOG.csv').read_text().replace(E, '2025-12-26')), 3, 'surge_not_sealed'),
            ('進入點雜湊不是登記值', lambda C, F, asm: (C.d / 'surge' / 'ENV.json').write_text(json.dumps(dict(entry_sha256='0' * 64))), 3, 'entry_sha_not_registered'),
            ('起始日不是基期', lambda C, F, asm: (C.d / 'surge' / 'OVERRIDES.json').write_text(json.dumps(dict(start='2015-07-01', end=E, start_is_base_day=False, rev_mode='snapshots'))), 3, 'surge_run_params_mismatch'),
            ('營收模式不是逐月快照', lambda C, F, asm: (C.d / 'surge' / 'OVERRIDES.json').write_text(json.dumps(dict(start=B, end=E, start_is_base_day=True, rev_mode='single'))), 3, 'surge_run_params_mismatch'),
            ('對照序列程式雜湊不符', lambda C, F, asm: (C.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(dict(C.env, bench_sha256='0' * 64))), 3, 'bench_run_params_mismatch'),
            ('兩條對照序列檔互換（K2 收件檔先擋）', lambda C, F, asm: [(C.d / 'bench' / 'x').write_bytes((C.d / 'bench' / 'b0050_nav.csv').read_bytes()),
                                              (C.d / 'bench' / 'b0050_nav.csv').write_bytes((C.d / 'bench' / 'bvol_nav.csv').read_bytes()),
                                              (C.d / 'bench' / 'bvol_nav.csv').write_bytes((C.d / 'bench' / 'x').read_bytes())], 3, 'bench_receipt_mismatch'),   # K2 後於讀入前即擋
            ('日曆檔≠組裝紀錄', lambda C, F, asm: (C.d / 'calendar.csv').write_text((C.d / 'calendar.csv').read_text() + '2025-12-30\n'), 3, 'calendar_not_from_assembly'),
            ('利率包內收件檔被改', lambda C, F, asm: (F / 'inputs' / '_rate_2025-12' / 'mon_receipt_rate_2025-12.json').write_text('{}'), 3, 'rate_receipt_mismatch'),
            ('利率包內利率檔被抽掉', lambda C, F, asm: (F / 'inputs' / '_rate_2025-12' / 'A13Rate.csv.gz').unlink(), 3, 'rate_pack_invalid'),
            ('首版利率檔內容被抽換（MANIFEST 未動）', lambda C, F, asm: (F / 'inputs' / '_rate_2025-11' / 'A13Rate.csv.gz').write_bytes(rate_gz('2025-11', '2025-06')), 3, 'rate_pack_invalid'),
            ('首版利率包整包刪除（MON 實測情境）', lambda C, F, asm: shutil.rmtree(F / 'inputs' / '_rate_2025-11'), 3, 'archive_chain_broken'),
            ('對照序列收件檔缺（K2）', lambda C, F, asm: (F / 'receipts' / f'bench_{E}.json').unlink(), 3, 'bench_receipt_missing'),
            ('對照檔淨值壓低（K2；MON 實測情境）', lambda C, F, asm: [(C.d / 'bench' / f).write_text((C.d / 'bench' / f).read_text().replace(',1.0', ',0.999', 3)) for f in ('b0050_nav.csv', 'bvol_nav.csv')], 3, 'bench_receipt_mismatch'),
            ('對照序列為檔案模式', lambda C, F, asm: (C.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(dict(C.env, mode='files'))), 3, 'bench_not_formal'),
            )
        post = {'dates_mismatch', 'header_mismatch'}
        for name, mut, code, key in refusals:
            C, F, asm = fixture('r', mut)
            r = go(C, F, asm, '2025-12-30T02:00:00+00:00', code)[1]; assert key in r.stdout, (name, r.stdout)
            st = list(csv.DictReader(open(F / 'JUDGE_LOG.csv', encoding='utf-8')))[-1]['stage']
            assert st == ('post_read' if key in post else 'pre_read'), (name, st)
            if key in post:                               # D-239：讀入淨值後才發現的拒絕也消耗
                r = go(C, F, asm, '2025-12-30T02:01:00+00:00', 2)[1]; assert 'already_judged' in r.stdout, (name, r.stdout)
            out.append(f'{name} → {code}（{st}）')
        C, F, asm = fixture('na', nav_edit(lambda t: t.replace(f'\n{days6[100]},', f'\n{days6[100]},x', 1)))
        J, _, o = go(C, F, asm, '2025-12-30T02:00:00+00:00', 0)
        assert J['status'] == '未完成' and '等同不通過' in (o / 'REPORT.txt').read_text(encoding='utf-8'), J['status']
        r = go(C, F, asm, '2025-12-30T02:01:00+00:00', 2)[1]; assert 'already_judged' in r.stdout
        out.append('讀入後才發現缺值 → 未完成（post_read）且消耗，再跑 → already_judged')
        C, F, asm = fixture('r', lambda C, F, asm: None)
        (C.d / 'params.json').write_text(json.dumps(dict(C.par, h0=1.06)))                 # 複本寫入的是原參數檔雜湊
        r = go(C, F, asm, '2025-12-30T02:00:00+00:00', 3)[1]; assert 'params_not_registered' in r.stdout, r.stdout; out.append('參數檔被換 → 3')
        C, F, asm = fixture('r', rates=())
        J, _, _ = go(C, F, asm, '2025-12-30T02:00:00+00:00', 0); assert J['status'] == '未完成' and 'rate_file_missing' in J['incomplete'], J
        C, F, asm = fixture('r', rates=('2025-11',))
        J, _, _ = go(C, F, asm, '2025-12-30T02:00:00+00:00', 0)                             # 只剩 2025-11 那份（到 2025-10）→ 2025-11 缺
        assert J['status'] == '未完成' and any(x.startswith('rf_missing_months:2025-11') for x in J['incomplete']), J['incomplete']
        out.append('沒有逐月利率檔、或最後一份沒涵蓋評估窗 → 未完成')
        C, F, asm = fixture('rev', lambda C, F, asm: [(F / 'rates_revised' / '2025-12_r1').mkdir(parents=True), (F / 'rates_revised' / '2025-12_r1' / 'A13Rate.csv.gz').write_bytes(b'junk')],
                            revise='2025-06')                # D-238 ②：鏈上後一包（2025-12）把 2025-06 改成 9%
        J, _, _ = go(C, F, asm, '2025-12-30T02:00:00+00:00', 0)
        assert J['window_A']['series'] == base_series and J['rate_revisions_disclosed'] == ['2025-12:2025-06'] and J['rate_revised_area'] == ['2025-12_r1'], J['rate_revisions_disclosed']
        out.append('D-238 ②：後一份修正舊月份 → 取首版、統計量與未修正時完全相同、修正與並列區揭露')
        C, F, asm = fixture('gap', rates=('2025-10', '2025-12'))
        r = go(C, F, asm, '2025-12-30T02:00:00+00:00', 3)[1]; assert 'rate_month_gap' in r.stdout, r.stdout; out.append('K3：鏈上利率包跳月 → 3')
        # ---- K1（D-240）：消耗以「已開始讀入」列為準，先落盤再打開淨值
        C, F, asm = fixture('k1a', lambda C, F, asm: (F / 'JUDGE_LOG.csv').mkdir())
        J, r, o = go(C, F, asm, '2025-12-30T02:00:00+00:00', 2); assert 'judge_log_unwritable' in r.stdout and not o.exists(), r.stdout
        (F / 'JUDGE_LOG.csv').rmdir()
        J, _, _ = go(C, F, asm, '2025-12-30T02:01:00+00:00', 0); assert J['status'] in ('通過', '不通過')
        out.append('K1：紀錄檔寫不進 → 拒絕、不出結果（pre_read，不消耗）→ 障礙移開後可正式執行一次（MON 實測情境）')
        C, F, asm = fixture('k1b', patch=(("    TMP.rename(OUT)\n", "    TMP.rename(OUT)\n    os._exit(1)\n"),))
        _, r, o = go(C, F, asm, '2025-12-30T02:00:00+00:00', 1); assert o.is_dir()
        jl = list(csv.DictReader(open(F / 'JUDGE_LOG.csv', encoding='utf-8'))); assert [(x['stage'], x['status']) for x in jl] == [('post_read', 'reading_started')], jl
        r = go(C, F, asm, '2025-12-30T02:01:00+00:00', 2)[1]; assert 'already_judged' in r.stdout, r.stdout
        out.append('K1：寫出結果後、補結果列前被殺 → 已消耗，再跑 already_judged（MON 實測情境）')
        C, F, asm = fixture('k1c', patch=(("    ctx['stage'] = 'post_read'", "    os._exit(1)\n    ctx['stage'] = 'post_read'"),))
        _, r, o = go(C, F, asm, '2025-12-30T02:00:00+00:00', 1); assert not o.exists()
        r = go(C, F, asm, '2025-12-30T02:01:00+00:00', 2)[1]; assert 'already_judged' in r.stdout, r.stdout
        out.append('K1：「已開始讀入」落盤後即被殺 → 已消耗')
        for name, mut, key in (
                ('對照序列用的利率檔不同（D-238 ①）', lambda C, F, asm: [(C.d / 'bench' / 'BENCH_ENV.json').write_text(json.dumps(dict(C.env, rate_sources=C.env['rate_sources'][1:]))), bench_receipt(C, F)], 'rate_differs_from_bench'),
                ('inputs/ 下有不在鏈上的目錄', lambda C, F, asm: (F / 'inputs' / '2025-12-15').mkdir(), 'archive_chain_broken'),
                ('年度檔內容被改', lambda C, F, asm: (F / 'inputs' / '_year_2025' / 'scheduled_2025.csv').write_text('date\n2025-12-31\n'), 'archive_chain_broken'),
                ('補記包 MANIFEST 被改（鏈斷）', lambda C, F, asm: (F / 'inputs' / f'_closure_{clo[0]}' / 'MANIFEST.json').write_text((F / 'inputs' / f'_closure_{clo[0]}' / 'MANIFEST.json').read_text().replace('"prev_manifest_sha256": "', '"prev_manifest_sha256": "0')), 'archive_chain_broken'),
                ('SEALED_LOG 的輸入鏈頭不在鏈上', lambda C, F, asm: (F / 'SEALED_LOG.csv').write_text((F / 'SEALED_LOG.csv').read_text().replace(C.head, '0' * 64)), 'surge_not_sealed')):
            C, F, asm = fixture('r', mut)
            r = go(C, F, asm, '2025-12-30T02:00:00+00:00', 3)[1]; assert key in r.stdout, (name, r.stdout); out.append(f'{name} → 3')
        return '；'.join(out)

    def j7_guard():
        """D-235 ⑤：fwd_guard 判定程式專用規則 J1～J5——本檔通過、改過的複本被擋。"""
        r = sh(*PY, HERE / 'fwd_guard.py', HERE / 'fwd_judge.py'); assert r.returncode == 0 and r.stdout.startswith('PASS'), r.stdout
        src = (HERE / 'fwd_judge.py').read_text(encoding='utf-8'); out = []
        for name, a_, b_, key in (
                ('k 改 3', 'K_REGISTERED = 7\n', 'K_REGISTERED = 3\n', 'J4'),
                ('z_k 用常數', 'zk = z_k(K_REGISTERED); out', 'zk = z_k(3); out', 'J4'),
                ('門檻常數', 'ALPHA = 0.05\n', 'ALPHA = 0.05\nTHR = 2.45\n', 'J4'),
                ('import subprocess', 'import sys, os, csv,', 'import subprocess, sys, os, csv,', 'J1'),
                ('import shutil', 'import sys, os, csv,', 'import shutil, sys, os, csv,', 'J1'),
                ('os.system', "    TMP.rename(OUT)\n", "    TMP.rename(OUT)\n    os.system('true')\n", 'J5'),
                ('取 benchlib 其他函式', 'm, se, t = bl.hac_mean_t(x)', 'm, se, t = bl.psr(x)', 'J3'),
                ('模組物件另存', 'sr, g3, g4, n = mt.moments(x)', 'mm = mt; sr, g3, g4, n = mm.moments(x)', 'J3'),
                ('另一處 exec', 'def z_k(k):\n', 'def z_k(k):\n    exec("pass")\n', 'J2'),
                ('open 寫入', "with open(p, encoding='utf-8', newline='') as fh:\n        return list(csv.reader(fh))", "with open(p, 'w') as fh:\n        return []", 'J5'),
                ('寫到輸出目錄外', "    TMP.rename(OUT)\n", "    TMP.rename(OUT)\n    Path(a.surge, 'x').write_text('')\n", 'J5')):
            assert src.count(a_) == 1, name
            f = S / 'guard_variant.py'; f.write_text(src.replace(a_, b_), encoding='utf-8')
            r = sh(*PY, HERE / 'fwd_guard.py', f); assert r.returncode == 1 and key in r.stdout, (name, r.stdout); out.append(name)
        return '本檔 PASS；變體全被擋：' + '、'.join(out)

    def j8_registered_hashes():
        """D-237：正式模式只收登記的凍結檔雜湊；三處一致（fwd_judge.PARAMS_SHA256＝fwd_bench.SIGMA_STAR_SHA256＝governance/GOV07c_PARAMS.json），
        fwd_judge.BENCH_SHA256＝目前 fwd_bench.py。合成模式不受影響（j1～j5 都用合成參數檔）。只讀參數檔的雜湊，不讀其數值以外的任何資料。"""
        import hashlib
        H = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
        src = (HERE / 'fwd_judge.py').read_text(encoding='utf-8'); bsrc = (HERE / 'fwd_bench.py').read_text(encoding='utf-8')
        g = lambda k, t: re.search(rf"^{k} = '([0-9a-f]{{64}})'", t, re.M).group(1)
        P = HERE.parents[1] / 'governance' / 'GOV07c_PARAMS.json'
        assert g('PARAMS_SHA256', src) == g('SIGMA_STAR_SHA256', bsrc) == H(P) == '0536222b76e34a9d4334ab0f0f41641fb0dc96826aa3830203cb7ad62f3567a4'
        assert g('BENCH_SHA256', src) == H(HERE / 'fwd_bench.py') and g('ENTRY_SHA256', src) == H(HERE / 'forward_entry.py')
        return '參數檔雜湊三處一致；BENCH_SHA256、ENTRY_SHA256＝目前檔案'

    for fn in (j1_known_answer, j2_general, j3_tail, j4_refusals, j5_incomplete, j6_formal_shifted_copy, j7_guard, j8_registered_hashes):
        test(fn)
    nfail = sum(1 for r in RESULTS if r[1] == 'FAIL')
    print(f'\n彙總：{len(RESULTS) - nfail} PASS、{nfail} FAIL')
    if not a.keep:
        shutil.rmtree(S)
    sys.exit(1 if nfail else 0)


if __name__ == '__main__':
    main()
