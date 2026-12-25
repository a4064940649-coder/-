#!/usr/bin/env python3
"""M-LITFACTOR 獨立重算程式（獨立複核研究員）。照 agents/methodology/m_litfactor/PREREG_v1_CANDIDATE.txt r4 與
agents/mon_gov07c/MON_LITFACTOR_R4_REVIEW.txt 的文字寫；沒有看方法論研究員的程式或 IMPL_NOTE。定版稿出來後逐條對齊（見 README 的待對齊清單）。

核心函式只吃陣列（交易日、代號、還原指數、原始收盤、市場別、創新板旗標、營收表、訊號日與遮罩函式），所以可用合成資料自測。
真實資料轉接（load_real）**故意未實作**：定版、放行前不讀真實資料、不算真實報酬。

用法：python3 -I -B litfactor_indep.py synth <outdir>
"""
import sys, json, math
from pathlib import Path
import numpy as np, pandas as pd

SEGS = (('2008-01～2012-12', '2008-01', '2012-12'), ('2013-01～2018-12', '2013-01', '2018-12'), ('2019-01～2026-10', '2019-01', '2026-10'), ('全期', '2008-01', '2026-10'))
CMP_WIN = ('2008-07', '2020-12')                        # 複製驗收對照窗
LIT_M = 0.01348                                          # 黃翊閎 2021，2008-07～2020-12
FEE = 0.001425 * 0.28; TAX = 0.003; SLIP = 0.003
MIN_END = 20; QF = 0.2; NW_LAG = 4
FIRST_HOLD, LAST_HOLD = pd.Period('2008-03', 'M'), pd.Period('2026-09', 'M')     # 3.0b：L1、L2 的第一與最後持有月
FIRST_REV_L3, LAST_REV_L3 = pd.Period('2008-01', 'M'), pd.Period('2026-08', 'M')  # 3.0b：L3 第一期自營收月 2008-01 的成交日；最後一期為 2026-09 成交至 2026-10 成交（營收月 2026-08）


# ------------------------------------------------------------------ 3.1、3.2 SUS
def sus_table(Rv, months):
    """Rv：月 × 代號營收（千元；≤0 已當缺值）。D＝Rv−Rv(−12)，2013 年 D 缺值；μ、σ＝D(t−1…t−24)，24 個全有值才算；σ 判零照 s17lib.zscore 相對門檻。"""
    T = len(months)
    D = np.full_like(Rv, np.nan); D[12:] = Rv[12:] - Rv[:-12]
    D[np.array([m.year for m in months]) == 2013] = np.nan
    S = np.full_like(Rv, np.nan)
    for t in range(24, T):
        W = D[t - 24:t]; ok = np.all(np.isfinite(W), axis=0) & np.isfinite(D[t])
        if ok.any():
            Wf = W[:, ok]; mu = Wf.sum(0) / 24; sd = np.sqrt(((Wf - mu) ** 2).sum(0) / 23)
            thr = 1e-9 * (np.abs(Wf).sum(0) / 24 + 1e-12); g = sd > thr
            S[t, ok] = np.where(g, (D[t, ok] - mu) / np.where(g, sd, 1), np.nan)
    return S


# ------------------------------------------------------------------ 分組
def quintiles(codes, score, members):
    """members 中依 SUS 由高到低（同分代號小者在前）排序，均分 5 組：R5＝前 floor(n/5)，R1＝後 floor(n/5)。
    【待定版對齊】「均分 5 組」的取整：此處取 floor(n×0.2)；文獻與定版若用分位點（qcut）要改。"""
    idx = np.flatnonzero(members & np.isfinite(score))
    o = idx[np.lexsort((codes[idx], -score[idx]))]
    k = int(math.floor(len(o) * QF))
    return o[:k], o[len(o) - k:] if k else o[:0], idx


def period_ret(G, a, b, js):
    """各股 a 日收盤到 b 日收盤的還原報酬；b 日以前下市（b 日無值）者持有到最後有值日，之後 0。回傳報酬陣列與下市筆數。"""
    out = np.empty(len(js)); nd = 0
    for i, j in enumerate(js):
        x = G[a:b + 1, j]; fin = np.flatnonzero(np.isfinite(x))
        last = fin[-1]
        out[i] = x[last] / x[0] - 1
        nd += int(last < len(x) - 1)
    return out, nd


# ------------------------------------------------------------------ L1、L1 多方、L1 空方、L2、D1、D2（持有月口徑）
def monthly_series(P, S, smonths, e50):
    """P：dict(idx 交易日, codes, G 還原指數, C 原始收盤, sii 布林, innov 布林)。營收月 m → 持有月 m+2：建倉＝持有月第一個交易日收盤，至次月第一個交易日收盤。"""
    idx = pd.DatetimeIndex(P['idx']); per = idx.to_period('M')
    first = {}
    for i, p in enumerate(per):
        first.setdefault(p, i)
    rows = []
    mi = {m: i for i, m in enumerate(smonths)}
    for m in smonths:
        h = m + 2
        if h < FIRST_HOLD or h > LAST_HOLD or h not in first or h + 1 not in first:
            continue
        a, b = first[h], first[h + 1]
        pool = P['sii'][a] & ~P['innov'][a] & np.isfinite(P['C'][a]) & (P['C'][a] > 0)
        sc = S[mi[m]]
        r5, r1, alln = quintiles(P['codes'], sc, pool)
        row = {'hold': str(h), 'rev_month': str(m), 'n_pool': int(len(alln)), 'n_end': int(len(r5))}
        e = e50[b] / e50[a] - 1
        if len(r5) < MIN_END or len(r1) < MIN_END:
            row.update(L1=np.nan, L1_long=np.nan, L1_short=np.nan, L2=np.nan, pool=np.nan, D1=np.nan, D2=np.nan, e50=e, n_delist=0)
        else:
            x5, d5 = period_ret(P['G'], a, b, r5); x1, d1 = period_ret(P['G'], a, b, r1); xa, da = period_ret(P['G'], a, b, alln)
            row.update(L1=x5.mean() - x1.mean(), L1_long=x5.mean(), L1_short=x1.mean(), L2=x5.mean() - xa.mean(), pool=xa.mean(),
                       D1=xa.mean() - x1.mean(), D2=xa.mean() - e, e50=e, n_delist=int(d5 + d1 + da))
        rows.append(row)
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ L3（月頻向量化，可交易時點）
def tick(p):
    """cslib.tick 的級距（台股升降單位）：【待定版對齊】真實執行時改呼叫 cslib.tick 並核對相同。"""
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def l3_series(P, S, smonths, e50, signal_day, ins15_ok):
    """signal_day(m)→訊號日列號；ins15_ok(m, k)→布林陣列（False＝訊號日早於該公司期限，當作沒有分數）。
    成交日＝訊號日＋1；成交價假設成交日收盤；名單＝訊號日股池內 SUS 前 20%，成交日無價格者剔除；每期調回等權、資金 100%；
    成本＝各股 |目標權重 − 漂移後權重| × 該邊費率（買：手續費＋滑價；賣：手續費＋證交稅＋滑價；滑價＝半檔÷成交價＋0.3%）。
    【待定版對齊】(1) 最後一期期末是否再扣一次全數賣出成本：此處不扣（文字只寫調整時扣）；(2) 期中下市者之後報酬 0、其權重在下次調整時視為 0 賣出無成本。"""
    G, C = P['G'], P['C']; mi = {m: i for i, m in enumerate(smonths)}
    plan = []
    for m in smonths:
        if m < FIRST_REV_L3 or m > LAST_REV_L3 + 1:                                # 最後一個營收月只用來給期末成交日
            continue
        k = signal_day(m)
        if k is None or k + 1 >= len(P['idx']):
            continue
        plan.append((m, k, k + 1))
    rows = []; w_prev = {}
    for n, (m, k, e) in enumerate(plan):
        if n + 1 >= len(plan):
            break
        e2 = plan[n + 1][2]
        pool = P['sii'][k] & ~P['innov'][k] & np.isfinite(C[k]) & (C[k] > 0)
        sc = np.where(ins15_ok(m, k), S[mi[m]], np.nan)
        r5, r1, alln = quintiles(P['codes'], sc, pool)
        r5 = np.array([j for j in r5 if np.isfinite(C[e, j]) and C[e, j] > 0], int)
        row = {'trade_ym': str(pd.Timestamp(P['idx'][e]).to_period('M')), 'rev_month': str(m), 'n_list': int(len(r5)), 'n_end_signal': int(min(len(r1), len(alln) // 5))}
        if len(r5) < MIN_END or len(r1) < MIN_END:
            row.update(gross=np.nan, cost=np.nan, net=np.nan, e50=e50[e2] / e50[e] - 1, excess=np.nan, turnover=np.nan)
            rows.append(row); w_prev = {}; continue
        tgt = {int(j): 1.0 / len(r5) for j in r5}
        cost = 0.0; turn = 0.0
        for j in set(tgt) | set(w_prev):
            dw = tgt.get(j, 0.0) - w_prev.get(j, 0.0)
            if abs(dw) < 1e-15:
                continue
            px = C[e, j]
            if not (np.isfinite(px) and px > 0):                                  # 已下市、無價：不計成本
                continue
            slip = 0.5 * float(tick(px)) / px + SLIP
            cost += abs(dw) * (FEE + slip + (TAX if dw < 0 else 0.0)); turn += abs(dw)
        rr, _ = period_ret(G, e, e2, list(tgt))
        gross = float(np.mean(rr))
        drift = {j: tgt[j] * (1 + r) / (1 + gross) for j, r in zip(tgt, rr)}
        e5 = e50[e2] / e50[e] - 1
        row.update(gross=gross, cost=cost, net=gross - cost, e50=e5, excess=gross - cost - e5, turnover=turn)
        rows.append(row); w_prev = drift
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ 第六節統計
def nw_t_mean(x, L=NW_LAG):
    x = np.asarray([v for v in x if np.isfinite(v)], float); T = len(x)
    if T < 3:
        return np.nan, T
    e = x - x.mean(); v = (e @ e) / T
    for l in range(1, L + 1):
        v += 2 * (1 - l / (L + 1)) * (e[l:] @ e[:-l]) / T
    return float(x.mean() / math.sqrt(v / T)), T


def nw_t_dummy(y, d, L=NW_LAG):
    """y＝a＋b·d；b 的 Newey-West t（Bartlett，落後 L）。缺值列略過。"""
    y = np.asarray(y, float); d = np.asarray(d, float); ok = np.isfinite(y)
    y, d = y[ok], d[ok]; T = len(y); X = np.c_[np.ones(T), d]
    XtXi = np.linalg.inv(X.T @ X); b = XtXi @ X.T @ y; u = y - X @ b
    Z = X * u[:, None]; S = Z.T @ Z
    for l in range(1, L + 1):
        G = Z[l:].T @ Z[:-l]; S += (1 - l / (L + 1)) * (G + G.T)
    V = XtXi @ S @ XtXi
    return float(b[1] / math.sqrt(V[1, 1])), float(b[1])


def seg_stats(df, key, cols):
    p = pd.PeriodIndex(df[key], freq='M'); out = {}
    for name, a, b in SEGS:
        msk = (p >= pd.Period(a, 'M')) & (p <= pd.Period(b, 'M'))
        out[name] = {}
        for c in cols:
            x = df.loc[msk, c].to_numpy(float); fx = x[np.isfinite(x)]
            t, n = nw_t_mean(fx)
            out[name][c] = {'mean': float(fx.mean()) if len(fx) else None, 't_nw': t, 'n': int(n), 'win': float((fx > 0).mean()) if len(fx) else None, 'n_missing': int(np.isnan(x).sum())}
    return out


def replication(L1df):
    p = pd.PeriodIndex(L1df['hold'], freq='M')
    x = L1df.loc[(p >= pd.Period(CMP_WIN[0], 'M')) & (p <= pd.Period(CMP_WIN[1], 'M')), 'L1'].to_numpy(float); x = x[np.isfinite(x)]
    m = float(x.mean())
    band = '複製成功' if 0.0085 <= m <= 0.0185 else ('部分相符' if (0.0035 <= m < 0.0085) or (0.0185 < m <= 0.0235) else '複製不符')
    return {'m': m, 'n_months': int(len(x)), 'band': band}


def run(P, Rv, months, e50, signal_day, ins15_ok):
    S = sus_table(Rv, months)
    L = monthly_series(P, S, months, e50)
    L3 = l3_series(P, S, months, e50, signal_day, ins15_ok)
    # D3：同一營收月配對（MON 必改 1）：L3 扣成本前組合報酬 − 對應持有月的 L1 多方；歸段用 L3 成交日
    m1 = L.set_index('rev_month')['L1_long']
    L3 = L3.copy(); L3['D3'] = L3['gross'] - L3['rev_month'].map(m1)
    rep = replication(L)
    out = {'replication': rep,
           'monthly': seg_stats(L, 'hold', ['L1', 'L1_long', 'L1_short', 'L2', 'D1', 'D2', 'pool', 'e50']),
           'L3': seg_stats(L3, 'trade_ym', ['excess', 'gross', 'net', 'cost', 'turnover', 'D3']),
           'D4': {'n_factor_missing_months': int(L['L1'].isna().sum()), 'mean_n_end': float(L['n_end'].mean())},
           'H0b': dict(zip(('t_nw', 'coef'), nw_t_dummy(L['L1'].to_numpy(float), (pd.PeriodIndex(L['hold'], freq='M') >= pd.Period('2019-01', 'M')).astype(float))))}
    return out, L, L3


# ------------------------------------------------------------------ 合成資料自測（不讀任何真實資料）
def synth(outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261225)
    idx = pd.bdate_range('2005-01-03', '2026-10-22'); T = len(idx); N = 260
    codes = np.array([str(1100 + i) for i in range(N)])
    months = pd.period_range('2005-01', '2026-09', freq='M')
    # 營收：隨機遊走；每月記下每家的「驚奇」以便植入下一個持有月的報酬
    Rv = np.empty((len(months), N)); lv = rng.uniform(1e4, 1e6, N)
    for t in range(len(months)):
        lv = lv * np.exp(rng.normal(0.004, 0.06, N)); Rv[t] = lv
    S = sus_table(Rv, months)
    # 日報酬：基本雜訊；持有月 m+2 內，依營收月 m 的 SUS 加上植入的月超額（0.6%／標準差）
    per = idx.to_period('M'); r = rng.normal(0.0003, 0.015, (T, N))
    mi = {m: i for i, m in enumerate(months)}
    for m in months:
        h = m + 2; sel = per == h
        if sel.any() and np.isfinite(S[mi[m]]).any():
            z = np.nan_to_num(S[mi[m]]); r[sel] += (0.006 * np.clip(z, -3, 3) / sel.sum())[None, :]
    G = np.cumprod(1 + r, axis=0); C = G * 50
    sii = np.ones((T, N), bool); sii[:, :20] = False                                # 20 家是上櫃
    innov = np.zeros((T, N), bool); innov[:, 20:25] = True                          # 5 家創新板
    dl = 30; G[idx > pd.Timestamp('2018-06-15'), dl] = np.nan; C[idx > pd.Timestamp('2018-06-15'), dl] = np.nan   # 1 家下市
    e50 = np.cumprod(1 + rng.normal(0.0003, 0.012, T))
    P = dict(idx=idx, codes=codes, G=G, C=C, sii=sii, innov=innov)
    pos = pd.Series(np.arange(T), index=idx)

    def signal_day(m):
        d = (m + 1).to_timestamp() + pd.Timedelta(days=9)                              # 次月 10 日
        k = int(pos.loc[d:].iloc[0]) if len(pos.loc[d:]) else None
        return None if k is None or k + 1 >= T else k + 1                              # 期限日後第一個交易日的下一個交易日

    def ins15_ok(m, k):
        ok = np.ones(N, bool); ok[40:45] = False if pd.Timestamp(idx[k]).day < 15 else True   # 5 家 15 日期限
        return ok

    out, L, L3 = run(P, Rv, months, e50, signal_day, ins15_ok)
    chk = {}
    chk['first_hold_2008_03'] = L['hold'].iloc[0] == '2008-03' if len(L) else False
    chk['L3_first_trade_2008_02'] = L3['trade_ym'].iloc[0] == '2008-02' if len(L3) else False
    chk['L3_last_rev_2026_08'] = L3['rev_month'].iloc[-1] == '2026-08' if len(L3) else False
    first_valid = L.loc[L['L1'].notna(), 'hold'].iloc[0]; chk['first_valid_hold'] = first_valid
    chk['first_valid_is_2008_03'] = first_valid == '2008-03'
    chk['last_hold_2026_09'] = L['hold'].iloc[-1] == '2026-09'
    miss = L.loc[L['L1'].isna(), 'hold'].tolist()
    chk['n_missing_months'] = len(miss); chk['missing_is_2013_03_to_2016_02'] = miss[:1] == ['2013-03'] and miss[-1:] == ['2016-02'] and len(miss) == 36
    chk['pool_excludes_otc_innov'] = int(L['n_pool'].max()) <= N - 25
    chk['quintile_floor'] = all(int(r_['n_end']) == int(r_['n_pool']) // 5 for _, r_ in L.dropna(subset=['L1']).iterrows())
    chk['identity_L1_eq_L2_plus_D1'] = bool(np.nanmax(np.abs(L['L1'] - (L['L2'] + L['D1']))) < 1e-14)
    chk['planted_signal_L1_positive'] = out['monthly']['全期']['L1']['mean'] > 0 and out['monthly']['全期']['L1']['t_nw'] > 3
    chk['delist_counted'] = int(L['n_delist'].sum()) > 0
    # NW t 對照：L＝0 時等於普通 t
    x = rng.normal(0.01, 0.05, 200); t0 = x.mean() / (x.std(ddof=0) / math.sqrt(len(x)))
    chk['nw_lag0_equals_t'] = abs(nw_t_mean(x, 0)[0] - t0) < 1e-10
    yy = np.r_[rng.normal(0, 1, 100), rng.normal(1, 1, 100)]; dd = np.r_[np.zeros(100), np.ones(100)]
    chk['dummy_coef'] = abs(nw_t_dummy(yy, dd)[1] - (yy[100:].mean() - yy[:100].mean())) < 1e-10
    # L3：成本手算核對（第一期全數買進）
    r0 = L3.dropna(subset=['gross']).iloc[0]
    e_row = int(np.flatnonzero(idx.to_period('M') == pd.Period(r0['trade_ym'], 'M'))[0])
    chk['L3_first_turnover_is_1'] = abs(r0['turnover'] - 1.0) < 1e-12
    chk['L3_cost_positive_small'] = 0 < r0['cost'] < 0.02
    chk['L3_segments_by_trade_month'] = 'excess' in out['L3']['全期']
    chk['L3_net_eq_gross_minus_cost'] = bool(np.nanmax(np.abs(L3['net'] - (L3['gross'] - L3['cost']))) < 1e-14)
    chk['D3_paired'] = int(L3['D3'].notna().sum()) > 100
    chk['replication_band'] = out['replication']['band']
    chk = {k: (bool(v) if isinstance(v, (bool, np.bool_)) else v) for k, v in chk.items()}
    json.dump({'checks': chk, 'summary': {'replication': out['replication'], 'D4': out['D4']}}, open(outdir / 'synth_checks.json', 'w'), ensure_ascii=False, indent=1, default=float)
    print(json.dumps(chk, ensure_ascii=False))


def load_real():
    raise NotImplementedError('定版、放行前不讀真實資料（總監指示）。定版後依定版稿實作：long_base_v3 面板、cslib.rev_avail_days、cslib.ins15_mask_row、cslib.tick、面板 0050 含息序列。')


if __name__ == '__main__':
    if sys.argv[1] == 'synth':
        synth(Path(sys.argv[2]))
