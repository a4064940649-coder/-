#!/usr/bin/env python3
"""GOV07：B 案（事前單一假設確認題）可達性表。

性質：描述性計算，N +0。不跑任何策略回測、不新增試驗、不改既有檔、不連網、不讀任何前推或實盤目錄。
只讀：
  agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz（S154 第二節成績單所用的既有淨值）
  benchmark/benchlib.py 與其本機輸入（B-0050 帳戶、B-VOL、日利率；與 S154 a_report.py 的 A5 節同一做法）
  governance/mtlib.py（psr、expected_max_sr）
方法：把既有的「日超額報酬」分段做循環區塊拔靴（固定種子，每格 20,000 次），在每條模擬路徑上照送審文件附錄 B 的檢定算是否通過。
用法：python3 -I -B research/tw_stock_selection/governance/GOV07_reachability.py
輸出：governance/GOV07_reachability_results.json、governance/GOV07_REACHABILITY_TABLE.txt
"""
import json, math, sys
from pathlib import Path
import numpy as np, pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
RS = HERE.parent
sys.path.insert(0, str(HERE)); sys.path.insert(0, str(RS / 'benchmark'))
import mtlib as M  # noqa: E402
import benchlib as B  # noqa: E402

SEED = 20261218
REPS = 20000
CHUNK = 1000
BLOCK_MAIN = 21
BLOCKS_SENS = (1, 63)
YEARS = (2, 4, 6, 10)
ALPHA = 0.05
ZC = float(stats.norm.ppf(1 - ALPHA))
K_SENS = 5                       # 條件 ② 敏感度：若把已在跑的前推題一併計入、以 k 做 Bonferroni（k＝5 為示範值，實際題數登記時以帳本核對）
ZC_K = float(stats.norm.ppf(1 - ALPHA / K_SENS))
N_A = 1719                       # A 案：SURGE 家族格數（會議紀錄 2026-12-18、治理組立場提案 2）
V_ANN = 3.48997654194804         # MON_AUDIT2 第二節門檻表所用 V（年化）；mtlib 口徑每期＝V_ANN／252
ANN = 252
NAV = RS / 'agents/s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz'
COLS = ('d_0050', 'd_BVOL', 'dt_0050', 'dt_BVOL')


def load():
    nv = pd.read_csv(NAV, parse_dates=['date']).set_index('date')
    D = B.Data(start=nv.index[0])
    rf = pd.Series(D.rf, index=D.IDX)
    last = lambda y: nv.index[nv.index.year == y][-1]
    out = {}
    for col in ('V_BRIDGE', 'V_MASK'):
        s = nv[col].pct_change().dropna()
        sig_exante, _ = B.sigma_star_from_returns(s, nv.index[0], last(2012))   # S154 A5 的事前口徑 σ*
        sig_full = B.log_vol(s)                                               # 2027 登記時的類比：登記前全部歷史
        b0 = B.b_0050(D)['ret'].reindex(s.index)
        bv = B.b_vol(D, sig_exante)['ret'].reindex(s.index)
        r = rf.reindex(s.index)
        h0 = sig_full / B.log_vol(b0); hv = sig_full / B.log_vol(bv)
        df = pd.DataFrame({'d_0050': s - b0, 'd_BVOL': s - bv,
                           'dt_0050': (s - r) - h0 * (b0 - r), 'dt_BVOL': (s - r) - hv * (bv - r)})
        assert np.isfinite(df.to_numpy()).all()
        out[col] = dict(df=df, sig_exante=sig_exante, sig_full=sig_full, h0=h0, hv=hv,
                        cagr=dict(strat=float((nv[col].iloc[-1] / nv[col].iloc[0]) ** (365.25 / (nv.index[-1] - nv.index[0]).days) - 1)))
    dpy = len(nv.index[1:]) / ((nv.index[-1] - nv.index[0]).days / 365.25)
    seg = {'2008～2018': (nv.index[0], last(2018)), '2019～2026': (last(2018), nv.index[-1]), '全期 2008～2026': (nv.index[0], nv.index[-1])}
    return nv, out, dpy, seg


def describe(x, dpy):
    m, se, t = B.hac_mean_t(x)
    sd = x.std(ddof=1)
    return dict(T=int(len(x)), mean_ann_pp=float(m * dpy * 100), te_ann_pp=float(sd * math.sqrt(dpy) * 100), ir_ann=float(m / sd * math.sqrt(dpy)),
                skew=float(stats.skew(x)), kurt=float(stats.kurtosis(x, fisher=False)), ac1=float(np.corrcoef(x[1:], x[:-1])[0, 1]),
                t_iid=float(m / sd * math.sqrt(len(x))), t_hac=float(t), nw_lag=B.nw_lag(len(x)))


def boot_stats(P, T, block, rng):
    """P：n×4 池（日超額四欄）。回傳每次拔靴的 mean、sd、skew、kurt、HAC 標準誤（皆與加常數無關，除 mean 外）。"""
    n = len(P); nb = int(math.ceil(T / block)); q = B.nw_lag(T)
    res = {k: np.empty((REPS, P.shape[1])) for k in ('mean', 'sd', 'skew', 'kurt', 'hac_se')}
    off = np.arange(block)
    for a in range(0, REPS, CHUNK):
        k = min(CHUNK, REPS - a)
        st = rng.integers(0, n, size=(k, nb))
        idx = ((st[:, :, None] + off[None, None, :]) % n).reshape(k, nb * block)[:, :T]
        X = P[idx]                                   # k×T×4
        mu = X.mean(1); Y = X - mu[:, None, :]
        m2 = (Y ** 2).mean(1); m3 = (Y ** 3).mean(1); m4 = (Y ** 4).mean(1)
        S = m2.copy()
        for j in range(1, q + 1):
            S += 2 * (1 - j / (q + 1)) * (Y[:, j:, :] * Y[:, :-j, :]).sum(1) / T
        res['mean'][a:a + k] = mu
        res['sd'][a:a + k] = np.sqrt(m2 * T / (T - 1))
        res['skew'][a:a + k] = m3 / m2 ** 1.5
        res['kurt'][a:a + k] = m4 / m2 ** 2
        res['hac_se'][a:a + k] = np.sqrt(np.maximum(S, 1e-300) / T)
    return res


def gates(st, shift, T, sr0_day, z_bonf):
    """shift：長度 4 的每日常數（加在四欄上）。回傳各判定的布林陣列（REPS×4）。"""
    mu = st['mean'] + shift[None, :]
    sr = mu / st['sd']
    den = np.sqrt(np.maximum(1 - st['skew'] * sr + (st['kurt'] - 1) / 4 * sr * sr, 1e-12))
    z_psr = sr * math.sqrt(T - 1) / den
    z_dsr = (sr - sr0_day) * math.sqrt(T - 1) / den
    t_hac = mu / st['hac_se']
    return dict(psr=z_psr >= ZC, hac=t_hac >= ZC, A_dsr=z_dsr >= ZC, A_bonf=(z_psr >= z_bonf) & (t_hac >= z_bonf),
                k5=(z_psr >= ZC_K) & (t_hac >= ZC_K))


def summarize(g):
    """欄序 COLS。B 案正式判定：每個基準的 d 與 d̃ 都要 PSR ≥0.95 且 HAC t ≥1.645。"""
    full = g['psr'] & g['hac']
    g0 = full[:, 0] & full[:, 2]; gv = full[:, 1] & full[:, 3]
    d0 = full[:, 0]; dv = full[:, 1]
    A = g['A_dsr']; Ab = g['A_bonf']; K = g['k5']
    p = lambda b: float(b.mean())
    return dict(B_both=p(g0 & gv), B_either=p(g0 | gv), B_0050_only=p(g0), B_BVOL_only=p(gv),
                B_both_k5=p(K.all(1)), B_either_k5=p((K[:, 0] & K[:, 2]) | (K[:, 1] & K[:, 3])),
                B_both_d_only=p(d0 & dv), B_0050_d_only=p(d0), B_BVOL_d_only=p(dv),
                B_0050_d_psr_only=p(g['psr'][:, 0]), B_0050_d_hac_only=p(g['hac'][:, 0]),
                A_dsr_both=p(A[:, 0] & A[:, 2] & A[:, 1] & A[:, 3]), A_dsr_0050_d_only=p(A[:, 0]),
                A_bonf_both=p(Ab[:, 0] & Ab[:, 2] & Ab[:, 1] & Ab[:, 3]), A_bonf_0050_d_only=p(Ab[:, 0]))


def main():
    nv, data, dpy, seg = load()
    OUT = dict(label='GOV07 可達性表（描述性；N +0；未經獨立重現）', seed=SEED, reps=REPS, block_main=BLOCK_MAIN, years=list(YEARS), alpha=ALPHA,
               days_per_year=dpy, k_sens=K_SENS, z_k_sens=ZC_K, T_by_years={str(y): int(round(y * dpy)) for y in YEARS}, N_A=N_A, V_ann=V_ANN, cols=list(COLS))
    # ---- 參數表
    OUT['params'] = {}
    for col, d in data.items():
        pp = dict(sigma_star_exante_2008_2012=d['sig_exante'], sigma_full=d['sig_full'], h_B0050=d['h0'], h_BVOL=d['hv'], segments={})
        for k, (a, b) in seg.items():
            sub = d['df'][(d['df'].index > a) & (d['df'].index <= b)]
            pp['segments'][k] = {c: describe(sub[c].to_numpy(), dpy) for c in COLS}
        OUT['params'][col] = pp
    # ---- A 案所需年化 SR（mtlib 反解的封閉近似：常態、忽略偏度峰度）
    sr0_day = M.expected_max_sr(N_A, V_ANN / ANN)
    z_bonf = float(stats.norm.ppf(1 - ALPHA / N_A))
    OUT['A_case'] = dict(sr0_ann=sr0_day * math.sqrt(ANN), z_bonferroni=z_bonf,
                         need_ann_sr_dsr={str(y): (sr0_day + ZC / math.sqrt(round(y * dpy) - 1)) * math.sqrt(ANN) for y in YEARS},
                         need_ann_sr_bonf={str(y): z_bonf / math.sqrt(round(y * dpy) - 1) * math.sqrt(ANN) for y in YEARS},
                         need_ann_sr_B_N1={str(y): ZC / math.sqrt(round(y * dpy) - 1) * math.sqrt(ANN) for y in YEARS})
    # ---- 情境
    df = data['V_BRIDGE']['df']
    pool = {k: df[(df.index > a) & (df.index <= b)].to_numpy() for k, (a, b) in seg.items()}
    mean = {k: v.mean(0) for k, v in pool.items()}
    tgt = {'S1': mean['2008～2018'][0], 'S2': mean['全期 2008～2026'][0], 'S3': mean['2019～2026'][0]}   # 每日算術平均（對 B-0050 的 d）
    R = '2019～2026'
    scen = [  # 代號, 說明, 池, shift（四欄）
        ('N0_全期池', '無效：四條受檢序列的真實平均都是 0（全期池、各欄去均值）', '全期 2008～2026', -mean['全期 2008～2026']),
        ('N0_近年池', '無效：同上，但波動取 2019 年後（各欄去均值）', R, -mean[R]),
        ('N1_近年池', '無效（只對 0050）：對 0050 的超額為 0，其餘照 2019 年後歷史關係', R, np.full(4, -mean[R][0])),
        ('I_2.4', '未來像 2008～2018（年化報酬差 2.4 個百分點）', '2008～2018', np.zeros(4)),
        ('I_9', '未來像全期（年化報酬差約 9 個百分點）', '全期 2008～2026', np.zeros(4)),
        ('I_20', '未來像 2019～2026（年化報酬差約 20 個百分點）', R, np.zeros(4)),
        ('II_2.4', '日超額平均同 2008～2018，但追蹤誤差維持 2019 年後水準', R, np.full(4, tgt['S1'] - mean[R][0])),
        ('II_9', '日超額平均同全期，但追蹤誤差維持 2019 年後水準', R, np.full(4, tgt['S2'] - mean[R][0])),
    ]
    OUT['scenarios'] = {}
    for code, desc, pk, sh in scen:
        mu = mean[pk] + sh; sd = pool[pk].std(0, ddof=1)
        OUT['scenarios'][code] = dict(desc=desc, pool=pk, true_mean_ann_pp={c: float(mu[i] * dpy * 100) for i, c in enumerate(COLS)},
                                      te_ann_pp={c: float(sd[i] * math.sqrt(dpy) * 100) for i, c in enumerate(COLS)},
                                      true_ir_ann={c: float(mu[i] / sd[i] * math.sqrt(dpy)) for i, c in enumerate(COLS)}, cells={})
    blocks = (BLOCK_MAIN,) + BLOCKS_SENS
    for bi, blk in enumerate(blocks):
        for y in YEARS:
            if blk != BLOCK_MAIN and y not in (4, 10):
                continue
            T = int(round(y * dpy))
            for pi, pk in enumerate(pool):
                rng = np.random.default_rng([SEED, blk, y, pi])
                st = boot_stats(pool[pk], T, blk, rng)
                for code, desc, spk, sh in scen:
                    if spk != pk:
                        continue
                    s = summarize(gates(st, sh, T, sr0_day, z_bonf))
                    ir = OUT['scenarios'][code]['true_ir_ann']['d_0050']
                    s['normal_approx_single_gate'] = float(stats.norm.cdf(ir * math.sqrt(y) - ZC))
                    OUT['scenarios'][code]['cells'].setdefault(f'block{blk}', {})[str(y)] = s
            print('done block', blk, 'years', y, flush=True)
    (HERE / 'GOV07_reachability_results.json').write_text(json.dumps(OUT, ensure_ascii=False, indent=1), encoding='utf8')
    # ---- 文字表
    L = []
    w = L.append
    w('GOV07 可達性表（B 案：事前單一假設確認題）　產生：GOV07_reachability.py　種子 %d　每格 %d 次　循環區塊拔靴（主：%d 日）' % (SEED, REPS, BLOCK_MAIN))
    w('性質：描述性，N +0，未經獨立重現。資料：S75 v3 既有淨值（V_BRIDGE）對 benchlib 的 B-0050、B-VOL（σ* %.4f）日超額，2008-01-03～2026-10-22。' % data['V_BRIDGE']['sig_exante'])
    w('每年交易日 %.2f；評估期 2／4／6／10 年＝%s 日。h（d̃ 用）：對 B-0050 %.4f、對 B-VOL %.4f（登記前全部歷史的類比值）。' % (
        dpy, '／'.join(str(OUT['T_by_years'][str(y)]) for y in YEARS), data['V_BRIDGE']['h0'], data['V_BRIDGE']['hv']))
    w('')
    w('一、參數（V_BRIDGE；年化＝日值×每年交易日）')
    w('| 段 | 序列 | 日數 | 年化算術超額(pp) | 追蹤誤差(pp) | 資訊比率 | 偏度 | 峰度 | 一階自相關 | t(iid) | t(HAC) |')
    w('|---|---|---|---|---|---|---|---|---|---|---|')
    for k in seg:
        for c in COLS:
            p = OUT['params']['V_BRIDGE']['segments'][k][c]
            w('| %s | %s | %d | %.2f | %.2f | %.3f | %.2f | %.1f | %.3f | %.2f | %.2f |' % (k, c, p['T'], p['mean_ann_pp'], p['te_ann_pp'], p['ir_ann'], p['skew'], p['kurt'], p['ac1'], p['t_iid'], p['t_hac']))
    w('')
    w('二、所需年化資訊比率（常態近似；評估期 2／4／6／10 年）')
    for nm, key in (('B 案（N＝1）', 'need_ann_sr_B_N1'), ('A 案 DSR（N＝1,719、V 3.49；SR0＝%.2f）' % OUT['A_case']['sr0_ann'], 'need_ann_sr_dsr'), ('A 案改用 Bonferroni（z ≥ %.2f；僅供對照，非現制）' % z_bonf, 'need_ann_sr_bonf')):
        w('  %s：%s' % (nm, '／'.join('%.2f' % OUT['A_case'][key][str(y)] for y in YEARS)))
    w('')
    def table(title, key, blk=BLOCK_MAIN, years=YEARS):
        w(title)
        w('| 情境 | 真實年化超額 對0050／對B-VOL (pp) | 資訊比率 對0050／對B-VOL | ' + ' | '.join('%d 年' % y for y in years) + ' |')
        w('|---|---|---|' + '---|' * len(years))
        for code, s in OUT['scenarios'].items():
            cells = s['cells'].get('block%d' % blk, {})
            w('| %s %s | %.2f／%.2f | %.2f／%.2f | ' % (code, s['desc'], s['true_mean_ann_pp']['d_0050'], s['true_mean_ann_pp']['d_BVOL'], s['true_ir_ann']['d_0050'], s['true_ir_ann']['d_BVOL'])
              + ' | '.join(('%.1f%%' % (cells[str(y)][key] * 100)) if str(y) in cells else '—' for y in years) + ' |')
        w('')
    table('三、B 案通過機率：兩關都過（對 0050 與對 B-VOL；每關 d 與 d̃ 都要 PSR ≥0.95 且 HAC t ≥1.645）', 'B_both')
    table('四、B 案通過機率：擇一（任一關過即算）', 'B_either')
    table('五、B 案只看對 0050 一關（含 d̃）', 'B_0050_only')
    table('六、B 案只看對 B-VOL 一關（含 d̃）', 'B_BVOL_only')
    table('七、B 案兩關都過，但只檢 d、不檢 d̃（分解用）', 'B_both_d_only')
    table('八、對 0050 的 d，只用 PSR（不加 HAC；看自相關修正的影響）', 'B_0050_d_psr_only')
    table('九、常態近似（單關、Φ(IR·√年 − 1.645)；交叉核對用）', 'normal_approx_single_gate')
    table('十、A 案通過機率（現制：DSR，N＝1,719，兩關、d 與 d̃）', 'A_dsr_both')
    table('十一、A 案若只看對 0050 的 d 一條（最寬讀法）', 'A_dsr_0050_d_only')
    table('十二、A 案改用 Bonferroni（對照，非現制；兩關、d 與 d̃）', 'A_bonf_both')
    table('十三、條件 ② 敏感度：B 案兩關都過，但單尾 α 改為 5%%÷%d＝%.1f%%（z ≥ %.3f）' % (K_SENS, ALPHA / K_SENS * 100, ZC_K), 'B_both_k5')
    for blk in BLOCKS_SENS:
        table('敏感度：區塊 %d 日，B 案兩關都過' % blk, 'B_both', blk, (4, 10))
        table('敏感度：區塊 %d 日，B 案擇一' % blk, 'B_either', blk, (4, 10))
    (HERE / 'GOV07_REACHABILITY_TABLE.txt').write_text('\n'.join(L) + '\n', encoding='utf8')
    print('\n'.join(L))


if __name__ == '__main__':
    main()
