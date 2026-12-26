#!/usr/bin/env python3
"""GOV07c 確認題　判定程式（登記文件第五節、第六節、3.4(d)、11.1～11.6；D-186 選項 B、D-220 ④、D-233、D-234、D-235）。
**第一層程式（登記後鎖雜湊）。正式判定只執行一次（11.4）；評估日前拒絕執行（11.1）。撰寫與測試只用合成資料（11.5）。**
本程式是全中心唯一同時讀判定序列與對照序列並算判定量的程式；只在 11.3 的條件成立後執行。

兩種模式：
  formal（正式）：BENCH_ENV.synthetic_inputs 與參數檔 "synthetic" 任一不是 true。必給 --forward <封存目錄> 與 --assembly <ASSEMBLY.json>。
  synthetic（合成測試）：兩個旗標都是 true。可給 --test-base、--test-eval-date；必給 --ops-log。輸出與報告第一行標明模式，**不得引用為判定**。
  （旗標是輸入檔自己宣告的，技術上擋不住手改；算數的只有 mode＝formal、程式雜湊＝登記值的那一次——11.2 的紀律與 MON 核雜湊，MON_REVIEW_JUDGE P1。）
輸入：--surge <進入點輸出目錄>（nav.csv、ENV.json、OVERRIDES.json）、--bench <對照序列輸出目錄>（b0050_nav.csv、bvol_nav.csv、BENCH_ENV.json）、
  --params <凍結參數檔 {"sigma_star","h0","h_V"}；與 fwd_bench 的 --sigma-star-file 是同一個檔>、--calendar <組裝目錄的 calendar.csv>。
  利率：formal 由封存鏈上的逐月利率包 inputs/_rate_<YYYY-MM>/ 導出（K3，D-240；fwd_archive rate 封存，包內利率檔＋MON 收件檔），
        每個月份取鏈上首次出現的值（D-238 ②；修正版在 rates_revised/ 並列、不讀），且須與 BENCH_ENV.rate_sources 相同（D-238 ①）；
  對照序列（K2，D-240）：formal 須有 MON 收件檔 <封存目錄>/receipts/bench_<評估日>.json，所記 b0050_nav.csv、bvol_nav.csv、BENCH_ENV.json 三檔 sha256 與
        bench_sha256 皆相符（只算檔案雜湊，讀入前）；
  消耗紀錄（K1，D-240）：formal 在打開任何淨值檔之前，先在 JUDGE_LOG.csv 追加 stage＝post_read、status＝reading_started 的一列並 fsync；寫不進 → 拒絕（2，讀入前、不消耗）；
        之後不論怎麼結束都已消耗；結束時再補一列結果。
        synthetic 讀 --rate-file。
日期：基期 B＝日曆上不晚於 BASE_ANCHOR 的最後一個實際交易日（3.2）；評估日 E＝EVAL_ANCHOR 那一年的年度檔排定開市日中不晚於 EVAL_ANCHOR 的最後一日，
  扣掉臨時休市補記（3.4 (a)(b)；D-234 ④）。牆上時間（台北）早於 E 次日 09:30 → 拒絕（11.1；D-234 ③；--test-now 只准合成模式）。
拒絕（不產生結果；結束碼見下）與「未完成」（產生結果檔，狀態＝未完成；D-234 ②⑩、D-235 ③④）分開：
  拒絕＝不准執行或輸入來歷不符：評估日前、已有一次正式判定（J2：紀錄檔固定為 <封存目錄>/JUDGE_LOG.csv；D-239：已有 stage＝post_read 的正式列即拒絕；讀入淨值內容前的拒絕記 pre_read、不消耗）、
        封存鏈斷或分岔（D-238 ⑥：補記與年度檔由封存鏈導出，不讀 CLOSURE_LIST.csv；鏈上可有補列包 <D>.amend<n>，D-246 ①）、
        組裝紀錄 ASSEMBLY.json 的 amends 不等於鏈上所屬日 ≤ 評估日的全部補列包（依鏈序，名稱與 MANIFEST sha256；amend_not_applied）、
        ASSEMBLY.json 的 ruleupd 不等於鏈上全部 ruleupd（名稱與 MANIFEST sha256，依鏈序；ruleupd_not_applied；AMEND 規格 v0.3 9.3）、
        AMEND_PENDING_LOG 重建後所屬日 ≤ 評估日仍有未結待補列（amend_pending_open）、DEADLINE_LOG 有 C 類列（incomplete_close）（D-248 N1；皆 pre_read）、
        雜湊或登記值不符、進入點／對照序列的程式雜湊與起止日與營收模式不符（J1）、淨值檔雜湊不等於 SEALED_LOG 評估日最後一列（ok 或其後追加的 ok_amended；前列補列包與 ruleupd 須為其子集；D-247 B3、D-250 ①）（J1）、
        日曆檔雜湊不等於組裝紀錄（J1）、日期不逐日等於日曆 [B, E]（第一列須是 B、最後一列須是 E）、欄名不符、尾端停牌紀錄不一致、--k-center ＜ 7（D-234 ⑨）。
  未完成＝准執行、但資料有缺：任一淨值不是數字、空白、非有限或 ≤ 0；判定序列基期淨值不是 1000000.0；評估窗任一日 rf 所需的月利率缺（不以 benchlib 的沿用補值）；
        逾期（評估日後第 10 個交易日之後才執行；有下一年度檔時才能判斷，沒有則記 deadline＝unchecked 並揭露；逾期時統計量照算並揭露，狀態仍記未完成）。
        未完成也算用掉正式判定的一次（9.4），寫入紀錄檔。
第五節：四條日超額序列 d₀＝r_S−r_B0、d_V＝r_S−r_BV、d̃₀＝(r_S−rf)−h₀(r_B0−rf)、d̃_V＝(r_S−rf)−h_V(r_BV−rf)；r＝淨值相除減 1；
  rf＝benchlib.rf_daily(日曆 [B, E], load_rate_monthly(利率檔, bank=RATE_BANK))，RATE_BANK＝土地銀行（D-446 ①）。PSR：SR̂＝平均÷標準差（ddof＝1）、γ₃、γ₄＝mtlib.moments（有偏；D-234 ①）；
  z₁＝SR̂·√(T−1)÷√(1−γ₃SR̂＋(γ₄−1)/4·SR̂²)。HAC t：benchlib.hac_mean_t（q＝nw_lag(T)）。門檻 z(1−0.05÷7)（公式值 2.4499977，5.3），含等號。
  5.8：標準差 0、PSR 根號內 ≤ 0、非有限 → 該項不成立。八項全成立＝該窗通過。
甲乙（3.4 (d)）：評估日 0050 停牌（BENCH_ENV.tail_untraded_days＞0）時甲＝(B, E]、乙＝(B, window_B_end]，兩窗都過才通過；tail＝0 時乙不啟動。
第六節（另一句報告，不進入通過）：S1～S5 照 C4-B 7.6（含首年補計；無完整年時最差年取 NAV1−1，D-234 ⑥），甲乙兩窗並列（D-234 ⑤）。BENCH-01 judge() 不實作（D-234 ⑧）。
5.3a：--k-center K（K ≥ 7）另並列該 k 的門檻與結果（不改登記判定；D-234 ⑨）。
benchlib、mtlib：讀原始位元組、核對寫死的 sha256、compile 後 exec（不經 import、不讀位元組碼）。
輸出（--out，必須不存在）：JUDGE.json、REPORT.txt（第一行：模式；第五節一句；第六節另一句）。終端只印「judged <模式> <狀態>」或「error <碼> <名稱>」。
結束碼：0 已產生結果（通過、不通過、未完成）；2 參數、評估日未到、已判定過、輸出已存在；3 雜湊、登記值或來歷不符；4 日期或欄位不符；9 其他例外。"""
import sys, os, csv, json, math, types, hashlib, argparse, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parents[1]
BENCHLIB = RESEARCH / 'benchmark' / 'benchlib_v14.py'
MTLIB = RESEARCH / 'governance' / 'mtlib.py'
BENCHLIB_SHA256 = '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900'      # 登記文件 4.3；與 fwd_bench 相同
MTLIB_SHA256 = '6ff9d4ad8a7a866eed33e19120e42cd69d152ed348b9cc97a6a24a5bb889514b'
ENTRY_SHA256 = '7daf56cf400598e9074885f796d00ca89cbd95c8aaf4b29d9cc80f9abefbfff2'        # forward_entry.py（D-233 鎖定值；登記時重測）
BENCH_SHA256 = 'b8d331f387f5e0917778586c814d2a3bd1dd4df4beaf1aad0eb97d82ffff93e4'        # fwd_bench.py（D-446：利率改看土地銀行後的版本；登記時重測）
RATE_BANK = '土地銀行'                                         # 無風險利率只看這家銀行的列（D-446 ①；登記起固定，不因臺灣銀行補值換回；benchlib 的預設是臺灣銀行，不改它、改傳 bank 參數）
PARAMS_SHA256 = '0536222b76e34a9d4334ab0f0f41641fb0dc96826aa3830203cb7ad62f3567a4'      # governance/GOV07c_PARAMS.json（D-237；與 fwd_bench.SIGMA_STAR_SHA256 同一檔）
K_REGISTERED = 7
ALPHA = 0.05
CAPITAL_TEXT = '1000000.0'
BASE_ANCHOR = '2027-01-29'
EVAL_ANCHOR = '2032-12-31'
DEADLINE_TRADING_DAYS = 10                                   # D-234 ⑩
SERIES = ('d0', 'dV', 'dt0', 'dtV')
HDR = dict(surge='date,nav', b0050='date,nav,x,e50_traded', bvol='date,nav,x,vol_est,e50_traded')
LOG_COLS = 'run_utc,mode,eval_date,stage,exit_code,status,judge_sha256,detail'


class Refuse(Exception):
    def __init__(self, code, name, detail=''):
        super().__init__(name); self.code, self.name, self.detail = code, name, detail


def sha256_file(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def load_locked(path, want, name):
    src = Path(path).read_bytes()
    if hashlib.sha256(src).hexdigest() != want:
        raise Refuse(3, name + '_sha_mismatch')
    m = types.ModuleType(name + '_locked'); m.__file__ = str(path)
    exec(compile(src, str(path), 'exec', dont_inherit=True), vars(m))
    return m


def read_rows(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.reader(fh))


def read_dicts(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def z_k(k):
    from scipy import stats
    return float(stats.norm.ppf(1.0 - ALPHA / k))


def num(s):
    """淨值欄 → float；不是數字、空白、非有限、≤ 0 → None（未完成，D-234 ②）。"""
    try:
        v = float(s)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) and v > 0 else None


def stats_one(x, zk, mt, bl):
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
    out.update(sr=sr, skew=g3, kurt=g4, psr_den=den, psr_z=z1, nw_lag=int(bl.nw_lag(T)), hac_se=se, hac_t=t)
    out['psr_ok'] = bool(math.isfinite(z1) and z1 >= zk)
    out['hac_ok'] = bool(math.isfinite(t) and t >= zk)
    if den <= 0:
        out['exception'] = 'psr_den_nonpositive'
    return out


def window_result(r, rf, h0, hV, zk, mt, bl):
    d = dict(d0=r['S'] - r['B0'], dV=r['S'] - r['BV'], dt0=(r['S'] - rf) - h0 * (r['B0'] - rf), dtV=(r['S'] - rf) - hV * (r['BV'] - rf))
    res = {k: stats_one(d[k], zk, mt, bl) for k in SERIES}
    return res, all(res[k]['psr_ok'] and res[k]['hac_ok'] for k in SERIES)


def section6(bl, rS, rf, days, B, nav_rel):
    """第六節 S1～S5（C4-B 7.6；首年補計；D-234 ⑥）。days＝[B, 窗止日]，nav_rel＝以基期為 1 的判定序列淨值（同長）。"""
    import pandas as pd
    IDX = pd.DatetimeIndex(days[1:])
    m = bl.metrics(pd.Series(rS, index=IDX), pd.Series(rf, index=IDX), B)
    fin = lambda v: v is not None and math.isfinite(v)
    y1 = int(days[1][:4]); E = days[-1]; Y = int(E[:4]) - y1 + 1
    nav1 = float(nav_rel[max(i for i, d in enumerate(days) if int(d[:4]) == y1)])
    n_loss = m['n_loss_years'] + (1 if (nav1 < 1 and y1 not in m['yearly']) else 0)
    worst = min([v for v in (m['worst_year'], nav1 - 1) if fin(v)], default=float('nan')) if y1 not in m['yearly'] else m['worst_year']
    g = dict(S1=dict(value=m['cagr'], met=bool(fin(m['cagr']) and m['cagr'] >= 0.06)),
             S2=dict(value=m['mdd_monthend'], met=bool(fin(m['mdd_monthend']) and m['mdd_monthend'] >= -0.20)),
             S3=dict(n_loss_years=n_loss, worst_year=worst, allowed_loss_years=(3 * Y) // 19, met=bool(n_loss <= (3 * Y) // 19 and fin(worst) and worst >= -0.10)),
             S4=dict(value=m['pos12_share'], met=bool(fin(m['pos12_share']) and m['pos12_share'] >= 0.80)),
             S5=dict(value=m['sharpe'], met=bool(fin(m['sharpe']) and m['sharpe'] >= 0.8)))
    return dict(end=E, Y=Y, metrics=m, gates=g, evaluable=dict(n_yearly=len(m['yearly']), n_rolling12_windows=max(0, len({d[:7] for d in days}) - 12)))


ARCHIVE_FORMAT = 'GOV07C-ARCHIVE-1'                           # fwd_archive 的包格式（MANIFEST.json）


def archive_chain(F):
    """D-238 ⑥：休市補記與年度檔一律由封存鏈導出（不讀 CLOSURE_LIST.csv）。依 prev 指標從基準包走到底；inputs/ 下每個包都須在鏈上、
    名稱與種類相符、不分岔。回傳 (補記日集合, {年: 排定開市日 list（檔案 sha256 須等於 MANIFEST 所記）}, 鏈上各包 MANIFEST sha256 的集合)。"""
    root = Path(F) / 'inputs'
    names = sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.endswith('.tmp')) if root.is_dir() else []

    def kind(n):
        if n == '_init':
            return 'init'
        if n.startswith('_year_') and len(n) == 10 and n[6:].isdigit():
            return 'year'
        if n.startswith('_closure_') and len(n) == 19:
            return 'closure'
        if n.startswith('_rate_') and len(n) == 13:
            return 'rate'
        if len(n) > 16 and n[4] == '-' and n[7] == '-' and n[10:16] == '.amend' and n[16:].isdigit() and n[16] != '0':
            return 'amend'                                   # 補列包 <D>.amend<n>（GOV07C-AMEND-1；D-246 ①）
        if n[:11] in ('_ruleupd_A_', '_ruleupd_B_') and n[11:].isdigit() and n[11:12] != '0':
            return 'ruleupd'                                 # (A)(B) 規則表更新 _ruleupd_<A|B>_<v>（GOV07C-RULEUPD-1；AMEND 規格 v0.3 9.3）
        return 'day' if len(n) == 10 and n[4] == '-' and n[7] == '-' else None
    info, by_prev = {}, {}
    for n in names:
        mb = (root / n / 'MANIFEST.json').read_bytes() if (root / n / 'MANIFEST.json').is_file() else b'{}'
        man = json.loads(mb)
        if kind(n) is None or man.get('format') != ARCHIVE_FORMAT or man.get('date') != n or man.get('kind', kind(n)) != kind(n):
            raise Refuse(3, 'archive_chain_broken', n)
        info[n] = (man, hashlib.sha256(mb).hexdigest())
        by_prev.setdefault(man.get('prev_manifest_sha256'), []).append(n)
    seq, prev = [], None
    while by_prev.get(prev):
        if len(by_prev[prev]) > 1 or (not seq and by_prev[prev][0] != '_init'):
            raise Refuse(3, 'archive_chain_broken', 'fork_or_no_init')
        n = by_prev[prev][0]; seq.append(n); prev = info[n][1]
    if not seq or len(seq) != len(names):
        raise Refuse(3, 'archive_chain_broken', 'not_on_chain')
    clo, years = set(), {}
    for n in seq:
        man = info[n][0]
        if kind(n) == 'closure':
            if man.get('closure_date') != n[9:]:
                raise Refuse(3, 'archive_chain_broken', n)
            clo.add(n[9:])
        elif kind(n) == 'year':
            Y = n[6:]; fn = f'scheduled_{Y}.csv'
            ent = [e for e in man.get('files', []) if e.get('path') == fn]
            if len(ent) != 1 or ent[0].get('sha256') != sha256_file(root / n / fn):
                raise Refuse(3, 'archive_chain_broken', f'{n}/{fn}')
            years[int(Y)] = [x for x in (root / n / fn).read_text(encoding='utf-8').split('\n')[1:] if x]
    return clo, years, {info[n][1] for n in seq}, [[n, info[n][1]] for n in seq if kind(n) == 'amend'], [[n, info[n][1]] for n in seq if kind(n) == 'ruleupd']


def eval_day_formal(years, clo):
    """3.4 (a)(b)：EVAL_ANCHOR 那一年的年度檔排定開市日 ≤ EVAL_ANCHOR 的最後一日 S，扣補記後不晚於 S 的最後一個實際交易日。"""
    Y = int(EVAL_ANCHOR[:4])
    if not years.get(Y):
        raise Refuse(2, 'eval_year_file_missing', f'封存鏈上沒有 {Y} 年度檔')
    S = max(d for d in years[Y] if d <= EVAL_ANCHOR)
    return max(d for d in years[Y] if d <= S and d not in clo)


def deadline_day(years, clo, E):
    """D-234 ⑩：評估日後第 10 個實際交易日（下一年度檔扣補記）；沒有下一年度檔 → None。"""
    Y = int(E[:4])
    if Y + 1 not in years:
        return None
    rest = [d for d in years.get(Y, []) + years[Y + 1] if d > E and d not in clo]
    return rest[DEADLINE_TRADING_DAYS - 1] if len(rest) >= DEADLINE_TRADING_DAYS else None


def sealed_rates(F, last_month, load):
    """K3（D-240）、D-238 ①②：逐月利率一律由封存鏈導出（fwd_bench 與 fwd_judge 是同一段程式）。依 MANIFEST 的 prev 指標從 _init 走到底，
    inputs/ 下每個包都須在鏈上（鏈外、分岔、斷鏈 → 3）。利率包 _rate_<YYYY-MM>（≤ last_month）：A13Rate.csv.gz 的 sha256 須等於 MANIFEST 所記，
    包內 MON 收件檔（GOV07C-RECEIPT-1、kind rate、date＝月、evidence_sha256＝利率檔）雜湊須等於 MANIFEST 所記；月份須依鏈序逐月連續（缺月、倒序 → 3）。
    每個月份的值取鏈上首次出現那一份（首版）；後來各份對同一月份的不同值只列入揭露、不採用；修正版並列區 rates_revised/ 不讀內容、只列名稱。
    回傳 ({'YYYY-MM': 年利率小數}, [[月, 利率檔 sha256]…], 修正揭露, 並列區名稱)。"""
    H = lambda b: hashlib.sha256(b).hexdigest()
    root = Path(F) / 'inputs'
    names = sorted(p.name for p in root.iterdir() if p.is_dir() and not p.name.endswith('.tmp')) if root.is_dir() else []
    info, by_prev = {}, {}
    for n in names:
        if not (root / n / 'MANIFEST.json').is_file():
            raise Refuse(3, 'archive_chain_broken', n)
        mb = (root / n / 'MANIFEST.json').read_bytes(); man = json.loads(mb)
        if man.get('format') != 'GOV07C-ARCHIVE-1' or man.get('date') != n:
            raise Refuse(3, 'archive_chain_broken', n)
        info[n] = (man, H(mb)); by_prev.setdefault(man.get('prev_manifest_sha256'), []).append(n)
    seq, prev = [], None
    while by_prev.get(prev):
        if len(by_prev[prev]) > 1 or (not seq and by_prev[prev][0] != '_init'):
            raise Refuse(3, 'archive_chain_broken', 'fork_or_no_init')
        seq.append(by_prev[prev][0]); prev = info[seq[-1]][1]
    if not seq or len(seq) != len(names):
        raise Refuse(3, 'archive_chain_broken', 'not_on_chain')
    first, srcs, rev = {}, [], []
    for n in [x for x in seq if x.startswith('_rate_')]:
        man, M = info[n][0], n[6:]
        if man.get('kind') != 'rate' or man.get('rate_month') != M:
            raise Refuse(3, 'rate_pack_invalid', n)
        if M > last_month:
            continue
        ent = {e.get('path'): e for e in man.get('files', [])}
        rcs = [k for k in ent if k.startswith('mon_receipt_')]
        f = root / n / 'A13Rate.csv.gz'
        h = H(f.read_bytes()) if f.is_file() else None
        if h is None or ent.get('A13Rate.csv.gz', {}).get('sha256') != h or man.get('rate_sha256') != h or len(rcs) != 1 or not (root / n / rcs[0]).is_file():
            raise Refuse(3, 'rate_pack_invalid', n)
        rb = (root / n / rcs[0]).read_bytes(); r = json.loads(rb)
        if H(rb) != ent[rcs[0]].get('sha256') or H(rb) != man.get('mon_receipt_sha256') or not (
                r.get('format') == 'GOV07C-RECEIPT-1' and r.get('kind') == 'rate' and r.get('date') == M and r.get('evidence_sha256') == h):
            raise Refuse(3, 'rate_receipt_mismatch', M)
        if srcs:
            y, m = int(srcs[-1][0][:4]), int(srcs[-1][0][5:])
            if M != f'{y + m // 12:04d}-{m % 12 + 1:02d}':
                raise Refuse(3, 'rate_month_gap', f'{srcs[-1][0]}→{M}')
        for p, v in load(f, bank=RATE_BANK).items():
            k = str(p)
            if k not in first:
                first[k] = float(v)
            elif float(v) != first[k]:
                rev.append(f'{M}:{k}')
        srcs.append([M, h])
    RV = Path(F) / 'rates_revised'
    side = sorted(p.name for p in RV.iterdir()) if RV.is_dir() else []
    return first, srcs, rev, side


def prior_formal(log):
    """D-238 ③、D-239：已讀入淨值內容（stage＝post_read）的任何一列正式紀錄（結果、未完成、拒絕、例外）即用掉唯一一次正式判定；
    讀入前的拒絕（stage＝pre_read：時間未到、參數錯、來歷核對只算檔案雜湊）不消耗。缺 stage 欄的列一律當作已消耗。"""
    return Path(log).is_file() and any(r.get('mode') == 'formal' and r.get('stage') != 'pre_read' for r in read_dicts(log))


def run(a, now, ctx):
    import numpy as np, pandas as pd
    OUT = Path(a.out)
    if OUT.exists() or OUT.with_name(OUT.name + '.tmp').exists():
        raise Refuse(2, 'dir_exists')
    benv = json.loads((Path(a.bench) / 'BENCH_ENV.json').read_text(encoding='utf-8'))
    pb = Path(a.params).read_bytes(); par = json.loads(pb)
    synthetic = benv.get('synthetic_inputs') is True and par.get('synthetic') is True
    ctx['mode'] = 'synthetic' if synthetic else 'formal'
    if synthetic:
        if not a.ops_log:
            raise Refuse(2, 'ops_log_required')
        ctx['log'] = a.ops_log
    else:
        if not (a.forward and a.assembly):
            raise Refuse(2, 'forward_and_assembly_required', '正式模式須給 --forward 與 --assembly')
        ctx['log'] = str(Path(a.forward) / 'JUDGE_LOG.csv')  # J2：紀錄檔固定在封存目錄，不由命令列給
    if any(x is not None for x in (a.test_base, a.test_eval_date, a.test_now)) and not synthetic:
        raise Refuse(2, 'test_args_need_synthetic', '測試參數（含 --test-now）只准合成資料')
    if a.k_center is not None and a.k_center < K_REGISTERED:
        raise Refuse(2, 'k_center_below_registered', 'k 只增不減（D-234 ⑨）')
    if not synthetic and prior_formal(ctx['log']):
        raise Refuse(2, 'already_judged', '已有一次正式判定（11.4）')
    bl = load_locked(BENCHLIB, BENCHLIB_SHA256, 'benchlib'); mt = load_locked(MTLIB, MTLIB_SHA256, 'mtlib')
    cal = [x for x in Path(a.calendar).read_text(encoding='utf-8').split('\n')[1:] if x]
    if not synthetic:
        clo, years, chain_shas, amends, ruleupds = archive_chain(a.forward)
    E = a.test_eval_date if (synthetic and a.test_eval_date) else (eval_day_formal(years, clo) if not synthetic else max(cal))
    ctx['E'] = E
    if not synthetic:                                        # 11.1、D-234 ③：評估日次日台北 09:30 之前拒絕；先於其他檢查
        if now < dt.datetime.fromisoformat(E) + dt.timedelta(days=1, hours=9, minutes=30):
            raise Refuse(2, 'before_evaluation_day', f'評估日 {E} 的資料尚未封存完成')
        if PARAMS_SHA256 is None or hashlib.sha256(pb).hexdigest() != PARAMS_SHA256:
            raise Refuse(3, 'params_not_registered', 'σ*、h₀、h_V 凍結檔未登記或雜湊不符')
        if benv.get('mode') != 'inputs' or benv.get('sigma_star_registered') is not True:
            raise Refuse(3, 'bench_not_formal', '對照序列須為正式模式；檔案模式的輸出不得作判定輸入')
    if (not synthetic or 'sigma_star_file_sha256' in benv) and benv.get('sigma_star_file_sha256') != hashlib.sha256(pb).hexdigest():
        raise Refuse(3, 'params_file_differs_from_bench', 'σ*、h₀、h_V 必須是對照序列所讀的同一個凍結檔')
    if not (isinstance(par.get('sigma_star'), (int, float)) and float(par['sigma_star']).hex() == benv.get('sigma_star_hex')):
        raise Refuse(3, 'sigma_star_differs_from_bench')
    h0, hV = par.get('h0'), par.get('h_V')
    if not all(isinstance(v, (int, float)) and math.isfinite(v) for v in (h0, hV)):
        raise Refuse(2, 'bad_params')
    h0, hV = float(h0), float(hV)
    B = a.test_base if (synthetic and a.test_base) else max([d for d in cal if d <= BASE_ANCHOR], default='')
    if not synthetic and B[:7] != BASE_ANCHOR[:7]:
        raise Refuse(2, 'base_day_not_derivable')
    if B not in cal or E not in cal or not E > B:
        raise Refuse(4, 'window_not_in_calendar')
    days = [d for d in cal if B <= d <= E]
    S_DIR, B_DIR = Path(a.surge), Path(a.bench)
    files = dict(surge=S_DIR / 'nav.csv', b0050=B_DIR / 'b0050_nav.csv', bvol=B_DIR / 'bvol_nav.csv')
    if not synthetic:                                        # J1（D-235 ①）：來歷與起點
        env = json.loads((S_DIR / 'ENV.json').read_text(encoding='utf-8')); ov = json.loads((S_DIR / 'OVERRIDES.json').read_text(encoding='utf-8'))
        if env.get('entry_sha256') != ENTRY_SHA256:
            raise Refuse(3, 'entry_sha_not_registered')
        if not (ov.get('start') == B and ov.get('start_is_base_day') is True and ov.get('rev_mode') == 'snapshots' and ov.get('end') == E):
            raise Refuse(3, 'surge_run_params_mismatch', '進入點的起始日、止日或營收模式不是登記值')
        if not (benv.get('bench_sha256') == BENCH_SHA256 and benv.get('start') == B and benv.get('end') == E):
            raise Refuse(3, 'bench_run_params_mismatch', '對照序列的程式雜湊或起止日不是登記值')
        sl = [r for r in read_dicts(Path(a.forward) / 'SEALED_LOG.csv') if r['end_date'] == E and r['status'] in ('ok', 'ok_amended')] if (Path(a.forward) / 'SEALED_LOG.csv').is_file() else []
        asm = json.loads(Path(a.assembly).read_text(encoding='utf-8'))
        am_of = lambda r: [x for x in (r.get('amends') or '').split(' ') if x]
        sl_ok = bool(sl) and sl[0]['status'] == 'ok' and all(r['status'] == 'ok_amended' for r in sl[1:]) and all(set(am_of(p)) < set(am_of(q)) for p, q in zip(sl, sl[1:]))
        last = sl[-1] if sl else {}                          # D-247 B3：取評估日最後一列（ok 或其後追加的 ok_amended），前列的補列包須為其子集
        if not sl_ok or last.get('inputs_head_manifest_sha256') not in chain_shas or last['entry_sha256'] != ENTRY_SHA256 or last['nav_sha256'] != sha256_file(files['surge']) \
                or last['assembly_sha256'] != sha256_file(a.assembly) or am_of(last) != [f'{x[0]}@{x[1]}' for x in (asm.get('amends') or []) + (asm.get('ruleupd') or [])]:
            raise Refuse(3, 'surge_not_sealed', '判定序列或組裝紀錄的雜湊不等於 SEALED_LOG 評估日最後一列，或該日各列不是 ok 之後接 ok_amended、補列包逐列嚴格遞增')
        if asm.get('files', {}).get('calendar.csv') != sha256_file(a.calendar) or asm.get('end') != E:
            raise Refuse(3, 'calendar_not_from_assembly')
        if [list(x[:2]) for x in asm.get('amends') or []] != [x for x in amends if x[0][:10] <= E]:   # D-246 ①、AMEND 規格 6.4：期末重播須套用鏈上全部所屬日 ≤ E 的補列包
            raise Refuse(3, 'amend_not_applied', '組裝紀錄的補列包清單不等於封存鏈上所屬日 ≤ 評估日的全部補列包')
        if [list(x[:2]) for x in asm.get('ruleupd') or []] != ruleupds:    # AMEND 規格 v0.3 9.3：期末組裝（--final）須用鏈上全部 ruleupd，不得挑版本
            raise Refuse(3, 'ruleupd_not_applied', '組裝紀錄的 ruleupd 清單不等於封存鏈上全部 ruleupd（期末組裝須加 --final）')
        pl, dl = Path(a.forward) / 'AMEND_PENDING_LOG.csv', Path(a.forward) / 'DEADLINE_LOG.csv'   # D-248 N1：待補列結清與 C 類逾期由程式核（同 fwd_archive.pending_state）
        pst = {}
        for r in (read_dicts(pl) if pl.is_file() else []):
            if r['event'] == 'opened':
                pst[r['pending']] = (r['date'], 'open')
            elif pst.get(r['pending'], ('', ''))[1] == 'open':
                pst[r['pending']] = (pst[r['pending']][0], r['event'])
        if any(d <= E and st == 'open' for d, st in pst.values()):
            raise Refuse(3, 'amend_pending_open', '所屬日 ≤ 評估日仍有未結的待補列紀錄（AMEND_PENDING_LOG）：結清並追加 ok_amended 後再判定')
        if any(r['class'] == 'C' for r in (read_dicts(dl) if dl.is_file() else [])):
            raise Refuse(3, 'incomplete_close', 'DEADLINE_LOG 有 C 類逾期列（9.2(c) 資料中斷，本題以未完成結案）：不判定，報總監')
        brc = Path(a.forward) / 'receipts' / f'bench_{E}.json'         # K2（D-240）：MON 獨立重跑對照序列後的收件檔；只算檔案雜湊（讀入前）
        if not brc.is_file():
            raise Refuse(3, 'bench_receipt_missing', brc.name)
        br = json.loads(brc.read_text(encoding='utf-8'))
        if not (br.get('format') == 'GOV07C-RECEIPT-1' and br.get('kind') == 'bench' and br.get('date') == E and br.get('bench_sha256') == BENCH_SHA256
                and br.get('b0050_nav_sha256') == sha256_file(files['b0050']) and br.get('bvol_nav_sha256') == sha256_file(files['bvol'])
                and br.get('bench_env_sha256') == sha256_file(B_DIR / 'BENCH_ENV.json')):
            raise Refuse(3, 'bench_receipt_mismatch', '對照序列三檔雜湊與 MON 收件檔不符')
        ctx['bench_receipt'] = sha256_file(brc)
    incomplete = []                                         # D-239：以下到讀入淨值內容之前的檢查都不消耗正式判定
    rate_rev, rate_side = [], []
    if synthetic:
        rate_file, rate_months = a.rate_file, []
    else:
        rate_first, rate_months, rate_rev, rate_side = sealed_rates(a.forward, E[:7], bl.load_rate_monthly)
        if [list(x) for x in benv.get('rate_sources') or []] != rate_months:
            raise Refuse(3, 'rate_differs_from_bench', '對照序列與判定程式須用同一組逐月封存利率檔（D-238 ①）')
        rate_file = None
    IDX = pd.DatetimeIndex(days)
    need = sorted({str(p) for p in (pd.PeriodIndex(IDX[:-1], freq='M') - 1)})        # rf_daily 用到的月份：t−1 日所屬月的前一月
    if synthetic:
        rm = bl.load_rate_monthly(rate_file, bank=RATE_BANK)
    else:
        rm = pd.Series(list(rate_first.values()), index=pd.PeriodIndex(list(rate_first), freq='M'), dtype=float).sort_index()
        if not rate_first:
            incomplete.append('rate_file_missing')
    have = {str(p) for p in rm.index}
    miss = [m for m in need if m not in have]
    if miss:                                                 # D-235 ③：評估窗任一日 rf 缺值 → 未完成（不以沿用補值）
        incomplete.append(f'rf_missing_months:{",".join(miss[:6])}')
    tv = benv.get('tail_untraded_days')                      # fwd_bench 記的是尾端停牌日的日期清單
    if benv.get('window_A_end') != E or not isinstance(tv, list) or tv != days[len(days) - len(tv):] or len(tv) >= len(days) - 1 \
            or benv.get('window_B_end') != days[len(days) - 1 - len(tv)]:
        raise Refuse(4, 'tail_untraded_inconsistent', 'BENCH_ENV 的甲乙窗紀錄與評估日不符（讀入前）')
    if not synthetic:                                        # K1（D-240）：打開任何淨值檔之前先落盤「已開始讀入」列；寫不進去 → 拒絕（仍屬讀入前、不消耗）
        try:
            log_row(ctx['log'], [ctx['stamp'], 'formal', E, 'post_read', '', 'reading_started', ctx['me'], ''])
        except OSError as e:
            raise Refuse(2, 'judge_log_unwritable', f'{e!r:.120}')
    ctx['stage'] = 'post_read'                               # D-239：從這裡開始讀入淨值檔內容；之後任何結果（含未完成、拒絕、例外）都消耗唯一一次
    raw = {}
    for k, p in files.items():
        rows = read_rows(p)
        if not rows or ','.join(rows[0]) != HDR[k]:
            raise Refuse(4, 'header_mismatch', k)
        if any(len(r) != len(rows[0]) for r in rows[1:]):
            raise Refuse(4, 'row_width_mismatch', k)
        if [r[0] for r in rows[1:]] != days:                 # 第一列＝基期、最後一列＝評估日、逐日相同（J1(a)、3.9(b)）
            raise Refuse(4, 'dates_mismatch', k)
        raw[k] = rows[1:]
        bad = [r[0] for r in rows[1:] if num(r[1]) is None]
        if bad:
            incomplete.append(f'{k}_nav_not_numeric_or_nonpositive:{bad[0]}')
    if raw['surge'][0][1] != CAPITAL_TEXT:
        incomplete.append('surge_base_nav_not_capital')
    tr0 = [r[-1] for r in raw['b0050']]
    if tr0 != [r[-1] for r in raw['bvol']] or set(tr0) - {'0', '1'}:
        raise Refuse(4, 'e50_traded_differs')
    tail = len(tr0) - len(''.join(tr0).rstrip('0'))
    if tail != len(tv):
        raise Refuse(4, 'tail_untraded_inconsistent')
    E_B = days[len(days) - 1 - tail]
    if benv.get('window_B_end') != E_B:
        raise Refuse(4, 'window_B_end_inconsistent')
    out = dict(format='GOV07C-JUDGE-1', mode=ctx['mode'], base_day=B, eval_day=E, k=K_REGISTERED, alpha=ALPHA, h0=h0, h_V=hV, sigma_star=float(par['sigma_star']),
               tail_untraded_days=tail, window_B_end=E_B, judge_sha256=sha256_file(__file__), benchlib_sha256=BENCHLIB_SHA256, mtlib_sha256=MTLIB_SHA256,
               inputs={k: sha256_file(p) for k, p in files.items()} | dict(bench_env=sha256_file(B_DIR / 'BENCH_ENV.json'), params=hashlib.sha256(pb).hexdigest(),
                                                                         calendar=sha256_file(a.calendar), rate=sha256_file(rate_file) if rate_file else None),
               closures_from_chain=sorted(clo) if not synthetic else None, bench_receipt_sha256=ctx.get('bench_receipt'),
               rate_sources=rate_months, rate_revisions_disclosed=rate_rev, rate_revised_area=rate_side)
    if not synthetic:                                        # D-234 ⑩：評估日後 10 個交易日內
        dl = deadline_day(years, clo, E)
        out['deadline'] = dl or 'unchecked'
        if dl and now.date().isoformat() > dl:
            out['overdue'] = True
    else:
        out['deadline'] = 'not_applicable_synthetic'
    zk = z_k(K_REGISTERED); out['z_k'] = zk
    if incomplete:
        out['status'] = '未完成'; out['incomplete'] = incomplete
    else:
        rf_all, rate_last = bl.rf_daily(IDX, rm)
        nav = {k: np.array([float(r[1]) for r in raw[k]], dtype=float) for k in files}
        ret = lambda v: v[1:] / v[:-1] - 1.0
        R = dict(S=ret(nav['surge']), B0=ret(nav['b0050']), BV=ret(nav['bvol'])); rf = np.asarray(rf_all[1:], dtype=float)
        out['rate_last'] = rate_last
        n = len(days) - 1 - tail
        resA, okA = window_result(R, rf, h0, hV, zk, mt, bl)
        out['window_A'] = dict(end=E, T=len(days) - 1, passed=okA, series=resA)
        okB = True
        if tail:
            resB, okB = window_result({k: v[:n] for k, v in R.items()}, rf[:n], h0, hV, zk, mt, bl)
            out['window_B'] = dict(end=E_B, T=n, passed=okB, series=resB)
        else:
            out['window_B'] = dict(activated=False)
        result = '通過' if (okA and okB) else '不通過'
        out['result_computed'] = result
        out['status'] = '未完成' if out.get('overdue') else result
        if out.get('overdue'):
            out['incomplete'] = ['overdue']
        if a.k_center:
            zc = z_k(a.k_center); _, oa = window_result(R, rf, h0, hV, zc, mt, bl); ob = True
            if tail:
                _, ob = window_result({k: v[:n] for k, v in R.items()}, rf[:n], h0, hV, zc, mt, bl)
            out['center_k'] = dict(k=a.k_center, z_k=zc, result='通過' if (oa and ob) else '不通過')
        nav_rel = nav['surge'] / nav['surge'][0]
        out['section6'] = dict(A=section6(bl, R['S'], rf, days, B, nav_rel), bench01_judge='未實作（D-234 ⑧：登記前不實作）')
        if tail:
            out['section6']['B'] = section6(bl, R['S'][:n], rf[:n], days[:n + 1], B, nav_rel[:n + 1])
    rep = [f'模式：{"正式判定（formal）" if not synthetic else "合成資料測試（synthetic）——不是判定，不得引用"}']
    st = out['status']
    if synthetic:
        rep.append(f'第五節（合成資料；k＝{K_REGISTERED}，門檻 {zk:.7f}）：八項計算結果＝{st}。')
    else:
        rep.append(f'第五節（k＝{K_REGISTERED}，門檻 {zk:.7f}）：本題{st}。' + (f'（逾期執行；照算結果為「{out["result_computed"]}」，依 D-234 ⑩ 記未完成。）' if out.get('overdue') else ''))
    if out.get('incomplete') and st == '未完成' and not out.get('overdue'):
        rep[-1] += f'（未完成原因：{"；".join(out["incomplete"])}）'
    if st == '未完成' and not synthetic:
        rep[-1] += '依 D-238 ③，未完成即為最終結果、等同不通過；資料更正後也不重跑。'
    if tail and 'window_A' in out:
        rep[-1] += f'（評估日 0050 停牌 {tail} 日：甲 {"過" if out["window_A"]["passed"] else "不過"}、乙 {"過" if out["window_B"]["passed"] else "不過"}，兩者都過才算過。）'
    if 'section6' in out:
        s6 = '；'.join(f'{w}窗 ' + '、'.join(f'{k} {"達到" if v["met"] else "沒達到"}' for k, v in out['section6'][x]['gates'].items())
                      for x, w in (('A', '甲'), ('B', '乙')) if x in out['section6'])
        rep.append(f'第六節（另外報告，不進入通過）：{s6}；BENCH-01 judge() 不屬通過條件，另行描述（D-234 ⑧）。')
    if 'center_k' in out:
        rep.append(f'5.3a 並列：全中心一致 k＝{out["center_k"]["k"]}，門檻 {out["center_k"]["z_k"]:.7f}，計算結果 {out["center_k"]["result"]}。')
    TMP = OUT.with_name(OUT.name + '.tmp'); TMP.mkdir(parents=True)
    (TMP / 'JUDGE.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True, default=float) + '\n', encoding='utf-8')
    (TMP / 'REPORT.txt').write_text('\n'.join(rep) + '\n', encoding='utf-8')
    TMP.rename(OUT)
    return out


def log_row(path, row):
    """追加一列並確實落盤（flush＋fsync；新檔另 fsync 所在目錄）。寫不進去丟 OSError。"""
    p = Path(path); new = not p.exists()
    with open(p, 'a', encoding='utf-8', newline='') as fh:
        w = csv.writer(fh, lineterminator='\n')
        if new:
            w.writerow(LOG_COLS.split(','))
        w.writerow(row)
        fh.flush(); os.fsync(fh.fileno())
    if new:
        fd = os.open(str(p.parent), os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def log_safe(path, row):
    """結束時補記的結果列：寫不進去只警告（是否已消耗以「已開始讀入」列為準，K1）。"""
    try:
        log_row(path, row)
    except OSError as e:
        sys.stderr.write(f'JUDGE_LOG 寫不進結果列：{e!r:.200}\n')


def main():
    ap = argparse.ArgumentParser()
    for k in ('--surge', '--bench', '--params', '--calendar', '--out'):
        ap.add_argument(k, required=True)
    ap.add_argument('--forward'); ap.add_argument('--assembly'); ap.add_argument('--rate-file'); ap.add_argument('--ops-log')
    ap.add_argument('--k-center', type=int); ap.add_argument('--test-base'); ap.add_argument('--test-eval-date'); ap.add_argument('--test-now')
    a = ap.parse_args()
    utc = dt.datetime.now(dt.timezone.utc)
    now = utc.astimezone(dt.timezone(dt.timedelta(hours=8))).replace(tzinfo=None)    # 台北牆上時間
    if a.test_now:                                           # 只准合成模式（run 內檢查）；只能把時鐘往前撥
        now = min(now, dt.datetime.fromisoformat(a.test_now))
    stamp = utc.strftime('%Y-%m-%dT%H:%M:%SZ'); me = sha256_file(__file__)
    ctx = dict(mode='', E='', log=None, stage='pre_read', stamp=stamp, me=me)
    try:
        out = run(a, now, ctx)
        log_safe(ctx['log'], [stamp, out['mode'], out['eval_day'], ctx['stage'], 0, out['status'], me, ';'.join(out.get('incomplete', []))[:200]])
        print('judged', out['mode'], out['status'])
    except Refuse as e:
        if ctx['log']:
            log_safe(ctx['log'], [stamp, ctx['mode'], ctx['E'], ctx['stage'], e.code, 'refused', me, f'{e.name} {e.detail}'[:200]])
        print('error', e.code, e.name); sys.exit(e.code)
    except Exception as e:                                   # noqa: BLE001
        if ctx['log']:
            log_safe(ctx['log'], [stamp, ctx['mode'], ctx['E'], ctx['stage'], 9, 'exception', me, type(e).__name__])
        print('error', 9, 'exception', type(e).__name__); sys.stderr.write(f'{e!r:.400}\n'); sys.exit(9)


if __name__ == '__main__':
    main()
