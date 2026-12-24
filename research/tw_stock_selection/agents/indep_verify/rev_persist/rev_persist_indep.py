#!/usr/bin/env python3
"""營收驚奇持續性：獨立複核研究員的獨立計算程式。
依據（只照文字，不看產業研究員 agents/industry/2026-12/rev_persist/ 的內部）：
  計畫 v3   agents/industry/2026-12/REV_PERSISTENCE_PLAN_v3.md            sha256 bd2b9e2ddc183fe8d55fcbd7ae29292f58deb4467a6613618bbfcbd4ea8544d1
  補充檔    agents/industry/2026-12/REV_PERSISTENCE_PLAN_v3_SUPPLEMENT.md  sha256 df5486ef5ccf4cd9da3fa48d1b6ace4b7924d361537c83c271a987f90c65bf9e
            （S1～S14、R1～R3 為正式規則；與 v3 有出入以補充檔為準；D-399 改鎖全碼）
用法：
  python3 -I -B rev_persist_indep.py run <outdir>     真實資料（兩個營收檔各一次）；判定檔最後寫（VERDICT_indep.json），不印內容
  python3 -I -B rev_persist_indep.py synth <outdir>   只用合成資料自測（不讀任何真實營收檔）
輸出（tag＝N0／U1）：monthly_<tag>.csv（逐月；比對用）、yearly_<tag>.csv、report_<tag>.json（必報與描述）、gate.json，最後 VERDICT_indep.json。
比對標準（R3）：每月 N、n、年值有值月數、判定完全相同；P1～P4、年值、統計量絕對差 ≤ 1e-10。
"""
import sys, os, re, json, gzip, hashlib, math
from pathlib import Path
import numpy as np, pandas as pd

ROOT = Path(__file__).resolve().parents[3]
AG = ROOT / 'agents'
PLAN = AG / 'industry' / '2026-12' / 'REV_PERSISTENCE_PLAN_v3.md'
SUPP = AG / 'industry' / '2026-12' / 'REV_PERSISTENCE_PLAN_v3_SUPPLEMENT.md'
N0 = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
U1 = AG / 'data_ops' / 'dataver' / 'REV-U1' / 'tw_revenue_U1.csv.gz'
PROV = AG / 'data_ops' / 'dataver' / 'REV-U1' / 'provenance_U1.csv.gz'
IND = AG / 'o_lc_sector_rotation_pit' / 'raw' / 'industry_pit.csv'
SHA = {'plan': 'bd2b9e2ddc183fe8d55fcbd7ae29292f58deb4467a6613618bbfcbd4ea8544d1', 'supp': 'df5486ef5ccf4cd9da3fa48d1b6ace4b7924d361537c83c271a987f90c65bf9e',
       'N0': '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898',
       'U1_gz': 'f3d7d75ae731e32e850530069bb457d33d0c16265e7f7401571ef230a496ae2f',
       'U1_raw': '6cdf0eaad0b0f7b5de800e1270bebd2477c86f85a8983e68715ba00329e472bf',
       'IND': 'e00f0890511d67950b5b2dbbe56718a1dacc1c723625f122e48157d604af73a7',
       'PROV_raw': '6f01d44e7e32a7754acbe225d27089acc1f19fd6bceb83e858a23b6ced64e8b6'}
KS = (1, 3, 6)
ELEC = {'半導體業', '電腦及週邊設備業', '光電業', '通信網路業', '電子零組件業', '電子通路業', '資訊服務業', '其他電子業', '數位雲端'}
CODE_RE = re.compile(r'^[1-9]\d{3}$')


def sha(b):
    return hashlib.sha256(b).hexdigest()


def gate():
    """R2：啟動時核雜湊（計畫 v3、補充檔、N0、U1 gzip 與解壓後、產業別檔、U1 來源旁檔），不符即停。"""
    got = {'plan': sha(PLAN.read_bytes()), 'supp': sha(SUPP.read_bytes()), 'N0': sha(N0.read_bytes()), 'U1_gz': sha(U1.read_bytes()),
           'U1_raw': sha(gzip.decompress(U1.read_bytes())), 'IND': sha(IND.read_bytes()), 'PROV_raw': sha(gzip.decompress(PROV.read_bytes()))}
    ok = all(got[k] == SHA[k] for k in ('plan', 'supp', 'N0', 'U1_gz', 'U1_raw', 'IND', 'PROV_raw'))
    if not ok:
        raise SystemExit(f'雜湊不符，停止：{got}')
    return got


# ---------------------------------------------------------------- 第二節：營收表與母體
def build_tables(df):
    """回傳 months（連續 Period）、codes（字串排序）、Rv（float64）、MK（每格留下那一列的市場別字串；無列為 ''）。"""
    df = df.copy()
    df['code'] = df['code'].astype(str)
    df = df[df['code'].map(lambda c: bool(CODE_RE.match(c)) and not c.startswith('91'))].copy()   # 第 1 步
    df['_ord'] = np.arange(len(df))
    df['_mk'] = df['market'].fillna('').astype(str)
    df['_pri'] = (df['_mk'] != 'sii').astype(int)                                                 # S10：完全等於 sii
    df['_m'] = pd.PeriodIndex(pd.to_datetime(df['month']), freq='M')
    df = df.sort_values(['_m', 'code', '_pri', '_ord'], kind='mergesort').drop_duplicates(['_m', 'code'], keep='first')   # 第 2 步、S9
    months = pd.period_range(df['_m'].min(), df['_m'].max(), freq='M')                             # 第 3 步
    codes = np.array(sorted(df['code'].unique()))
    mi = {m: i for i, m in enumerate(months)}; ci = {c: j for j, c in enumerate(codes)}
    Rv = np.full((len(months), len(codes)), np.nan)
    MK = np.full((len(months), len(codes)), '', dtype=object)
    ii = df['_m'].map(mi).to_numpy(); jj = df['code'].map(ci).to_numpy()
    Rv[ii, jj] = pd.to_numeric(df['revenue_k_twd'], errors='coerce').to_numpy(float)
    MK[ii, jj] = df['_mk'].to_numpy()
    Rv[~(Rv > 0)] = np.nan                                                                         # ≤0、非數字為缺值
    return months, codes, Rv, MK


# ---------------------------------------------------------------- 第三、四節
def surge(months, Rv):
    T = len(months)
    D = np.full_like(Rv, np.nan); D[12:] = Rv[12:] - Rv[:-12]
    yr = np.array([m.year for m in months])
    D[yr == 2013] = np.nan                                                                         # 營收月份屬 2013 年
    S = np.full_like(Rv, np.nan)
    for t in range(24, T):
        W = D[t - 24:t]                                                                            # D(m−24)…D(m−1)
        full = np.all(np.isfinite(W), axis=0) & np.isfinite(D[t])
        if not full.any():
            continue
        Wf = W[:, full]
        mu = Wf.sum(axis=0) / 24.0
        sd = np.sqrt(((Wf - mu) ** 2).sum(axis=0) / 23.0)
        thr = 1e-9 * (np.abs(Wf).sum(axis=0) / 24.0 + 1e-12)                                     # s19lib 相對門檻
        ok = sd > thr
        S[t, full] = np.where(ok, (D[t, full] - mu) / np.where(ok, sd, 1.0), np.nan)
    YOY = np.full_like(Rv, np.nan); YOY[12:] = Rv[12:] / Rv[:-12] - 1                           # 不遮 2013
    return D, S, YOY


def s2lib_count(D, S, MK):
    """S12：pandas 滾動寫法重現 s2lib，數「它有分數、本計畫沒有」的公司月（全體、上市）；不列入獨立比對。"""
    Dd = pd.DataFrame(D)
    mu = Dd.shift(1).rolling(24, min_periods=24).mean(); sd = Dd.shift(1).rolling(24, min_periods=24).std(ddof=1)
    S2 = ((Dd - mu) / sd.where(sd > 0)).replace([np.inf, -np.inf], np.nan).to_numpy()
    m = np.isfinite(S2) & ~np.isfinite(S)
    return {'all': int(m.sum()), 'sii': int((m & (MK == 'sii')).sum())}


# ---------------------------------------------------------------- 第五節
def rank_avg(x):
    return pd.Series(x).rank(method='average').to_numpy(float)


def top(codes, S_row, members, n):
    idx = np.flatnonzero(members)
    o = idx[np.lexsort((codes[idx], -S_row[idx]))]                                                # SURGE 大→小，同分代號小→大
    return set(o[:n].tolist())


def measures(months, codes, S, YOY, MK, pop):
    T = len(months)
    N = pop.sum(axis=1)
    nn = np.maximum(10, np.floor(0.05 * N + 0.5)).astype(int)
    TOP, TOP20 = {}, {}
    for t in range(T):
        if N[t] >= 30:
            TOP[t] = top(codes, S[t], pop[t], int(nn[t])); TOP20[t] = top(codes, S[t], pop[t], 20)
    rows = []
    for t in range(T):
        row = {'month': str(months[t]), 'N': int(N[t]), 'n': int(nn[t]) if N[t] >= 30 else None}
        for k in KS:
            v = dict(P1=np.nan, P2=np.nan, P3=np.nan, P4=np.nan, TOP20=np.nan, P1_common=np.nan, P2_den=np.nan, P4_den=np.nan, TOP20_den=np.nan)
            u = t + k
            if N[t] >= 30 and u < T:
                com = np.flatnonzero(pop[t] & pop[u]); v['P1_common'] = len(com)
                if len(com) >= 30:
                    a = rank_avg(S[t, com]); b = rank_avg(S[u, com])
                    if a.std() > 0 and b.std() > 0:                                                # S2
                        v['P1'] = float(np.corrcoef(a, b)[0, 1])
                inu = [j for j in TOP[t] if pop[u, j]]; v['P2_den'] = len(inu)
                if N[u] >= 30 and len(inu) >= 5:                                                   # S1
                    v['P2'] = sum(j in TOP[u] for j in inu) / len(inu)
                    v['P3'] = sum(S[u, j] > 0 for j in inu) / len(inu)
                t20 = [j for j in TOP20[t] if pop[u, j]]; v['TOP20_den'] = len(t20)
                if N[u] >= 30 and len(t20) >= 5:                                                   # S11
                    v['TOP20'] = sum(j in TOP20[u] for j in t20) / len(t20)
                d4 = [j for j in TOP[t] if MK[u, j] == 'sii' and np.isfinite(YOY[u, j])]; v['P4_den'] = len(d4)
                if len(d4) >= 5:                                                                   # S1：P4 不看 m+k 月有無分數
                    v['P4'] = sum(YOY[u, j] > 0 for j in d4) / len(d4)
            for key, val in v.items():
                row[f'{key}_k{k}'] = val
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 第六節
def yearly(mo, col):
    y = pd.Series(mo[col].to_numpy(float), index=[int(m[:4]) for m in mo['month']])
    g = y.groupby(level=0)
    val = g.apply(lambda s: float(np.nanmean(s)) if np.isfinite(s).any() else np.nan)             # S8：簡單平均
    cnt = g.apply(lambda s: int(np.isfinite(s).sum()))
    return pd.DataFrame({'value': val, 'n_months': cnt})


def included(yv):
    return [int(y) for y in yv.index if yv.loc[y, 'n_months'] >= 9]


def segments(yv, inc):                                                                             # S14
    out = {}
    for name, a, b in (('2008～2012', 2008, 2012), ('2013～2018', 2013, 2018), ('2019～2026', 2019, 2026)):
        ys = [y for y in inc if a <= y <= b]
        out[name] = float(np.mean([yv.loc[y, 'value'] for y in ys])) if ys else None
    return out


def stats(yv, inc):
    val = {y: float(yv.loc[y, 'value']) for y in inc}
    A = sorted(y for y in inc if y >= 2019); Bs = sorted(y for y in inc if y <= 2018)
    B1 = [y for y in Bs if y <= 2012]; B2 = [y for y in Bs if 2013 <= y <= 2018]                  # S3
    o = {'A_years': A, 'B_years': Bs, 'B1_years': B1, 'B2_years': B2, 'n_A': len(A), 'n_B': len(Bs)}
    if len(A) < 2 or len(Bs) < 2:                                                                  # S4
        o['insufficient'] = True
        return o
    a = np.array([val[y] for y in A]); b = np.array([val[y] for y in Bs])
    o['mean_A'] = float(a.mean()); o['mean_B'] = float(b.mean()); o['diff'] = o['mean_A'] - o['mean_B']
    o['se'] = float(math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b)))                   # Welch
    eA = {y: val[y] - o['mean_A'] for y in A}; eB = {y: val[y] - o['mean_B'] for y in Bs}
    num = d1 = d2 = 0.0; pairs = []
    for e in (eB, eA):                                                                             # 同組內、曆年相鄰且都列入
        for y in sorted(e):
            if y + 1 in e:
                num += e[y] * e[y + 1]; d1 += e[y] ** 2; d2 += e[y + 1] ** 2; pairs.append([y, y + 1])
    den = math.sqrt(d1 * d2)
    rho_raw = num / den if den > 0 else None
    rho = 0.3 if rho_raw is None else min(0.7, max(0.3, rho_raw))
    o.update({'pairs': pairs, 'rho_raw': rho_raw, 'rho': rho, 'se_adj': o['se'] * math.sqrt((1 + rho) / (1 - rho))})
    medB = float(np.median(b))
    o.update({'median_B': medB, 'n_above_median': int((a > medB).sum()), 'need_above': int(math.ceil(6 * len(A) / 7))})
    o['mean_B1'] = float(np.mean([val[y] for y in B1])) if B1 else None
    o['mean_B2'] = float(np.mean([val[y] for y in B2])) if B2 else None
    o['diff_vs_B1'] = o['mean_A'] - o['mean_B1'] if B1 else None
    o['diff_vs_B2'] = o['mean_A'] - o['mean_B2'] if B2 else None
    return o


def verdict(o):
    if o.get('insufficient'):
        return '分不出來'
    c1 = o['diff'] > 2 * o['se_adj']
    c2 = o['n_above_median'] >= o['need_above']
    c3 = o['mean_B1'] is not None and o['mean_B2'] is not None and o['mean_A'] > o['mean_B1'] and o['mean_A'] > o['mean_B2']   # S5
    if c1 and c2 and c3:
        return '看到差異'
    if o['diff'] <= 1 * o['se_adj']:
        return '沒有看到差異'
    return '分不出來'


# ---------------------------------------------------------------- 第七節、七之二
def industry_groups(codes, ind):
    x = ind[ind['end'].isna() | (ind['end'].astype(str).str.strip() == '')].copy()
    x['code'] = x['code'].astype(str)
    x = x.sort_values(['code', 'start'], kind='mergesort').drop_duplicates('code', keep='last')    # start 最晚
    m = dict(zip(x['code'], x['industry']))
    return np.array([m.get(c) in ELEC for c in codes]), np.array([c not in m for c in codes])


def stats_block(mo, keys=('P1_k3', 'P2_k3')):
    out = {}
    for col in keys:
        yv = yearly(mo, col); inc = included(yv)
        out[col] = {'yearly': {int(y): {'value': (float(yv.loc[y, 'value']) if np.isfinite(yv.loc[y, 'value']) else None), 'n_months': int(yv.loc[y, 'n_months'])} for y in yv.index},
                    'included': inc, 'segments': segments(yv, inc), 'stats': stats(yv, inc)}
    return out


def run_file(tag, df, ind, outdir, prov_est=None):
    months, codes, Rv, MK = build_tables(df)
    D, S, YOY = surge(months, Rv)
    pop = (MK == 'sii') & np.isfinite(S)                                                           # 第二節第 4 點
    mo = measures(months, codes, S, YOY, MK, pop)
    mo.to_csv(outdir / f'monthly_{tag}.csv', index=False, float_format='%.17g')
    cols = [c for c in mo.columns if c.split('_')[0] in ('P1', 'P2', 'P3', 'P4', 'TOP20') and not c.endswith(('_common_k1', '_common_k3', '_common_k6')) and '_den_' not in c and '_common_' not in c]
    yrows, seg_all = [], {}
    for col in cols:
        yv = yearly(mo, col)
        seg_all[col] = segments(yv, included(yv))
        yrows += [{'measure': col, 'year': int(y), 'value': yv.loc[y, 'value'], 'n_months': int(yv.loc[y, 'n_months'])} for y in yv.index]
    pd.DataFrame(yrows).to_csv(outdir / f'yearly_{tag}.csv', index=False, float_format='%.17g')
    main = stats_block(mo)
    elec, missing = industry_groups(codes, ind)
    ind_out = {}
    for name, g, fn in (('電子相關', elec, 'elec'), ('其他', ~elec, 'other')):
        mog = measures(months, codes, S, YOY, MK, pop & g[None, :])
        mog.to_csv(outdir / f'monthly_{tag}_ind_{fn}.csv', index=False, float_format='%.17g')
        ind_out[name] = stats_block(mog)                                                           # S7：不產生判定
    yr = np.array([m.year for m in months])
    F = np.ones(len(codes), bool)
    for y in main['P1_k3']['included']:                                                            # S6
        F &= pop[yr == y].sum(axis=0) >= 6
    mof = measures(months, codes, S, YOY, MK, pop & F[None, :])
    mof.to_csv(outdir / f'monthly_{tag}_fixed.csv', index=False, float_format='%.17g')
    fixed = stats_block(mof)
    rep = {'tag': tag, 'n_months': len(months), 'first_month': str(months[0]), 'last_month': str(months[-1]), 'n_codes': len(codes),
           's2lib_more_scores': s2lib_count(D, S, MK), 'segments_all_measures': seg_all,
           'industry': {k: {kk: {'segments': vv['segments'], 'stats': vv['stats'], 'included': vv['included'], 'yearly': vv['yearly']} for kk, vv in v.items()} for k, v in ind_out.items()},
           'industry_missing_codes_in_population': int((missing & pop.any(axis=0)).sum()),
           'fixed': {'n_F': int(F.sum()), **{kk: {'segments': vv['segments'], 'stats': vv['stats'], 'included': vv['included'], 'yearly': vv['yearly']} for kk, vv in fixed.items()}},
           'u1_estimated_rows': prov_est}
    json.dump(rep, open(outdir / f'report_{tag}.json', 'w'), ensure_ascii=False, indent=1, default=float)
    return main


def finish(outdir, mains):
    V = {}
    for tag, main in mains.items():
        for col in ('P1_k3', 'P2_k3'):
            V[f'{tag}|{col}'] = {'stats': main[col]['stats'], 'segments': main[col]['segments'], 'included': main[col]['included'],
                                 'yearly': main[col]['yearly'], 'verdict': verdict(main[col]['stats'])}
    vs = [v['verdict'] for v in V.values()]
    V['overall'] = '看到差異' if all(v == '看到差異' for v in vs) else ('沒有看到差異' if all(v == '沒有看到差異' for v in vs) else '分不出來')
    json.dump(V, open(outdir / 'VERDICT_indep.json', 'w'), ensure_ascii=False, indent=1, default=float)


def main_run(outdir):
    hs = gate()
    outdir.mkdir(parents=True, exist_ok=False)
    ind = pd.read_csv(IND, dtype=str)
    prov = pd.read_csv(PROV, dtype=str)
    est = int(prov['estimated'].isin(['1', 'True', 'true']).sum())                               # S13
    mains = {}
    for tag, path in (('N0', N0), ('U1', U1)):
        df = pd.read_csv(path, dtype={'code': str, 'market': str})
        mains[tag] = run_file(tag, df, ind, outdir, est if tag == 'U1' else None)
    json.dump({'hashes': hs, 'program_sha256': sha(Path(__file__).read_bytes())}, open(outdir / 'gate.json', 'w'), indent=1)
    finish(outdir, mains)                                                                          # 判定最後寫
    print('完成；判定檔已寫，未印內容')


# ---------------------------------------------------------------- 合成資料自測（不讀真實營收檔）
def synth(outdir):
    outdir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(7)
    months = pd.period_range('2005-01', '2026-09', freq='M')
    rows = []
    for c in range(1101, 1101 + 140):
        mk = 'sii' if c % 9 else 'otc'; lvl = rng.uniform(1e4, 1e6)
        for i, m in enumerate(months):
            lvl *= math.exp(rng.normal(0.004, 0.08))
            if c % 23 == 0 and i % 50 == 0:
                continue
            mm = 'otc' if (c % 17 == 0 and i < 60) else mk
            d = m.to_timestamp().strftime('%Y-%m-%d')
            if c % 31 == 0 and i % 40 == 0:
                rows.append((d, 'otc', str(c), 'dup', lvl * 2))                                   # 同月雙列：上市列在後
            rows.append((d, mm, str(c), 'x', lvl))
    rows += [('2010-05-01', 'sii', '9101', 'x', 5.0), ('2010-05-01', 'sii', '0050', 'x', 5.0), ('2010-05-01', 'sii', '12345', 'x', 5.0)]
    df = pd.DataFrame(rows, columns=['month', 'market', 'code', 'name', 'revenue_k_twd'])
    M, codes, Rv, MK = build_tables(df)
    chk = {'codes_filtered': not any(c in codes for c in ('9101', '0050', '12345'))}
    j31 = int(np.flatnonzero(codes == '1116')[0]) if '1116' in codes else None                    # 1116 % 31 == 0
    if j31 is not None:
        chk['dup_sii_priority'] = MK[0, j31] in ('sii', 'otc') and (MK[0, j31] == 'sii' or (1116 % 9 == 0))
    D, S, YOY = surge(M, Rv)
    yr = np.array([m.year for m in M])
    chk['mask2013'] = bool(np.all(np.isnan(D[yr == 2013])))
    chk['no_score_2013_to_2015'] = bool(np.all(np.isnan(S[(yr >= 2013) & (yr <= 2015)])))
    hits = 0; tries = 0
    for t in (100, 200, 230):
        for j in range(5):
            W = D[t - 24:t, j]
            if np.all(np.isfinite(W)) and np.isfinite(D[t, j]):
                mu = math.fsum(W) / 24; sd = math.sqrt(math.fsum((w - mu) ** 2 for w in W) / 23)
                tries += 1; hits += abs(S[t, j] - (D[t, j] - mu) / sd) < 1e-9
    chk['surge_direct_n'] = int(hits); chk['surge_direct_tries'] = tries; chk['surge_direct_all'] = bool(tries > 0 and hits == tries)
    R2 = Rv.copy(); R2[:, 0] = 1000.0 + 12 * np.arange(len(M))                                    # D 恆為 144 → σ=0
    chk['sigma_zero_no_score'] = bool(np.all(np.isnan(surge(M, R2)[1][:, 0])))
    pop = (MK == 'sii') & np.isfinite(S)
    mo = measures(M, codes, S, YOY, MK, pop)
    chk['N_lt30_all_nan'] = bool(mo.loc[mo['N'] < 30, [c for c in mo.columns if c[:2] == 'P1' and '_common' not in c]].isna().all().all())
    r = mo[mo['N'] >= 30].iloc[5]
    chk['n_rule'] = int(r['n']) == max(10, int(math.floor(0.05 * r['N'] + 0.5)))
    t = int(np.flatnonzero(mo['N'] >= 30)[10]); u = t + 3
    com = np.flatnonzero(pop[t] & pop[u])
    a = pd.Series(S[t, com]).rank().to_numpy(); b = pd.Series(S[u, com]).rank().to_numpy()
    chk['P1_direct'] = bool(abs(mo.loc[t, 'P1_k3'] - float(np.corrcoef(a, b)[0, 1])) < 1e-12) if len(com) >= 30 else None
    T3 = top(codes, S[t], pop[t], int(mo.loc[t, 'n'])); T3u = top(codes, S[u], pop[u], int(mo.loc[u, 'n']))
    inu = [j for j in T3 if pop[u, j]]
    chk['P2_direct'] = bool(abs(mo.loc[t, 'P2_k3'] - sum(j in T3u for j in inu) / len(inu)) < 1e-15) if len(inu) >= 5 else None
    for col in ('P1_k3', 'P2_k3', 'P3_k3', 'P4_k3', 'TOP20_k3'):
        x = mo[col].dropna(); chk[f'{col}_range'] = bool(len(x) > 0 and ((x >= -1) & (x <= 1)).all())
    yv = yearly(mo, 'P1_k3'); inc = included(yv)
    chk['included_ge9'] = all(yv.loc[y, 'n_months'] >= 9 for y in inc)
    st = stats(yv, inc)
    chk['stats_keys'] = all(k in st for k in ('diff', 'se', 'rho', 'se_adj', 'n_above_median'))
    chk['rho_clamped'] = 0.3 <= st['rho'] <= 0.7
    chk['no_cross_pair_2018_19'] = [2018, 2019] not in st['pairs']
    base = dict(mean_A=1.0, mean_B=0.0, diff=1.0, se_adj=0.4, n_above_median=6, need_above=6, mean_B1=0.0, mean_B2=0.5)
    chk['verdict_seen'] = verdict(base) == '看到差異'
    chk['verdict_not_seen'] = verdict(dict(base, diff=0.4)) == '沒有看到差異'
    chk['verdict_unclear_noB2'] = verdict(dict(base, mean_B2=None)) == '分不出來'
    chk['verdict_insufficient'] = verdict({'insufficient': True}) == '分不出來'
    chk = {k: (bool(v) if isinstance(v, (bool, np.bool_)) else (int(v) if isinstance(v, np.integer) else v)) for k, v in chk.items()}
    json.dump(chk, open(outdir / 'synth_checks.json', 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(chk, ensure_ascii=False))


if __name__ == '__main__':
    os.nice(19)
    mode, out = sys.argv[1], Path(sys.argv[2])
    {'run': main_run, 'synth': synth}[mode](out)
