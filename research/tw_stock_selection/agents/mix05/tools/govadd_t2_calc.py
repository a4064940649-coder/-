#!/usr/bin/env python3
"""T2（GOV_ADDENDUM_PREREG v2.2 第十一節）：附帶報告計算工具。
4.2 的 judge（每評估日、每格、每個宣告各一次）、5.1(c) excess 輸出、5.1(d) B-VOL 判讀、5.1(e) 兩種口徑描述性 p（含 mtlib.spa 層一）、
5.2 S1～S5、5.3 S6 DSR 兩口徑（S6 以口徑 B 為準，D-051；口徑 A 並列）與 D-020 配套欄、5.4 PBO 不適用、5.5 摘要。
只用 benchlib v1.5（底線 v1.4／v1.3／v1.2）與 mtlib（第 1.4 節 sha；MT_SPEC v1.3）。只寫 agents/mix05/gov_addendum/。

正式：python3 -I -B -W ignore agents/mix05/tools/govadd_t2_calc.py --real --eval-date 2027-12-31
D-061／D-062 裁決後的前置條件（格式與規則見 tools/README.txt）：
  Q4  MON 收件檔 gov_addendum/FREEZE_RECEIPT_<D>_v<k>.txt：取已推送的最大 k，逐值核對 T1 紀錄 sha 與各格 series_sha256；
  Q5  MANIFEST_MIX05GOVADD_<D>_v<k>.json 與 MON 核對檔 MANIFEST_CHECK_<D>_v<j>.txt：取已推送的最大 j，須 PASS 且指向已推送的清單版本；
  B1  FREEZE_GOVADD.txt 以只追加核對（歷代逐版為前綴、最後修改已推送、本日凍結列在已推送 commit 中）；
  Q17 benchlib 是否已稽核讀 DECISIONS 的 T5-AUDIT 列；I2 有 BENCHLIB-FIX 列時用修正版，並以 063fab08 舊版同跑作附加底線；
  I1  0.2(1) 執行前、計算後、寫檔後各核一次；m2 工具已登記後的拒跑另寫 REFUSED_T2_<D>_<utc>.json；m3 其他例外一律寫未完成紀錄。
  Q10 T1 紀錄有 spa_only（已定案格）時，該序列只加入層一 SPA 競爭欄，不報告、不判定。
  Q11 S6-d 跨宣告取最小；Q16「未完成」優先於「中期只描述」。
回傳碼：0＝已寫 REPORT_<D>.json；3＝未完成（已寫 REPORT_INCOMPLETE 紀錄，視同未達標，修正後補跑）；5＝拒跑。
MON-A2：N2-2 舊版 benchlib → BenchVersionError（未完成（輸入不符））；N2-3 judge 例外分類 → govadd_common.classify_bench_error。
"""
import sys
sys.pycache_prefix = '/nonexistent/govadd_t2_no_pyc'
import argparse
import json
import math
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import govadd_common as C  # noqa: E402
import govadd_t1_export as T1  # noqa: E402
import govadd_t4_manifest as T4  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

SQ = math.sqrt(C.ANN)
PREREG_CELL_KEYS = ('strict', 'x2', 'n_switch', 'evaluable', 'K', 'K_x2', 'verdict', 'sharpe_diff_ci90', 'vs_C_SEL')


class Params:
    """4.1／4.2／4.5 寫死的參數。正式執行只准用預設值（is_official）；合成測試可替換訓練窗與 σ*（合成資料不可能有 2027 以後的日期）。"""

    def __init__(self, train_start=None, train_end=None, sigma=None, spa_B=None, label='official'):
        self.train_start = train_start or C.TRAIN_START
        self.train_end = dict(train_end or C.TRAIN_END)
        self.sigma = dict(sigma or C.SIGMA_STAR)
        self.spa_B = int(spa_B or C.SPA_B)
        self.label = label

    def is_official(self):
        return (self.train_start == C.TRAIN_START and self.train_end == dict(C.TRAIN_END) and self.sigma == dict(C.SIGMA_STAR)
                and self.spa_B == C.SPA_B)


class Ctx:
    def __init__(self, **kw):
        self.__dict__.update(kw)


# ================================================================ 數值小工具
def _finite(*xs):
    return all(x is not None and isinstance(x, (int, float, np.floating, np.integer)) and math.isfinite(float(x)) for x in xs)


def dsr_safe(MT, x, n_trials):
    """4.4(d)／8.3：SR̂、γ3、γ4、T＝mtlib.moments(日序列)；V＝每期 V；輸入含非有限值、T ≤ 1、分母 ≤ 0 或結果非有限 → 無法評估（數值）。
    D-062 m4：mtlib.moments 會靜默丟棄非有限值，故先自行檢查輸入全部有限，不得以少幾筆的資料照算。"""
    xa = np.asarray(x, float)
    if xa.size == 0 or not np.isfinite(xa).all():
        return dict(N=float(n_trials), T=int(xa.size), V_ann=C.V_ANN, V_per=C.V_PER, dsr=None, status=C.ST_NUMERIC,
                    why=f'輸入序列含 {int((~np.isfinite(xa)).sum())} 個非有限值（或為空）')
    sr, g3, g4, T = MT.moments(xa)
    base = dict(N=float(n_trials), T=int(T), gamma3=g3, gamma4=g4, V_ann=C.V_ANN, V_per=C.V_PER, sr_per=sr,
                sr_ann=sr * SQ if _finite(sr) else float('nan'))
    if T <= 1 or not _finite(sr, g3, g4):
        return dict(base, dsr=None, status=C.ST_NUMERIC, why='T ≤ 1 或動差非有限')
    den = 1.0 - g3 * sr + (g4 - 1.0) / 4.0 * sr * sr
    if not (den > 0):
        return dict(base, dsr=None, status=C.ST_NUMERIC, why=f'DSR 分母 {den} ≤ 0')
    r = MT.dsr(sr, T, n_trials, C.V_PER, g3, g4)
    if not _finite(r['dsr'], r['sr0']):
        return dict(base, dsr=None, status=C.ST_NUMERIC, why='DSR 非有限')
    return dict(base, dsr=float(r['dsr']), sr0_per=float(r['sr0']), sr0_ann=float(r['sr0']) * SQ, z=float(r['z']), status='ok')


def caliber_status(entries, threshold=C.DSR_THRESHOLD):
    """一組必須全部 ≥ 門檻的 DSR：任一有限值 < 門檻 → 未達標；否則任一數值問題（None 或非有限，D-062 m4）→ 無法評估（數值）；否則達標。"""
    vals = [e['dsr'] for e in entries]
    fin = [v for v in vals if _finite(v)]
    if any(v < threshold for v in fin):
        return C.ST_FAIL
    if len(fin) != len(vals):
        return C.ST_NUMERIC
    return C.ST_PASS


# ================================================================ judge（4.2）
def run_judges(ctx, cells=None):
    """每格、每個宣告各一次（參數寫死）。例外依 MON-A2 N2-3 分類；回傳 {(格, 宣告): dict(ok, out|status, error)}。"""
    res = {}
    for c in (ctx.cells if cells is None else cells):
        s = ctx.series[c]
        r = s['r']
        for k in C.DECLS:
            try:
                out = ctx.B.judge(r, ctx.p.train_start, ctx.p.train_end[k], r.index[0], r.index[-1],
                                  strategy_start=r.index[0], strategy_sha256=s['sha'], declared_sigma=ctx.p.sigma[(c, k)],
                                  p_adj=None, p_adj_source=None, with_sensitivity=True, data_ext=ctx.manifest)
                fix = getattr(ctx, 'bench_fix', None)
                if fix:
                    C.check_judge_versions_fix(out, fix)
                else:
                    C.check_judge_versions(out)
                res[(c, k)] = dict(ok=True, out=out)
                if fix:                                  # 8.5／A-N8：舊 sha（063fab08）版同跑作附加底線；舊版報錯即未完成（輸入不符）
                    try:
                        ex = ctx.B_extra.judge(r, ctx.p.train_start, ctx.p.train_end[k], r.index[0], r.index[-1],
                                               strategy_start=r.index[0], strategy_sha256=s['sha'], declared_sigma=ctx.p.sigma[(c, k)],
                                               p_adj=None, p_adj_source=None, with_sensitivity=True, data_ext=ctx.manifest)
                        C.check_judge_versions(ex)
                        res[(c, k)]['extra_floor'] = ex
                    except Exception as e2:              # noqa: BLE001
                        res[(c, k)] = dict(ok=False, status=C.ST_INC_INPUT,
                                           error=f'附加底線（第 1.4 節 benchlib v1.5 舊 sha 版）無法執行：{type(e2).__name__}：{e2}')
            except Exception as e:                       # noqa: BLE001 — 一律 fail-closed 分類，不吞掉
                st, msg = C.classify_bench_error(e)
                res[(c, k)] = dict(ok=False, status=st, error=msg)
    return res


def bench_series(ctx, c, out):
    """以 judge 輸出的 σ*、σ_ref、基期重建三基準評估窗序列（BENCH 4.5／MT 1.4），並以 judge sha256 欄逐一核對；不符＝未完成（序列不一致）。"""
    B = ctx.B
    base = pd.Timestamp(out['base'])
    Db = B.Data(base, ext=ctx.manifest)
    rf = pd.Series(Db.rf, index=Db.IDX)
    sh = out['sha256']
    if B.series_sha256(rf) != sh['rf']:
        raise C.IncompleteSeries(f'{c}：重建 rf 與 judge sha256 不符')
    os_, oe = (pd.Timestamp(x) for x in out['windows']['oos'])
    win = lambda x: x[(x.index >= os_) & (x.index <= oe)]   # noqa: E731
    b0 = win(B.b_0050(Db)['ret'].iloc[1:])
    if B.series_sha256(b0) != sh['b0050']:
        raise C.IncompleteSeries(f'{c}：重建 B-0050 與 judge sha256 不符')
    res = {}
    for lab, v in out['variants'].items():
        bv = win(B.b_vol(Db, v['sigma_star'])['ret'].iloc[1:])
        br = win(B.b_vol(Db, v['sigma_ref'])['ret'].iloc[1:])
        if B.series_sha256(bv) != sh[f'{lab}:bvol'] or B.series_sha256(br) != sh[f'{lab}:bvol_ref']:
            raise C.IncompleteSeries(f'{c}／{lab}：重建 B-VOL 或 B-VOL_REF 與 judge sha256 不符')
        res[lab] = {'BVOL': bv, 'B0050': b0, 'BVOL_REF': br}
    return Db, rf, win, res


def h_of(v, X):
    """MT 1.6／5.6(b2)：h 讀 variants[v].detail[X].h，無則 variants[v].h[X]；ex_post 無 h → None（d̃＝d，即 h＝1）。"""
    h = (v.get('detail') or {}).get(X, {}).get('h')
    if h is None:
        h = (v.get('h') or {}).get(X)
    return None if h is None else float(h)


def excess_and_d(ctx, c, k, out):
    """5.1(c) excess 檔與 d、d̃（同一 judge、同一 variant、同一基準）。回傳 {(v, X): dict(frame, d, dt, h)}。"""
    B = ctx.B
    Db, rf, win, bser = bench_series(ctx, c, out)
    s_oos = win(ctx.series[c]['r'])
    res = {}
    for lab, v in out['variants'].items():
        for X in C.BENCH_KEYS:
            h = h_of(v, X)
            fr = B.excess_frame(s_oos, bser[lab][X], rf, h=h, calendar=Db.IDX)
            d = fr['excess']
            dt = fr['excess_voladj'] if h is not None else fr['excess']
            res[(lab, X)] = dict(frame=fr, d=d, dt=dt, h=h)
    return res, rf


# ================================================================ 5.1(b) 必報、5.1(d) 判讀
def required_table(out):
    rows = []
    for lab, v in out['variants'].items():
        for X in C.BENCH_KEYS:
            d = v['detail'][X]
            rows.append(dict(variant=lab, bench=X, sigma_source=v['sigma_source'], sigma_star=v['sigma_star'], sigma_ref=v['sigma_ref'],
                             branch=v['branch'], primary=v['primary'], failed=v['failed'], h1_threshold=v['h1_threshold'],
                             sensitive_to_benchmark_params=v['sensitive_to_benchmark_params'], sensitivity_w1_p=v['sensitivity_w1_p'],
                             p_raw_lw=d['lw_p_one'], vol_ratio=d['vol_ratio'], excess_t_hac=d['excess_t_hac'],
                             dtilde_t_hac=d.get('excess_voladj_t_hac'), h=d.get('h'), win12_share=d['win12_share'], risk_match=d['risk_match'],
                             strategy={k: d['strategy'][k] for k in ('cagr', 'vol', 'sharpe', 'mdd_daily', 'mdd_monthend', 'calmar')},
                             benchmark={k: d['benchmark'][k] for k in ('cagr', 'vol', 'sharpe', 'mdd_daily', 'mdd_monthend', 'calmar')}))
    return rows


def judge_summary(out):
    return dict(verdict=out['verdict'], final=out['final'], beat=out['beat'], beat_provisional=out['beat_provisional'],
                beat_v15_rules=out['beat_v15_rules'], floors=out['floors'], judge_core_sha256=out['judge_core_sha256'],
                p_adj_source=out['p_adj_source'], variants={k: dict(branch=v['branch'], failed=v['failed'], sigma_source=v['sigma_source'])
                                                           for k, v in out['variants'].items()})


R_NOT_BEAT = '未打贏（確定）'
R_PROV = '暫定：原始 p 下全部成立'
R_BEAT = '打贏'


def bvol_reading(outs):
    """5.1(d)：任一 judge beat_provisional＝False → 未打贏（確定）；全部 final＝True 且 beat＝True → 打贏；否則暫定。"""
    if any(not o['beat_provisional'] for o in outs):
        return R_NOT_BEAT
    if all(o['final'] is True and o['beat'] is True for o in outs):
        return R_BEAT
    return R_PROV


READING_STATUS = {R_NOT_BEAT: C.ST_FAIL, R_PROV: C.ST_PROV, R_BEAT: C.ST_PASS}


# ================================================================ 5.1(e) 描述性 p
def w1_keys(B, branch):
    req = getattr(B, '_REQ', {}).get(branch)
    if req is None:
        return None
    return {X for X, cs in req.items() if 'W1' in cs}


def required_w1_keys(B, out, v):
    """v1.5 分支與各底線分支所要求 W1 鍵的聯集；任一底線取不到該 variant 的分支 → 三鍵全部要求（5.1(e) 較嚴）。
    v1.2 底線只有單一分支，只在其 σ*＝該 variant σ* 時視為同一 variant 的分支。"""
    fl = out.get('floors') or {}
    vv = out['variants'][v]
    br = [('v1.5', vv.get('branch')),
          ('v1.4', ((fl.get('v1.4') or {}).get('branches') or {}).get(v)),
          ('v1.3', ((fl.get('v1.3') or {}).get('branches') or {}).get(v)),
          ('v1.2', (fl.get('v1.2') or {}).get('branch') if C.f64_equal((fl.get('v1.2') or {}).get('sigma_star_v12'), vv.get('sigma_star')) else None)]
    keys, missing = set(), []
    for tag, b in br:
        kb = w1_keys(B, b) if b is not None else None
        if kb is None:
            missing.append(tag)
        else:
            keys |= kb
    if missing:
        return set(C.BENCH_KEYS), dict(branches=dict(br), missing=missing, rule='取不到底線分支 → 三鍵全部要求')
    return keys, dict(branches=dict(br), missing=[])


def spa_layer1(ctx, c, k, lab, X, dd):
    """4.5／5.1(e)：層一族群 {M3, M4} 的 SPA（mtlib.spa，B＝10,000，種子 20261231）。候選欄＝本格 (宣告, variant, X) 的 d／d̃；
    競爭欄＝他格同一 (宣告, variant) 對三種基準的同版序列（MT 4.4b(3)：三版各跑取最大）＋本格其他 variants 同版序列（MT 5.6(b2)）。
    區塊長度 L0＝mtlib.block_length(D, cand_col＝0)，0.5L／L／2L（下限 1）取最大 p；T＜1,000 時 p＝max(p_c, p_u)（MT 4.5(a)）。"""
    MT = ctx.MT
    runs = []
    spa_cells = list(getattr(ctx, 'spa_cells', None) or [])
    others = [o for o in list(ctx.cells) + spa_cells if o != c and (o, k) in dd]
    for t in ('d', 'dt'):
        cand = dd[(c, k)][(lab, X)][t].to_numpy(float)
        sib = [dd[(c, k)][(v2, X)][t].to_numpy(float) for (v2, X2) in dd[(c, k)] if X2 == X and v2 != lab]
        comps = []
        for o in others:                                 # D-062 I3：他格競爭欄缺欄或日期不同 → 未完成（序列不一致），不得靜默略過
            for cv in C.BENCH_KEYS:
                if (lab, cv) not in dd[(o, k)]:
                    raise C.IncompleteSeries(f'層一 SPA：{o}/{k} 缺 ({lab}, {cv}) 競爭欄')
                s = dd[(o, k)][(lab, cv)][t]
                if not s.index.equals(dd[(c, k)][(lab, X)][t].index):
                    raise C.IncompleteSeries(f'層一 SPA：{o}/{k}/{lab}/{cv} 的日期與 {c} 不同（MT 9.1：不得取交集或略過）')
                comps.append((f'{o}:{cv}', s.to_numpy(float)))
        groups = comps if comps else [('（無他格序列）', None)]
        for name, comp in groups:
            cols = [cand] + ([comp] if comp is not None else []) + sib
            D_ = np.column_stack(cols)
            L0 = MT.block_length(D_, cand_col=0)
            for mult in C.SPA_MULTS:
                L = max(1.0, mult * L0)
                r = MT.spa(D_, B=ctx.p.spa_B, mean_block=L, seed=C.SPA_SEED, chunk=2000)
                p = max(r['p_c'], r['p_u']) if len(cand) < C.SPA_T_CONSERVATIVE else r['p_c']
                runs.append(dict(version=t, competitor=name, n_sibling=len(sib), K=D_.shape[1], T=len(cand), L_base=L0, L=L,
                                 p_c=r['p_c'], p_u=r['p_u'], p_used=p))
    top = max(runs, key=lambda z: z['p_used'])
    fam = sorted([c] + others)
    return top['p_used'], dict(n_runs=len(runs), argmax=top, family=fam, spa_only_competitors=[o for o in others if o in spa_cells],
                               note='p 為下界（層一族群，MT 4.6(a)）' + ('；含已定案格的 SPA 競爭欄（D-061 Q10，只用於 p）' if
                                                                     any(o in spa_cells for o in others) else ''))


def descriptive_p(ctx, dd, outs_ok, dd_spa=None):
    """5.1(e) 每格、每 variant、每基準：口徑 A p_A、口徑 B p_B（N＝14）、敏感度 p_B2（N＝2）。只報告，不交給 judge。"""
    N, NU = ctx.N, ctx.N_upper
    NM = max(N - C.N_FAMILY, NU - C.N_FAMILY)
    rows = {}
    for (c, k), out in outs_ok.items():
        for lab, v in out['variants'].items():
            for X in C.BENCH_KEYS:
                p_raw = float(v['p_raw'][X])
                e = dd[(c, k)][(lab, X)]
                dsrs = {f'{t}:{nm}': dsr_safe(ctx.MT, e[t], n) for t in ('d', 'dt') for nm, n in (('N', N), ('N_upper', NU))}
                p_spa, spa_info = spa_layer1(ctx, c, k, lab, X, {**dd, **(dd_spa or {})})
                if any(x['dsr'] is None for x in dsrs.values()):
                    p_A, why = None, '口徑 A 的 DSR 無法評估（數值），p_A 不可得（W1 描述視為不成立）'
                else:
                    dmin = min(x['dsr'] for x in dsrs.values())
                    p_A = max(p_raw, min(1.0, NM * p_raw + p_spa), 1.0 - dmin)
                    why = ''
                p_B = min(1.0, C.N_B * p_raw)
                p_B2 = min(1.0, C.N_B_SENS * p_raw)
                rows[(c, k, lab, X)] = dict(cell=c, decl=k, variant=lab, bench=X, p_raw=p_raw, N=N, N_upper=NU, N_missing=NM,
                                            p_spa_l1=p_spa, spa=spa_info, dsr_A={kk: vv['dsr'] for kk, vv in dsrs.items()},
                                            p_A=p_A, p_B=p_B, p_B2=p_B2,
                                            w1_A=bool(p_A is not None and max(p_raw, p_A) < C.ALPHA),
                                            w1_B=bool(max(p_raw, p_B) < C.ALPHA), w1_B2=bool(max(p_raw, p_B2) < C.ALPHA), note=why)
    return rows


def descriptive_conclusion(ctx, c, reading, prow, outs_ok):
    """「口徑 X 下打贏（未經管線定版）」：(d) 為暫定，且本格所有 judge 的所有 variant 在要求鍵聯集上 W1 描述皆成立。"""
    out = {}
    keysets = {}
    for (cc, k), o in outs_ok.items():
        if cc != c:
            continue
        for lab in o['variants']:
            ks, info = required_w1_keys(ctx.B, o, lab)
            keysets[f'{k}/{lab}'] = dict(keys=sorted(ks), **info)
    for cal in ('A', 'B', 'B2'):
        ok = reading == R_PROV
        fails = []
        for (cc, k), o in outs_ok.items():
            if cc != c:
                continue
            for lab in o['variants']:
                for X in keysets[f'{k}/{lab}']['keys']:
                    if not prow[(c, k, lab, X)][f'w1_{cal}']:
                        ok = False
                        fails.append(f'{k}/{lab}/{X}')
        out[cal] = dict(holds=bool(ok), text=(f'口徑 {cal} 下打贏（未經管線定版）' if ok else f'口徑 {cal} 下未打贏'), failed_keys=fails)
    out['required_keys'] = keysets
    return out


# ================================================================ 5.2 S1～S5
def rf_for(ctx, base, idx):
    """A-B2(a)：rf＝pd.Series(benchlib.Data(IDX[t0], ext＝MANIFEST_D).rf, index＝該 Data 的 IDX).reindex(r_c.index)；缺值即未完成（輸入不符），不補值。"""
    D0 = ctx.B.Data(base, ext=ctx.manifest)
    rf = pd.Series(D0.rf, index=D0.IDX).reindex(idx)
    if rf.isna().any():
        raise C.IncompleteInput(f'5.2：rf 在評估窗缺 {int(rf.isna().sum())} 日（不得補值）')
    return rf, D0.IDX


def complete_years(cal, base, end, end_is_year_end, years):
    """S3 可評估條件「至少 1 個完整日曆年」：該年全部市場交易日都在 (基期, oos_end] 內。最後一年只有在 oos_end 為該年最後交易日
    （forward_eval_v7 窗末規則；end_is_year_end）時才算完整（日曆可能只延伸到 oos_end，無法自行確認）。"""
    out = []
    for y in years:
        dy = cal[cal.year == y]
        if len(dy) == 0 or dy.min() <= base:
            continue
        if y < end.year:
            out.append(y)
        elif y == end.year and end_is_year_end and dy.max() == end:
            out.append(y)
    return out


def rolling12_count(r, base):
    nav0 = pd.concat([pd.Series([1.0], index=[pd.Timestamp(base)]), (1 + r).cumprod()])
    me = nav0.groupby(nav0.index.to_period('M')).last()
    return int((me / me.shift(12) - 1).dropna().size)


def s1_s5(ctx, c):
    s = ctx.series[c]
    r, base = s['r'], s['base']
    rf, cal = rf_for(ctx, base, r.index)
    m = ctx.B.metrics(r, rf, base)
    y1 = int(r.index[0].year)
    nav = (1 + r).cumprod()
    NAV1 = float(nav[nav.index.year == y1].iloc[-1])
    in_y = y1 in m['yearly']
    n_loss_star = int(m['n_loss_years'] + (1 if (not in_y and NAV1 < 1) else 0))
    if in_y:
        worst_star = m['worst_year']
    else:
        cand = [x for x in (m['worst_year'], NAV1 - 1) if _finite(x)]
        worst_star = min(cand) if cand else float('nan')
    years = sorted(set(int(y) for y in r.index.year))
    Y = len(years)
    allowed = (3 * Y) // 19
    comp = complete_years(cal, base, r.index[-1], ctx.end_is_year_end, years)
    n12 = rolling12_count(r, base)
    ge = lambda v, th: bool(_finite(v) and v >= th)   # noqa: E731（非有限值 → 不成立，取嚴）
    st = {}
    st['S1'] = C.ST_PASS if ge(m['cagr'], C.S_TH['S1']) else C.ST_FAIL
    st['S2'] = C.ST_PASS if ge(m['mdd_monthend'], C.S_TH['S2']) else C.ST_FAIL
    st['S3'] = C.ST_SAMPLE if not comp else (C.ST_PASS if (n_loss_star <= allowed and ge(worst_star, C.S_TH['S3_WORST'])) else C.ST_FAIL)
    st['S4'] = C.ST_SAMPLE if n12 < C.S4_MIN_WINDOWS else (C.ST_PASS if ge(m['pos12_share'], C.S_TH['S4']) else C.ST_FAIL)
    st['S5'] = C.ST_PASS if ge(m['sharpe'], C.S_TH['S5']) else C.ST_FAIL
    vals = dict(S1=m['cagr'], S2=m['mdd_monthend'], S3=dict(n_loss_years_star=n_loss_star, worst_year_star=worst_star, allowed_loss_years=allowed, Y=Y,
                                                           years=years, complete_years=comp, y1=y1, NAV1=NAV1, y1_in_yearly=in_y, yearly=m['yearly']),
                S4=dict(pos12_share=m['pos12_share'], n_windows=n12), S5=m['sharpe'])
    return dict(metrics=m, values=vals, status=st), rf


def s15_all(st):
    v = [st[k] for k in ('S1', 'S2', 'S3', 'S4', 'S5')]
    if len(set(v)) == 1 and v[0] in (C.ST_INTERIM, C.ST_SAMPLE, C.ST_UNVERIFIED):
        return v[0]
    if all(x == C.ST_PASS for x in v):
        return '全部達標'
    if any(x in (C.ST_FAIL, C.ST_INC_INPUT, C.ST_INC_SERIES) for x in v):
        return '未全部達標'
    return '無法全部評估'


def bench_s15_values(outs_ok, c):
    """5.2 另報（不判）：同期 B-0050、B-VOL（與 B-VOL_REF）的 S1～S5 數值（取自各 judge 的 declared variant）。"""
    res = {}
    for (cc, k), o in outs_ok.items():
        if cc != c:
            continue
        v = o['variants'].get('declared') or next(iter(o['variants'].values()))
        res[k] = {X: {kk: v['detail'][X]['benchmark'][kk] for kk in ('cagr', 'mdd_monthend', 'n_loss_years', 'worst_year', 'pos12_share', 'sharpe')}
                  for X in C.BENCH_KEYS}
    return res


# ================================================================ 5.3 S6
S6_COLS = (('DSR_A_full', 'N'), ('DSR_A_upper', 'N_upper'), ('DSR_A_hist', 'hist'), ('DSR_A_prereg', 'prereg'), ('DSR_B', 'B'), ('DSR_B_sens', 'B_sens'))


S6D_SCOPE = '本格 TRAIN、PRE 兩次 judge（跨宣告）× 各 variant × 三基準 × {d, d̃} 全部取最小（D-061 Q11）'


def s6_ns(ctx):
    return dict(N=ctx.N, N_upper=ctx.N_upper, hist=C.N_HIST, prereg=C.N_PREREG, B=C.N_B, B_sens=C.N_B_SENS)


def s6(ctx, c, rf, dd):
    ns = s6_ns(ctx)
    x = ctx.series[c]['r'] - rf
    s6r = {col: dsr_safe(ctx.MT, x, ns[n]) for col, n in S6_COLS}
    s6d = {}
    for col, n in S6_COLS:
        ents = []
        for (cc, k), e in dd.items():
            if cc != c:
                continue
            for (lab, X), z in e.items():
                for t in ('d', 'dt'):
                    q = dsr_safe(ctx.MT, z[t], ns[n])
                    ents.append(dict(key=f'{k}/{lab}/{X}/{t}', **q))
        fin = [q for q in ents if q['dsr'] is not None]
        mn = min(fin, key=lambda q: q['dsr']) if fin else None
        s6d[col] = dict(min=mn, n_series=len(ents), n_numeric_fail=len(ents) - len(fin), all=ents, scope=S6D_SCOPE)
    need_A = [s6r['DSR_A_full'], s6r['DSR_A_upper']] + [q for col in ('DSR_A_full', 'DSR_A_upper') for q in s6d[col]['all']]
    need_B = [s6r['DSR_B']] + s6d['DSR_B']['all']
    return dict(S6_r=s6r, S6_d={k: dict(min=v['min'], n_series=v['n_series'], n_numeric_fail=v['n_numeric_fail'], scope=v['scope'])
                                for k, v in s6d.items()},
                S6_d_all={k: v['all'] for k, v in s6d.items()},
                status_A=caliber_status(need_A), status_B=caliber_status(need_B),
                status_B_sens=caliber_status([s6r['DSR_B_sens']] + s6d['DSR_B_sens']['all']),
                conclusion=C.S6_RULING)


def hist_s6r(ctx, path):
    """5.3 D-020 配套（只報告，標「非盲、描述」）：歷史診斷 nav_hist（2008-01～2026-10）M3、M4 的 S6-r，同一 V、報告時帳尾 N／N_upper。"""
    df = pd.read_csv(path, parse_dates=['date']).set_index('date').sort_index()
    out = dict(label='非盲、描述（D-020 配套；只報告）', source=str(path), source_sha256=C.sha_file(path))
    for c in C.CELLS:
        nav = df[c].astype(float)
        r = nav.pct_change().iloc[1:]
        D0 = ctx.B.Data(nav.index[0])
        rf = pd.Series(D0.rf, index=D0.IDX).reindex(r.index)
        if rf.isna().any() or r.isna().any():
            out[c] = dict(status='無法計算（rf 或報酬在歷史段有缺日；描述欄不補值）', n_rf_missing=int(rf.isna().sum()))
            continue
        x = r - rf
        out[c] = dict(window=[str(r.index[0].date()), str(r.index[-1].date())],
                      DSR_A_full=dsr_safe(ctx.MT, x, ctx.N), DSR_A_upper=dsr_safe(ctx.MT, x, ctx.N_upper))
    return out


# ================================================================ 5.5 狀態彙整
def cell_flags(ctx, c):
    fin = ((ctx.J.get('final') or {}).get(c) or {})
    interim = (ctx.E == C.INTERIM_DATE) or fin.get('status') == 'interim'
    final = fin.get('status') in ('settled', 'closed_unverified') and fin.get('settled_on') == ctx.E
    return interim, final


GOV_COLS = ('BVOL', 'DESC_A', 'DESC_B', 'S1', 'S2', 'S3', 'S4', 'S5', 'S6_A', 'S6_B')


def statuses(ctx, c, computed, sample):
    """優先序：未完成＞中期只描述（6.1）＞樣本不足（8.1；最終報告→未能驗證，8.7）＞項目判讀；
    「未完成」優先於「中期只描述」依 D-061 Q16（整份未完成由 compute 丟例外、呼叫端寫 REPORT_INCOMPLETE；此處再擋任何欄位的未完成）。
    benchlib v1.5 未經 MON 稽核（DECISIONS 無有效 T5-AUDIT 列，D-061 Q17）時 B-VOL 相關欄一律「暫定」（8.5、MON-B 2）。"""
    inc = [v for v in computed.values() if v in (C.ST_INC_SERIES, C.ST_INC_INPUT)]
    if inc:
        st = C.ST_INC_SERIES if C.ST_INC_SERIES in inc else C.ST_INC_INPUT
        return {k: st for k in GOV_COLS}, '未完成（優先於中期只描述，D-061 Q16；8.4 視同未達標）'
    interim, final = cell_flags(ctx, c)
    if interim:
        return {k: C.ST_INTERIM for k in GOV_COLS}, '中期只描述（6.1）'
    if sample:
        st = C.ST_UNVERIFIED if final else C.ST_SAMPLE
        return {k: st for k in GOV_COLS}, ('未能驗證（8.7：最終附帶報告仍樣本不足）' if final else '無法評估（樣本不足）（8.1）')
    st = dict(computed)
    note = ''
    if not ctx.benchlib_audited:
        for k in ('BVOL', 'DESC_A', 'DESC_B'):
            st[k] = C.ST_PROV
        note = (f'暫定（benchlib v1.5 未經 T5 稽核；計算結果：B-VOL {computed.get("BVOL")}、口徑 A 描述 {computed.get("DESC_A")}、'
                f'口徑 B 描述 {computed.get("DESC_B")}）——對外說明須一併引用計算結果（D-062 m1）')
    return st, note


def summary_row(ctx, c, st, note, extra):
    fin = ((ctx.J.get('final') or {}).get(c) or {})
    s15 = {k: st[k] for k in ('S1', 'S2', 'S3', 'S4', 'S5')}
    return dict(cell=c, prereg_verdict_copy=fin.get('verdict'), prereg_cells_verdict_copy=((ctx.J.get('cells') or {}).get(c) or {}).get('verdict'),
                **{k: st[k] for k in GOV_COLS}, S1_S5_all=s15_all(s15), S6=st['S6_B'], S6_rule=C.S6_RULING, note=note, **(extra or {}))


# ================================================================ 主計算
def compute(ctx):
    """回傳 (report dict, judge 輸出, excess 檔)。未完成一律丟 IncompleteInput／IncompleteSeries（呼叫端寫 REPORT_INCOMPLETE）。"""
    jres = run_judges(ctx)
    inc = {kk: v for kk, v in jres.items() if not v['ok'] and v['status'] in (C.ST_INC_INPUT, C.ST_INC_SERIES)}
    if inc:
        raise C.IncompleteInput('judge：' + '；'.join(f'{c}/{k}：{v["error"]}' for (c, k), v in inc.items()))
    sample_cells = {c for (c, k), v in jres.items() if not v['ok'] and v['status'] == C.ST_SAMPLE}
    outs_ok = {kk: v['out'] for kk, v in jres.items() if v['ok']}
    extra_ok = {kk: v['extra_floor'] for kk, v in jres.items() if v['ok'] and 'extra_floor' in v}
    spa_cells = list(getattr(ctx, 'spa_cells', None) or [])
    dd_spa, spa_info = {}, {}
    if spa_cells:                                    # D-061 Q10：已定案格只進 SPA 競爭欄；judge 只在內部用來重建基準與 h，輸出不寫檔、不判讀
        jspa = run_judges(ctx, spa_cells)
        bad = {kk: v for kk, v in jspa.items() if not v['ok']}
        if bad:
            raise C.IncompleteInput('SPA 競爭欄（已定案格，只用於 p）judge：' + '；'.join(f'{c}/{k}：{v["error"]}' for (c, k), v in bad.items()))
        for (c, k), v in jspa.items():
            dd_spa[(c, k)], _ = excess_and_d(ctx, c, k, v['out'])
        spa_info = {c: dict(series_sha256=ctx.series[c]['sha'], n=int(len(ctx.series[c]['r'])),
                            use='只用於層一 SPA 競爭欄計算 p（D-061 Q10）；不報告、不判定；內部 judge 只用於重建基準序列與 h，其判讀捨棄、不寫檔')
                    for c in spa_cells}
    dd, excess_files, rfs = {}, {}, {}
    for (c, k), out in outs_ok.items():
        dd[(c, k)], _ = excess_and_d(ctx, c, k, out)
        for (lab, X), e in dd[(c, k)].items():
            fn = ctx.B.excess_filename(C.STRATEGY_CODE[c], C.BENCH_FILE_CODE[X], f'oosF{ctx.E[:4]}')
            excess_files[f'excess_{ctx.E}{getattr(ctx, "report_suffix", "")}/{c}_{k}_{lab}/{fn}'] = e['frame'].to_csv(float_format='%.17g')
    reading = bvol_reading(list(outs_ok.values()) + list(extra_ok.values())) if outs_ok else None     # 8.5：修正版與舊版附加底線取嚴
    per_cell_reading = {c: bvol_reading([o for (cc, k), o in list(outs_ok.items()) + list(extra_ok.items()) if cc == c]) for c in ctx.cells
                        if any(cc == c for (cc, _) in outs_ok)}
    prow = descriptive_p(ctx, dd, outs_ok, dd_spa) if outs_ok else {}
    cells_rep, summary = {}, []
    for c in ctx.cells:
        n = int(len(ctx.series[c]['r']))
        sample = (n < C.E1_MIN_DAYS) or (c in sample_cells)
        rep = dict(n_days=n, sample_insufficient_8_1=dict(a_n_lt_400=bool(n < C.E1_MIN_DAYS), b_judge_sample_error=bool(c in sample_cells)))
        s15, rf = s1_s5(ctx, c)
        rep['S1_S5'] = s15
        rep['S1_S5_bench_values'] = bench_s15_values(outs_ok, c)
        if c in sample_cells:
            rep['S6'] = dict(note='judge 因評估窗內策略資料過少報錯（8.1(b)），S6-d 不可得', S6_r={col: dsr_safe(ctx.MT, ctx.series[c]['r'] - rf, s6_ns(ctx)[nn])
                                                                                       for col, nn in S6_COLS})
            st6A = st6B = C.ST_SAMPLE
            desc = None
        else:
            rep['S6'] = s6(ctx, c, rf, {kk: v for kk, v in dd.items() if kk[0] == c})
            st6A, st6B = rep['S6']['status_A'], rep['S6']['status_B']
            desc = descriptive_conclusion(ctx, c, reading, prow, outs_ok)
        rep['descriptive_conclusion'] = desc
        computed = dict(BVOL=READING_STATUS.get(reading, C.ST_SAMPLE), DESC_A=(C.ST_PROV if desc and desc['A']['holds'] else C.ST_FAIL),
                        DESC_B=(C.ST_PROV if desc and desc['B']['holds'] else C.ST_FAIL), S6_A=st6A, S6_B=st6B, **s15['status'])
        st, note = statuses(ctx, c, computed, sample)
        rep['status'] = st
        rep['computed_before_overrides'] = computed
        cells_rep[c] = rep
        summary.append(summary_row(ctx, c, st, note, dict(bvol_reading_text=reading, desc_A_text=(desc or {}).get('A', {}).get('text'),
                                                           desc_B_text=(desc or {}).get('B', {}).get('text'),
                                                           desc_B2_sens_text=(desc or {}).get('B2', {}).get('text'))))
    report = dict(
        header=C.SUMMARY_HEADER, addendum_sha256=C.ADDENDUM_SHA, eval_date=ctx.E, run_utc=ctx.run_utc, params=ctx.p.label,
        official_params=ctx.p.is_official(),
        prereg_copy=dict(json_sha256=ctx.jsha, window=ctx.J.get('window'), e50=ctx.J.get('e50'),
                         cells={c: ({k: ctx.J['cells'][c].get(k) for k in PREREG_CELL_KEYS} if not ctx.J['cells'][c].get('locked') else ctx.J['cells'][c])
                                for c in C.CELLS if c in (ctx.J.get('cells') or {})},
                         overall=ctx.J.get('overall'), interim=ctx.J.get('interim'), final=ctx.J.get('final'), note='5.0：只抄、不算'),
        inputs=ctx.inputs_info,
        bvol=dict(reading_5_1_d=reading, reading_status=READING_STATUS.get(reading), per_cell_reading_reference=per_cell_reading,
                  rule='5.1(d)：當日全部 judge 合併取嚴（字面「4 次 judge 全部合併」，D-061 Q3）；per_cell_reading_reference 只供參考',
                  benchlib_v15_mon_audited=bool(ctx.benchlib_audited), t5_audit=getattr(ctx, 't5', None),
                  benchlib_fix_8_5=getattr(ctx, 'bench_fix', None),
                  extra_floor_judges={f'{c}_{k}': judge_summary(o) for (c, k), o in extra_ok.items()},
                  judges={f'{c}_{k}': (judge_summary(v['out']) if v['ok'] else dict(status=v['status'], error=v['error'])) for (c, k), v in jres.items()},
                  required_5_1_b={f'{c}_{k}': required_table(o) for (c, k), o in outs_ok.items()}),
        descriptive_p_5_1_e=[dict(v, spa=v['spa']) for v in prow.values()],
        spa_competitors_q10=spa_info,
        cells=cells_rep,
        pbo_5_4='不適用／樣本不足（5.4）',
        trials=dict(N=ctx.N, N_upper=ctx.N_upper, N_hist=C.N_HIST, N_prereg=C.N_PREREG, N_B=C.N_B, N_B_sens=C.N_B_SENS,
                    N_missing=max(ctx.N - C.N_FAMILY, ctx.N_upper - C.N_FAMILY), V_ann=C.V_ANN, V_per=C.V_PER, registry=ctx.registry_info),
        s6_ruling=C.S6_RULING,
        summary_header=C.SUMMARY_HEADER, summary=summary,
        notes=['「未完成」在摘要表與任何對外說明中一律視同「未達標」（8.4）。',
               '不得寫成「MIX-05 經治理標準通過／不通過」；MIX-05 結論一律先寫 PREREG 判定（0.2(4)）。',
               '本報告不新增候選，N＋0（第九節）；禁止任何「任一基準／任一口徑／任一 σ* 過即算」的讀法（9.3(a)）。'])
    if ctx.E == C.EVAL_DATES[0] and ctx.nav_hist is not None:
        report['hist_s6r_D020'] = hist_s6r(ctx, ctx.nav_hist)
    sfx = getattr(ctx, 'report_suffix', '')                                       # D-067：經授權重跑的第 n 版加 _v<n>，不覆寫前版
    judge_files = {f'judge_{c}_{k}_{ctx.E}{sfx}.json': ctx.B.judge_json(v['out']) for (c, k), v in jres.items() if v['ok']}
    for (c, k), o in extra_ok.items():
        judge_files[f'judge_{c}_{k}_{ctx.E}{sfx}_extra_floor_{C.BENCHLIB_LOCK["benchlib.py"][:8]}.json'] = ctx.B_extra.judge_json(o)
    return report, judge_files, excess_files


def incomplete_report(ctx_like, err):
    st = err.status if isinstance(err, C.GovAddError) and err.status else C.ST_INC_INPUT
    rows = [dict(cell=c, **{k: st for k in GOV_COLS}, S6=st, S1_S5_all='未全部達標', note=f'未完成：{err}（8.4：視同未達標，修正後補跑）')
            for c in getattr(ctx_like, 'cells', C.CELLS)]
    return dict(header=C.SUMMARY_HEADER, addendum_sha256=C.ADDENDUM_SHA, eval_date=ctx_like.E, run_utc=ctx_like.run_utc,
                status=st, error=f'{type(err).__name__}：{err}', summary_header=C.SUMMARY_HEADER, summary=rows,
                inputs=getattr(ctx_like, 'inputs_info', None),
                rule='8.4：未完成不是終局；修正來源、交新版 MANIFEST 或修正程式（14.3）後依 6.2 逾期照跑（late＝true），重跑次數與原因全部揭露。')


def write_outputs(out, ctx, report, judge_files, excess_files):
    for name, txt in judge_files.items():
        report.setdefault('files', {})[name] = out.write_new(name, txt)
    for name, txt in excess_files.items():
        report.setdefault('files', {})[name] = out.write_new(name, txt)
    name = getattr(ctx, 'report_file', None) or C.report_name(ctx.E)
    report['files']['REPORT'] = name
    return out.write_new(name, C.dumps(report))


def write_incomplete(out, ctx_like, err):
    rep = incomplete_report(ctx_like, err)
    name = f'REPORT_INCOMPLETE_{ctx_like.E}_{ctx_like.run_utc.replace(":", "").replace("-", "")}.json'
    out.write_new(name, C.dumps(rep))
    return name, rep


# ================================================================ 序列載入（3.4 凍結列核對）
def load_series(out, E, rec, B):
    rows = [x for x in C.parse_freeze(out.read_text(C.FREEZE_NAME)) if x['eval_date'] == E]
    series = {}
    for c in rec['cells']:
        rr = [x for x in rows if x['cell'] == c]
        if len(rr) != 1:
            raise C.IncompleteSeries(f'{c}：FREEZE_GOVADD.txt 中評估日 {E} 的凍結列數 {len(rr)} ≠ 1（3.4）')
        txt = out.read_text(T1.series_name(E, c))
        if txt is None:
            raise C.IncompleteSeries(f'{c}：序列檔不存在')
        if C.sha_bytes(txt.encode('utf-8')) != rec['series'][c].get('file_sha256'):
            raise C.IncompleteSeries(f'{c}：序列檔位元組 sha 與 T1 紀錄 file_sha256 不同（D-062 m5）')
        base, nav, r = T1.read_series_csv(txt)
        sha = B.series_sha256(r)
        row = rr[0]
        if sha != row['series_sha256'] or sha != rec['series'][c]['series_sha256']:
            raise C.IncompleteSeries(f'{c}：序列 sha {sha[:16]}… 與凍結列／T1 紀錄不同')
        if str(r.index[0].date()) != row['strategy_start'] or str(r.index[-1].date()) != row['end'] or int(row['n']) != len(r):
            raise C.IncompleteSeries(f'{c}：序列首日／末日／筆數與凍結列不同')
        if str(base.date()) != rec['base_date']:
            raise C.IncompleteSeries(f'{c}：序列基期與 T1 紀錄不同')
        series[c] = dict(base=base, nav=nav, r=r, sha=sha)
    return series


def load_spa_series(out, E, rec, B):
    """D-061 Q10：T1 紀錄 spa_only 的已定案格序列（只供 SPA 競爭欄）；sha 須＝T1 紀錄（收件檔另核）。"""
    series = {}
    for c, x in (rec.get('spa_only') or {}).items():
        if c in rec['cells'] or c not in C.CELLS:
            raise C.IncompleteSeries(f'T1 紀錄 spa_only 的格 {c} 不合法（不得同時是報告格）')
        txt = out.read_text(T1.spa_series_name(E, c))
        if txt is None:
            raise C.IncompleteSeries(f'{c}：SPA 競爭欄序列檔不存在')
        if C.sha_bytes(txt.encode('utf-8')) != x['file_sha256']:
            raise C.IncompleteSeries(f'{c}：SPA 競爭欄序列檔 sha 與 T1 紀錄不同')
        base, nav, r = T1.read_series_csv(txt)
        sha = B.series_sha256(r)
        if sha != x['series_sha256'] or len(r) != int(x['n']):
            raise C.IncompleteSeries(f'{c}：SPA 競爭欄序列 sha／筆數與 T1 紀錄不同')
        if str(base.date()) != rec['base_date']:
            raise C.IncompleteSeries(f'{c}：SPA 競爭欄序列基期與 T1 紀錄不同')
        series[c] = dict(base=base, nav=nav, r=r, sha=sha)
    return series


def load_registry():
    """7.4：帳尾 N／N_upper（gov03_registry.tail()，其內先 verify）。"""
    p = C.GOV_DIR / 'gov03_registry.py'
    m = C._load_by_path('gov03_registry', p) if 'gov03_registry' not in sys.modules else sys.modules['gov03_registry']
    try:
        t = m.tail()
    except Exception as e:                           # noqa: BLE001
        raise C.IncompleteInput(f'7.4：gov03_registry verify／tail 不通過：{e}')
    return int(t['N']), int(t['N_upper']), dict(t, gov03_registry_sha256=C.sha_file(p))


# ================================================================ 正式執行
def run_real(E, git=None, now_utc=None):
    """正式執行。前置（任一不符 → 拒跑 rc 5；工具已登記後的拒跑另寫 REFUSED_T2_<D>_<utc>.json，D-062 m2）：
    CODE_GOVADD 相符；REPORT_<D>.json 未產出過；forward JSON、T1 紀錄已 commit 並推送（只新建檔）；FREEZE_GOVADD.txt 只追加核對（D-062 B1）；
    MON 收件檔有已推送版本（D-062 B2）；DECISIONS.md 已推送（T5-AUDIT、BENCHLIB-FIX 列）；0.2(1) 執行前核對。
    D-063：origin 主線須是 HEAD 的祖先；REPORT 既存與重跑次數查 git 所有 ref；曾進過 git 的版本須已推送且＝HEAD；
    有更高版本未推送 → 拒跑；RUNLOG_T2.txt 只追加核對並每次附加一列；採用的收件檔與核對檔須有 DECISIONS 的 MON-APPROVE 列。
    計算區塊內的任何其他例外一律寫 REPORT_INCOMPLETE（未完成（輸入不符）並保留型別，D-062 m3）。"""
    if E not in C.EVAL_DATES:
        raise C.Refused(f'評估日只能是 {C.EVAL_DATES}（6.1）')
    run_utc = now_utc or C.utc_now()
    out = C.OutDir(C.GOVADD, official=True)
    git = git or C.GitRepo()
    code_info = C.verify_code_govadd(official=True)
    try:
        return _run_real_registered(E, out, git, run_utc, code_info)
    except C.Refused as e:
        name = C.write_refusal(out, 'T2', E, run_utc, e)
        C.append_runlog(out, run_utc, E, 'REFUSED', name, C.sha_file(out.root / name) if name else None, e)   # D-063 重要 2
        print(f'[{E}] 拒跑：{e}（{"已寫 " + name if name else "拒跑紀錄寫不出"}）')
        raise


def _report_exists(E, out, git, runlog=None, dec_text=None, run_date=None):
    """D-063 阻擋 2（查 git 所有 ref 與 RUNLOG）＋D-067 重要 1：已有 REPORT 時只有總監 DIRECTOR-RERUN 授權者可重跑（新版本號）。回傳 next_report。"""
    rname = f'REPORT_{E}.json'
    if (not out.exists(rname)) and (any(b is not None for _, b in git.commits_touching(out.root / rname))
                                    or rname in git.ever_added_all(out.root)):
        raise C.Refused(f'{rname} 已產出過（同一評估日只寫一次；含 git 所有 ref）')
    return C.next_report(git, out, E, (runlog or {}).get('rows', ()), dec_text, run_date)


def start_real(E, git=None, now_utc=None):
    """D-065 重要 1 a：兩段式的第一段。核對 CODE、REPORT 未產出、主線（含 ls-remote）、RUNLOG 只追加後，在 RUNLOG_T2.txt 附加一列 START
    （detail 記 DECISIONS sha 與主線 commit）。須 commit 並推送後才可執行計算（--real）。拒跑另寫 REFUSED_T2START_<D>_<utc>.json（不計入重跑次數）。"""
    if E not in C.EVAL_DATES:
        raise C.Refused(f'評估日只能是 {C.EVAL_DATES}（6.1）')
    run_utc = now_utc or C.utc_now()
    out = C.OutDir(C.GOVADD, official=True)
    git = git or C.GitRepo()
    C.verify_code_govadd(official=True)
    try:
        _report_exists(E, out, git)
        om, _ = C.require_head_on_origin(git)
        runlog = C.check_runlog(git, out)
        dec = C.read_decisions(git)
        nxt = _report_exists(E, out, git, runlog, dec['text'], run_utc[:10])
    except C.Refused as e:
        name = C.write_refusal(out, 'T2START', E, run_utc, e)
        print(f'[{E}] START 拒跑：{e}（{"已寫 " + name if name else "拒跑紀錄寫不出"}）')
        raise
    open_, _ = C.runlog_starts(runlog['rows'], E)
    if open_ is not None:
        print(f'[{E}] 注意：前一個 START（{open_["run_utc"]}）沒有結果列，將計為一次被丟棄的執行（D-065 重要 1 c）')
    have = {(r['file'], r['sha256']) for r in runlog['rows'] if r['eval_date'] == E and r['outcome'] == C.VOID_OUTCOME}
    for v in nxt['voided']:                                                           # D-067 重要 1：被平行推送打斷的前版記 VOID 列
        if (v['file'], v['sha256']) not in have:
            C.append_runlog(out, run_utc, E, C.VOID_OUTCOME, v['file'], v['sha256'], '未完成（平行推送）；' + v['authorization'])
    C.append_runlog(out, run_utc, E, 'START', None, None, f'decisions_sha256={dec["sha256"]} origin_main={om}')
    print(f'[{E}] 已在 {C.RUNLOG_NAME} 附加 START（本次將寫 {nxt["file"]}）；請「只」commit RUNLOG、直接接在主線最新 commit 上推送，'
          f'研究分支凍結到 REPORT 推送為止（README 第十四節），立即執行 --real')
    return 0


def _run_real_registered(E, out, git, run_utc, code_info):
    _report_exists(E, out, git)                                                       # 早擋（DECISIONS 讀不到 → 不承認授權）
    origin_main, head = C.require_head_on_origin(git)                                # D-063 阻擋 2；D-065 ls-remote 比對
    jpath = C.FWD / f'forward_eval_v7_{E}.json'
    jb, _ = C.require_committed_and_pushed(git, jpath, jpath.name)
    J = C.json_loads_strict(jb, jpath.name)
    recb, _ = C.require_committed_and_pushed(git, out.root / T1.record_name(E), T1.record_name(E))
    rec = C.json_loads_strict(recb, T1.record_name(E))
    if rec.get('forward_json', {}).get('sha256') != C.sha_bytes(jb):
        raise C.Refused('T1 紀錄引用的 forward JSON sha 與現檔不同')
    want_rows = {(E, c, rec['series'][c]['series_sha256']) for c in rec['cells']}
    _, fcommit, fversions = C.require_append_only(                                     # D-062 B1：3.4 只追加檔
        git, out.root / C.FREEZE_NAME, C.FREEZE_NAME,
        contains=lambda b: want_rows <= {(x['eval_date'], x['cell'], x['series_sha256']) for x in C.parse_freeze(b.decode('utf-8'))})
    receipt = C.check_freeze_receipt_refusing(git, out, E, rec, recb)              # D-061 Q4／D-062 B2
    versions = {kind: C.list_versions(git, out, kind, E) for kind in ('receipt', 'mcheck', 'manifest')}
    for kind, vs in versions.items():                                                 # D-063 重要 1
        C.refuse_unpushed_higher(vs, C.VERSIONED[kind][1].format(E=E) + '<k>')
    runlog = C.check_runlog(git, out)                                                 # D-063 重要 2
    dec = C.read_decisions(git)                                                       # D-061 Q17／D-062 I2
    start = C.require_open_start(git, runlog, E, dec['sha256'], run_utc)             # D-065 重要 1：兩段式 START
    eff_date = start['run_utc'][:10]                                                  # 日期條件（T5、FIX、APPROVE）一律以 START 當日為準
    nxt = _report_exists(E, out, git, runlog, dec['text'], eff_date)                 # D-067 重要 1：授權重跑 → 新版本號
    have = {(r['file'], r['sha256']) for r in runlog['rows'] if r['eval_date'] == E and r['outcome'] == C.VOID_OUTCOME}
    miss = [v['file'] for v in nxt['voided'] if (v['file'], v['sha256']) not in have]
    if miss:
        raise C.Refused(f'{C.RUNLOG_NAME} 沒有前版 {miss} 的 VOID 列：授權重跑須以 --start 重新開始（D-067），拒跑')
    guard = C.Guard02(C.ledger_paths(E))                                              # D-062 I1：執行前
    prior = C.count_prior_runs(out, E, git=git, runlog=runlog, voided=[v['file'] for v in nxt['voided']])   # D-063；D-067 作廢前版計入
    ctx = Ctx(E=E, J=J, jsha=C.sha_bytes(jb), cells=list(rec['cells']), spa_cells=sorted(rec.get('spa_only') or {}), run_utc=run_utc,
              p=Params(), benchlib_audited=False, t5=None, bench_fix=None, end_is_year_end=None, nav_hist=C.NAV_HIST, manifest=None)
    ctx.report_file, ctx.report_suffix = nxt['file'], ('' if nxt['n'] == 1 else f'_v{nxt["n"]}')
    ctx.inputs_info = dict(report_version_d067=dict(n=nxt['n'], file=nxt['file'], voided=nxt['voided'],
                                                    rule='被平行推送打斷且經總監 DIRECTOR-RERUN 授權者以新版本號重跑；前版全部保留並揭露，計入重跑次數'),
                           forward_json_sha256=ctx.jsha, t1_record_sha256=C.sha_bytes(recb), code=code_info, ledger_sha_pre=guard.pre,
                           freeze_append_only_b1=dict(last_commit=fcommit, n_versions=fversions),
                           freeze_receipt_q4=(receipt if not isinstance(receipt, C.GovAddError) else
                                              dict(error=str(receipt), versions=getattr(receipt, 'versions', None))),
                           decisions=dict(sha256=dec['sha256'], commit=dec['commit']), prior_runs_8_4=prior,
                           git_d063=dict(origin_main_commit=origin_main, head_commit=head, mainline_ref=C.MAINLINE_REF,
                                         remote_ls=getattr(git, 'last_remote', None),
                                         rule='origin 主線須是 HEAD 的祖先（D-063 阻擋 2）；主線須＝ls-remote 遠端研究分支（D-065）；供 MON-C 對照'),
                           start_d065=dict(start_run_utc=start['run_utc'], effective_date=eff_date, start_commit=runlog['last_commit'],
                                           rule='兩段式：START 列先 commit 並推送才可計算；有 START 無結果＝被丟棄的執行，計入重跑次數'),
                           runlog_d063=dict(file=C.RUNLOG_NAME, present=runlog['present'], sha256=runlog['sha256'],
                                            last_commit=runlog['last_commit'], n_versions=runlog['n_versions'], n_rows=len(runlog['rows'])),
                           deadline_6_2=dict(t1_lag_trading_days=rec.get('lag_trading_days'), late=rec.get('late'),
                                             rule='窗末後第 20 個交易日內；逾期照跑並揭露（late＝true）'))
    try:
        if isinstance(receipt, C.GovAddError):
            raise receipt
        ctx.inputs_info['mon_approval_d063'] = dict(
            receipt=C.check_mon_approval(dec['text'], receipt, eff_date, 'MON 收件檔'))      # D-063 次要
        fix = C.benchlib_fix_status(dec['text'], eff_date)
        ctx.bench_fix = fix
        t5 = C.t5_audit_status(dec['text'], eff_date, lock=C.effective_lock(fix))
        t5.update(decisions_sha256=dec['sha256'], decisions_commit=dec['commit'])
        ctx.t5, ctx.benchlib_audited = t5, bool(t5['audited'])
        ctx.inputs_info.update(t5_audit_q17=t5, benchlib_fix_8_5=fix)
        if fix:
            ctx.B = C.load_benchlib_fix(fix)
            ctx.B_extra = C.load_benchlib()
        else:
            ctx.B = C.load_benchlib()
        ctx.MT = C.load_mtlib()
        mcheck = C.check_manifest_mon(git, out, E)                                    # D-061 Q5／D-062 B2
        ctx.inputs_info['manifest_check_q5'] = mcheck
        ctx.inputs_info['mon_approval_d063']['manifest_check'] = C.check_mon_approval(dec['text'], mcheck, eff_date, 'MON 核對檔')
        mpath = Path(mcheck['manifest_path'])
        v = T4.validate_manifest(ctx.B, mpath, E, rec)
        ctx.inputs_info['manifest'] = v['info']
        if not v['ok']:
            raise C.IncompleteInput(f'MANIFEST_D（{mpath.name}）：' + '；'.join(v['errors']))
        if v['info']['manifest_sha256'] != mcheck['manifest_sha256']:
            raise C.IncompleteInput('MANIFEST_D 工作目錄內容與 MON 核對的版本不同')
        ctx.manifest = str(mpath)
        ctx.N, ctx.N_upper, reg = load_registry()
        ctx.registry_info = reg
        ctx.series = load_series(out, E, rec, ctx.B)
        ctx.series.update(load_spa_series(out, E, rec, ctx.B))
        ctx.end_is_year_end = bool(rec['oos_end'] == J['window']['end'])     # forward_eval_v7 窗末＝該年證交所最後交易日
        report, jf, ef = compute(ctx)
        report['inputs']['ledger_sha_post'] = guard.check('計算後')                   # D-062 I1
    except C.Refused:
        raise
    except (C.IncompleteInput, C.IncompleteSeries) as e:
        name, _ = write_incomplete(out, ctx, e)
        C.append_runlog(out, run_utc, E, 'INCOMPLETE', name, C.sha_file(out.root / name), e)      # D-063 重要 2
        print(f'[{E}] 未完成：{e}（已寫 {name}；視同未達標，修正後補跑）')
        return 3
    except Exception as e:                                                            # noqa: BLE001 — D-062 m3：不得崩潰而不留紀錄
        err = C.IncompleteInput(f'未預期的例外 {type(e).__name__}：{e}')
        name, _ = write_incomplete(out, ctx, err)
        C.append_runlog(out, run_utc, E, 'INCOMPLETE', name, C.sha_file(out.root / name), err)
        print(f'[{E}] 未完成：{err}（已寫 {name}）')
        return 3
    report['inputs']['guard_0_2_1'] = guard.log
    sha = write_outputs(out, ctx, report, jf, ef)
    guard.check('寫檔後')                                                            # D-062 I1：不符 → Refused（REFUSED 紀錄＋MON 查明）
    C.append_runlog(out, run_utc, E, 'REPORT', ctx.report_file, sha, '已寫 REPORT')                # D-063 重要 2
    for r in report['summary']:
        print(r)
    print(f'已寫 {ctx.report_file}（sha256 {sha}）；請 MON-C 獨立重算後發布，並請總監 commit gov_addendum/')
    return 0


# ================================================================ MON-C 全新 clone 覆核（D-065 阻擋 1 修法 2；D-067；README 第十三、十四節）
GOV_REL = 'research/tw_stock_selection/agents/mix05/gov_addendum'
DEC_REL = 'research/tw_stock_selection/governance/DECISIONS.md'
_STAMP = re.compile(r'_(\d{8}T\d{6}Z)')
PARALLEL_VERDICT = '未完成（平行推送）'


def _vt(vs):
    return [(v['k'], v['file'], v['sha256'], v['status']) for v in (vs or [])]


def derive_start(git, out, E, rows, report_file, tip):
    """D-067 a：不採信 REPORT 自報值，由 git 歷史推導 S。RUNLOG（HEAD 版，已核只追加）中 report_file 的 REPORT 列須恰有一列，
    且緊接在本評估日的 START 列之後；S＝沿 RUNLOG 的 git 歷史（topo 順序，由舊到新）該 START 列首次出現的 commit。回傳 (S, START 列, 列號)。"""
    cut = [i for i, r in enumerate(rows) if r['eval_date'] == E and r['outcome'] == 'REPORT' and r['file'] == report_file]
    if len(cut) != 1:
        raise C.Refused(f'{C.RUNLOG_NAME} 中 {report_file} 的 REPORT 列不是恰好一列（{len(cut)}）')
    si = cut[0] - 1
    if si < 0 or rows[si]['eval_date'] != E or rows[si]['outcome'] != 'START':
        raise C.Refused(f'{C.RUNLOG_NAME} 中 {report_file} 的 REPORT 列前一列不是本評估日的 START')
    srow, p = rows[si], out.root / C.RUNLOG_NAME
    for c in git.history_topo(p, tip):
        b = git.blob_at(c, p)
        try:
            rs = C.parse_runlog(b.decode('utf-8')) if b else []
        except (C.Refused, UnicodeDecodeError):
            continue
        if len(rs) > si and rs[si] == srow:
            return c, srow, si
    raise C.Refused(f'git 歷史中找不到 {C.RUNLOG_NAME} 第 {si + 2} 列 START 首次出現的 commit')


def _first_with_row(git, out, rows, idx, tip):
    p = out.root / C.RUNLOG_NAME
    for c in git.history_topo(p, tip):
        b = git.blob_at(c, p)
        try:
            rs = C.parse_runlog(b.decode('utf-8')) if b else []
        except (C.Refused, UnicodeDecodeError):
            continue
        if len(rs) > idx and rs[idx] == rows[idx]:
            return c
    return None


def _default_protect():
    rel = lambda x: str(Path(x).relative_to(C.REPO))                                  # noqa: E731
    return tuple([rel(C.FWD) + '/', rel(C.GOV_DIR) + '/'] + [rel(C.RS / k) for k in C.LOCKS])


def interruption(git, out, E, rows, report_file, tip, clone, protect):
    """D-068 3d：S（derive_start）到 REPORT 結束 commit（REPORT 檔加入的 commit 與 RUNLOG 中 REPORT 列首次出現的 commit，取後者）之間
    ancestry-path 上的每個 commit，只准改本次輸出（本版 REPORT、judge、excess、REPORT_INCOMPLETE、REFUSED）與 RUNLOG 的追加列（只准追加本 REPORT 列），
    不得是合併 commit。回傳 dict(S, srow, si, end, par, others, forbidden)：
    others＝夾在中間的他人 commit（含合併 commit；比照平行推送）；forbidden＝改到 MON 檔／gov_addendum 其他檔、DECISIONS／governance、forward、鎖定檔，
    或改寫 RUNLOG（一律 FAIL）；par＝與 S 平行的 commit（3a）。"""
    S, srow, si = derive_start(git, out, E, rows, report_file, tip)
    ri = si + 1
    rc = git.adding_commit(out.root / report_file) if hasattr(git, 'adding_commit') else None
    rr = _first_with_row(git, out, rows, ri, tip)
    ends = [c for c in (rc, rr) if c]
    end = ends[-1] if ends else None
    if rc and rr and rc != rr:
        end = rr if git.is_ancestor(rc, rr) else (rc if git.is_ancestor(rr, rc) else None)
    if not end or not git.is_ancestor(S, end):
        raise C.Refused(f'{report_file} 的 REPORT 結束 commit 不是 S 的後代（或 REPORT 檔與 RUNLOG 列分處平行分支）')
    gov_rel = str(Path(os.path.abspath(out.root)).relative_to(Path(os.path.abspath(clone))))
    n = C.report_version_of(E, report_file) or 1
    sfx = '' if n == 1 else f'_v{n}'
    own = re.compile(r'(?:' + re.escape(report_file) + r'|judge_.+_' + re.escape(E + sfx) + r'(?:_extra_floor_[0-9a-f]+)?\.json|'
                     r'excess_' + re.escape(E + sfx) + r'/.+|REPORT_INCOMPLETE_' + re.escape(E) + r'_[^/]+\.json|REFUSED_T2_' + re.escape(E) + r'_[^/]+\.json)')
    others, forbidden = [], []
    rl_rel = f'{gov_rel}/{C.RUNLOG_NAME}'
    for c in git.ancestry(S, end):
        if len(git.parents(c)) > 1:
            others.append((c, '合併 commit'))
        for path in git.changed_paths(c):
            if path == rl_rel:
                b = git.blob_at(c, out.root / C.RUNLOG_NAME)
                try:
                    rs = C.parse_runlog(b.decode('utf-8')) if b else None
                except (C.Refused, UnicodeDecodeError):
                    rs = None
                if rs is None or rs[:ri] != rows[:ri] or len(rs) > ri + 1 or (len(rs) == ri + 1 and rs[ri] != rows[ri]):
                    forbidden.append((c, path + '（非本 REPORT 列的追加）'))
            elif path.startswith(gov_rel + '/'):
                if not own.fullmatch(path[len(gov_rel) + 1:]):
                    forbidden.append((c, path))
            elif any(path == x or (x.endswith('/') and path.startswith(x)) for x in protect):
                forbidden.append((c, path))
            else:
                others.append((c, path))
    par = git.parallel_since(S, tip) if git.is_ancestor(S, tip) else None
    return dict(S=S, srow=srow, si=si, end=end, par=par, others=others, forbidden=forbidden)


def _used_versions(git, out, E, S, inp, need):
    """D-067 c：REPORT 實際採用的收件檔、核對檔＝S 時已推送的最大 k（檔名與 sha 相符），且該核對檔（S 時內容）result＝PASS、所指清單＝REPORT 所記。"""
    errs = []
    rq, mq = inp.get('freeze_receipt_q4') or {}, inp.get('manifest_check_q5') or {}
    for label, used, vs in (('收件檔', rq, need['receipt']), ('核對檔', mq, need['mcheck'])):
        top = vs[-1] if vs else None
        got = (used.get('k'), used.get('file'), used.get('sha256'))
        if top is None or got != (top['k'], top['file'], top['sha256']):
            errs.append(f'{label}：REPORT 採用 {got[:2]}，S 時已推送的最大版本 {top and (top["k"], top["file"])}')
    if need['mcheck']:
        top = need['mcheck'][-1]
        try:
            b = git.blob_at(S, out.root / top['file'])
            if b is None:
                raise C.IncompleteInput(f'S 時沒有 {top["file"]}')
            d = C.parse_tab_file(C._decode(b, top['file']), top['file'], 'check', C.MCHECK_TAG, E,
                                 keys=('manifest_file', 'manifest_sha256', 'result', 'mon', 'utc'))
            if C._one(d, 'result', 1, top['file'])[0] != 'PASS':
                errs.append(f'{top["file"]}（S 時已推送的最大 k）result 不是 PASS')
            if C._one(d, 'manifest_file', 1, top['file'])[0] != mq.get('manifest_file'):
                errs.append(f'{top["file"]} 所指清單與 REPORT 的 manifest_file（{mq.get("manifest_file")}）不同')
        except C.GovAddError as e:
            errs.append(f'{top["file"]}：{e}')
    return errs


def verify_clone(clone, E, git=None, gov_rel=GOV_REL, today=None, dec_rel=DEC_REL, protect=None):
    """唯讀覆核（不寫任何檔）：在直接取自遠端的全新 clone 上覆核本評估日最新一版 REPORT。回傳 dict(result, verdict, checks, row)。
    D-067：凡拿來當基準的值一律由 verify 從 git 歷史自行推導，不採信 REPORT／RUNLOG 自報值。
    1 主線＝ls-remote 遠端研究分支且是 HEAD 的祖先；2 REPORT 已在遠端研究分支；3 本 clone 內所有 REPORT*.json 記錄的 origin_main_commit
    都是遠端研究分支的祖先；3b S（START 列首次出現的 commit）＝REPORT 自報的 start_commit＝origin_main_commit；3c START 列 origin_main＝S 的
    第一個 parent；3a S 之後沒有平行推送；4 三張版本表＝S 時已存在的版本；4c 採用版本＝S 時已推送的最大 k 且核對檔 PASS；5 重跑次數；
    6 RUNLOG 只追加且 REPORT 列 sha 相符；7 第 n≥2 版：前版皆被打斷、S 時的 DECISIONS 有總監授權列、新 START 前有 VOID 列。
    D-068：3d S 到 REPORT 之間的 commit 只准是本次輸出與 RUNLOG 追加列、不得是合併；7 授權列的 interrupt commit 存在、屬前版的打斷 commit
    （與前版 S 平行或夾在前版 S..REPORT 之間）且時間早於前版 REPORT 結束 commit；前版沒有 MON-VERIFY PASS 列（PASS 即終局）；decision 編號已列入 DECISIONS。
    NG 只在 3a／3d 且只因他人 commit（無 forbidden）→ verdict＝未完成（平行推送）（result 仍為 FAIL；總監可依 README 第十四節授權重跑）。"""
    protect = _default_protect() if protect is None else tuple(protect)
    clone = Path(clone)
    git = git or C.GitRepo(clone, remote_url=C.REMOTE_URL)
    out = C.OutDir(clone / gov_rel, official=False)
    checks = []
    rname, rb, rcommit, om, it = f'REPORT_{E}.json', b'', None, None, None

    def ck(name, ok, detail=''):
        checks.append(dict(check=name, ok=bool(ok), detail=str(detail)[:300]))

    try:
        om, head = C.require_head_on_origin(git)
        ck('1 主線＝遠端研究分支且為 HEAD 祖先', True, f'{om}')
        rl = C.check_runlog(git, out)
        rows_all = rl['rows']
        vers = C.report_versions(git, out, E, rows_all)
        if vers:
            n_t, rname = vers[-1]
        else:
            n_t = 1
        rp = out.root / rname
        rb, rcommit = C.require_committed_and_pushed(git, rp, rp.name)
        ck('2 REPORT 已在遠端研究分支', True, f'{rname} {rcommit}')
        rep = C.json_loads_strict(rb, rp.name)
        inp = rep['inputs']
        bad = []
        for n in sorted(os.listdir(out.root)):
            if n.startswith('REPORT') and n.endswith('.json'):
                x = json.loads((out.root / n).read_text(encoding='utf-8'))
                c = ((x.get('inputs') or {}).get('git_d063') or {}).get('origin_main_commit')
                if c and not git.is_ancestor(c, om):
                    bad.append((n, c))
        ck('3 各 REPORT 的 origin_main_commit 皆為遠端研究分支的祖先', not bad, bad or inp['git_d063']['origin_main_commit'])
        it = interruption(git, out, E, rows_all, rname, om, clone, protect)
        S, srow, si, par = it['S'], it['srow'], it['si'], it['par']
        claim = (inp['git_d063'].get('origin_main_commit'), (inp.get('start_d065') or {}).get('start_commit'),
                 (inp.get('start_d065') or {}).get('start_run_utc'))
        ck('3b S＝git 歷史中 START 列首次出現的 commit；REPORT 自報的 start_commit、origin_main_commit、START 時間皆須相符，S 為主線祖先（D-067 a）',
           claim == (S, S, srow['run_utc']) and git.is_ancestor(S, om), f'S={S}（START {srow["run_utc"]}）；REPORT 自報 {claim}')
        m = C.START_DETAIL.fullmatch(srow['detail'])
        fp = git.first_parent(S)
        ck('3c START 列的 origin_main＝S 的第一個 parent（D-067 b）', bool(m) and fp is not None and m.group(2) == fp,
           f'START origin_main={m and m.group(2)}；S^1={fp}')
        ck('3a 遠端研究分支在 S 之後沒有平行推送（以 git 推導的 S 為準；D-066、D-067 a）', par == [], f'S={S}；平行 commit {par}')
        ck('3d S 到 REPORT 之間只有本次輸出與 RUNLOG 追加列、無合併 commit（他人 commit → 未完成（平行推送）；改到 MON 檔／DECISIONS／forward／鎖定檔 → FAIL；D-068）',
           not it['others'] and not it['forbidden'], f'S={S}；REPORT 結束 {it["end"]}；他人 {it["others"][:5]}；禁改 {it["forbidden"][:5]}')
        mc = inp.get('manifest_check_q5') or {}
        need = {}
        for kind, got in (('receipt', inp['freeze_receipt_q4'].get('versions')), ('mcheck', mc.get('check_versions')),
                          ('manifest', mc.get('manifest_versions'))):
            now = C.list_versions(git, out, kind, E)
            need[kind] = [v for v in now if v.get('commit') and git.is_ancestor(v['commit'], S)]   # S 時已存在者全部要揭露
            ck(f'4 版本表 {kind}（S 時已存在的版本須全部揭露，不以 kmax 截斷）', _vt(got) == _vt(need[kind]),
               f'REPORT {_vt(got)}；S 時已存在 {_vt(need[kind])}；clone 全部 {_vt(now)}')
        errs = _used_versions(git, out, E, S, inp, need)
        ck('4c REPORT 採用的收件檔、核對檔＝S 時已推送的最大 k，且該核對檔 result＝PASS（D-067 c）', not errs, errs or 'OK')
        rows = rows_all[:si + 1]
        stamp = rep['run_utc'].replace(':', '').replace('-', '')
        voided = [n for k, n in vers if k < n_t]
        pr = C.count_prior_runs(out, E, git=git, runlog=dict(rows=rows), voided=voided)
        keep = lambda n: (not _STAMP.search(n)) or _STAMP.search(n).group(1) < stamp   # noqa: E731
        pr = dict(pr, incomplete=[n for n in pr['incomplete'] if keep(n)], refused=[n for n in pr['refused'] if keep(n)])
        pr['n_prior_runs'] = len(pr['incomplete']) + len(pr['refused']) + len(pr['discarded_starts']) + len(pr['voided_reports'])
        want = inp['prior_runs_8_4']
        ck('5 重跑次數', (pr['n_prior_runs'], sorted(pr['incomplete']), sorted(pr['refused']), pr['discarded_starts'], pr['voided_reports']) ==
           (want['n_prior_runs'], sorted(want['incomplete']), sorted(want['refused']), want.get('discarded_starts', []),
            sorted(want.get('voided_reports', []))), f'REPORT {want["n_prior_runs"]}；clone {pr["n_prior_runs"]}')
        rr = [r for r in rows_all if r['eval_date'] == E and r['outcome'] == 'REPORT']
        mine = [r for r in rr if r['file'] == rname]
        ck('6 RUNLOG 只追加且 REPORT 列 sha 相符', len(mine) == 1 and mine[0]['sha256'] == C.sha_bytes(rb)
           and all(r['file'] in {n for _, n in vers} for r in rr), rr)
        if n_t == 1:
            ck('7 重跑授權（D-067 重要 1）', True, '第 1 版，無重跑')
        else:
            errs = []
            decb = git.blob_at(S, clone / dec_rel)
            dect = decb.decode('utf-8', 'replace') if decb else ''
            headb = git.blob_at(om, clone / dec_rel)
            headt = headb.decode('utf-8', 'replace') if headb else ''
            try:
                auth = C.rerun_authorizations(dect, E)
            except C.Refused as e:
                auth = {}
                errs.append(str(e))
            vrows = {(r['file'], r['sha256']) for r in rows_all[:si] if r['eval_date'] == E and r['outcome'] == C.VOID_OUTCOME}
            for k, n in vers[:-1]:
                try:
                    b, _ = C.require_committed_and_pushed(git, out.root / n, n)
                    sha = C.sha_bytes(b)
                    if C.verify_passed(dect, n, sha) or C.verify_passed(headt, n, sha):
                        errs.append(f'{n}：DECISIONS 已有其 MON-VERIFY result=PASS 列，PASS 即終局，不得作廢（D-068 a）')
                    a = auth.get((n, sha))
                    if not a or a['date'] > srow['run_utc'][:10]:
                        errs.append(f'{n}：S 時的 DECISIONS 沒有（日期不晚於新 START 的）DIRECTOR-RERUN 授權列')
                    if (n, sha) not in vrows:
                        errs.append(f'{n}：RUNLOG 在新 START 之前沒有 VOID 列')
                    j = interruption(git, out, E, rows_all, n, om, clone, protect)
                    if j['forbidden']:
                        errs.append(f'{n}：其 S..REPORT 之間改到禁改檔 {j["forbidden"][:3]}，屬 FAIL，不得作廢重跑')
                    hits = set(j['par'] or []) | {c for c, _ in j['others']}
                    if not hits:
                        errs.append(f'{n}：其 START（{j["S"]}）之後沒有平行推送或夾入的他人 commit，不屬「被打斷」，不得作廢重跑')
                    if a:
                        x = a['interrupt']
                        if not a['decision_listed']:
                            errs.append(f'{n}：授權列引用的 {a["decision"]} 不在 DECISIONS 表中（D-068 b）')
                        tx, te = git.commit_time(x), git.commit_time(j['end'])
                        if tx is None:
                            errs.append(f'{n}：授權列的 interrupt commit {x} 不存在（D-068 b）')
                        elif x not in hits:
                            errs.append(f'{n}：interrupt commit {x[:12]} 不是前版 START 的平行 commit，也不在其 S..REPORT 之間（D-068 b）')
                        elif te is None or not tx < te:
                            errs.append(f'{n}：interrupt commit 的時間不早於前版 REPORT 結束 commit（事後製造；D-068 b）')
                except C.GovAddError as e:
                    errs.append(f'{n}：{e}')
            ck('7 重跑授權：前版皆被打斷且未經 PASS、S 時的 DECISIONS 有總監授權列（interrupt commit 核對）、新 START 前有 VOID 列（D-067 重要 1、D-068）',
               not errs, errs or [n for _, n in vers[:-1]])
    except (C.GovAddError, KeyError, ValueError, TypeError, AttributeError) as e:
        ck('前置／格式', False, f'{type(e).__name__}：{e}')
        rcommit = om = None
        rb = b''
    ok = bool(checks) and all(c['ok'] for c in checks)
    ng = [c['check'][:2] for c in checks if not c['ok']]
    interrupted = bool(it) and not it['forbidden'] and bool(it['par'] or it['others'])
    verdict = 'PASS' if ok else (PARALLEL_VERDICT if ng and set(ng) <= {'3a', '3d'} and interrupted else 'FAIL')
    tag = {'PASS': 'PASS', 'FAIL': 'FAIL', PARALLEL_VERDICT: 'INCOMPLETE-PARALLEL'}[verdict]
    row = (f'MON-VERIFY report={rname} sha256={C.sha_bytes(rb)} report_commit={rcommit} mainline={om} '
           f'result={tag} auditor=MON-<ID> date={today or C.utc_now()[:10]}')
    return dict(result='PASS' if ok else 'FAIL', verdict=verdict, checks=checks, row=row)


# ================================================================ 合成執行（測試與 MON-B 示範；不得用真實前推資料）
def run_synthetic(folder, E, J, jsha, series, N, N_upper, params, manifest=None, end_is_year_end=True, benchlib_audited=False,
                  nav_hist=None, write=True, B=None, MT=None, spa_series=None, decisions_text=None, bench_fix=None, B_extra=None):
    out = C.OutDir(Path(folder) / 'gov_addendum', official=False) if write else None
    t5 = None
    if decisions_text is not None:                   # D-061 Q17：以 DECISIONS 文字判定（合成）
        t5 = C.t5_audit_status(decisions_text, C.utc_now()[:10], lock=C.effective_lock(bench_fix))
        benchlib_audited = t5['audited']
    ctx = Ctx(E=E, J=J, jsha=jsha, cells=[c for c in C.CELLS if c in series], series={**series, **(spa_series or {})},
              spa_cells=sorted(spa_series or {}), t5=t5, N=int(N), N_upper=int(N_upper),
              registry_info=dict(source='synthetic（注入）'), p=params, manifest=manifest, end_is_year_end=end_is_year_end,
              benchlib_audited=benchlib_audited, nav_hist=nav_hist, run_utc=C.utc_now(), inputs_info=dict(synthetic=True),
              B=B or C.load_benchlib(), MT=MT or C.load_mtlib(), bench_fix=bench_fix, B_extra=B_extra)
    try:
        report, jf, ef = compute(ctx)
    except (C.IncompleteInput, C.IncompleteSeries) as e:
        rep = incomplete_report(ctx, e)
        if write:
            write_incomplete(out, ctx, e)
        return rep, None, None
    if write:
        write_outputs(out, ctx, report, jf, ef)
    return report, jf, ef


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--start', action='store_true', help='兩段式第一段：附加 START 列（D-065）')
    g.add_argument('--real', action='store_true', help='兩段式第二段：計算（START 須已 commit 並推送）')
    g.add_argument('--verify', metavar='CLONE', help='MON-C 在全新 clone 上唯讀覆核 REPORT（D-065；不寫任何檔）')
    ap.add_argument('--eval-date', required=True)
    a = ap.parse_args()
    try:
        if a.verify:
            r = verify_clone(a.verify, a.eval_date)
            for c in r['checks']:
                print(('OK  ' if c['ok'] else 'NG  ') + c['check'] + '：' + c['detail'])
            print(f'判定：{r["verdict"]}')
            print(r['row'])
            sys.exit(0 if r['result'] == 'PASS' else 4)
        sys.exit(start_real(a.eval_date) if a.start else run_real(a.eval_date))
    except C.Refused as e:
        print(f'拒跑：{e}')
        sys.exit(5)


if __name__ == '__main__':
    main()
