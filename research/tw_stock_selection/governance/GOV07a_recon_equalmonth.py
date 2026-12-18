#!/usr/bin/env python3
"""GOV07a 對帳版（等長月口徑）：與原稿 GOV07、MON 重算、REP 複核「口徑 A」同一近似，只供對帳；送審數字以 GOV07a_reachability.py（正式日曆口徑）為準。
本檔是 GOV07a 第一次重算（2026-12-18 台北 15:29～16:00 執行）的程式，其後只改了輸出檔名、表頭與 --render-only 選項。

性質：描述性模擬，試驗數 +0。不跑任何策略回測、不新增試驗、不改既有檔、不連網。
不讀任何前推或實盤目錄（live_tracking、o_forward_infra_live、各題 forward 子目錄、SURGE 前推或實盤淨值）。
只讀：
  agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz（V_MASK、V_BRIDGE 既有回測淨值，至 2026-10-22）
  /home/user/-/xq_scripts/site/navs_official.csv.gz 的 E0|W10_70 欄（正式引擎既有回測淨值；逐列串流讀取，
      讀到日期 > 2026-10-22 即停，其後各列一律不讀）
  agents/s69_forward_validation_plan/PLAN_FROZEN.json（S69 界線；登記文件，不是淨值）
  benchmark/benchlib.py 與其本機輸入（B-0050 帳戶、B-VOL、日利率），截至 2026-10-22
  governance/GOV07_reachability_results.json、agents/mon_gov07/mon_recalc_results.json（只供對帳）
與 GOV07_reachability.py 的差別（詳見 GOV07a_CHANGES.txt）：
  1. 主版本改為 V_MASK（完全照現行凍結規則），V_BRIDGE 與 E0|W10_70 並列。
  2. σ* 與 h 用同一口徑：登記版本回測淨值、訓練段 (基期, 2026-10-22] 的對數波動（原稿 B-VOL 用 2008～2012 的 24.76%、h 卻用全期波動）。
     原稿口徑另跑一組供對帳。
  3. 每格並列「只算統計關」與「全部關卡（統計關＋S1～S5）」；另加 BENCH-01 的 W2、W3 近似。
  4. k＝1／5／6／7 與單尾 2.5% 並列。
  5. 同一條路徑上加算 S69 十年計畫（年度檢視、有效與停用界線）。
  6. 評估期 4／6／10 年取自同一條 10 年路徑的前段（巢狀），月＝每年 12 個等長區間（約 20.46 個交易日）。
用法：python3 -I -B research/tw_stock_selection/governance/GOV07a_recon_equalmonth.py [--reps N] [--procs P] [--render-only]
      預設 20,000 次、3 個行程。亂數種子寫死，結果與行程數無關，重跑逐位相同。
輸出：governance/GOV07a_recon_equalmonth_results.json、governance/GOV07a_RECON_EQUALMONTH_TABLE.txt
"""
import os
for _v in ('OMP_NUM_THREADS', 'OPENBLAS_NUM_THREADS', 'MKL_NUM_THREADS'):
    os.environ.setdefault(_v, '1')
import gzip, json, math, sys, time
from pathlib import Path
from multiprocessing import Pool
import numpy as np, pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
RS = HERE.parent
sys.path.insert(0, str(RS / 'benchmark'))
import benchlib as B  # noqa: E402

SEED = 2026121801                 # GOV07a 專用種子（與原稿 20261218、MON 的亂數流都不同）
REPS = 20000
CHUNK = 500
YEARS = (4, 6, 10)
NMON = 120                        # 10 年路徑＝120 個等長「月」
T10 = 2455                        # 10 年×245.54
BLOCK_MAIN = 21
BLOCKS_SENS = (1, 63, 126, 252)
ALPHA = 0.05
KS = (1, 5, 6, 7)
ZK = {k: float(stats.norm.ppf(1 - ALPHA / k)) for k in KS}
Z025 = float(stats.norm.ppf(0.975))
CUT = pd.Timestamp('2026-10-22')  # 一切輸入的截止日（S75 v3 淨值檔末日；早於 S69 起算日 2026-11-12）
NAV75 = RS / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
NAVOFF = Path('/home/user/-/xq_scripts/site/navs_official.csv.gz')
S69PLAN = RS / 'agents/s69_forward_validation_plan/PLAN_FROZEN.json'
SIG_ORIG = None                   # 原稿口徑的 σ*（V_BRIDGE 2008～2012），build 時算
COLS = ('d_0050', 'd_BVOL', 'dt_0050', 'dt_BVOL')
ME_I = np.round(np.arange(1, NMON + 1) * T10 / NMON).astype(int) - 1      # 月底位置（0 起算）
TY = {y: int(ME_I[12 * y - 1] + 1) for y in YEARS}                         # 982／1473／2455
S_THR = dict(S1=0.06, S2=-0.20, S3_worst=-0.10, S4=0.80, S5=0.8)

# 設定：名稱 →（淨值來源、欄、σ* 口徑）
CONFIGS = {
    'MASK': dict(src='s75', col='V_MASK', sig='full', label='V_MASK（完全照現行凍結規則的 2008 起連續帳戶回測）；σ*、h 取全期'),
    'MASK_s2476': dict(src='s75', col='V_MASK', sig='orig', label='V_MASK；B-VOL 的 σ* 沿用原稿 24.76%（2008～2012），h 取全期（對 MON 3.5 對帳用）'),
    'BRIDGE_orig': dict(src='s75', col='V_BRIDGE', sig='orig', label='V_BRIDGE；原稿口徑（σ* 24.76%、h 全期；對原稿與 MON 對帳用）'),
    'BRIDGE': dict(src='s75', col='V_BRIDGE', sig='full', label='V_BRIDGE（2013 年以事後設計口徑銜接）；σ*、h 取全期'),
    'E0W1070': dict(src='off', col='E0|W10_70', sig='full', label='E0|W10_70 正式引擎回測（2015-07-01 起）；σ*、h 取其全期'),
}


def read_official():
    """串流讀取，日期 > CUT 即停；不讀其後任何一列。"""
    rows = []
    with gzip.open(NAVOFF, 'rt', encoding='utf8') as f:
        head = f.readline().rstrip('\n').split(',')
        j = head.index('E0|W10_70')
        for line in f:
            d = line[:10]
            if d > CUT.strftime('%Y-%m-%d'):
                break
            rows.append((d, float(line.rstrip('\n').split(',')[j])))
    s = pd.Series([v for _, v in rows], index=pd.to_datetime([d for d, _ in rows]))
    return s


_CACHE = {}


def build(name):
    if name in _CACHE:
        return _CACHE[name]
    c = CONFIGS[name]
    if c['src'] == 's75':
        nv = pd.read_csv(NAV75, parse_dates=['date']).set_index('date')
        assert nv.index[-1] == CUT
        nav = nv[c['col']]
    else:
        nav = read_official()
        assert nav.index[-1] <= CUT
    base = nav.index[0]
    s = nav.pct_change().dropna()
    D = B.Data(start=base)
    rf = pd.Series(D.rf, index=D.IDX).reindex(s.index)
    sig_full = B.log_vol(s)
    if c['src'] == 's75':
        nvb = pd.read_csv(NAV75, parse_dates=['date']).set_index('date')['V_BRIDGE'].pct_change().dropna()
        last2012 = nvb.index[nvb.index.year == 2012][-1]
        sig_orig, _ = B.sigma_star_from_returns(nvb, base, last2012)
    else:
        sig_orig = float('nan')
    sig = sig_full if c['sig'] == 'full' else sig_orig
    b0 = B.b_0050(D)['ret'].reindex(s.index)
    bv = B.b_vol(D, sig)['ret'].reindex(s.index)
    h0 = sig_full / B.log_vol(b0); hv = sig_full / B.log_vol(bv)
    df = pd.DataFrame({'d_0050': s - b0, 'd_BVOL': s - bv, 'dt_0050': (s - rf) - h0 * (b0 - rf), 'dt_BVOL': (s - rf) - hv * (bv - rf),
                       'rs': s, 'rf': rf, 'b0': b0, 'bv': bv})
    assert np.isfinite(df.to_numpy()).all()
    sig50_train = B.sigma_0050(D, base, CUT)
    sig50_pre = B.sigma_0050(D, B.E50_FIRST, CUT)
    dpy = len(s) / ((s.index[-1] - base).days / 365.25)
    if c['src'] == 's75':
        last2018 = s.index[s.index.year == 2018][-1]
        seg = {'full': (base, CUT), 'early': (base, last2018), 'late': (last2018, CUT)}
    else:
        seg = {'full': (base, CUT)}
    out = dict(df=df, base=base, sig=sig, sig_full=sig_full, sig_orig=sig_orig, h0=h0, hv=hv, dpy=dpy, seg=seg,
               sig50_train=sig50_train, sig50_pre=sig50_pre, h1_possible=bool(sig >= max(sig50_train, sig50_pre)))
    _CACHE[name] = out
    return out


def seg_df(cfg, k):
    a, b = cfg['seg'][k]
    df = cfg['df']
    return df[(df.index > a) & (df.index <= b)]


def describe(x, dpy):
    m, se, t = B.hac_mean_t(x)
    sd = x.std(ddof=1)
    return dict(T=int(len(x)), mean_ann_pp=float(m * dpy * 100), te_ann_pp=float(sd * math.sqrt(dpy) * 100), ir_ann=float(m / sd * math.sqrt(dpy)),
                skew=float(stats.skew(x)), kurt=float(stats.kurtosis(x, fisher=False)), ac1=float(np.corrcoef(x[1:], x[:-1])[0, 1]),
                t_iid=float(m / sd * math.sqrt(len(x))), t_hac=float(t))


def scenarios(cfg, pool):
    """回傳 [(代號, 說明, shift4（加在四條受檢序列上）, c_rs（加在策略日報酬上；None＝不算其他關卡）)]"""
    mean = {k: seg_df(cfg, k)[list(COLS)].to_numpy().mean(0) for k in cfg['seg']}
    out = []
    m = mean[pool]
    if pool in ('full', 'late'):
        out.append((f'N0_{pool}', '無效：四條受檢序列的真實平均都是 0（各欄去均值）', -m, -m[0]))
        for j, cn in enumerate(COLS):
            out.append((f'NB{j}_{pool}', f'無效邊界：只有 {cn} 的真實平均為 0，其餘照歷史關係', np.full(4, -m[j]), None))
    out.append((f'I_{pool}', {'full': '未來像全期', 'early': '未來像 2008～2018', 'late': '未來像 2019～2026'}[pool], np.zeros(4), 0.0))
    if pool == 'late' and 'full' in mean:
        c = mean['full'][0] - m[0]
        out.append(('II_full_lateTE', '日超額平均同全期，但起伏維持 2019 年後水準', np.full(4, c), c))
    return out


def run_task(args):
    name, pool, block, reps = args
    t0 = time.time()
    cfg = build(name)
    P = seg_df(cfg, pool)[list(COLS) + ['rs', 'rf', 'b0', 'bv']].to_numpy()
    n = len(P); nb = int(math.ceil(T10 / block)); off = np.arange(block)
    pi = list(cfg['seg']).index(pool)
    rng = np.random.default_rng([SEED, list(CONFIGS).index(name), pi, block])
    scen = scenarios(cfg, pool)
    plan = json.loads(S69PLAN.read_text(encoding='utf8'))
    UT = [l['efficacy_t_min'] for l in plan['looks']]; FT = [l['futility_t3_max'] for l in plan['looks']]
    PRAG = [l['pragmatic_stop_if_m_lt0'] for l in plan['looks']]
    # 累計器
    acc = {code: {y: {} for y in YEARS} for code, *_ in scen}
    brn = {y: np.zeros(4) for y in YEARS}      # 分支份額（S、H1、H2、L；與情境無關，因平移不改變波動）

    def add(code, y, key, v, vec=False):
        d = acc[code][y]
        d[key] = d.get(key, 0.0) + (np.asarray(v, float) if vec else float(np.sum(v)))

    for a in range(0, reps, CHUNK):
        k = min(CHUNK, reps - a)
        st = rng.integers(0, n, size=(k, nb))
        idx = ((st[:, :, None] + off[None, None, :]) % n).reshape(k, nb * block)[:, :T10]
        X = P[idx]                                            # k×T10×8
        rs = X[:, :, 4]; rf = X[:, :, 5]
        # ---- 與情境無關的量
        S4c = {}; EX = {}; VR = {}
        navb0 = np.cumprod(1 + X[:, :, 6], axis=1); navbv = np.cumprod(1 + X[:, :, 7], axis=1)
        ddb0 = navb0 / np.maximum(np.maximum.accumulate(navb0, axis=1), 1.0) - 1
        ddbv = navbv / np.maximum(np.maximum.accumulate(navbv, axis=1), 1.0) - 1
        meb0 = np.concatenate([np.ones((k, 1)), navb0[:, ME_I]], axis=1)
        for y in YEARS:
            T = TY[y]; q = B.nw_lag(T)
            x = X[:, :T, :4]
            mu = x.mean(1); Y = x - mu[:, None, :]
            m2 = (Y ** 2).mean(1); m3 = (Y ** 3).mean(1); m4 = (Y ** 4).mean(1)
            S = m2.copy()
            for j in range(1, q + 1):
                S += 2 * (1 - j / (q + 1)) * (Y[:, j:, :] * Y[:, :-j, :]).sum(1) / T
            S4c[y] = dict(mean=mu, sd=np.sqrt(m2 * T / (T - 1)), skew=m3 / m2 ** 1.5, kurt=m4 / m2 ** 2, hac_se=np.sqrt(np.maximum(S, 1e-300) / T))
            ex = rs[:, :T] - rf[:, :T]
            EX[y] = (ex.mean(1), ex.std(1, ddof=1))
            vr = rs[:, :T].std(1, ddof=1) / X[:, :T, 7].std(1, ddof=1)
            VR[y] = vr
            isS = (vr >= 0.8) & (vr <= 1.25); isH = vr > 1.25; isL = vr < 0.8
            brn[y] += np.array([isS.sum(), (isH.sum() if cfg['h1_possible'] else 0), (0 if cfg['h1_possible'] else isH.sum()), isL.sum()])
        del Y
        # ---- 各情境
        for code, desc, sh, c in scen:
            stat = {}
            for y in YEARS:
                T = TY[y]; s4 = S4c[y]
                mu = s4['mean'] + sh[None, :]
                sr = mu / s4['sd']
                den = np.sqrt(np.maximum(1 - s4['skew'] * sr + (s4['kurt'] - 1) / 4 * sr * sr, 1e-12))
                zp = sr * math.sqrt(T - 1) / den; th = mu / s4['hac_se']
                both = {}
                for kk in KS:
                    ok = (zp >= ZK[kk]) & (th >= ZK[kk])
                    both[kk] = ok.all(1)
                    add(code, y, f'stat_k{kk}', both[kk])
                    if kk == 1:
                        add(code, y, 'either_k1', (ok[:, 0] & ok[:, 2]) | (ok[:, 1] & ok[:, 3]))
                        add(code, y, 'single_k1', ok.sum(0), vec=True)
                        add(code, y, 'single_hac_k1', (th >= ZK[1]).sum(0), vec=True)
                        add(code, y, 'gate0050_k1', ok[:, 0] & ok[:, 2])
                        add(code, y, 'd_only_k1', ok[:, 0] & ok[:, 1])
                okb = (zp >= Z025) & (th >= Z025)
                add(code, y, 'stat_a025', okb.all(1))
                stat[y] = both
            if c is None:
                continue
            nav = np.cumprod(1 + rs + c, axis=1)
            dd = nav / np.maximum(np.maximum.accumulate(nav, axis=1), 1.0) - 1
            me = np.concatenate([np.ones((k, 1)), nav[:, ME_I]], axis=1)          # k×121
            ddm = me / np.maximum.accumulate(me, axis=1) - 1
            r12 = me[:, 12:] / me[:, :-12] - 1
            ye = me[:, ::12]; yr = ye[:, 1:] / ye[:, :-1] - 1                      # k×10
            # S69（同一起點近似；10 次年度檢視全部在 10 年路徑上）
            xm = me[:, 1:] / me[:, :-1] - meb0[:, 1:] / meb0[:, :-1]              # 月超額（簡單報酬相減）
            eff_at = np.full(k, 99); stop_at = np.full(k, 99)
            for look in range(1, 11):
                w = xm[:, :12 * look]; mean = w.mean(1); se = w.std(1, ddof=1) / math.sqrt(12 * look)
                t = mean / se; t3 = (mean - 0.0025) / se
                alive = (eff_at == 99) & (stop_at == 99)
                e = alive & (t >= UT[look - 1])
                eff_at[e] = look
                s_ = alive & ~e & ((t3 <= FT[look - 1]) | (PRAG[look - 1] & (mean < 0)))
                stop_at[s_] = look
                if look == 10:
                    term = alive & ~e & ~s_ & (mean * 12 < 0.03)
            eff10 = eff_at <= 10
            for y in YEARS:
                T = TY[y]; g = {}
                g['S1'] = me[:, 12 * y] ** (1 / y) - 1 >= S_THR['S1']
                g['S2'] = ddm[:, :12 * y + 1].min(1) >= S_THR['S2']
                yy = yr[:, :y]
                g['S3'] = ((yy < 0).sum(1) <= math.floor(3 * y / 19)) & (yy.min(1) >= S_THR['S3_worst'])
                g['S4'] = (r12[:, :12 * y - 11] > 0).mean(1) >= S_THR['S4']
                g['S5'] = (EX[y][0] + c) / EX[y][1] * math.sqrt(252) >= S_THR['S5']
                s15 = g['S1'] & g['S2'] & g['S3'] & g['S4'] & g['S5']
                # MON 口徑（每 21 個交易日為一個月）供對帳
                m21 = np.concatenate([np.ones((k, 1)), nav[:, np.arange(20, T, 21)]], axis=1)
                s2m = (m21 / np.maximum.accumulate(m21, axis=1) - 1).min(1) >= S_THR['S2']
                s4m = (m21[:, 12:] / m21[:, :-12] - 1 > 0).mean(1) >= S_THR['S4']
                s15m = g['S1'] & s2m & g['S3'] & s4m & g['S5']
                # BENCH-01 judge 的 W2、W3（近似；不含 W1 的夏普差檢定與 B-VOL(σ_ref)）
                Sm = -dd[:, :T].min(1); B0m = -ddb0[:, :T].min(1); BVm = -ddbv[:, :T].min(1); vr = VR[y]
                w2v = nav[:, T - 1] > navbv[:, T - 1]; w20 = nav[:, T - 1] > navb0[:, T - 1]
                w3v = Sm <= BVm + 0.05; w30 = Sm <= B0m + 0.05
                isH = vr > 1.25
                if cfg['h1_possible']:
                    wH = w20 & (Sm <= B0m) & (Sm <= vr * BVm + 0.05)
                else:
                    wH = w2v & w3v & w20 & w30
                w23 = np.where(isH, wH, w2v & w3v)
                for nm, v in g.items():
                    add(code, y, nm, v)
                add(code, y, 'S1to5', s15); add(code, y, 'S1to5_m21', s15m); add(code, y, 'S2_m21', s2m); add(code, y, 'W23', w23)
                add(code, y, 'S2_and_S3', g['S2'] & g['S3'])
                eff_by = eff_at <= y; stop_by = stop_at <= y
                add(code, y, 's69_eff_by_eval', eff_by); add(code, y, 's69_stop_by_eval', stop_by)
                for kk in KS:
                    b_ = stat[y][kk]
                    add(code, y, f'all_k{kk}', b_ & s15)
                    add(code, y, f'allW_k{kk}', b_ & s15 & w23)
                    add(code, y, f'stat_k{kk}_or_s69eff', b_ | eff10)
                    add(code, y, f'stat_k{kk}_and_s69stop', b_ & stop_by)
                    add(code, y, f'stat_k{kk}_not_stopped', b_ & ~stop_by)
                    add(code, y, f'all_k{kk}_not_stopped', b_ & s15 & ~stop_by)
                    add(code, y, f's69eff_and_fail_k{kk}', eff10 & ~b_)
                    add(code, y, f's69eff_and_failall_k{kk}', eff10 & ~(b_ & s15))
                add(code, y, 'all_k1_m21', stat[y][1] & s15m)
                add(code, y, 's69_eff10', eff10); add(code, y, 's69_term_stop', term)
                add(code, y, 's69_stop_any', stop_at <= 10)
    res = {}
    for code, desc, sh, c in scen:
        res[code] = dict(desc=desc, pool=pool, has_gates=c is not None, cells={})
        for y in YEARS:
            res[code]['cells'][str(y)] = {kk: (float(v) / reps if np.ndim(v) == 0 else [float(z) / reps for z in v]) for kk, v in acc[code][y].items()}
    return dict(name=name, pool=pool, block=block, scen=res, branch={str(y): (brn[y] / reps).tolist() for y in YEARS}, secs=time.time() - t0)


def hist_metrics(cfg):
    """歷史各段的 S1～S5（benchlib.metrics；描述性）。"""
    out = {}
    for k, (a, b) in cfg['seg'].items():
        sub = seg_df(cfg, k)
        m = B.metrics(sub['rs'], sub['rf'], a)
        m0 = B.metrics(sub['b0'], sub['rf'], a)
        yrs = len([v for v in m['yearly']])
        out[k] = dict(start=str(a.date()), end=str(b.date()), cagr=m['cagr'], cagr_0050=m0['cagr'], mdd_monthend=m['mdd_monthend'], mdd_daily=m['mdd_daily'],
                      n_loss_years=m['n_loss_years'], worst_year=m['worst_year'], pos12_share=m['pos12_share'], sharpe=m['sharpe'], n_cal_years=yrs,
                      S1=bool(m['cagr'] >= 0.06), S2=bool(m['mdd_monthend'] >= -0.20), S3=bool(m['n_loss_years'] <= math.floor(3 * yrs / 19) and m['worst_year'] >= -0.10),
                      S4=bool(m['pos12_share'] >= 0.80), S5=bool(m['sharpe'] >= 0.8))
    return out


def main():
    reps = REPS; procs = 3
    av = sys.argv[1:]
    if '--render-only' in av:
        O = json.loads((HERE / 'GOV07a_recon_equalmonth_results.json').read_text(encoding='utf8'))
        (HERE / 'GOV07a_RECON_EQUALMONTH_TABLE.txt').write_text(render(O), encoding='utf8')
        return
    if '--reps' in av:
        reps = int(av[av.index('--reps') + 1])
    if '--procs' in av:
        procs = int(av[av.index('--procs') + 1])
    suffix = '' if reps == REPS else f'_TEST{reps}'
    tasks = []
    for name in CONFIGS:
        cfg = build(name)
        blocks = (BLOCK_MAIN,) + (BLOCKS_SENS if name == 'MASK' else ())
        for blk in blocks:
            for pool in cfg['seg']:
                tasks.append((name, pool, blk, reps))
    t0 = time.time()
    with Pool(procs) as p:
        results = []
        for r in p.imap(run_task, tasks):
            results.append(r)
            print('done', r['name'], r['pool'], 'block', r['block'], '%.0fs' % r['secs'], 'elapsed %.0fs' % (time.time() - t0), flush=True)
    OUT = dict(label='GOV07a 可達性重算表（描述性；試驗數 +0；統計關主要格子可與 MON 重算對帳；全部關卡欄、S69 欄、E0|W10_70 欄未經第三方重現）',
               seed=SEED, reps=reps, chunk=CHUNK, block_main=BLOCK_MAIN, blocks_sens=list(BLOCKS_SENS), years=list(YEARS), T_by_years={str(y): TY[y] for y in YEARS},
               alpha=ALPHA, z_k={str(k): ZK[k] for k in KS}, z_a025=Z025, cols=list(COLS), cutoff=str(CUT.date()), S_thresholds=S_THR, configs={}, cells={})
    for name, c in CONFIGS.items():
        cfg = build(name)
        pp = dict(label=c['label'], base=str(cfg['base'].date()), sigma_star_used=cfg['sig'], sigma_full=cfg['sig_full'], sigma_orig_2008_2012=cfg['sig_orig'],
                  h_B0050=cfg['h0'], h_BVOL=cfg['hv'], days_per_year=cfg['dpy'], sigma0050_train=cfg['sig50_train'], sigma0050_preoos=cfg['sig50_pre'],
                  h1_branch_possible=cfg['h1_possible'], segments={}, hist_S1to5=hist_metrics(cfg), scen_params={})
        for k in cfg['seg']:
            sub = seg_df(cfg, k)
            pp['segments'][k] = {cn: describe(sub[cn].to_numpy(), cfg['dpy']) for cn in COLS}
            for code, desc, sh, cc in scenarios(cfg, k):
                mu = sub[list(COLS)].to_numpy().mean(0) + sh; sd = sub[list(COLS)].to_numpy().std(0, ddof=1)
                pp['scen_params'][code] = dict(desc=desc, pool=k, true_mean_ann_pp=[float(v * cfg['dpy'] * 100) for v in mu],
                                               true_ir_ann=[float(v) for v in mu / sd * math.sqrt(cfg['dpy'])])
        OUT['configs'][name] = pp
    for r in results:
        OUT['cells'].setdefault(r['name'], {}).setdefault('block%d' % r['block'], {}).update(r['scen'])
        OUT['cells'][r['name']].setdefault('branch_share_S_H1_H2_L', {}).setdefault('block%d' % r['block'], {})[r['pool']] = r['branch']
    dpy = OUT['configs']['MASK']['days_per_year']
    OUT['need_ir_ann'] = {f'k{k}': {str(y): ZK[k] / math.sqrt(TY[y] - 1) * math.sqrt(dpy) for y in YEARS} for k in KS}
    (HERE / f'GOV07a_recon_equalmonth_results{suffix}.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1), encoding='utf8')
    txt = render(OUT)
    (HERE / f'GOV07a_RECON_EQUALMONTH_TABLE{suffix}.txt').write_text(txt, encoding='utf8')
    print(txt)
    print('total secs %.0f' % (time.time() - t0))


# ================================================================ 文字表
def pc(v):
    return '%.1f%%' % (v * 100)


def render(O):
    L = []; w = L.append
    C = O['cells']; Y = [str(y) for y in O['years']]
    bm = 'block%d' % O['block_main']

    def cell(name, code, y, key, blk=bm):
        try:
            return C[name][blk][code]['cells'][y][key]
        except KeyError:
            return None

    def row(name, code, key, blk=bm, f=pc):
        return '／'.join((f(cell(name, code, y, key, blk)) if cell(name, code, y, key, blk) is not None else '—') for y in Y)

    def rng2(name, codes, key, blk=bm):
        out = []
        for y in Y:
            v = [cell(name, c, y, key, blk) for c in codes]
            out.append('%.1f～%.1f%%' % (min(v) * 100, max(v) * 100))
        return '／'.join(out)

    w('【對帳版：等長月口徑，不是送審數字；送審數字見 GOV07a_REACHABILITY_TABLE.txt】')
    w('GOV07a 對帳表（B 案：事前單一假設確認題）　產生：GOV07a_recon_equalmonth.py　種子 %d　每格 %d 次　循環區塊拔靴（主：%d 日）' % (O['seed'], O['reps'], O['block_main']))
    w('性質：描述性模擬，試驗數 +0；未跑策略回測；未讀任何前推或實盤淨值；輸入一律截至 %s。' % O['cutoff'])
    w('重現狀態：「只算統計關」k＝1 的主要格子可與 MON 獨立重算（agents/mon_gov07）對帳，見第九節；')
    w('　　　　　「全部關卡」欄、W2／W3 欄、S69 欄、E0|W10_70 欄、長區塊敏感度**未經第三方重現**。')
    w('評估期 4／6／10 年＝%s 個交易日，取自同一條 10 年模擬路徑的前段；月＝每年 12 個等長區間（約 20.46 日），年＝12 個月。' % '／'.join(str(O['T_by_years'][y]) for y in Y))
    w('格內數字一律為 4 年／6 年／10 年。每格抽樣誤差（一個標準誤）最大約 0.35 個百分點。')
    w('')
    w('〇、三個版本各是什麼（B4(a)）')
    w('| 設定 | 內容 | 基期 | σ*（B-VOL 目標波動） | h 對 0050／對 B-VOL | 每年交易日 | σ0050 訓練段／登記前全期 | 高波動時走 H1 分支 |')
    w('|---|---|---|---|---|---|---|---|')
    for n, p in O['configs'].items():
        w('| %s | %s | %s | %.4f | %.4f／%.4f | %.2f | %.4f／%.4f | %s |' % (n, p['label'], p['base'], p['sigma_star_used'], p['h_B0050'], p['h_BVOL'], p['days_per_year'],
                                                                 p['sigma0050_train'], p['sigma0050_preoos'], '是' if p['h1_branch_possible'] else '否（走 H2）'))
    w('')
    w('一、參數（年化＝日值×每年交易日；對 0050 的 d／對 B-VOL 的 d／d̃ 對 0050／d̃ 對 B-VOL）')
    w('| 設定 | 段 | 日數 | 年化算術超額(pp) | 追蹤誤差(pp) | 資訊比率 | t(HAC) |')
    w('|---|---|---|---|---|---|---|')
    segn = {'full': '全期', 'early': '2008～2018', 'late': '2019～2026'}
    for n, p in O['configs'].items():
        for k, s in p['segments'].items():
            w('| %s | %s | %d | %s | %s | %s | %s |' % (n, segn[k], s['d_0050']['T'], '／'.join('%.2f' % s[c]['mean_ann_pp'] for c in O['cols']),
                                                '／'.join('%.2f' % s[c]['te_ann_pp'] for c in O['cols']), '／'.join('%.3f' % s[c]['ir_ann'] for c in O['cols']),
                                                '／'.join('%.2f' % s[c]['t_hac'] for c in O['cols'])))
    w('')
    w('二、歷史上各段是否符合 S1～S5（benchlib.metrics，實際日曆；描述性）')
    w('門檻：S1 年化 ≥6%；S2 月底最大回撤 ≤20%；S3 虧損年數 ≤floor(3·年數÷19) 且最差年 ≥−10%；S4 滾動 12 個月為正 ≥80%；S5 夏普 ≥0.8。')
    w('注意：benchlib.metrics 的年度報酬不含基期所在的那一年（2008、2015、2018 之後段為 2019 起），所以 2008 年不在「最差年」內；首年如何補計以登記文件為準。')
    w('| 設定 | 段 | 年化 | 0050 年化 | 月底最大回撤 | 虧損年數／計入年數 | 最差年 | 滾動 12 月為正 | 夏普 | S1 S2 S3 S4 S5 |')
    w('|---|---|---|---|---|---|---|---|---|---|')
    for n, p in O['configs'].items():
        if n in ('MASK_s2476', 'BRIDGE_orig'):
            continue
        for k, m in p['hist_S1to5'].items():
            w('| %s | %s | %.2f%% | %.2f%% | %.1f%% | %d／%d | %.1f%% | %.1f%% | %.2f | %s |' % (n, segn[k], m['cagr'] * 100, m['cagr_0050'] * 100, m['mdd_monthend'] * 100, m['n_loss_years'], m['n_cal_years'],
                                                                                 m['worst_year'] * 100, m['pos12_share'] * 100, m['sharpe'], ' '.join('過' if m[s] else '**不過**' for s in ('S1', 'S2', 'S3', 'S4', 'S5'))))
    w('')
    w('三、所需年化資訊比率（常態近似；統一用每年 %.2f 個交易日年化，m1）' % O['configs']['MASK']['days_per_year'])
    w('| k（單尾 α） | z | 4 年 | 6 年 | 10 年 |')
    w('|---|---|---|---|---|')
    for k in (1, 5, 6, 7):
        w('| k＝%d（%.3f%%） | %.3f | %s |' % (k, 5.0 / k, O['z_k'][str(k)], ' | '.join('%.2f' % O['need_ir_ann']['k%d' % k][y] for y in Y)))
    w('')

    def main_table(name, title):
        p = O['configs'][name]
        w(title)
        w('| 情境（真實資訊比率 對 0050 的 d） | 定義 | k＝1 | k＝6 | k＝7 |')
        w('|---|---|---|---|---|')
        codes = [c for c in ('N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full_lateTE') if c in C[name][bm]]
        for c in codes:
            ir = p['scen_params'][c]['true_ir_ann'][0]
            d = C[name][bm][c]['desc']
            w('| %s %s（%.2f） | 只算統計關 | %s | %s | %s |' % (c, d, ir, row(name, c, 'stat_k1'), row(name, c, 'stat_k6'), row(name, c, 'stat_k7')))
            w('| 同上 | **全部關卡（統計關＋S1～S5）** | **%s** | **%s** | **%s** |' % (row(name, c, 'all_k1'), row(name, c, 'all_k6'), row(name, c, 'all_k7')))
            w('| 同上 | 全部關卡再加 W2、W3（近似） | %s | %s | %s |' % (row(name, c, 'allW_k1'), row(name, c, 'allW_k6'), row(name, c, 'allW_k7')))
        w('')

    w('四、通過機率：兩欄並列（B1）×k＝1／6／7（B3）；兩關都過（對 0050 與對 B-VOL，d 與 d̃ 都要 PSR ≥ 門檻且 HAC t ≥ 門檻）')
    w('「全部關卡」＝統計關且 S1～S5 全部達標。「再加 W2、W3」＝另須年化報酬高於基準、日最大回撤不比基準多 5 個百分點以上（依 BENCH-01 分支；不含 W1 夏普差檢定與 B-VOL(σ_ref)，所以仍是上限）。')
    w('')
    main_table('MASK', '四之 1　V_MASK（完全照現行凍結規則；治理組建議的登記版本）')
    main_table('BRIDGE', '四之 2　V_BRIDGE（事後銜接版；不是現行規則，只供對照）')
    main_table('E0W1070', '四之 3　E0|W10_70 正式引擎回測（2015-07 起；抽樣池只有 11.3 年，2015-07～2018 加 2019～2026）')
    w('五、單項關卡達標率（k 無關；V_MASK；4／6／10 年）')
    w('| 情境 | S1 年化≥6% | S2 月底回撤≤20% | S3 虧損年 | S4 滾動 12 月 | S5 夏普≥0.8 | S2 且 S3 | S1～S5 全過 | W2、W3（近似） |')
    w('|---|---|---|---|---|---|---|---|---|')
    for c in ('N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full_lateTE'):
        w('| %s | %s |' % (c, ' | '.join(row('MASK', c, k_) for k_ in ('S1', 'S2', 'S3', 'S4', 'S5', 'S2_and_S3', 'S1to5', 'W23'))))
    w('BENCH-01 分支份額（S／H1／H2／L；V_MASK；與情境平移無關）：' + '；'.join('%s 池 %s' % (segn[pk], '、'.join('%s 年 %s' % (y, '／'.join('%.0f%%' % (v * 100) for v in C['MASK']['branch_share_S_H1_H2_L'][bm][pk][y])) for y in Y)) for pk in C['MASK']['branch_share_S_H1_H2_L'][bm]))
    w('')
    w('六、「無效卻通過」的上界（m2；只算統計關，k＝1；V_MASK）')
    w('| 情境 | 兩關都過 | 擇一（不採） | 單一序列自己的拒絕率（四條：d0／dV／d̃0／d̃V），10 年 |')
    w('|---|---|---|---|')
    for c in ('N0_full', 'N0_late'):
        w('| %s 四條真實平均皆 0 | %s | %s | %s |' % (c, row('MASK', c, 'stat_k1'), row('MASK', c, 'either_k1'), '／'.join(pc(v) for v in cell('MASK', c, '10', 'single_k1'))))
    for pk in ('full', 'late'):
        cs = ['NB%d_%s' % (j, pk) for j in range(4)]
        w('| 邊界：只有一條序列真實平均為 0、其餘照歷史（%s 池；四種取最小～最大） | %s | %s | — |' % (segn[pk], rng2('MASK', cs, 'stat_k1'), rng2('MASK', cs, 'either_k1')))
    w('各區塊長度下「四條皆 0」兩關都過（V_MASK；全期池、近年池）：' + '；'.join('%d 日 %s、%s' % (b, row('MASK', 'N0_full', 'stat_k1', 'block%d' % b), row('MASK', 'N0_late', 'stat_k1', 'block%d' % b)) for b in (1, 21, 63, 126, 252)))
    w('各區塊長度下單一序列拒絕率的最大值（V_MASK；N0 兩池、四條、三個評估期取最大）：' + '；'.join(
        '%d 日 %s' % (b, pc(max(max(cell('MASK', c, y, 'single_k1', 'block%d' % b)) for c in ('N0_full', 'N0_late') for y in Y))) for b in (1, 21, 63, 126, 252)))
    w('')
    w('七、區塊長度敏感度（V_MASK；k＝1；區塊越長，越能保留長空頭）')
    w('| 情境 | 定義 | 1 日 | 21 日（主） | 63 日 | 126 日 | 252 日 |')
    w('|---|---|---|---|---|---|---|')
    for c in ('N0_full', 'I_early', 'I_full', 'I_late', 'II_full_lateTE'):
        w('| %s | 只算統計關 | %s |' % (c, ' | '.join(row('MASK', c, 'stat_k1', 'block%d' % b) for b in (1, 21, 63, 126, 252))))
        w('| 同上 | 全部關卡 | %s |' % ' | '.join(row('MASK', c, 'all_k1', 'block%d' % b) for b in (1, 21, 63, 126, 252)))
        w('| 同上 | S2 單項 | %s |' % ' | '.join(row('MASK', c, 'S2', 'block%d' % b) for b in (1, 21, 63, 126, 252)))
    w('')
    w('八、與 S69 十年計畫的交互作用（B2；V_MASK；近似：兩題視為同一起點、S69 用引擎淨值代替實盤淨值、月為等長區間）')
    w('實際日曆上 S69 的檢視日是每年 10 月底（2027-10～2036-10），確認題評估日若訂在年底，則 S69 第 1～Y 次檢視都早於 Y 年期確認題的評估日。')
    w('| 情境 | S69 十次內「判定有效」 | 其中早於確認題評估日 | S69 在評估日前建議停用 | 第 10 次終局停用 |')
    w('|---|---|---|---|---|')
    for c in ('N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full_lateTE'):
        w('| %s | %s | %s | %s | %s |' % (c, pc(cell('MASK', c, '10', 's69_eff10')), row('MASK', c, 's69_eff_by_eval'), row('MASK', c, 's69_stop_by_eval'), pc(cell('MASK', c, '10', 's69_term_stop'))))
    w('')
    w('| 情境 | 定義 | 確認題通過（k＝6） | 確認題通過（k＝7） | 通過但 S69 已先建議停用（k＝6） | S69「有效」而確認題不通過（k＝6） | 確認題通過或 S69「有效」（k＝1／6／7 聯集） |')
    w('|---|---|---|---|---|---|---|')
    for c in ('N0_full', 'N0_late', 'I_early', 'I_full', 'I_late', 'II_full_lateTE'):
        w('| %s | 只算統計關 | %s | %s | %s | %s | k1 %s；k6 %s；k7 %s |' % (c, row('MASK', c, 'stat_k6'), row('MASK', c, 'stat_k7'), row('MASK', c, 'stat_k6_and_s69stop'), row('MASK', c, 's69eff_and_fail_k6'),
                                                              row('MASK', c, 'stat_k1_or_s69eff'), row('MASK', c, 'stat_k6_or_s69eff'), row('MASK', c, 'stat_k7_or_s69eff')))
        w('| 同上 | 全部關卡 | %s | %s | — | %s | — |' % (row('MASK', c, 'all_k6'), row('MASK', c, 'all_k7'), row('MASK', c, 's69eff_and_failall_k6')))
    w('')
    w('九、對帳')
    w('九之 1　BRIDGE_orig（原稿口徑）只算統計關 k＝1 兩關都過，對原稿 GOV07_reachability_results.json 與 MON mon_recalc_results.json（4／6／10 年；百分點）')
    try:
        g0 = json.loads((HERE / 'GOV07_reachability_results.json').read_text(encoding='utf8'))
        m0 = json.loads((RS / 'agents/mon_gov07/mon_recalc_results.json').read_text(encoding='utf8'))
        mp = {'N0_full': ('N0_全期池', 'N0_full'), 'N0_late': ('N0_近年池', 'N0_late'), 'I_early': ('I_2.4', 'I_2.4'), 'I_full': ('I_9', 'I_9'), 'I_late': ('I_20', 'I_20'), 'II_full_lateTE': ('II_9', 'II_9')}
        w('| 情境 | GOV07a | 原稿 | MON | GOV07a−原稿 | GOV07a−MON |')
        w('|---|---|---|---|---|---|')
        mx = [0, 0]
        for c, (gk, mk) in mp.items():
            a = [cell('BRIDGE_orig', c, y, 'stat_k1') for y in Y]
            b = [g0['scenarios'][gk]['cells']['block21'][y]['B_both'] for y in Y]
            m = [m0['V_BRIDGE']['cells']['%s|b21|%sy' % (mk, y)]['k1_both'] for y in Y]
            mx[0] = max(mx[0], max(abs(x - z) for x, z in zip(a, b))); mx[1] = max(mx[1], max(abs(x - z) for x, z in zip(a, m)))
            w('| %s | %s | %s | %s | %s | %s |' % (c, '／'.join(pc(v) for v in a), '／'.join(pc(v) for v in b), '／'.join(pc(v) for v in m),
                                             '／'.join('%+.1f' % ((x - z) * 100) for x, z in zip(a, b)), '／'.join('%+.1f' % ((x - z) * 100) for x, z in zip(a, m))))
        w('最大絕對差：對原稿 %.1f、對 MON %.1f 個百分點。' % (mx[0] * 100, mx[1] * 100))
        w('')
        w('九之 2　k＝6、k＝7（BRIDGE_orig）對 MON（4／6／10 年）')
        w('| 情境 | GOV07a k＝6 | MON k＝6 | GOV07a k＝7 | MON k＝7 |')
        w('|---|---|---|---|---|')
        mx6 = 0
        for c, (gk, mk) in mp.items():
            a6 = [cell('BRIDGE_orig', c, y, 'stat_k6') for y in Y]; a7 = [cell('BRIDGE_orig', c, y, 'stat_k7') for y in Y]
            m6 = [m0['V_BRIDGE']['cells']['%s|b21|%sy' % (mk, y)]['k6_both'] for y in Y]; m7 = [m0['V_BRIDGE']['cells']['%s|b21|%sy' % (mk, y)]['k7_both'] for y in Y]
            mx6 = max(mx6, max(abs(x - z) for x, z in zip(a6 + a7, m6 + m7)))
            w('| %s | %s | %s | %s | %s |' % (c, '／'.join(pc(v) for v in a6), '／'.join(pc(v) for v in m6), '／'.join(pc(v) for v in a7), '／'.join(pc(v) for v in m7)))
        w('最大絕對差 %.1f 個百分點。' % (mx6 * 100))
        w('')
        w('九之 3　全部關卡（統計關 k＝1 且 S1～S5）對 MON 3.4（MON 以每 21 個交易日為一個月；本表另算同口徑欄「m21」）')
        w('| 設定 | 情境 | GOV07a 主口徑（等長月） | GOV07a m21 口徑 | MON | m21−MON |')
        w('|---|---|---|---|---|---|')
        mxg = 0
        for nm, mv in (('BRIDGE_orig', 'V_BRIDGE'), ('MASK_s2476', 'V_MASK')):
            for c, (gk, mk) in mp.items():
                try:
                    m = [m0[mv]['cells']['%s|b21|%sy' % (mk, y)]['gates']['both_and_S1to5'] for y in Y]
                except KeyError:
                    continue
                a = [cell(nm, c, y, 'all_k1') for y in Y]; a21 = [cell(nm, c, y, 'all_k1_m21') for y in Y]
                mxg = max(mxg, max(abs(x - z) for x, z in zip(a21, m)))
                w('| %s | %s | %s | %s | %s | %s |' % (nm, c, '／'.join(pc(v) for v in a), '／'.join(pc(v) for v in a21), '／'.join(pc(v) for v in m), '／'.join('%+.1f' % ((x - z) * 100) for x, z in zip(a21, m))))
        w('m21 口徑對 MON 最大絕對差 %.1f 個百分點。治理組不是第三方（本表作者即提案人），此對帳不構成第三方重現。' % (mxg * 100))
        w('')
        w('九之 4　V_MASK、σ* 24.76%（MASK_s2476）只算統計關 k＝1／k＝6 對 MON 3.5（4／6／10 年）')
        w('| 情境 | GOV07a k＝1 | MON k＝1 | GOV07a k＝6 | MON k＝6 |')
        w('|---|---|---|---|---|')
        mxm = 0
        for c, (gk, mk) in mp.items():
            a = [cell('MASK_s2476', c, y, 'stat_k1') for y in Y]; a6 = [cell('MASK_s2476', c, y, 'stat_k6') for y in Y]
            m = [m0['V_MASK']['cells']['%s|b21|%sy' % (mk, y)]['k1_both'] for y in Y]; m6 = [m0['V_MASK']['cells']['%s|b21|%sy' % (mk, y)]['k6_both'] for y in Y]
            mxm = max(mxm, max(abs(x - z) for x, z in zip(a + a6, m + m6)))
            w('| %s | %s | %s | %s | %s |' % (c, '／'.join(pc(v) for v in a), '／'.join(pc(v) for v in m), '／'.join(pc(v) for v in a6), '／'.join(pc(v) for v in m6)))
        w('最大絕對差 %.1f 個百分點。注意：MON 的 II_9 是把近年池平移到全期平均，與本表 II_full_lateTE 定義相同。' % (mxm * 100))
        w('')
        w('九之 5　σ* 口徑的影響（V_MASK；主口徑 σ* 全期 對 σ* 24.76%；只算統計關 k＝1／全部關卡 k＝1）')
        w('| 情境 | 統計關 σ* 全期 | 統計關 σ* 24.76% | 全部關卡 σ* 全期 | 全部關卡 σ* 24.76% |')
        w('|---|---|---|---|---|')
        for c in mp:
            w('| %s | %s | %s | %s | %s |' % (c, row('MASK', c, 'stat_k1'), row('MASK_s2476', c, 'stat_k1'), row('MASK', c, 'all_k1'), row('MASK_s2476', c, 'all_k1')))
    except FileNotFoundError as e:
        w('對帳檔缺：%s' % e)
    w('')
    w('十、其他並列數字（V_MASK；k＝1；只算統計關）')
    w('| 情境 | 單尾 2.5%（z ≥ 1.960） | k＝5 | 擇一（不採） | 只看對 0050 一關（不採） | 兩關但只檢 d（分解用） |')
    w('|---|---|---|---|---|---|')
    for c in ('N0_full', 'I_early', 'I_full', 'I_late', 'II_full_lateTE'):
        w('| %s | %s | %s | %s | %s | %s |' % (c, row('MASK', c, 'stat_a025'), row('MASK', c, 'stat_k5'), row('MASK', c, 'either_k1'), row('MASK', c, 'gate0050_k1'), row('MASK', c, 'd_only_k1')))
    w('')
    w('十一、限制')
    w('- 全部是「如果未來像歷史某一段」的條件機率，不是預測。拔靴只重排已發生過的日報酬。')
    w('- 月、年用等長區間近似；正式判定用實際日曆與 benchlib.metrics，S3 的首年不完整年度處理以登記文件為準。')
    w('- 區塊 21 日會打散長空頭，低估大回撤；第七節給到 252 日。')
    w('- W2、W3 是近似；BENCH-01 的 W1（夏普差檢定）與 B-VOL(σ_ref) 沒有算，所以「再加 W2、W3」欄仍是上限。')
    w('- S69 欄把兩題當成同一起點（實際 S69 早約 2.5 個月）、用引擎淨值代替實盤帳戶淨值、月為等長區間；只看量級。')
    w('- E0|W10_70 的抽樣池只有 2015-07～2026-10（11.3 年），沒有 2008 年空頭；其「像全期」不等於 V_MASK 的「像全期」。')
    w('- 「全部關卡」欄、W2／W3 欄、S69 欄、E0|W10_70 欄、長區塊敏感度未經第三方重現。')
    return '\n'.join(L) + '\n'


if __name__ == '__main__':
    main()
