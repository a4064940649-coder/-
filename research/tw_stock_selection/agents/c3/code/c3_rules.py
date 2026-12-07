#!/usr/bin/env python3
"""C3 VOL-TREND 程式（PREREG_DRAFT v3.6 第二節規則、2.8 凍結、6.1～6.3 判定；Stage 0(c)，D-035、D-037）。一律 python3 -I -B 執行。

只實作 PREREG 條文，不加任何規則；所有參數為下方常數（事前寫死）。
讀取範圍：benchmark/benchlib_v14.py（所鎖規則）、benchmark/benchlib.py（v1.5 附加底線，只在需要時載入）——兩者皆「讀檔位元組 → 核 PREREG 1.2 sha →
  由同一位元組 compile/exec」（G-C1）；同目錄 c3_simulate_slip.py 以絕對路徑載入（G-P2）。資料只經 benchlib_v14.Data（PREREG 1.1 三檔）載入；
  calendar_day_counts() 只讀 e50 的 date 欄與 trading_days.txt（核對日數，不讀價格）。
run_stage 的授權閘門另讀：agents/c3/PREREG_DRAFT.txt 第九節（code 與資料 sha）、governance/gov03_registry.py verify 與 trial_registry.csv（只讀；登記列核對）。
不讀 live_tracking、任何他題序列。p_adj、DSR、PBO 不在本程式計算（6.5、F-3：由 MON 以 mtlib 產生），由呼叫端傳入。
真實資料（benchlib 的 Data 物件）只能經 run_stage 執行 7 格（G-C1）；本檔測試只用合成資料。記憶體內替換函式等攻擊本程式防不住，
最終控制為 PREREG 2.8(e) 的 MON 獨立重跑。
"""
import os, sys, re, math, hashlib, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]                      # research/tw_stock_selection
BENCH = ROOT / 'benchmark'
PREREG_FILE = HERE.parent / 'PREREG_DRAFT.txt'
GOV_REGISTRY = ROOT / 'governance' / 'gov03_registry.py'

# ---------------------------------------------------------------- PREREG 1.2 所鎖檔（MON 執行前另以 sha256sum 核對並留證據，6.5）
LOCKED_SHA = {
    'benchlib_v14.py': '9a2ff4711210e306e74be022955cdf2d34504023cddbb43fefa2718f7cdaf900',
    'benchlib_v13.py': '2ec9a540648ac4fa8c2e93b5a304cb8b4d9032c77a7fe8697ec9a234e020a62c',
    'benchlib_v12.py': '83a95957ea1e83c7c0aeaef8e667a6295af49b076995ec9fdf0519ba0a85fd2e',
    'benchlib.py': '063fab08d449c3b2c93905f7997e8a32e6512e9248cb2074f0e1cb42b2ed71e9',
}


class C3Error(ValueError):
    pass


def _sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def _load_verified(name, path, sha=None):
    """讀檔位元組 →（給 sha 時）核 sha → 由同一位元組 compile/exec；不經 sys.path、不先執行後核對（G-C1、G-P2）。"""
    path = Path(path).resolve()
    src = path.read_bytes()
    if sha is not None and _sha_bytes(src) != sha:
        raise C3Error(f'{path.name} sha256 {_sha_bytes(src)} ≠ 所鎖 {sha}，停止')
    spec = importlib.util.spec_from_file_location(name, str(path))
    m = importlib.util.module_from_spec(spec)
    exec(compile(src, str(path), 'exec'), m.__dict__)
    return m


B14 = _load_verified('c3_benchlib_v14', BENCH / 'benchlib_v14.py', LOCKED_SHA['benchlib_v14.py'])
_B15 = None


def b15():
    """v1.5（benchmark/benchlib.py）；只在需要時載入（核 sha 後執行）。"""
    global _B15
    if _B15 is None:
        _B15 = _load_verified('c3_benchlib_v15', BENCH / 'benchlib.py', LOCKED_SHA['benchlib.py'])
    return _B15


_SLIP = _load_verified('c3_simulate_slip_mod', HERE / 'c3_simulate_slip.py')
simulate_slip, STRESS_SLIP = _SLIP.simulate_slip, _SLIP.STRESS_SLIP


# ---------------------------------------------------------------- 第二節規則參數（事前寫死）
SIGMA_C = 0.15          # 2.2 σ_c
L_VOL = 63              # 2.2
CAP = 1.0               # 2.2 上限
HALF = 0.5              # 2.5 HALF
T2_LOOKBACK = 12        # 2.4 TSMOM12
T1_LOOKBACK = 10        # 2.4 SMA10
LAG = 1                 # 2.6
CAPITAL = 1e7           # 2.6
COST_MULT = 1.0         # 2.6
STRESS_COST_MULT = 2.0  # 3.2 成本×2
CELLS = ('C3-M1', 'C3-M2', 'C3-M3', 'C3-M4', 'C3-V', 'C3-T2', 'C3-T1')
MAIN_CELLS = ('C3-M1', 'C3-M2', 'C3-M3', 'C3-M4')

# 各段（2.1、2.8(a)、第五節；B2：D 段 4,637 市場日，其中 0050 成交 4,632）
SEG = {
    'D': dict(base='2007-12-31', start='2008-01-02', end='2026-11-20', n_days=4637, n_traded=4632),
    'H': dict(base='2004-07-30', start='2004-08-02', end='2007-12-31', n_days=848),
    'F': dict(base='2007-12-31', start='2008-01-02', prefix_end='2026-11-20'),
}
H_TRAIN = ('2003-06-30', '2004-07-30')
D_TRAIN = ('2007-12-31', '2026-11-20')
H_PARTIAL_YEAR = 2004   # 6.2 H-b S3（B1）


# ================================================================ 2.3、2.4 月底與趨勢
def month_end_map(IDX):
    """{Period('M'): 該月最後一個市場交易日的位置}（2.3；含暖機月份）。"""
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    return {p: int(v) for p, v in s.groupby(IDX.to_period('M')).max().items()}


def _check_decision(IDX, me, d):
    m0 = IDX[d].to_period('M')
    if me.get(m0) != d:
        raise C3Error(f'判斷日 {IDX[d].date()} 不是該月最後一個市場交易日（只用 ≤d 資料，不得前視）')
    return m0


def trend_T2(IDX, C, rf, d, me=None):
    """T2（TSMOM12）：on ⇔ P(m0)／P(m−12)−1 ＞ ∏_{t∈(ME(m−12), d]}(1＋rf_t)−1（嚴格不等式）。資料不足即報錯。"""
    me = month_end_map(IDX) if me is None else me
    m0 = _check_decision(IDX, me, d)
    m12 = m0 - T2_LOOKBACK
    if m12 not in me:
        raise C3Error(f'T2 資料不足：{IDX[d].date()} 需 {m12} 月底收盤')
    p0, p12 = float(C[d]), float(C[me[m12]])
    rf_cum = float(np.prod(1.0 + np.asarray(rf, float)[me[m12] + 1:d + 1])) - 1.0
    return bool(p0 / p12 - 1.0 > rf_cum)


def trend_T1(IDX, C, d, me=None):
    """T1（SMA10）：on ⇔ P(m0) ＞ 平均{P(m−k), k＝0..9}（嚴格不等式）。資料不足即報錯。"""
    me = month_end_map(IDX) if me is None else me
    m0 = _check_decision(IDX, me, d)
    ps = []
    for k in range(T1_LOOKBACK):
        m = m0 - k
        if m not in me:
            raise C3Error(f'T1 資料不足：{IDX[d].date()} 需 {m} 月底收盤')
        ps.append(float(C[me[m]]))
    return bool(float(C[d]) > float(np.mean(ps)))


# ================================================================ 2.2、2.5 權重
def w_vol(sig_hat):
    """w_vol＝min(1.0, max(0, 0.15／σ̂))；σ̂ 非有限（或 ≤0）即報錯。運算式與 benchlib_v14.vol_target_weights 相同（逐位一致）。"""
    v = float(sig_hat)
    if not np.isfinite(v) or v <= 0:
        raise C3Error(f'σ̂ 非有限或非正（{v}）')
    return float(min(CAP, max(0.0, SIGMA_C / v)))


def cell_weight(cell, t2_on, t1_on, wv):
    """2.5 表。wv＝w_vol（C3-T2、C3-T1 不用，可為 None）。"""
    if cell == 'C3-M1':
        return wv if t2_on else 0.0
    if cell == 'C3-M2':
        return wv if t2_on else HALF * wv
    if cell == 'C3-M3':
        return wv if t1_on else 0.0
    if cell == 'C3-M4':
        return wv if t1_on else HALF * wv
    if cell == 'C3-V':
        return wv
    if cell == 'C3-T2':
        return 1.0 if t2_on else 0.0
    if cell == 'C3-T1':
        return 1.0 if t1_on else 0.0
    raise C3Error(f'未知格 {cell}（不得增刪，3.1）')


_USES = {'C3-M1': ('T2', 'V'), 'C3-M2': ('T2', 'V'), 'C3-M3': ('T1', 'V'), 'C3-M4': ('T1', 'V'),
         'C3-V': ('V',), 'C3-T2': ('T2',), 'C3-T1': ('T1',)}


def targets(D, cell):
    """{判斷日位置: w_d}；判斷日＝D.dec（基期 ∪ 其後各月最後交易日，同 B-VOL；benchlib_v14.Data）。"""
    if cell not in _USES:
        raise C3Error(f'未知格 {cell}')
    use = _USES[cell]
    vol = B14.realized_vol(D.IDX, D.e50, L_VOL) if 'V' in use else None
    me = month_end_map(D.IDX)
    out = {}
    for d in D.dec:
        d = int(d)
        t2 = trend_T2(D.IDX, D.C, D.rf, d, me) if 'T2' in use else None
        t1 = trend_T1(D.IDX, D.C, d, me) if 'T1' in use else None
        wv = w_vol(vol[d]) if 'V' in use else None
        out[d] = float(cell_weight(cell, t2, t1, wv))
    return out


# ================================================================ 2.6 執行與壓力版（3.2）
_STAGE = {'active': None}


def run_cell(D, cell, cost_mult=COST_MULT, slip=None):
    """r＝out['ret'].iloc[1:]（2.6）。slip＝None 用 benchlib_v14.simulate；給 slip 用逐位複製版 simulate_slip。
    D 為 benchlib 的 Data（真實資料）時，只能在 run_stage 授權後呼叫（G-C1）。"""
    if type(D).__name__ == 'Data' and not _STAGE['active']:
        raise C3Error('真實資料（benchlib Data）只能經 run_stage 執行（G-C1；8.1、8.2）')
    tg = targets(D, cell)
    if slip is None:
        out = B14.simulate(D.IDX, D.C, D.TRADED, D.rf, tg, lag=LAG, t0=D.t0, capital=CAPITAL, cost_mult=cost_mult)
    else:
        out = simulate_slip(D.IDX, D.C, D.TRADED, D.rf, tg, lag=LAG, t0=D.t0, capital=CAPITAL, cost_mult=cost_mult, slip=slip)
    return out['ret'].iloc[1:]


def run_all_cells(D):
    return {c: run_cell(D, c) for c in CELLS}


def run_stress_M1(D):
    """3.2：只跑 M1；成本×2（基準 1×）；滑價每邊＋0.2%（slip 0.003）。"""
    return {'cost_x2': run_cell(D, 'C3-M1', cost_mult=STRESS_COST_MULT),
            'slip_plus_0.2pct': run_cell(D, 'C3-M1', slip=STRESS_SLIP)}


# ================================================================ 2.7 引擎驗收、2.8 凍結
def engine_acceptance(D, r_V, sigma=SIGMA_C, tol=1e-12):
    """2.7：C3-V 日報酬須與 benchlib_v14.b_vol(D, 0.15)['ret'].iloc[1:] 逐日相同（≤1e-12）。回傳 (ok, 最大差)。"""
    b = B14.b_vol(D, sigma)['ret'].iloc[1:]
    if not r_V.index.equals(b.index):
        return False, float('inf')
    md = float(np.max(np.abs(r_V.to_numpy(float) - b.to_numpy(float)))) if len(b) else 0.0
    return bool(md <= tol), md


def series_sha256(r):
    """2.8(b)：benchlib.series_sha256（日期 int64 ns＋float64 值位元組）。"""
    return B14.series_sha256(r)


def segment_slice(r, start, end):
    return r[(r.index >= pd.Timestamp(start)) & (r.index <= pd.Timestamp(end))]


def prefix_check(r_F, sha_D, prefix_end=SEG['F']['prefix_end']):
    """2.8(c)：F 序列截至 2026-11-20 的前綴 series_sha256 須等於 Stage 1 凍結的 D 序列 sha。"""
    pre = r_F[r_F.index <= pd.Timestamp(prefix_end)]
    return bool(series_sha256(pre) == sha_D), series_sha256(pre)


def freeze_row(utc, seg, cell, r, code_sha, data_sha):
    """2.8(b) 凍結列（追加、不改舊列）：UTC、段、格、strategy_start、末日、筆數、sha256、code sha、資料 sha。"""
    return '\t'.join([utc, seg, cell, str(r.index[0].date()), str(r.index[-1].date()), str(len(r)), series_sha256(r), code_sha, data_sha])


# ================================================================ 4.1 σ*
def sigma_star(r, train_start, train_end, expected_days):
    """4.1(a)（C1）：σ*＝sigma_star_from_returns(...)[0]，且 [1] 須等於 expected_days（D 段 4,637）並 ≥504。"""
    s, n = B14.sigma_star_from_returns(r, train_start, train_end)
    if n != expected_days or n < 504:
        raise C3Error(f'σ* 訓練日數 {n} ≠ 預期 {expected_days} 或 <504')
    return float(s)


# ================================================================ 6.1 閘門 P0
def gate_from_values(m, sharpe_diff_bvol, sharpe_T2):
    """G1～G7 純邏輯（門檻照 6.1；≥／≤／＞ 照字面）。m＝benchlib_v14.metrics 輸出。"""
    g = dict(G1=m['cagr'] >= 0.06, G2=abs(m['mdd_monthend']) <= 0.20,
             G3=(m['n_loss_years'] <= 3 and m['worst_year'] >= -0.10), G4=m['pos12_share'] >= 0.80,
             G5=m['sharpe'] >= 0.8, G6=sharpe_diff_bvol > 0, G7=m['sharpe'] > sharpe_T2)
    g = {k: bool(v) for k, v in g.items()}
    g['P0'] = all(g.values())
    return g


def gate_P0(D, r_M1, r_T2, sigma_star_M1, base=SEG['D']['base']):
    """6.1：m＝metrics(r_M1, rf^D, base)；B-VOL(σ*_M1)＝b_vol(D, σ*_M1)['ret'].iloc[1:]；G6 用 compare(…, calendar＝IDX)['sharpe_ann_diff']。"""
    rf = pd.Series(D.rf, index=D.IDX).reindex(r_M1.index)
    m = B14.metrics(r_M1, rf, base)
    bv = B14.b_vol(D, sigma_star_M1)['ret'].iloc[1:]
    diff = B14.compare(r_M1, bv, rf, base, calendar=D.IDX)['sharpe_ann_diff']
    sT2 = B14.metrics(r_T2, rf, base)['sharpe']
    return gate_from_values(m, diff, sT2), m


# ================================================================ 6.2 H 段
def partial_first_year_adjust(r, m, year=H_PARTIAL_YEAR):
    """B1（6.2 H-b S3）：nav＝(1＋r).cumprod()（基期＝1）；n_loss_years_H＝m['n_loss_years']＋1[nav(該年最後市場交易日)＜1]；
    worst_year_H＝min(m['worst_year'], nav(該年最後市場交易日)−1)。回傳 (n_loss_years_H, worst_year_H, 部分年報酬)。"""
    nav = (1.0 + r.astype(float)).cumprod()
    py = nav[nav.index.year == year]
    if len(py) == 0:
        raise C3Error(f'{year} 年無資料')
    ret_py = float(py.iloc[-1]) - 1.0
    n = int(m['n_loss_years']) + int(float(py.iloc[-1]) < 1.0)
    w = ret_py if not np.isfinite(m['worst_year']) else float(min(m['worst_year'], ret_py))
    return n, w, ret_py


def s_floors(m, dsr_N, dsr_Nupper, n_loss_years=None, worst_year=None):
    """S1～S6（6.2 H-b、6.3 F-2 共用門檻）：S1 cagr ≥6%；S2 |mdd_monthend| ≤20%；S3 n_loss_years＝0 且 worst_year ≥−10%；S4 pos12_share ≥80%；
    S5 sharpe ≥0.8；S6 DSR（N 與 N_upper 兩口徑）≥0.95——DSR 由 MON 產出後傳入，缺值即不過。"""
    nl = m['n_loss_years'] if n_loss_years is None else n_loss_years
    wy = m['worst_year'] if worst_year is None else worst_year
    s6 = (dsr_N is not None and dsr_Nupper is not None and np.isfinite(dsr_N) and np.isfinite(dsr_Nupper)
          and dsr_N >= 0.95 and dsr_Nupper >= 0.95)
    s = dict(S1=m['cagr'] >= 0.06, S2=abs(m['mdd_monthend']) <= 0.20, S3=(nl == 0 and wy >= -0.10),
             S4=m['pos12_share'] >= 0.80, S5=m['sharpe'] >= 0.8, S6=s6)
    s = {k: bool(v) for k, v in s.items()}
    s['all'] = all(s.values())
    return s


def eval_H_b(r_H, rf_H, dsr_N, dsr_Nupper, base=SEG['H']['base']):
    m = B14.metrics(r_H, rf_H.reindex(r_H.index), base)
    n, w, ret_py = partial_first_year_adjust(r_H, m)
    s = s_floors(m, dsr_N, dsr_Nupper, n_loss_years=n, worst_year=w)
    s.update(n_loss_years_H=n, worst_year_H=w, ret_2004_partial=ret_py)
    return s


P_KEYS = ('BVOL', 'B0050', 'BVOL_REF')


def bonf4_ok(judge_out, variants):
    """第九節「4 選 1」：每個 variant、每個 X，min(1, 4·p_raw[X]) ≤0.05（p_raw 取自 judge 輸出 variants[v]['p_raw']）。"""
    bad = []
    for v in variants:
        pr = judge_out['variants'][v]['p_raw']
        for x in P_KEYS:
            p = float(pr[x])
            if not np.isfinite(p) or min(1.0, 4.0 * p) > 0.05:
                bad.append(f'{v}:{x}')
    return not bad, bad


H_VARIANTS = ('declared', 'ex_post')
F_VARIANTS = ('realized', 'realized_preoos')


def eval_H_a(j14, j15):
    """6.2 H-a：兩個 judge 都須「打贏」（v1.4：final 且 beat，declared、ex_post 皆打贏，含 v1.3、v1.2 底線；v1.5：final 且 beat，floors 皆 beat）；
    且兩個輸出的 p_raw 都滿足 4 選 1 條件（取嚴：兩份 MON 自跑輸出都核）。只能「暫定」即不打贏。違反任一 → H 段失敗。"""
    reasons = []
    for nm, j in (('v1.4', j14), ('v1.5', j15)):
        if set(j['variants']) != set(H_VARIANTS):
            reasons.append(f'{nm} variants＝{sorted(j["variants"])}（須 declared＋ex_post）')
            continue
        if not j.get('final') or j.get('beat') is not True:
            reasons.append(f'{nm} 未判打贏或只能暫定（final={j.get("final")}, beat={j.get("beat")}）')
        if not all(j['variants'][v].get('beat') for v in H_VARIANTS):
            reasons.append(f'{nm} 有 variant 未打贏')
        ok, bad = bonf4_ok(j, H_VARIANTS)
        if not ok:
            reasons.append(f'{nm} 4·p_raw＞0.05：{bad}')
    fl = j15.get('floors', {})
    for k in ('v1.4', 'v1.3', 'v1.2'):
        if not (fl.get(k) or {}).get('beat'):
            reasons.append(f'v1.5 底線 {k} 未打贏')
    fl14 = j14.get('floors', {})
    for k in ('v1.3', 'v1.2'):
        if not (fl14.get(k) or {}).get('beat'):
            reasons.append(f'v1.4 底線 {k} 未打贏')
    return not reasons, reasons


def judge_calls_H(r_H, sha_H, P_H, SRC_H, judge14=None, judge15=None):
    """2.8(d) H 段兩個 judge 呼叫（參數逐字照 PREREG）。judge14／judge15 可注入（測試用）。"""
    judge14 = judge14 or B14.judge
    judge15 = judge15 or b15().judge
    j14 = judge14(r_H, '2003-06-30', '2004-07-30', '2004-08-02', '2007-12-31', declared_sigma=0.15, p_adj=P_H,
                  with_sensitivity=True, data_ext=None)
    j15 = judge15(r_H, '2003-06-30', '2004-07-30', '2004-08-02', '2007-12-31', strategy_start='2004-08-02', strategy_sha256=sha_H,
                  declared_sigma=0.15, p_adj=P_H, p_adj_source=SRC_H, with_sensitivity=True, data_ext=None)
    return j14, j15


def judge_call_F(r_F, sha_F, F_start, F_end, P_F, SRC_F, MANIFEST_F, judge15=None):
    """2.8(d) F 段 judge 呼叫（v1.4 規則取 floors['v1.4']）。"""
    judge15 = judge15 or b15().judge
    return judge15(r_F, '2007-12-31', '2026-11-20', F_start, F_end, strategy_start='2008-01-02', strategy_sha256=sha_F,
                   declared_sigma=None, p_adj=P_F, p_adj_source=SRC_F, with_sensitivity=True, data_ext=MANIFEST_F)


# ================================================================ 6.3 F 段
def eval_F1(j15):
    reasons = []
    if set(j15['variants']) != set(F_VARIANTS):
        reasons.append(f'variants＝{sorted(j15["variants"])}（須 realized＋realized_preoos）')
    else:
        if not all(j15['variants'][v].get('beat') for v in F_VARIANTS):
            reasons.append('有 variant 未打贏')
    if j15.get('final') is not True or j15.get('beat') is not True or j15.get('verdict') != '打贏':
        reasons.append(f'final／verdict 非打贏（final={j15.get("final")}, verdict={j15.get("verdict")}）')
    for k in ('v1.4', 'v1.3', 'v1.2'):
        if not (j15.get('floors', {}).get(k) or {}).get('beat'):
            reasons.append(f'底線 {k} 未打贏')
    return not reasons, reasons


def eval_F2(r_F_win, rf_F, F_base, dsr_N, dsr_Nupper):
    """F-2：benchlib(v1.5).metrics(r_F 截 F 窗, rf^F, F 基準日)；S3 n_loss_years＝0（F 基期為年末，無首個部分年）。"""
    m = b15().metrics(r_F_win, rf_F.reindex(r_F_win.index), F_base)
    return s_floors(m, dsr_N, dsr_Nupper), m


def eval_F3(dsr_full, dsr_upper, pbo, j15):
    """F-3：DSR_full、DSR_upper ≥0.95（MON 產出）；PBO＜0.5（MON 以 4 主格 D 段 T＝4,637 計算）；4 選 1 條件（realized、realized_preoos）。"""
    reasons = []
    for nm, v in (('DSR_full', dsr_full), ('DSR_upper', dsr_upper)):
        if v is None or not np.isfinite(v) or v < 0.95:
            reasons.append(f'{nm}＝{v}（須 ≥0.95）')
    if pbo is None or not np.isfinite(pbo) or not pbo < 0.5:
        reasons.append(f'PBO＝{pbo}（須 <0.5）')
    ok, bad = bonf4_ok(j15, F_VARIANTS)
    if not ok:
        reasons.append(f'4·p_raw＞0.05：{bad}')
    return not reasons, reasons


def pbo_matrix(r_by_cell, expected_T=SEG['D']['n_days']):
    """F-3 PBO 輸入：M1～M4 四格 D 段日報酬（T＝4,637，停牌日照列）。PBO 本身由 MON 計算。"""
    df = pd.DataFrame({c: r_by_cell[c] for c in MAIN_CELLS})
    if len(df) != expected_T or df.isna().any().any():
        raise C3Error(f'PBO 輸入 T＝{len(df)}（須 {expected_T}）或含缺值')
    return df


def judge_call_F4(r_k, sha_k, F_start, F_end, MANIFEST_F, judge15=None):
    """F-4 (ii)（G-B1）：benchlib.judge(r_k^F，與 2.8(d) F 段相同窗與參數，strategy_sha256＝SHA_k，p_adj＝None)。"""
    judge15 = judge15 or b15().judge
    return judge15(r_k, '2007-12-31', '2026-11-20', F_start, F_end, strategy_start='2008-01-02', strategy_sha256=sha_k,
                   declared_sigma=None, p_adj=None, p_adj_source=None, with_sensitivity=True, data_ext=MANIFEST_F)


def judge_sharpe_diff(j):
    """F-4 (ii) 取值：variants['realized']['detail']['BVOL']['sharpe_ann_diff']（暫定與否不論）。"""
    return float(j['variants']['realized']['detail']['BVOL']['sharpe_ann_diff'])


def eval_F4(diffs_compare, diffs_judge, sharpe_M1, sharpe_T2, sharpe_V):
    """F-4（G-B1）：k∈{M2,M3,M4} 兩法都須 ＞0：(i) compare 式 sharpe_ann_diff；(ii) judge 式（judge_sharpe_diff）。兩組都須三格齊全；
    另 M1 sharpe ＞ C3-T2、C3-V。"""
    reasons = []
    for nm, dd in (('compare', diffs_compare), ('judge', diffs_judge)):
        dd = dd or {}
        for k in ('C3-M2', 'C3-M3', 'C3-M4'):
            v = dd.get(k)
            if v is None or not np.isfinite(v) or not v > 0:
                reasons.append(f'{nm}：{k} sharpe_ann_diff＝{v}（須 ＞0）')
    if not sharpe_M1 > sharpe_T2:
        reasons.append('M1 sharpe 未 ＞ C3-T2')
    if not sharpe_M1 > sharpe_V:
        reasons.append('M1 sharpe 未 ＞ C3-V')
    return not reasons, reasons


BRANCHES = ('S', 'H1', 'H2', 'L')
STRESS_KEYS = ('cost_x2', 'slip_plus_0.2pct')


def eval_F5(stress, j15):
    """F-5（G-B2）：分支與主要基準一律取自 F-1 的 j15['variants']['realized']（branch、primary）；分支 ∉ {S,H1,H2,L} 報錯。
    stress＝{'cost_x2': {'bench': 基準鍵, 'compare': benchlib.compare(壓力版, 主要基準, …) 輸出}, 'slip_plus_0.2pct': {…}}；
    基準鍵須＝primary，否則報錯。W2＝cond_cagr；W3 鍵依 benchlib_v14._REQ[branch][primary]（H1 → W3_strict＝cond_mdd_strict）。"""
    v = j15['variants']['realized']
    branch, primary = v.get('branch'), v.get('primary')
    if branch not in BRANCHES:
        raise C3Error(f'F-5：未知分支 {branch!r}（須 S／H1／H2／L）')
    if primary != B14._PRIMARY[branch]:
        raise C3Error(f'F-5：主要基準 {primary!r} 與分支 {branch} 不符')
    req = B14._REQ[branch][primary]
    w3 = [c for c in req if c.startswith('W3')]
    if 'W2' not in req or len(w3) != 1:
        raise C3Error(f'F-5：分支 {branch} 主要基準要求 {req} 無 W2／W3')
    w3k = B14._COND[w3[0]]
    if set(stress) != set(STRESS_KEYS):
        raise C3Error(f'F-5：壓力版須恰為 {STRESS_KEYS}，收到 {sorted(stress)}')
    reasons = []
    for k in STRESS_KEYS:
        if stress[k].get('bench') != primary:
            raise C3Error(f'F-5：{k} 的比較基準 {stress[k].get("bench")!r} ≠ 主要基準 {primary}')
        c = stress[k]['compare']
        if not c['cond_cagr']:
            reasons.append(f'{k} W2 不成立')
        if not c[w3k]:
            reasons.append(f'{k} {w3[0]} 不成立')
    return not reasons, dict(branch=branch, primary=primary, w3=w3[0], reasons=reasons)


def final_verdict(p0, h_failed, f_results):
    """6.3 最終：P0 ∧（H 段未失敗）∧ F-1～F-5 → C3 通過。"""
    if not p0:
        return '不通過（D 段閘門）'
    if h_failed:
        return '不通過（H 段失敗）'
    if not all(f_results.get(k) for k in ('F-1', 'F-2', 'F-3', 'F-4', 'F-5')):
        return 'C3 不通過'
    return 'C3 通過'


# ================================================================ 日數核對（只讀日期欄與日曆，不讀價格）
def calendar_day_counts():
    """以 benchlib_v14 相同的日曆規則（2015-01-05 前＝e50 日期；其後＝trading_days.txt 至 e50 末日）計數；只讀 e50 的 date 欄。"""
    e = pd.DatetimeIndex(pd.read_csv(B14.E50_FILE, usecols=['date'], parse_dates=['date'])['date'])
    td = pd.DatetimeIndex(pd.read_csv(B14.TD_FILE, header=None)[0].astype(str).str.strip().pipe(pd.to_datetime))
    end = e.max()
    IDX = e[e < B14.TD_START].union(td[(td >= B14.TD_START) & (td <= end)])
    me = month_end_map(IDX)
    cnt = lambda a, b: int(((IDX > pd.Timestamp(a)) & (IDX <= pd.Timestamp(b))).sum())
    traded = lambda a, b: int(((e > pd.Timestamp(a)) & (e <= pd.Timestamp(b))).sum())
    halts = IDX[(IDX > pd.Timestamp('2007-12-31')) & (IDX <= pd.Timestamp('2026-11-20'))].difference(e)
    return dict(D=cnt('2007-12-31', '2026-11-20'), D_traded=traded('2007-12-31', '2026-11-20'),
                H=cnt('2004-07-30', '2007-12-31'), D_halts=[str(x.date()) for x in halts],
                base_D_is_ME=int(np.searchsorted(IDX.values, np.datetime64('2007-12-31'))) in me.values(),
                base_H_is_ME=int(np.searchsorted(IDX.values, np.datetime64('2004-07-30'))) in me.values(),
                first_date=str(IDX[0].date()), last_date=str(IDX[-1].date()))


def file_sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def verify_locked_sha():
    """PREREG 1.2(c) 輔助：回傳 {檔: (實測, 預期, 相符)}。MON 仍須另以 sha256sum 核對並留證據（6.5）。"""
    return {k: (file_sha256(BENCH / k), v, file_sha256(BENCH / k) == v) for k, v in LOCKED_SHA.items()}


# ================================================================ 真實資料執行（須授權；測試不呼叫）
SEC9_FILES = {'c3_rules.py': lambda: HERE / 'c3_rules.py', 'c3_simulate_slip.py': lambda: HERE / 'c3_simulate_slip.py',
              'e50_spliced': lambda: B14.E50_FILE, 'trading_days': lambda: B14.TD_FILE, 'A13Rate': lambda: B14.RATE_FILE}


def prereg_sec9_sha(text=None):
    """自 PREREG 第九節（「九、定版時才填的欄位」至「附錄 B」）讀 <鍵>＝<64 位 hex>；未填者為 None。"""
    text = PREREG_FILE.read_text(encoding='utf-8') if text is None else text
    i = text.index('九、定版時才填的欄位'); j = text.index('附錄 B：', i)
    sec = text[i:j]
    out = {}
    for k in SEC9_FILES:
        m = re.findall(re.escape(k) + r'＝([0-9a-f]{64})', sec)
        out[k] = m[0] if len(m) == 1 else None
    return out


def ledger_check(seg, row_id):
    """G-C1 (1)：gov03_registry.verify() 通過，且帳本有 序＝row_id 的列、其題目代號以 'C3-<段>' 開頭。只讀。"""
    G = _load_verified('c3_gov03_registry_ro', GOV_REGISTRY)
    G.verify()
    _, rows = G.last_row()
    hit = [r for r in rows if r['序'].strip() == str(row_id)]
    if len(hit) != 1:
        raise C3Error(f'帳本無 序＝{row_id} 的登記列')
    if not hit[0]['題目代號'].startswith(f'C3-{seg}'):
        raise C3Error(f'序 {row_id} 的題目代號 {hit[0]["題目代號"]!r} 不是 C3-{seg} 段登記列')
    return hit[0]


def _require_authorized(seg, ledger=None, sec9_text=None):
    """G-C1：(1) 授權字串 C3_STAGE_AUTHORIZED＝'<段>:<登記列序>'，該列存在於帳本且 verify 通過；(2) benchlib 所鎖 sha；
    (3) c3_rules.py、c3_simulate_slip.py 與三資料檔 sha＝PREREG 第九節值（第九節未填即不得執行）。"""
    tag = os.environ.get('C3_STAGE_AUTHORIZED', '')
    m = re.fullmatch(rf'{seg}:(\d+)', tag)
    if not m:
        raise C3Error(f'Stage {seg} 未授權：須 PREREG 定版、{seg} 段登記列入帳、MON 核對錨點後，'
                      f'以 C3_STAGE_AUTHORIZED="{seg}:<登記列序>" 執行（8.1、8.2）')
    (ledger or ledger_check)(seg, int(m.group(1)))
    bad = [k for k, (a, e, ok) in verify_locked_sha().items() if not ok]
    if bad:
        raise C3Error(f'所鎖 benchlib sha 不符：{bad}（1.2(c)，停止）')
    want = prereg_sec9_sha(sec9_text)
    for k, f in SEC9_FILES.items():
        if want[k] is None:
            raise C3Error(f'PREREG 第九節 {k} sha 未填（MON 核後填入前不得執行）')
        got = file_sha256(f())
        if got != want[k]:
            raise C3Error(f'{k} sha256 {got} ≠ 第九節 {want[k]}，停止')


def run_stage(seg, _ledger=None, _sec9_text=None):
    """Stage 1（D）／Stage 2（H）：只產生 7 格（H 另 2 壓力版）扣成本日報酬，供 2.8(b) 凍結；不計算任何指標（凍結並經 MON 收件後才可計算）。
    F 段執行程式依 PREREG 1.3、8.2 另經 MON 審並記 sha（2027-01 F 段登記前），不在本函式。_ledger／_sec9_text 只供測試注入。"""
    if seg not in ('D', 'H'):
        raise C3Error('run_stage 只處理 D、H；F 段執行程式另經 MON 審（G-C2）')
    _require_authorized(seg, _ledger, _sec9_text)
    cfg = SEG[seg]
    _STAGE['active'] = seg
    try:
        D = B14.Data(cfg['base'])
        rets = {c: segment_slice(run_cell(D, c), cfg['start'], cfg['end']) for c in CELLS}
        if seg == 'H':
            rets.update({f'C3-M1|{k}': segment_slice(v, cfg['start'], cfg['end']) for k, v in run_stress_M1(D).items()})
    finally:
        _STAGE['active'] = None
    n_cal = calendar_day_counts()[seg]
    for k, r in rets.items():
        if (len(r) != cfg['n_days'] or len(r) != n_cal or str(r.index[0].date()) != cfg['start']
                or str(r.index[-1].date()) != cfg['end']):
            raise C3Error(f'{k}：筆數 {len(r)}／首日 {r.index[0].date()}／末日 {r.index[-1].date()} 與 PREREG 或日曆（{n_cal}）不符')
    return rets
