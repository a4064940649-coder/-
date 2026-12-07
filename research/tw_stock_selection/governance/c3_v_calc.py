#!/usr/bin/env python3
"""C3 PREREG 第九節 V_F、V_H 計算（GOV；D-029 (g)、D-030；C3_PREREG_PARAMS 第二節；MT_SPEC v1.3 2.3；mtlib）。

用法：cd governance && python3 -I -B c3_v_calc.py   → 輸出 governance/C3_V_VALUES.txt（決定性；不含時間戳）

規則（D-030 裁定的「取較嚴」：所有可行讀法都算，V_F＝max(年化 0.25, 全部估值)）
- V_H：H 窗 2004-08-02～2007-12-31 只採完整覆蓋的已保存序列；本程式逐檔核對起點，可用條數＜30 時 V_H＝max(0.25, 可估口徑)。
- V_F：代理窗 W1 2008-01-02～2026-11-20、W2 2022-11-21～2026-11-20；讀法＝
    覆蓋 {完整, ≥98%, min_obs 24} × 成員 {(i) 策略報酬欄, (ii) 全部報酬類欄} × 頻率組 {日, 月, 日＋月合併} ×
    口徑 {V_abs, V_IR0050, V_IRBVOL_d, V_IRBVOL_dt}；V_IRBVOL＝max(d, d̃)。
    日頻年化＝每期 SR 變異×252；月頻年化＝月 SR 變異×12；合併組＝各試驗年化 SR（日×√252、月×√12）的樣本變異。
- V_fam（F07）：F07 已保存序列只有 1 條部分序列（<2 條不可估）→ 依 PARAMS 2.2(c) 以年化 0.25 代入。
- 近似 B-VOL（MT 4.4b，D-030）：σ_k＝代理窗內該試驗對數報酬標準差×√(期數/年)，取 BENCH-01 網格 BVOL03～BVOL30 最近一格；
  d＝r−b；d̃＝(r−rf)−h·(b−rf)，h＝σ_k／同期同觀測日該格對數波動。rf、B0050、BVOL 一律取 benchmark/out/review/bvol_grid_daily.csv.gz。
  月頻（o5 訊號窗）以日網格在窗內複利；S78、S81、S85 只有對 0050 月超額，V_abs、V_IRBVOL 標「不可估」。
- 排除（D-030）：S77、CORR-D018-W12_PRE_HOLIDAY_0050（非序列）；NEW-10（基準）；NEW-06、NEW-06-POST、NEW-06R（MIX-07 隔離，整檔不讀）；
  任何 C3、MIX-07、live_tracking、o_forward_infra_live、mix05/forward 路徑（程式先過濾，命中即拒絕）。S103 只用 nav| 鍵。
- 成員 (i) 策略報酬欄：去基準欄（0050、E50、e50、e0050、r_0050、CASH、pool_ew、poolEW）、成本壓力版（名稱記號 x<數字>、zero、ZERO、STRESS、stress、
  gross、GROSS）、資金規模路徑重複（「<規則>|<金額>萬|<位移>」只留檔內第一條）、窗內逐位元相同序列（含凍結／現行並列）只留第一條。
  成員 (ii) 全部報酬類欄：所有報酬／淨值欄（含基準欄）；只去部位與訊號欄（名稱為 w，或含 frac、pos_、hedge、eff_stock、sigma_hat、invested、
  state、regime、F_NTbn、target）、數值型態非報酬者（非「全正且首值 >0.5 的淨值」、亦非「有負值、|中位數|<0.05、|最大|<1 的日報酬」），及 S103 非 nav 鍵。
  兩版的非報酬欄逐一列在輸出檔第五節。
- 窗內原始報酬標準差為 0 的序列（恆定，例如停用後恆為 0）不估 SR，同 mtlib.var_sr_from_trials 的 std>0 條件；條數列於輸出檔第四節。
- 帳本只讀前 338 行（D-028 帳尾；前綴 sha 須等於 FREEZE 錨點），之後追加列不影響本程式輸出。
- 不讀任何 C3 或 MIX-07 序列；不產生 p 值；不寫任何其他檔案。隨機種子 20261207（本程式無隨機步驟，僅依 PARAMS 固定）。
"""
from __future__ import annotations
import csv, hashlib, io, math, re, sys
from pathlib import Path
import numpy as np
import pandas as pd
from scipy import optimize

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
AG = ROOT / 'agents'
sys.path.insert(0, str(HERE))
import mtlib as M  # noqa: E402

SEED = 20261207
np.random.seed(SEED)
OUT = HERE / 'C3_V_VALUES.txt'
REG = HERE / 'trial_registry.csv'
REG_LINES = 338
REG_PREFIX_SHA = '3c965c5b8a03f0aace42b5360b878321c330ff776bb72d6c470be083d8ea7131'
O5_MEMBERS_SHA = 'abe0d2b671f5fabb1d830914c2ebf4291ce1efcb327f17fb62f581ad26e77435'
GRID = ROOT / 'benchmark/out/review/bvol_grid_daily.csv.gz'
O5 = AG / 'o_main_spa_breaks/data'
V_FLOOR_A = 0.25
WIN_H = ('2004-08-02', '2007-12-31')
WINS = {'W1': ('2008-01-02', '2026-11-20'), 'W2': ('2022-11-21', '2026-11-20')}
COVS = ['完整', '≥98%', 'min_obs24']
MEMS = ['(i)策略報酬欄', '(ii)全部報酬類欄']
MEAS = ['V_abs', 'V_IR0050', 'V_IRBVOL_d', 'V_IRBVOL_dt']
EXCL_IDS = {'S77': '非序列（訓練／驗證摘要）', 'CORR-D018-W12_PRE_HOLIDAY_0050': '非序列（results.json）', 'NEW-10': '基準（D-030）',
            'NEW-06': 'MIX-07 隔離（D-030）', 'NEW-06-POST': 'MIX-07 隔離（D-030）', 'NEW-06R': 'MIX-07 隔離（D-030）'}
FORBID = ['live_tracking', 'o_forward_infra_live', 'mix05/forward', '/c3/', 'mix07', 'mix_07', 'MIX-07']
MONTHLY_EXCESS = {'s78_full_period_consistent_rule/grid_monthly_excess.csv.gz', 's81_breadth_fill_hold/train_monthly_excess.csv.gz',
                  's85_two_strategy_blend/monthly_excess.csv'}
BENCH_COLS = {'0050', 'E50', 'e50', 'e0050', 'r_0050', 'CASH', 'pool_ew', 'poolEW'}
POS_COLS = {'w', 'hedge', 'pos_open', 'target', 'F_NTbn', 'state'}
POS_PAT = re.compile(r'(frac|pos_|hedge|eff_stock|sigma_hat|invested|state|regime|F_NTbn|target)')
NONRET: list = []
ZERO_VAR: list = []


def is_pos_col(c):
    return c in POS_COLS or bool(POS_PAT.search(c))
COST_TOK = re.compile(r'^(x\d+(\.\d+)?|zero|ZERO|STRESS|stress|gross|GROSS)$')
CAP_PATH = re.compile(r'^(.*)\|\d+萬\|[+\-]?\d+$')
REQ_T = {'H': 848, 'F': 980}
N_POINTS = [('現行帳尾（第 338 行，D-028）', 6341, 11734), ('D 段登記後（示意）', 6348, 11743),
            ('H 段登記後（示意）', 6357, 11754), ('F 段登記後（示意）', 6366, 11765)]

INPUTS: dict[str, str] = {}


def sha_file(p: Path) -> str:
    h = hashlib.sha256(p.read_bytes()).hexdigest()
    INPUTS[str(p.relative_to(ROOT))] = h
    return h


def guard(p: Path):
    s = str(p)
    if any(k in s for k in FORBID):
        raise SystemExit(f'拒絕：禁區或隔離路徑 {s}')


def registry_rows():
    raw = REG.read_bytes().splitlines(keepends=True)[:REG_LINES]
    h = hashlib.sha256(b''.join(raw)).hexdigest()
    if len(raw) != REG_LINES or h != REG_PREFIX_SHA:
        raise SystemExit('拒絕：trial_registry 前 338 行與 FREEZE 錨點不符')
    INPUTS[f'governance/trial_registry.csv[行1-{REG_LINES}]'] = h
    return list(csv.DictReader(io.StringIO(b''.join(raw).decode('utf8'))))


def is_cost_variant(name):
    return any(COST_TOK.match(t) for t in re.split(r'[|_#\s]', name) if t)


# ------------------------------------------------------------ 讀檔
def load_daily(rel):
    p = AG / rel; guard(p); sha_file(p)
    if p.suffix == '.npz':
        z = np.load(p, allow_pickle=False)
        idx = pd.to_datetime(z['dates'])
        d = pd.DataFrame({k: z[k] for k in z.files if k.startswith('nav|')}, index=idx)
    elif p.suffix == '.parquet':
        d = pd.read_parquet(p)
    else:
        d = pd.read_csv(p); d = d.set_index(d.columns[0])
    d.index = pd.to_datetime(d.index)
    d = d[~d.index.duplicated()].sort_index()
    out = {}
    for c in d.columns:
        c = str(c)
        if is_pos_col(c):
            NONRET.append((rel, c, '部位／訊號欄（名稱）')); continue
        s = pd.to_numeric(d[c], errors='coerce')
        v = s.dropna()
        if len(v) == 0:
            NONRET.append((rel, c, '無數值')); continue
        if (v > 0).all() and v.iloc[0] > 0.5:                       # 淨值欄（全正、首值 >0.5）→ 日報酬（自身日期）
            r = v.pct_change(fill_method=None).iloc[1:]
        elif (v < 0).any() and abs(v.median()) < 0.05 and v.abs().max() < 1:   # 已是日報酬
            r = v
        else:
            NONRET.append((rel, c, '非報酬（數值型態）')); continue
        out[c] = r
    return out


def load_monthly_excess(rel):
    p = AG / rel; guard(p); sha_file(p)
    d = pd.read_csv(p); d = d.set_index(d.columns[0])
    d.index = pd.PeriodIndex(d.index.astype(str), freq='M')
    out = {}
    for c in d.columns:
        c = str(c)
        if is_pos_col(c):
            NONRET.append((rel, c, '部位／訊號欄（名稱）')); continue
        out[c] = pd.to_numeric(d[c], errors='coerce')
    return out


# ------------------------------------------------------------ 計算工具
def sr_vec(X):
    """X：T×K（可含 NaN）→ 每欄每期 SR（ddof 1）。"""
    m = np.nanmean(X, axis=0); s = np.nanstd(X, axis=0, ddof=1)
    with np.errstate(invalid='ignore', divide='ignore'):
        return m / s


def var_ann(srs, ppy):
    srs = np.asarray(srs, float); srs = srs[np.isfinite(srs)]
    return (float(np.var(srs, ddof=1) * ppy) if len(srs) >= 2 else float('nan')), int(len(srs))


def nearest_grid(sig, levels):
    return np.argmin(np.abs(levels[None, :] - np.asarray(sig)[:, None]), axis=1)


def irbvol(R, rfv, G, levels, ppy):
    """R：T×K 報酬（NaN 為無觀測）；rfv：T；G：T×L 網格報酬。回傳 (SR_d, SR_dt)。σ、h 皆以該欄有觀測日計。"""
    T, K = R.shape
    lr = np.log1p(R)
    sig = np.nanstd(lr, axis=0, ddof=1) * math.sqrt(ppy)
    gi = nearest_grid(sig, levels)
    srd = np.full(K, np.nan); srt = np.full(K, np.nan)
    lG = np.log1p(G)
    for j in np.unique(gi):
        cols = np.where(gi == j)[0]
        b = G[:, j][:, None]; mask = np.isfinite(R[:, cols])
        Rb = np.where(mask, b, np.nan)
        D = R[:, cols] - Rb
        srd[cols] = sr_vec(D)
        sb = np.nanstd(np.where(mask, lG[:, j][:, None], np.nan), axis=0, ddof=1) * math.sqrt(ppy)
        h = sig[cols] / sb
        Dt = (R[:, cols] - rfv[:, None]) - h[None, :] * (Rb - rfv[:, None])
        srt[cols] = sr_vec(Dt)
    return srd, srt


def dedupe(df):
    """窗內逐位元相同的欄只留第一條。"""
    seen, keep = set(), []
    for c in df.columns:
        a = df[c].to_numpy(dtype=float)
        h = hashlib.sha256(np.where(np.isnan(a), np.inf, a).tobytes()).hexdigest()
        if h not in seen:
            seen.add(h); keep.append(c)
    return df[keep]


def strategy_filter(names_by_file):
    """成員 (i) 的名稱規則（逐位元去重在窗內另做）。輸入 {file: [col]}，回傳保留的 key 集合。"""
    keep = set()
    for f, cols in names_by_file.items():
        seen_base = set()
        for c in cols:
            if c in BENCH_COLS or is_cost_variant(c):
                continue
            m = CAP_PATH.match(c)
            if m:
                if m.group(1) in seen_base:
                    continue
                seen_base.add(m.group(1))
            keep.add(f'{f}::{c}')
    return keep


# ------------------------------------------------------------ 主程式
def main():
    prog_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    rows = registry_rows()
    mt_sha = sha_file(HERE / 'mtlib.py'); sha_file(HERE / 'C3_PREREG_PARAMS.txt'); sha_file(HERE / 'MULTIPLE_TESTING_SPEC.txt')
    grid = pd.read_csv(GRID, parse_dates=['date']).set_index('date'); sha_file(GRID)
    gcols = [c for c in grid.columns if re.fullmatch(r'BVOL\d\d', c)]
    levels = np.array([int(c[4:]) / 100 for c in gcols])
    cal = grid.index

    # ---- 序列檔清單
    used, excluded, files = [], [], {}
    for x in rows:
        cov = x['序列覆蓋']
        if not (cov.startswith('完整') or cov.startswith('部分')):
            continue
        rid, f = x['題目代號'], x['序列檔'].strip()
        if rid in EXCL_IDS:
            excluded.append((x['序'], rid, f, EXCL_IDS[rid])); continue
        guard(AG / f)
        if 'family_excess' in f:
            files.setdefault('o5', []).append(rid); continue
        files.setdefault(f, []).append(rid)
    o5_ids = files.pop('o5')

    daily, mexcess, names_by_file, starts = {}, {}, {}, {}
    for f in sorted(files):
        if f in MONTHLY_EXCESS:
            cols = load_monthly_excess(f)
            names_by_file[f] = list(cols)
            for c, s in cols.items():
                mexcess[f'{f}::{c}'] = s
            starts[f] = str(min(s.dropna().index.min() for s in cols.values()))
        else:
            cols = load_daily(f)
            names_by_file[f] = list(cols)
            for c, s in cols.items():
                daily[f'{f}::{c}'] = s
            starts[f] = str(min(s.index.min() for s in cols.values()).date())
        used.append((','.join(files[f]), f, len(cols)))

    # o5：family_excess（對 0050，6,872）＋ family_ret（原始，1,800）；窗＝(t_i, t_{i+1}]，以 bench.r0050 逐窗核對對齊
    if hashlib.sha256((O5 / 'family_members.csv').read_bytes()).hexdigest() != O5_MEMBERS_SHA:
        raise SystemExit('拒絕：o5 族群檔 sha 不符凍結值')
    sha_file(O5 / 'family_members.csv')
    fe = pd.read_parquet(O5 / 'family_excess.parquet'); sha_file(O5 / 'family_excess.parquet')
    fr = pd.read_parquet(O5 / 'family_ret.parquet'); sha_file(O5 / 'family_ret.parquet')
    bench = pd.read_parquet(O5 / 'bench.parquet'); sha_file(O5 / 'bench.parquet')
    starts['o5 family_excess'] = str(fe.index.min().date())
    o5_start = list(fe.index)
    o5_end = []
    gb = grid['B0050']
    for i, t in enumerate(o5_start):
        if i + 1 < len(o5_start):
            o5_end.append(o5_start[i + 1]); continue
        # 末窗終點：40 個交易日內使複利 B0050 最接近 bench.r0050 的交易日（誤差須 <1e-3）；找不到則該窗不用
        errs = [(abs((1 + gb[(cal > t) & (cal <= d)]).prod() - 1 - bench['r0050'].iloc[i]), d) for d in cal[cal > t][:40]]
        e_best, d_best = min(errs) if errs else (1.0, pd.NaT)
        o5_end.append(d_best if e_best < 1e-3 else pd.NaT)
    o5_end = pd.DatetimeIndex(o5_end)
    chk = []
    for i, (a, b) in enumerate(zip(o5_start, o5_end)):
        if a >= cal[0] and not pd.isna(b):
            chk.append(abs((1 + gb[(cal > a) & (cal <= b)]).prod() - 1 - bench['r0050'].iloc[i]))
    chk = np.array(chk); o5_align_err = float(chk.max()); o5_align_med = float(np.median(chk)); o5_align_n = int((chk > 1e-5).sum())
    if o5_align_med > 1e-6 or o5_align_err > 0.01 or o5_align_n > 0.02 * len(chk):   # 個別窗差異屬 0050 資料版本（股利還原）差
        raise SystemExit(f'拒絕：o5 窗對齊核對失敗（中位 {o5_align_med}、最大 {o5_align_err}、>1e-5 窗數 {o5_align_n}）')

    lines = []
    P = lines.append
    results = []   # (窗, 覆蓋, 成員, 頻率組, 口徑, 值, 條數)

    # ---- H 窗覆蓋核對
    h0 = pd.Timestamp(WIN_H[0])
    h_cover = []
    for f in sorted(starts):
        h_cover.append((f, starts[f], '是' if pd.Timestamp(starts[f]) <= h0 else '否'))
    nH = sum(1 for _, _, ok in h_cover if ok == '是')

    strat_keep = strategy_filter(names_by_file)
    o5_keep_i = set(fe.columns)          # o5 已由 o5 去重；(i) 另做窗內逐位元去重

    for wn, (a, b) in WINS.items():
        a_, b_ = pd.Timestamp(a), pd.Timestamp(b)
        wcal = cal[(cal >= a_) & (cal <= b_)]; T = len(wcal)
        Dm = pd.DataFrame({k: s.reindex(wcal) for k, s in daily.items()})
        dropped = sum(int(((s.index >= a_) & (s.index <= b_)).sum()) - int(s.reindex(wcal).notna().sum()) for s in daily.values())
        rfw = grid['rf'].reindex(wcal).to_numpy(); b50 = grid['B0050'].reindex(wcal).to_numpy()
        Gw = grid[gcols].reindex(wcal).to_numpy()
        # 月頻：o5 訊號窗（完全落在代理窗內者）
        sel = [i for i, (s, e) in enumerate(zip(o5_start, o5_end))
               if not pd.isna(e) and s >= a_ - pd.Timedelta(days=0) and cal[cal > s][0] >= a_ and e <= b_]
        o5_days = sum(int(((cal > o5_start[i]) & (cal <= o5_end[i])).sum()) for i in sel)
        FE = fe.iloc[sel]; FR = fr.iloc[sel]
        rf_m = np.array([(1 + grid['rf'][(cal > o5_start[i]) & (cal <= o5_end[i])]).prod() - 1 for i in sel])
        Gm = np.array([(1 + grid[gcols][(cal > o5_start[i]) & (cal <= o5_end[i])]).prod().to_numpy() - 1 for i in sel])
        # 月頻：S78、S81、S85 曆月（該月全部交易日落在窗內者）
        per = wcal.to_period('M')
        months = [m for m in pd.PeriodIndex(sorted(set(per)), freq='M')
                  if (cal[cal.to_period('M') == m] >= a_).all() and (cal[cal.to_period('M') == m] <= b_).all()]
        mdays = {m: int((cal.to_period('M') == m).sum()) for m in months}
        ME = pd.DataFrame({k: s.reindex(pd.PeriodIndex(months, freq='M')) for k, s in mexcess.items()})
        P(f'[{wn}] {a}～{b}：網格交易日 T＝{T}；o5 完整落窗訊號窗 {len(sel)} 個（{o5_days} 交易日）；曆月 {len(months)} 個；'
          f'日頻序列在窗內但不在網格日曆的觀測 {dropped} 筆（不用）')

        for cov in COVS:
            # 每欄覆蓋判定
            nd = Dm.notna().sum()
            if cov == '完整':
                kd = nd == T
            elif cov == '≥98%':
                kd = nd >= 0.98 * T
            else:
                kd = nd >= 24
            fe_days = FE.notna().mul(pd.Series([int(((cal > o5_start[i]) & (cal <= o5_end[i])).sum()) for i in sel], index=FE.index), axis=0).sum()
            fr_days = FR.notna().mul(pd.Series([int(((cal > o5_start[i]) & (cal <= o5_end[i])).sum()) for i in sel], index=FR.index), axis=0).sum()
            me_days = ME.notna().mul(pd.Series([mdays[m] for m in months], index=ME.index), axis=0).sum()
            def cov_ok(days, nobs):
                if cov == '完整':
                    return days == T
                if cov == '≥98%':
                    return days >= 0.98 * T
                return nobs >= 24
            kfe = cov_ok(fe_days, FE.notna().sum()); kfr = cov_ok(fr_days, FR.notna().sum()); kme = cov_ok(me_days, ME.notna().sum())
            for mem in MEMS:
                si = mem.startswith('(i)')
                D = Dm.loc[:, kd[kd].index]
                E = FE.loc[:, kfe[kfe].index]; Rr = FR.loc[:, kfr[kfr].index]; X = ME.loc[:, kme[kme].index]
                # 窗內原始報酬標準差為 0（恆定，如停用序列恆為 0）者不是可估試驗（同 mtlib.var_sr_from_trials 的 std>0 條件）
                D = D.loc[:, D.std(ddof=1) > 0]
                zr = set(Rr.columns[~(Rr.std(ddof=1) > 0)]); Rr = Rr.loc[:, Rr.std(ddof=1) > 0]
                E = E[[c for c in E.columns if c not in zr]]; X = X.loc[:, X.std(ddof=1) > 0]
                if cov == COVS[0] and mem == MEMS[0]:
                    ZERO_VAR.append((wn, int((~(Dm.std(ddof=1) > 0)).sum()), int((~(FR.std(ddof=1) > 0)).sum())))
                if si:
                    D = dedupe(D[[c for c in D.columns if c in strat_keep]])
                    E = dedupe(E[[c for c in E.columns if c in o5_keep_i]]); Rr = dedupe(Rr)
                    X = dedupe(X[[c for c in X.columns if c in strat_keep]])
                Rd = D.to_numpy(float)
                sr = {}
                # 日頻
                sr[('日', 'V_abs')] = (sr_vec(Rd - rfw[:, None]), 252)
                sr[('日', 'V_IR0050')] = (sr_vec(Rd - b50[:, None]), 252)
                if Rd.shape[1]:
                    d1, d2 = irbvol(Rd, rfw, Gw, levels, 252)
                else:
                    d1 = d2 = np.array([])
                sr[('日', 'V_IRBVOL_d')] = (d1, 252); sr[('日', 'V_IRBVOL_dt')] = (d2, 252)
                # 月頻：IR0050＝o5 family_excess ∪ S78/S81/S85；abs、IRBVOL＝o5 family_ret（其餘不可估）
                Rm = Rr.to_numpy(float)
                ir_m = np.concatenate([sr_vec(E.to_numpy(float)), sr_vec(X.to_numpy(float))]) if (E.shape[1] + X.shape[1]) else np.array([])
                sr[('月', 'V_IR0050')] = (ir_m, 12)
                sr[('月', 'V_abs')] = (sr_vec(Rm - rf_m[:, None]) if Rm.shape[1] else np.array([]), 12)
                if Rm.shape[1]:
                    m1, m2 = irbvol(Rm, rf_m, Gm, levels, 12)
                else:
                    m1 = m2 = np.array([])
                sr[('月', 'V_IRBVOL_d')] = (m1, 12); sr[('月', 'V_IRBVOL_dt')] = (m2, 12)
                for ms in MEAS:
                    vd, nd_ = var_ann(*sr[('日', ms)]); vm, nm_ = var_ann(*sr[('月', ms)])
                    pooled = np.concatenate([np.asarray(sr[('日', ms)][0]) * math.sqrt(252), np.asarray(sr[('月', ms)][0]) * math.sqrt(12)])
                    vp, np_ = var_ann(pooled, 1)
                    results += [(wn, cov, mem, '日', ms, vd, nd_), (wn, cov, mem, '月', ms, vm, nm_), (wn, cov, mem, '日＋月', ms, vp, np_)]

    # ---- 彙總
    df = pd.DataFrame(results, columns=['窗', '覆蓋', '成員', '頻率組', '口徑', 'V年化', '條數'])
    fin = df[np.isfinite(df["V年化"])]
    top = fin.sort_values(['V年化', '窗', '覆蓋', '成員', '頻率組', '口徑'], ascending=[False, True, True, True, True, True]).iloc[0]
    V_F_a = max(V_FLOOR_A, float(top['V年化']))
    V_H_a = V_FLOOR_A
    V_F_d, V_H_d = V_F_a / 252, V_H_a / 252

    inputs_list = '\n'.join(f'{h}  {k}' for k, h in sorted(INPUTS.items()))
    inputs_sha = hashlib.sha256(inputs_list.encode()).hexdigest()

    o = []
    O = o.append
    O('C3 PREREG 第九節 V 值（GOV；D-029 (g)、D-030）')
    O('=' * 100)
    O('依據：governance/C3_PREREG_PARAMS.txt 第二節；MULTIPLE_TESTING_SPEC.txt v1.3 2.1、2.3、4.4b；DECISIONS D-029 (d)(g)、D-030。')
    O('本檔由 governance/c3_v_calc.py 決定性產生（種子 20261207；無隨機步驟）；未讀任何 C3、MIX-07（含 NEW-06／NEW-06R 整檔）或禁區序列；不產生 p 值。')
    O('')
    O('一、結果（填入 PREREG 第九節）')
    O(f'  V_F 年化＝{V_F_a!r}　→ 管線每期（日）V＝{V_F_d!r}')
    O(f'      取 max 的來源：{"讀法估值 " + str(top["窗"]) + "／" + str(top["覆蓋"]) + "／" + str(top["成員"]) + "／" + str(top["頻率組"]) + "／" + str(top["口徑"]) + f"＝{float(top['V年化']):.6f}（{int(top['條數'])} 條）" if float(top["V年化"]) > V_FLOOR_A else "下限年化 0.25（全部估值皆較小）"}')
    O(f'      全部讀法最大估值＝{float(top["V年化"]):.6f}（{top["窗"]}／{top["覆蓋"]}／{top["成員"]}／{top["頻率組"]}／{top["口徑"]}，{int(top["條數"])} 條）；下限 0.25')
    O(f'  V_H 年化＝{V_H_a!r}　→ 管線每期（日）V＝{V_H_d!r}')
    O(f'      H 窗 {WIN_H[0]}～{WIN_H[1]} 完整覆蓋的已保存序列＝{nH} 條（<30；三口徑皆不可估）；B-VOL 網格起於 {cal[0].date()}，H 窗 V_IRBVOL 亦不可估。')
    O('  V_fam（F07）＝年化 0.25（F07 已保存序列 1 條部分序列，<2 條不可估；PARAMS 2.2(c)、D-029 (d)）。')
    O(f'  程式 sha256（governance/c3_v_calc.py）＝{prog_sha}')
    O(f'  輸入清單 sha256（下列「sha256  路徑」各行以 \\n 連接後的 sha256）＝{inputs_sha}')
    O(f'  mtlib.py sha256＝{mt_sha}')
    O('')
    O('二、DSR 門檻（mtlib.expected_max_sr、mtlib.dsr；SR0＝√V×[(1−γ)Φ⁻¹(1−1/N)＋γΦ⁻¹(1−1/(Ne))]；所需 Sharpe＝DSR 恰為 0.95 的年化 SR̂，常態 γ3＝0、γ4＝3）')
    O('  判定以執行時帳尾 N、N_upper 為準；下列 N 只是現值與示意（PREREG 3.4）。H 用 V_H、T＝848；F 用 V_F、T＝980。')
    O('  | 時點 | 段 | 年化 V | N | SR0 日 | SR0 年化 | 所需年化 SR̂ | N_upper | SR0 日 | SR0 年化 | 所需年化 SR̂ |')
    for seg, Vd, Va in [('H', V_H_d, V_H_a), ('F', V_F_d, V_F_a)]:
        T = REQ_T[seg]
        for lab, n, nu in N_POINTS:
            cells = []
            for N in (n, nu):
                s0 = M.expected_max_sr(N, Vd)
                req = optimize.brentq(lambda s: M.dsr(s, T, N, Vd)['dsr'] - 0.95, 0.0, 2.0, xtol=1e-14)
                cells.append(f'{N:,} | {s0:.10f} | {s0 * math.sqrt(252):.4f} | {req * math.sqrt(252):.4f}')
            O(f'  | {lab} | {seg} | {Va:.6f} | ' + ' | '.join(cells) + ' |')
    O('  敏感度（只報告，不判定；MT 2.3(c)）：SR0 年化（N＝6,341／11,734）')
    for seg, Va in [('H', V_H_a), ('F', V_F_a)]:
        for k, vv in [('0.5×', 0.5 * Va), ('2×', 2 * Va), ('年化 0.04', 0.04)]:
            O(f'    {seg} {k}（年化 V {vv:.6f}）：' + '／'.join(f'{M.expected_max_sr(N, vv / 252) * math.sqrt(252):.4f}' for N in (6341, 11734)))
    O('')
    O('三、V_F 全部讀法（年化；條數＝可估 SR 的試驗數；nan＝不可估或 <2 條；V_IRBVOL＝max(d, d̃)，兩版分列）')
    O('  | 窗 | 覆蓋 | 成員 | 頻率組 | 口徑 | V 年化 | 條數 |')
    for r in results:
        O(f'  | {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5]:.6f} | {r[6]} |')
    O('')
    O('四、窗與資料說明')
    for s in lines:
        O('  ' + s)
    O(f'  o5 訊號窗對齊：以 bench.r0050 與日網格 B0050 窗內複利逐窗核對，{len(chk)} 窗，誤差中位 {o5_align_med:.1e}、最大 {o5_align_err:.2e}、>1e-5 者 {o5_align_n} 窗（0050 資料版本差；判準：中位 ≤1e-6、最大 ≤0.01、>1e-5 者 ≤2%）；末窗終點 {o5_end[-1].date() if not pd.isna(o5_end[-1]) else "不可定（不用）"}。')
    O('  月頻 V_abs、V_IRBVOL 只有 o5 family_ret（原始報酬 1,800 條）可估；o5 其餘 5,072 條與 S78、S81、S85 只有對 0050 超額，該二口徑不可估。')
    for wn_, nd0, nr0 in ZERO_VAR:
        O(f'  {wn_}：窗內原始報酬標準差為 0 或窗內無觀測而不估者——日頻 {nd0} 欄、o5 family_ret {nr0} 條（其 family_excess 同步不用）；同 mtlib.var_sr_from_trials 的 std>0 條件。')
    O('  成員 (i) 規則見程式說明；(ii) 只去部位與訊號欄。覆蓋：完整＝窗內每個網格交易日都有觀測；≥98%＝有觀測交易日 ≥0.98·T；min_obs24＝≥24 期（mtlib 預設）。')
    O('')
    O('五、使用與排除的序列檔（trial_registry 前 338 行「序列覆蓋＝完整／部分」）')
    O('  使用（題目代號｜檔案｜報酬類欄數）：')
    for ids, f, n in used:
        O(f'    {ids}｜{f}｜{n}')
    O(f'    {",".join(o5_ids[:3])} 等 {len(o5_ids)} 列｜o_main_spa_breaks/data/family_excess.parquet（{fe.shape[1]} 條）＋family_ret.parquet（{fr.shape[1]} 條）')
    O('  非報酬欄（兩版都不用）：')
    for f, c, why in NONRET:
        O(f'    {f}｜{c}｜{why}')
    O('  排除：')
    for sq, rid, f, why in excluded:
        O(f'    序 {sq} {rid}｜{f}｜{why}')
    O('  H 窗覆蓋核對（檔案｜最早觀測｜覆蓋 2004-08-02 起？）：')
    for f, st, ok in h_cover:
        O(f'    {f}｜{st}｜{ok}')
    O('')
    O('六、輸入檔 sha256')
    for line in inputs_list.splitlines():
        O('  ' + line)
    OUT.write_text('\n'.join(o) + '\n', encoding='utf8')
    print(f'V_F 年化 {V_F_a}（日 {V_F_d}）；V_H 年化 {V_H_a}（日 {V_H_d}）；讀法 {len(results)}；程式 {prog_sha}；輸入清單 {inputs_sha}')


if __name__ == '__main__':
    main()
