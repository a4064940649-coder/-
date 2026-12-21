#!/usr/bin/env python3
"""GOV07c 確認題　判定程式（登記文件第五節、第六節、3.4(d)、11.1、11.3、11.5；D-186 選項 B、D-220 ④；D-233 交辦）。
**第一層程式（登記後鎖雜湊）。正式判定只執行一次（11.4）；評估日前拒絕執行（11.1）。撰寫與測試只用合成資料（11.5）。**
本程式是全中心唯一同時讀判定序列與對照序列並算判定量的程式；只在 11.3 的條件成立後執行。

輸入：
  --surge <進入點輸出目錄>　讀 nav.csv（date,nav；評估日整段重播所得的判定序列，3.8(a)）。
  --bench <對照序列輸出目錄>　讀 b0050_nav.csv、bvol_nav.csv（date,nav,…,e50_traded）、BENCH_ENV.json（σ*、模式、尾端 0050 停牌）。
  --params <json>　{"sigma_star": σ*, "h0": h₀, "h_V": h_V}（登記文件 4.2；sha256 須等於 PARAMS_SHA256，未登記前只准合成資料）。
               與 fwd_bench.py 的 --sigma-star-file 是**同一個凍結檔**（fwd_bench 只讀 sigma_star 鍵）：其 sha256 須等於 BENCH_ENV.sigma_star_file_sha256。
  --calendar <calendar.csv>　組裝目錄的實際開市日曆（1.4 (i)）。
  --rate-file <利率檔>　benchlib 的月牌告利率檔（正式模式 sha256 須等於 RATE_SHA256＝benchlib 預設檔）。
  --forward <封存目錄>　正式模式必給：讀 inputs/_year_2032/scheduled_2032.csv（排定開市日）與 CLOSURE_LIST.csv（臨時休市補記）導出評估日（3.4 (a)(b)）。
  --ops-log <OPS_LOG.csv>　每次執行（含被拒絕的）追加一列（11.1）。　--out <輸出目錄>（必須不存在）。
  合成測試專用（只在 BENCH_ENV.synthetic_inputs＝true 且 params 含 "synthetic": true 時接受）：--test-base、--test-eval-date、--test-k-center。
日期：基期 B＝日曆上不晚於 2027-01-29 的最後一個實際交易日（3.2）；評估日 E＝2032 年排定開市日中不晚於 2032-12-31 的最後一日 S，
  扣掉補記後不晚於 S 的最後一個實際交易日（3.4 (a)(b)）。E 必須在日曆內；牆上時間（台北）須晚於 E 的次日 09:30（封存完成）——否則拒絕（2）。
評估窗：(B, E] 的全部實際交易日（3.5）；三條淨值的日期必須逐日等於日曆的 [B, E]，不得缺日、多日、非有限或 ≤ 0（否則 4，不補值、不刪列）。
報酬：r_t＝nav_t ÷ nav_{t−1} − 1（三條序列同法）。rf＝benchlib.rf_daily(日曆 [B, E], load_rate_monthly(利率檔))（MULTIPLE_TESTING_SPEC 1.6；C4-B 7.6 同一建構）。
第五節：四條日超額序列 d₀＝r_S−r_B0、d_V＝r_S−r_BV、d̃₀＝(r_S−rf)−h₀(r_B0−rf)、d̃_V＝(r_S−rf)−h_V(r_BV−rf)。
  PSR：SR̂＝平均÷標準差（ddof＝1）；γ₃、γ₄＝mtlib.moments（scipy 樣本偏度、非超額峰度，有偏估計）；z₁＝SR̂·√(T−1)÷√(1−γ₃SR̂＋(γ₄−1)/4·SR̂²)。
  HAC t：benchlib.hac_mean_t（Newey–West Bartlett，q＝benchlib.nw_lag(T)＝floor(4·(T/100)^(2/9))）。
  門檻 z_k＝Φ⁻¹(1−0.05÷k)，k＝7（K_REGISTERED；登記值 2.450 為四捨五入值，以公式值為準，5.3）。比較含等號（5.5）。
  數值例外（5.8）：標準差為 0、PSR 根號內 ≤ 0、或任一統計量非有限 → 該項不成立。八項全部成立＝該窗通過。
甲乙（3.4 (d)；D-220 ④）：BENCH_ENV.tail_untraded_days＞0（評估日 0050 停牌）時，甲＝窗 (B, E]；乙＝窗 (B, window_B_end]（0050 最後成交日），
  四條序列與 rf 都截到該日。兩次都八項全過才「通過」。tail＝0 時乙不啟動，結論只看甲。尾端停牌日數與 e50_traded 欄須一致（否則 4）。
第六節（只報「達到／沒達到」，不進入通過；6.3 另起一句）：S1～S5 照 C4-B 7.6（benchlib.metrics(r_S, rf, base_date＝B)；首年不完整年度補計），算在甲窗。
  BENCH-01 judge()（6.2）**未實作**：需訓練段策略淨值（V_MASK）與 p_adj 定稿（登記文件 6.2 待定），本程式不讀任何歷史淨值。
5.3a：--k-center（或合成的 --test-k-center）給「評估日當時全中心一致 k」時，另並列該 k 的門檻與結果（不改登記判定）。
benchlib、mtlib：讀原始位元組、核對寫死的 sha256、compile 後 exec（不經 import、不讀位元組碼；比照 fwd_bench A4(1)）。
輸出（--out）：JUDGE.json（全部數字與結論）、REPORT.txt（第五節結論一句；第六節另起一句）。終端只印「judged <狀態>」或「error <碼> <名稱>」。
結束碼：0 已判定（通過或不通過都是 0）；2 參數、評估日未到、輸出已存在；3 雜湊不符或未登記；4 輸入日期或數值不符；9 其他例外。
用法：python3 -I -B fwd_judge.py --surge … --bench … --params … --calendar … --rate-file … --ops-log … --out … [--forward F] [--k-center K]"""
import sys, os, csv, json, math, time, types, hashlib, argparse, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1]
BENCHLIB = RESEARCH / 'benchmark' / 'benchlib_v14.py'
MTLIB = RESEARCH / 'governance' / 'mtlib.py'
BENCHLIB_SHA256 = '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900'      # 登記文件 4.3 起草時實測；與 fwd_bench 相同
MTLIB_SHA256 = '6ff9d4ad8a7a866eed33e19120e42cd69d152ed348b9cc97a6a24a5bb889514b'
RATE_SHA256 = '9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba'          # benchlib 預設利率檔（fwd_bench DEFAULT_DATA_SHA256）
PARAMS_SHA256 = None                                         # σ*、h₀、h_V 凍結檔（登記文件 4.2 定值後寫入；第一層改動，登記前）
K_REGISTERED, ALPHA = 7, 0.05
BASE_ANCHOR, EVAL_ANCHOR = '2027-01-29', '2032-12-31'
SERIES = ('d0', 'dV', 'dt0', 'dtV')
OPS_COLS = 'run_utc,mode,eval_date,exit_code,status,detail'


class Refuse(Exception):
    def __init__(self, code, name, detail=''):
        super().__init__(name); self.code, self.name, self.detail = code, name, detail


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_locked(path, want, name):
    src = Path(path).read_bytes()
    if hashlib.sha256(src).hexdigest() != want:
        raise Refuse(3, f'{name}_sha_mismatch')
    m = types.ModuleType(name + '_locked'); m.__file__ = str(path)
    exec(compile(src, str(path), 'exec', dont_inherit=True), vars(m))
    return m


def read_csv(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def z_k(k):
    from scipy import stats
    return float(stats.norm.ppf(1.0 - ALPHA / k))


def stats_one(x, zk, mt, bl):
    """一條序列的兩個統計量與「成立」與否（5.4、5.5、5.8）。x：numpy float64。"""
    import numpy as np
    T = int(len(x)); out = dict(T=T, mean=float(np.mean(x)) if T else float('nan'))
    sd = float(np.std(x, ddof=1)) if T > 1 else float('nan')
    out['sd'] = sd
    if not (T > 1 and math.isfinite(sd) and sd > 0 and bool(np.isfinite(x).all())):
        out.update(psr_z=float('nan'), hac_t=float('nan'), psr_ok=False, hac_ok=False, exception='sd_zero_or_nonfinite')
        return out
    sr, g3, g4, n = mt.moments(x)
    den = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr
    z1 = sr * math.sqrt(T - 1.0) / math.sqrt(den) if den > 0 else float('nan')
    m, se, t = bl.hac_mean_t(x)
    out.update(sr=sr, skew=g3, kurt=g4, psr_den=den, psr_z=z1, psr_prob=(mt.psr(sr, T, g3, g4) if den > 0 else float('nan')),
               nw_lag=int(bl.nw_lag(T)), hac_se=se, hac_t=t)
    out['psr_ok'] = bool(math.isfinite(z1) and z1 >= zk)
    out['hac_ok'] = bool(math.isfinite(t) and t >= zk)
    if den <= 0:
        out['exception'] = 'psr_den_nonpositive'
    return out


def window_result(r, rf, h0, hV, zk, mt, bl):
    d = dict(d0=r['S'] - r['B0'], dV=r['S'] - r['BV'], dt0=(r['S'] - rf) - h0 * (r['B0'] - rf), dtV=(r['S'] - rf) - hV * (r['BV'] - rf))
    res = {k: stats_one(d[k], zk, mt, bl) for k in SERIES}
    return res, all(res[k]['psr_ok'] and res[k]['hac_ok'] for k in SERIES)


def gates(m, Y, nav1, y1):
    """第六節 S1～S5（C4-B 7.6；首年不完整年度補計）。只報達到與否。"""
    n_loss = m['n_loss_years'] + (1 if (nav1 < 1 and y1 not in m['yearly']) else 0)
    fin = lambda v: v is not None and math.isfinite(v)
    worst = min([v for v in (m['worst_year'], nav1 - 1) if fin(v)], default=float('nan')) if y1 not in m['yearly'] else m['worst_year']   # m 沒有完整年時 worst_year＝NaN，只取 NAV1−1（待裁，見 PROGRESS）
    return dict(S1=dict(value=m['cagr'], met=bool(fin(m['cagr']) and m['cagr'] >= 0.06)),
                S2=dict(value=m['mdd_monthend'], met=bool(fin(m['mdd_monthend']) and m['mdd_monthend'] >= -0.20)),
                S3=dict(n_loss_years=n_loss, worst_year=worst, allowed_loss_years=(3 * Y) // 19,
                        met=bool(n_loss <= (3 * Y) // 19 and fin(worst) and worst >= -0.10)),
                S4=dict(value=m['pos12_share'], met=bool(fin(m['pos12_share']) and m['pos12_share'] >= 0.80)),
                S5=dict(value=m['sharpe'], met=bool(fin(m['sharpe']) and m['sharpe'] >= 0.8)))


def eval_day_formal(F, cal):
    """3.4 (a)(b)：排定的最後交易日 S（2032 年度檔）扣補記 → E。"""
    sch = [x for x in (Path(F) / 'inputs' / '_year_2032' / 'scheduled_2032.csv').read_text(encoding='utf-8').split('\n')[1:] if x]
    S = max(d for d in sch if d <= EVAL_ANCHOR)
    clo = {r['closure_date'] for r in read_csv(Path(F) / 'CLOSURE_LIST.csv')} if (Path(F) / 'CLOSURE_LIST.csv').is_file() else set()
    act = [d for d in sch if d <= S and d not in clo]
    return max(act)                                          # 不在組裝日曆內（尚未封存）→ 之後的日曆檢查拒絕（4）


def run(a, now):
    import numpy as np, pandas as pd
    OUT = Path(a.out)
    if OUT.exists() or OUT.with_name(OUT.name + '.tmp').exists():
        raise Refuse(2, 'dir_exists')
    bl = load_locked(BENCHLIB, BENCHLIB_SHA256, 'benchlib'); mt = load_locked(MTLIB, MTLIB_SHA256, 'mtlib')
    benv = json.loads((Path(a.bench) / 'BENCH_ENV.json').read_text(encoding='utf-8'))
    pb = Path(a.params).read_bytes(); par = json.loads(pb)
    synthetic = benv.get('synthetic_inputs') is True and par.get('synthetic') is True
    tests = [x for x in (a.test_base, a.test_eval_date, a.test_k_center) if x is not None]
    if tests and not synthetic:
        raise Refuse(2, 'test_args_need_synthetic', '合成測試參數只准合成資料')
    cal = [x for x in Path(a.calendar).read_text(encoding='utf-8').split('\n')[1:] if x]
    if synthetic and a.test_eval_date:
        E = a.test_eval_date
    else:
        if not a.forward:
            raise Refuse(2, 'forward_required', '正式模式須給 --forward 以導出評估日')
        E = eval_day_formal(a.forward, cal)
    if not synthetic:                                        # 11.1：評估日收盤資料封存完成（次日台北 09:30）之前拒絕執行；先於其他檢查
        sealed = dt.datetime.fromisoformat(E) + dt.timedelta(days=1, hours=9, minutes=30)
        if now < sealed:
            raise Refuse(2, 'before_evaluation_day', f'評估日 {E} 的資料尚未封存完成')
    if not synthetic:
        if PARAMS_SHA256 is None or hashlib.sha256(pb).hexdigest() != PARAMS_SHA256:
            raise Refuse(3, 'params_not_registered', 'σ*、h₀、h_V 凍結檔未登記或雜湊不符')
        if sha256_file(a.rate_file) != RATE_SHA256:
            raise Refuse(3, 'rate_file_sha_mismatch')
        if benv.get('mode') != 'inputs' or benv.get('sigma_star_registered') is not True:
            raise Refuse(3, 'bench_not_formal', '對照序列須為正式模式（mode＝inputs、σ* 已登記）；檔案模式的輸出不得作判定輸入')
    if (not synthetic or 'sigma_star_file_sha256' in benv) and benv.get('sigma_star_file_sha256') != hashlib.sha256(pb).hexdigest():
        raise Refuse(3, 'params_file_differs_from_bench', 'σ*、h₀、h_V 必須是對照序列所讀的同一個凍結檔（一檔一雜湊）')
    if not (isinstance(par.get('sigma_star'), (int, float)) and float(par['sigma_star']).hex() == benv.get('sigma_star_hex')):
        raise Refuse(3, 'sigma_star_differs_from_bench')
    h0, hV = par.get('h0'), par.get('h_V')
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (h0, hV)):
        raise Refuse(2, 'bad_params')
    h0, hV = float(h0), float(hV)
    if synthetic and a.test_base:
        B = a.test_base
    else:
        B = max([d for d in cal if d <= BASE_ANCHOR], default='')
        if B[:7] != '2027-01':
            raise Refuse(2, 'base_day_not_derivable')
    if B not in cal or E not in cal or not E > B:
        raise Refuse(4, 'window_not_in_calendar')
    days = [d for d in cal if B <= d <= E]

    def series(p, col='nav'):
        rows = read_csv(p)
        if [r['date'] for r in rows if B <= r['date'] <= E] != days or [r['date'] for r in rows][-1] != E:
            raise Refuse(4, 'dates_mismatch', str(Path(p).name))
        v = np.array([float(r[col]) for r in rows if B <= r['date'] <= E], dtype=float)
        if not (np.isfinite(v).all() and (v > 0).all()):
            raise Refuse(4, 'nav_not_finite_or_nonpositive', str(Path(p).name))
        return v, rows
    nS, _ = series(Path(a.surge) / 'nav.csv'); nB0, rb0 = series(Path(a.bench) / 'b0050_nav.csv'); nBV, rbv = series(Path(a.bench) / 'bvol_nav.csv')
    tr0 = [r['e50_traded'] for r in rb0 if B <= r['date'] <= E]
    if tr0 != [r['e50_traded'] for r in rbv if B <= r['date'] <= E]:
        raise Refuse(4, 'e50_traded_differs')
    tail = len(tr0) - len(''.join(tr0).rstrip('0'))
    if tail != int(benv.get('tail_untraded_days', -1)) or benv.get('window_A_end') != E or tail >= len(days) - 1:
        raise Refuse(4, 'tail_untraded_inconsistent')
    E_B = days[len(days) - 1 - tail]
    if benv.get('window_B_end') != E_B:
        raise Refuse(4, 'window_B_end_inconsistent')
    IDX = pd.DatetimeIndex(days)
    rf_all, rate_last = bl.rf_daily(IDX, bl.load_rate_monthly(a.rate_file))
    ret = lambda v: v[1:] / v[:-1] - 1.0
    R = dict(S=ret(nS), B0=ret(nB0), BV=ret(nBV)); rf = np.asarray(rf_all[1:], dtype=float)
    zk = z_k(K_REGISTERED)
    out = dict(format='GOV07C-JUDGE-1', mode='synthetic' if synthetic else 'formal', base_day=B, eval_day=E, k=K_REGISTERED, alpha=ALPHA, z_k=zk,
               h0=h0, h_V=hV, sigma_star=float(par['sigma_star']), rate_last=rate_last, tail_untraded_days=tail, window_B_end=E_B,
               inputs=dict(surge_nav_sha256=sha256_file(Path(a.surge) / 'nav.csv'), b0050_sha256=sha256_file(Path(a.bench) / 'b0050_nav.csv'),
                           bvol_sha256=sha256_file(Path(a.bench) / 'bvol_nav.csv'), bench_env_sha256=sha256_file(Path(a.bench) / 'BENCH_ENV.json'),
                           params_sha256=hashlib.sha256(pb).hexdigest(), calendar_sha256=sha256_file(a.calendar), rate_sha256=sha256_file(a.rate_file)),
               judge_sha256=sha256_file(__file__), benchlib_sha256=BENCHLIB_SHA256, mtlib_sha256=MTLIB_SHA256)
    resA, okA = window_result(R, rf, h0, hV, zk, mt, bl)
    out['window_A'] = dict(end=E, T=len(days) - 1, passed=okA, series=resA)
    if tail:
        n = len(days) - 1 - tail
        resB, okB = window_result({k: v[:n] for k, v in R.items()}, rf[:n], h0, hV, zk, mt, bl)
        out['window_B'] = dict(end=E_B, T=n, passed=okB, series=resB)
    else:
        okB = True; out['window_B'] = dict(activated=False)
    out['status'] = '通過' if (okA and okB) else '不通過'
    kc = a.k_center or a.test_k_center
    if kc:                                                   # 5.3a (ii)：另並列全中心一致 k 的門檻與結果
        kc = int(kc); zc = z_k(kc)
        ra, oa = window_result(R, rf, h0, hV, zc, mt, bl); ob = True
        if tail:
            n = len(days) - 1 - tail; _, ob = window_result({k: v[:n] for k, v in R.items()}, rf[:n], h0, hV, zc, mt, bl)
        out['center_k'] = dict(k=kc, z_k=zc, status='通過' if (oa and ob) else '不通過')
    rs = pd.Series(R['S'], index=IDX[1:]); rfs = pd.Series(rf, index=IDX[1:])
    m = bl.metrics(rs, rfs, B)
    y1 = int(days[1][:4]); nav_rel = nS / nS[0]
    nav1 = float(nav_rel[max(i for i, d in enumerate(days) if int(d[:4]) == y1)])
    Y = int(E[:4]) - y1 + 1
    out['section6'] = dict(window='A', Y=Y, metrics=m, gates=gates(m, Y, nav1, y1),
                           evaluable=dict(n_yearly=len(m['yearly']), n_rolling12_windows=max(0, len({d[:7] for d in days}) - 12)),   # 供參考（C4-B 7.6 的可評估條件；見 PROGRESS 待裁）
                           bench01_judge='未實作（登記文件 6.2：需訓練段策略淨值與 p_adj 定稿）')
    s5 = '；'.join(f'{k} {"達到" if v["met"] else "沒達到"}' for k, v in out['section6']['gates'].items())
    rep = (f'第五節（k＝{K_REGISTERED}，門檻 {zk:.6f}）：本題{out["status"]}。' + ('' if not tail else f'（評估日 0050 停牌 {tail} 日：甲 {"過" if okA else "不過"}、乙 {"過" if okB else "不過"}，兩者都過才算通過。）')
           + '\n' + f'第六節（另外報告，不進入通過）：{s5}；BENCH-01 judge 未實作。\n')
    if 'center_k' in out:
        rep += f'5.3a 並列：全中心一致 k＝{out["center_k"]["k"]}，門檻 {out["center_k"]["z_k"]:.6f}，結果 {out["center_k"]["status"]}。\n'
    TMP = OUT.with_name(OUT.name + '.tmp'); TMP.mkdir(parents=True)
    (TMP / 'JUDGE.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True, default=float) + '\n', encoding='utf-8')
    (TMP / 'REPORT.txt').write_text(rep, encoding='utf-8')
    TMP.rename(OUT)
    return out


def ops(path, row):
    p = Path(path); new = not p.exists()
    with open(p, 'a', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        if new:
            w.writerow(OPS_COLS.split(','))
        w.writerow(row)


def main():
    ap = argparse.ArgumentParser()
    for k in ('--surge', '--bench', '--params', '--calendar', '--rate-file', '--ops-log', '--out'):
        ap.add_argument(k, required=True)
    ap.add_argument('--forward'); ap.add_argument('--k-center', type=int)
    ap.add_argument('--test-base'); ap.add_argument('--test-eval-date'); ap.add_argument('--test-k-center', type=int); ap.add_argument('--test-now')
    a = ap.parse_args()
    utc = dt.datetime.now(dt.timezone.utc)
    now = utc.astimezone(dt.timezone(dt.timedelta(hours=8))).replace(tzinfo=None)   # 台北牆上時間
    if a.test_now:                                           # 測試用：只能把時鐘往前撥（不能用來提早執行）
        now = min(now, dt.datetime.fromisoformat(a.test_now))
    try:
        out = run(a, now)
        ops(a.ops_log, [utc.strftime('%Y-%m-%dT%H:%M:%SZ'), out['mode'], out['eval_day'], 0, out['status'], ''])
        print('judged', out['status'])
    except Refuse as e:
        ops(a.ops_log, [utc.strftime('%Y-%m-%dT%H:%M:%SZ'), '', '', e.code, 'refused', f'{e.name} {e.detail}'[:200]])
        print('error', e.code, e.name); sys.exit(e.code)
    except Exception as e:                                   # noqa: BLE001
        ops(a.ops_log, [utc.strftime('%Y-%m-%dT%H:%M:%SZ'), '', '', 9, 'exception', type(e).__name__])
        print('error', 9, 'exception', type(e).__name__); sys.stderr.write(f'{e!r:.400}\n'); sys.exit(9)


if __name__ == '__main__':
    main()
