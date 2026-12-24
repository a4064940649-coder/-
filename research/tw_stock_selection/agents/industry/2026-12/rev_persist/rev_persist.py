# -*- coding: utf-8 -*-
"""營收驚奇分數的延續程度（REV_PERSISTENCE_PLAN_v3.md）。只用月營收；不讀任何價格、報酬或回測結果。

用法
  python3 -I -B rev_persist.py --selftest      只跑合成資料的自我檢查（不碰任何真實檔）
  python3 -I -B rev_persist.py --run           正式跑：需總監放行檔 RELEASE_rev_persist.txt（已 commit），只跑一次

門禁（正式跑）
  1. 本程式、計畫 v3、計畫補充檔（REV_PERSISTENCE_PLAN_v3_SUPPLEMENT.md）、放行檔都已 commit 且工作樹內無改動；
  2. 計畫 v3、補充檔與資料檔（N0、U1 gzip 與解壓後、產業別、U1 來源旁檔）的 sha256 與下列常數相同，不符即停；
  3. 放行檔 KEY=VALUE：PROGRAM=rev_persist、DECISION=D-…（須在 governance/DECISIONS.md 有唯一一列，
     且該列含固定句「放行執行：REV-PERSIST rev_persist」）、PLAN_SHA256、PLAN_SUPP_SHA256、CODE_SHA256（本檔的 sha256）；
  4. 輸出資料夾 out/ 已存在即拒跑（只跑一次）。中途當掉留下半套輸出時報總監，不自行刪除重跑。
輸出順序：逐月、逐年、必報統計先寫檔；判定（VERDICT.json）最後才產生。兩邊逐月比對相符之前不打開 VERDICT.json。

實作解讀已由稽核部同意（MON_REV_PERSIST_V3.txt）並列為正式規則，見計畫補充檔；IMPLEMENTATION_NOTES.md 保留為紀錄。
"""
import sys, re, io, gzip, json, math, hashlib, subprocess
from pathlib import Path
import numpy as np
import pandas as pd

H = Path(__file__).resolve().parent
RS = H.parents[3]                      # research/tw_stock_selection
PLAN = H.parent / 'REV_PERSISTENCE_PLAN_v3.md'
PLAN_SHA = 'bd2b9e2ddc183fe8d55fcbd7ae29292f58deb4467a6613618bbfcbd4ea8544d1'
SUPP = H.parent / 'REV_PERSISTENCE_PLAN_v3_SUPPLEMENT.md'
SUPP_SHA = 'df5486ef5ccf4cd9da3fa48d1b6ace4b7924d361537c83c271a987f90c65bf9e'
N0_PATH = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
N0_SHA = '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'
U1_PATH = RS / 'agents/data_ops/dataver/REV-U1/tw_revenue_U1.csv.gz'
U1_SHA_GZ = 'f3d7d75ae731e32e850530069bb457d33d0c16265e7f7401571ef230a496ae2f'
U1_SHA_RAW = '6cdf0eaad0b0f7b5de800e1270bebd2477c86f85a8983e68715ba00329e472bf'
PROV_PATH = RS / 'agents/data_ops/dataver/REV-U1/provenance_U1.csv.gz'
PROV_SHA_RAW = '6f01d44e7e32a7754acbe225d27089acc1f19fd6bceb83e858a23b6ced64e8b6'
IND_PATH = RS / 'agents/o_lc_sector_rotation_pit/raw/industry_pit.csv'
IND_SHA = 'e00f0890511d67950b5b2dbbe56718a1dacc1c723625f122e48157d604af73a7'
ELEC = {'半導體業', '電腦及週邊設備業', '光電業', '通信網路業', '電子零組件業', '電子通路業', '資訊服務業', '其他電子業', '數位雲端'}
KS = (1, 3, 6)
MIN_N, MIN_COMMON, MIN_DEN, MIN_MONTHS, FIX_MONTHS = 30, 30, 5, 9, 6
CODE_RE = re.compile(r'^[1-9]\d{3}$')


class Refuse(Exception):
    pass


def sha_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha_file(p):
    return sha_bytes(Path(p).read_bytes())


# ---------------------------------------------------------------- 第二節：營收表與母體
def build_tables(df):
    """df 欄位 month, market, code, revenue_k_twd。回傳 (Rv, MK)：月份(Period) × 代號；MK＝該月留下那一列的市場別字串。"""
    d = df.copy()
    d['code'] = d['code'].astype(str)
    d = d[d['code'].map(lambda c: bool(CODE_RE.match(c)) and not c.startswith('91'))]
    d['month'] = pd.PeriodIndex(pd.to_datetime(d['month']), freq='M')
    d['market'] = d['market'].fillna('').astype(str)
    d['pri'] = (d['market'] != 'sii').astype(int)
    d['_ord'] = np.arange(len(d))
    d = d.sort_values(['month', 'code', 'pri', '_ord'], kind='mergesort').drop_duplicates(['month', 'code'], keep='first')
    d['rev'] = pd.to_numeric(d['revenue_k_twd'], errors='coerce')
    full = pd.period_range(d['month'].min(), d['month'].max(), freq='M')
    Rv = d.pivot(index='month', columns='code', values='rev').reindex(full).sort_index(axis=1)
    MK = d.pivot(index='month', columns='code', values='market').reindex(full).reindex(columns=Rv.columns)
    Rv = Rv.where(Rv > 0)
    return Rv, MK


# ---------------------------------------------------------------- 第三、四節：分數與年增率
def surge_table(Rv):
    """SURGE：D＝Rv(m)−Rv(m−12)；2013 年的 D 缺值；視窗 D(m−1…m−24) 24 個全有值；μ、σ(ddof 1) 直接算；
    σ ≤ 1e-9×(窗內|D|平均＋1e-12) 無分數。回傳 (S, D)。"""
    D = Rv - Rv.shift(12)
    D[D.index.year == 2013] = np.nan
    A = D.to_numpy(float)
    M, Nc = A.shape
    out = np.full((M, Nc), np.nan)
    w = 24
    if M > w:
        sw = np.lib.stride_tricks.sliding_window_view(A, w, axis=0)      # sw[i] = A[i:i+w]
        for r in range(w, M):
            V = sw[r - w]                                                 # (Nc, w)：D(r−24)…D(r−1)
            full = np.isfinite(V).all(axis=1) & np.isfinite(A[r])
            if not full.any():
                continue
            Vf = V[full]
            mu = Vf.mean(axis=1)
            s = np.sqrt(((Vf - mu[:, None]) ** 2).sum(axis=1) / (w - 1))
            scale = np.abs(Vf).mean(axis=1)
            pos = s > 1e-9 * (scale + 1e-12)
            z = np.full(Vf.shape[0], np.nan)
            z[pos] = (A[r][full][pos] - mu[pos]) / s[pos]
            row = np.full(Nc, np.nan); row[np.where(full)[0]] = z
            out[r] = row
    return pd.DataFrame(out, index=Rv.index, columns=Rv.columns), D


def surge_s2_style(Rv):
    """只供必報計數：照 s2lib 的滾動寫法與 σ > 0。"""
    D = Rv - Rv.shift(12)
    D[D.index.year == 2013] = np.nan
    mu = D.shift(1).rolling(24, min_periods=24).mean()
    sd = D.shift(1).rolling(24, min_periods=24).std(ddof=1)
    return ((D - mu) / sd.where(sd > 0)).replace([np.inf, -np.inf], np.nan)


def yoy_table(Rv):
    return Rv / Rv.shift(12) - 1


# ---------------------------------------------------------------- 第五節：四個量
def top_n_count(N):
    return max(10, int(math.floor(0.05 * N + 0.5)))


def top_set(s, n):
    """s：Series（代號→SURGE，無缺值）。SURGE 由大到小、同分代號由小到大，取前 n。"""
    order = sorted(s.index, key=lambda c: (-float(s[c]), str(c)))
    return order[:n]


def spearman(x, y):
    from scipy.stats import rankdata
    rx, ry = rankdata(x, method='average'), rankdata(y, method='average')
    if rx.std() == 0 or ry.std() == 0:
        return float('nan')
    return float(np.corrcoef(rx, ry)[0, 1])


def universe(S, MK, restrict=None):
    """回傳 {月份: Series(代號→SURGE)}：該月市場別為 sii 且有分數；restrict 為代號集合時再取交集。"""
    U = {}
    for m in S.index:
        ok = S.loc[m].notna() & (MK.loc[m] == 'sii')
        s = S.loc[m][ok]
        if restrict is not None:
            s = s[[c for c in s.index if c in restrict]]
        U[m] = s
    return U


def monthly_measures(U, MK, Y, ks=KS, min_n=MIN_N):
    """逐月：N、n、P1～P4、前 20 名版與各分母。U 來自 universe()；Y＝年增率表。"""
    months = list(U.keys())
    pos = {m: i for i, m in enumerate(months)}
    rows = []
    tops = {}
    for m in months:
        N = len(U[m])
        tops[m] = (top_set(U[m], top_n_count(N)), top_set(U[m], 20)) if N >= min_n else None
    for m in months:
        N = len(U[m])
        row = dict(month=str(m), N=N, n=(top_n_count(N) if N >= min_n else None))
        for k in ks:
            for nm in ('P1', 'P2', 'P3', 'P4', 'P2_top20'):
                row[f'{nm}_k{k}'] = float('nan')
            for nm in ('common', 'den_P2', 'den_P4', 'den_top20'):
                row[f'{nm}_k{k}'] = None
            i2 = pos[m] + k
            if N < min_n or i2 >= len(months):
                continue
            m2 = months[i2]
            u1, u2 = U[m], U[m2]
            common = [c for c in u1.index if c in u2.index]
            row[f'common_k{k}'] = len(common)
            if len(common) >= MIN_COMMON:
                row[f'P1_k{k}'] = spearman(u1[common].to_numpy(float), u2[common].to_numpy(float))
            T1, T1b = tops[m]
            # P4：不看 m+k 月有沒有分數，只看市場別與年增率（計畫第五節 P4 列）
            d4 = [c for c in T1 if MK.loc[m2].get(c) == 'sii' and np.isfinite(Y.loc[m2].get(c, np.nan))]
            row[f'den_P4_k{k}'] = len(d4)
            if len(d4) >= MIN_DEN:
                row[f'P4_k{k}'] = sum(1 for c in d4 if Y.loc[m2][c] > 0) / len(d4)
            if len(u2) < min_n or tops[m2] is None:
                continue                                    # N(m+k) < 30：P2、P3、前 20 名版缺值
            T2, T2b = tops[m2]
            d2 = [c for c in T1 if c in u2.index]
            row[f'den_P2_k{k}'] = len(d2)
            if len(d2) >= MIN_DEN:
                s2 = set(T2)
                row[f'P2_k{k}'] = sum(1 for c in d2 if c in s2) / len(d2)
                row[f'P3_k{k}'] = sum(1 for c in d2 if u2[c] > 0) / len(d2)
            d2b = [c for c in T1b if c in u2.index]
            row[f'den_top20_k{k}'] = len(d2b)
            if len(d2b) >= MIN_DEN:
                s2b = set(T2b)
                row[f'P2_top20_k{k}'] = sum(1 for c in d2b if c in s2b) / len(d2b)
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- 第六節：年值與判定
def yearly_values(monthly, col):
    """回傳 DataFrame：year、value（有值月份的平均）、months（有值月數）、eligible（月數 ≥ 9）。沒有任何有值月份的年不列。"""
    t = monthly[['month', col]].copy()
    t['year'] = t['month'].str[:4].astype(int)
    t = t[np.isfinite(t[col].astype(float))]
    g = t.groupby('year')[col].agg(['mean', 'count']).reset_index()
    g.columns = ['year', 'value', 'months']
    g['eligible'] = g['months'] >= MIN_MONTHS
    return g


def median(v):
    v = sorted(v); n = len(v)
    return v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def rho_adjacent(years_vals_groups):
    """years_vals_groups：[(years, values), …] 每組各自去平均；取組內曆年相鄰的年份對合併計算。回傳原始 ρ（分母 0 回傳 None）。"""
    num = a2 = b2 = 0.0
    for years, vals in years_vals_groups:
        if not len(vals):
            continue
        mu = float(np.mean(vals)); e = {y: v - mu for y, v in zip(years, vals)}
        for y in years:
            if y + 1 in e:
                num += e[y] * e[y + 1]; a2 += e[y] ** 2; b2 += e[y + 1] ** 2
    den = math.sqrt(a2 * b2)
    return None if den == 0 else num / den


def judge(yv):
    """yv：yearly_values 的輸出。回傳判定用的全部統計量；verdict 欄最後才填。"""
    e = yv[yv['eligible']]
    A = e[e['year'] >= 2019]; B = e[e['year'] <= 2018]
    B1 = B[B['year'] <= 2012]; B2 = B[B['year'] >= 2013]
    out = dict(years_A=A['year'].tolist(), years_B=B['year'].tolist(), n_A=len(A), n_B=len(B),
               not_eligible=yv[~yv['eligible']]['year'].tolist())
    if len(A) < 2 or len(B) < 2:
        out.update(verdict='分不出來', reason='列入判定的年值不足 2 個，無法算標準誤')
        return out
    a, b = A['value'].to_numpy(float), B['value'].to_numpy(float)
    diff = float(a.mean() - b.mean())
    se = math.sqrt(a.var(ddof=1) / len(a) + b.var(ddof=1) / len(b))
    rho_raw = rho_adjacent([(A['year'].tolist(), a.tolist()), (B['year'].tolist(), b.tolist())])
    rho = 0.3 if rho_raw is None else min(0.7, max(0.3, rho_raw))
    se_adj = se * math.sqrt((1 + rho) / (1 - rho))
    medB = median(b.tolist())
    n_above = int(sum(1 for v in a if v > medB)); need = int(math.ceil(6 * len(a) / 7))
    mB1 = float(B1['value'].mean()) if len(B1) else None
    mB2 = float(B2['value'].mean()) if len(B2) else None
    c1 = diff > 2 * se_adj
    c2 = n_above >= need
    c3 = (mB1 is not None and mB2 is not None and a.mean() > mB1 and a.mean() > mB2)
    out.update(mean_A=float(a.mean()), mean_B=float(b.mean()), diff=diff, se_welch=se, rho_raw=rho_raw, rho_used=rho, se_adj=se_adj,
               median_B=medB, n_above=n_above, need_above=need, mean_B1=mB1, mean_B2=mB2,
               diff_vs_B1=(None if mB1 is None else float(a.mean() - mB1)), diff_vs_B2=(None if mB2 is None else float(a.mean() - mB2)),
               cond1=bool(c1), cond2=bool(c2), cond3=bool(c3))
    if c1 and c2 and c3:
        out['verdict'] = '看到差異'
    elif diff <= 1 * se_adj:
        out['verdict'] = '沒有看到差異'
    else:
        out['verdict'] = '分不出來'
    return out


def overall(verdicts):
    """四個判定（P1、P2 × N0、U1）。"""
    v = list(verdicts)
    if len(v) == 4 and all(x == '看到差異' for x in v):
        return '看到差異'
    if len(v) == 4 and all(x == '沒有看到差異' for x in v):
        return '沒有看到差異'
    return '分不出來'


def segments(yv):
    e = yv[yv['eligible']]
    seg = {}
    for name, lo, hi in (('2008～2012', 2008, 2012), ('2013～2018', 2013, 2018), ('2019～2026', 2019, 2026)):
        x = e[(e['year'] >= lo) & (e['year'] <= hi)]['value']
        seg[name] = (float(x.mean()) if len(x) else None)
    return seg


# ---------------------------------------------------------------- 第七節、七之二
def industry_groups(ind_df, codes):
    d = ind_df.copy(); d['code'] = d['code'].astype(str)
    d = d[d['end'].isna() | (d['end'].astype(str) == '')]
    d = d.sort_values(['code', 'start'], kind='mergesort').drop_duplicates('code', keep='last')
    mp = dict(zip(d['code'], d['industry']))
    elec = {c for c in codes if mp.get(c) in ELEC}
    other = set(codes) - elec
    return elec, other, sum(1 for c in codes if c not in mp)


def fixed_set(U, eligible_years):
    cnt = {}
    for m, s in U.items():
        if m.year in eligible_years:
            for c in s.index:
                cnt.setdefault(c, {}).setdefault(m.year, 0)
                cnt[c][m.year] += 1
    return {c for c, d in cnt.items() if all(d.get(y, 0) >= FIX_MONTHS for y in eligible_years)} if eligible_years else set()


def analyse(df, ind_df=None):
    """一個資料檔的全部計算。回傳 dict：monthly、yearly、stats（不含判定）、judge_inputs。"""
    Rv, MK = build_tables(df)
    S, D = surge_table(Rv)
    Y = yoy_table(Rv)
    U = universe(S, MK)
    mon = monthly_measures(U, MK, Y)
    yearly = {}
    for nm in ('P1', 'P2', 'P3', 'P4', 'P2_top20'):
        for k in KS:
            yearly[f'{nm}_k{k}'] = yearly_values(mon, f'{nm}_k{k}')
    S2 = surge_s2_style(Rv)
    stats = dict(n_codes=int(Rv.shape[1]), months=[str(Rv.index[0]), str(Rv.index[-1])],
                 sigma_rule_diff_all=int((S2.notna() & S.isna()).to_numpy().sum()),
                 sigma_rule_diff_in_sii=int((S2.notna() & S.isna() & (MK == 'sii')).to_numpy().sum()),
                 blank_market_rows=int((MK == '').to_numpy().sum()))
    extra = {}
    if ind_df is not None:
        elec, other, n_noind = industry_groups(ind_df, list(Rv.columns))
        stats['codes_without_industry'] = n_noind
        for gname, gset in (('電子相關', elec), ('其他', other)):
            mg = monthly_measures(universe(S, MK, gset), MK, Y, ks=(3,))
            extra[gname] = {c: yearly_values(mg, c) for c in ('P1_k3', 'P2_k3')}
    elig = sorted(yearly['P1_k3'][yearly['P1_k3']['eligible']]['year'].tolist())
    F = fixed_set(U, elig)
    stats['fixed_set_size'] = len(F); stats['fixed_set_years'] = elig
    mf = monthly_measures(universe(S, MK, F), MK, Y, ks=(3,))
    extra['固定公司'] = {c: yearly_values(mf, c) for c in ('P1_k3', 'P2_k3')}
    return dict(monthly=mon, yearly=yearly, stats=stats, extra=extra)


# ---------------------------------------------------------------- 門禁與正式跑
def git(*a):
    return subprocess.run(['git', '-c', 'gc.auto=0', *a], cwd=RS, capture_output=True, text=True, env={'GIT_NO_LAZY_FETCH': '1', 'PATH': '/usr/bin:/bin'})


def committed(p):
    p = Path(p)
    if git('ls-files', '--error-unmatch', str(p)).returncode != 0:
        return False
    return git('status', '--porcelain', '--', str(p)).stdout.strip() == ''


def release_text_ok(row):
    return re.search(r'(?<!不)放行執行：REV-PERSIST rev_persist(?![A-Za-z0-9_])', row) is not None


def require_release(home=H, decisions=None, code_sha=None, plan_sha=PLAN_SHA, check_commit=True, supp_sha=None):
    f = Path(home) / 'RELEASE_rev_persist.txt'
    if not f.exists() or (check_commit and not committed(f)):
        raise Refuse('放行檔 RELEASE_rev_persist.txt 不存在或未 commit：拒絕讀取真實資料')
    kv = dict(ln.strip().split('=', 1) for ln in f.read_text(encoding='utf-8').splitlines() if '=' in ln)
    if kv.get('PROGRAM') != 'rev_persist' or not kv.get('DECISION', '').startswith('D-'):
        raise Refuse('放行檔的 PROGRAM／DECISION 欄不符')
    decf = Path(decisions) if decisions else RS / 'governance' / 'DECISIONS.md'
    if check_commit and not committed(decf):
        raise Refuse('governance/DECISIONS.md 有未 commit 的改動')
    rows = [ln for ln in decf.read_text(encoding='utf-8').splitlines() if f"| {kv['DECISION']} |" in ln]
    if len(rows) != 1 or not release_text_ok(rows[0]):
        raise Refuse(f"{kv['DECISION']} 的決策列不存在、不唯一，或沒有固定句「放行執行：REV-PERSIST rev_persist」")
    if kv.get('PLAN_SHA256') != plan_sha:
        raise Refuse('放行檔的 PLAN_SHA256 與計畫 v3 不符')
    if supp_sha is not None and kv.get('PLAN_SUPP_SHA256') != supp_sha:
        raise Refuse('放行檔的 PLAN_SUPP_SHA256 與計畫補充檔不符')
    if kv.get('CODE_SHA256') != (code_sha or sha_file(Path(__file__))):
        raise Refuse('放行檔的 CODE_SHA256 與現行程式不符')
    return kv


def check_hash(label, got, want):
    if got != want:
        raise Refuse(f'{label} 的 sha256 不符：{got[:16]}… ≠ {want[:16]}…')


def run():
    if not committed(Path(__file__)) or not committed(PLAN) or not committed(SUPP):
        raise Refuse('本程式、計畫 v3 或計畫補充檔未 commit，或有未 commit 的改動')
    check_hash('計畫 v3', sha_file(PLAN), PLAN_SHA)
    check_hash('計畫 v3 補充檔', sha_file(SUPP), SUPP_SHA)
    kv = require_release(supp_sha=SUPP_SHA)
    out = H / 'out'
    if out.exists():
        raise Refuse('out/ 已存在：只跑一次，拒絕重跑')
    # ---- 以下才開始讀真實資料
    b0 = N0_PATH.read_bytes(); check_hash('N0', sha_bytes(b0), N0_SHA)
    g1 = U1_PATH.read_bytes(); check_hash('U1 gzip', sha_bytes(g1), U1_SHA_GZ)
    b1 = gzip.decompress(g1); check_hash('U1 解壓後', sha_bytes(b1), U1_SHA_RAW)
    bi = IND_PATH.read_bytes(); check_hash('產業別', sha_bytes(bi), IND_SHA)
    bp = gzip.decompress(PROV_PATH.read_bytes()); check_hash('U1 來源旁檔', sha_bytes(bp), PROV_SHA_RAW)
    ind = pd.read_csv(io.BytesIO(bi), dtype=str)
    out.mkdir()
    res = {}
    for tag, b in (('N0', b0), ('U1', b1)):
        df = pd.read_csv(io.BytesIO(b), dtype={'code': str, 'market': str})
        r = analyse(df, ind)
        if tag == 'U1':
            pv = pd.read_csv(io.BytesIO(bp), dtype=str)
            r['stats']['u1_estimated_rows'] = int((pv['estimated'].astype(str).isin(['1', 'True', 'true'])).sum())
        r['monthly'].to_csv(out / f'monthly_{tag}.csv', index=False)
        pd.concat([v.assign(measure=k) for k, v in r['yearly'].items()]).to_csv(out / f'yearly_{tag}.csv', index=False)
        pd.concat([v.assign(measure=k, group=g) for g, d in r['extra'].items() for k, v in d.items()]).to_csv(out / f'yearly_extra_{tag}.csv', index=False)
        (out / f'stats_{tag}.json').write_text(json.dumps(r['stats'], ensure_ascii=False, indent=1), encoding='utf-8')
        res[tag] = r
    # ---- 判定最後才產生
    V = dict(provenance=dict(plan_sha256=PLAN_SHA, plan_supp_sha256=SUPP_SHA, code_sha256=sha_file(Path(__file__)), release=kv, n0=N0_SHA, u1_raw=U1_SHA_RAW, industry=IND_SHA),
             judge={}, extra={}, segments={})
    four = []
    for tag in ('N0', 'U1'):
        for nm in ('P1_k3', 'P2_k3'):
            j = judge(res[tag]['yearly'][nm]); V['judge'][f'{tag}|{nm}'] = j; four.append(j['verdict'])
            V['segments'][f'{tag}|{nm}'] = segments(res[tag]['yearly'][nm])
        for g, d in res[tag]['extra'].items():
            for nm, yv in d.items():
                j = judge(yv); j.pop('verdict', None)          # 只報告，不給判定
                V['extra'][f'{tag}|{g}|{nm}'] = j
                V['segments'][f'{tag}|{g}|{nm}'] = segments(yv)   # 產業兩組與固定公司版的段值（補充檔 S14）
    V['overall'] = overall(four)
    (out / 'VERDICT.json').write_text(json.dumps(V, ensure_ascii=False, indent=1), encoding='utf-8')
    print('完成；輸出在 out/。依補充檔第四節：先交逐月檔給獨立複核比對，相符之後才打開 out/VERDICT.json。')


if __name__ == '__main__':
    try:
        if '--run' in sys.argv:
            run()
        elif '--selftest' in sys.argv:
            sys.path.insert(0, str(H))
            import test_rev_persist
            test_rev_persist.main()
        else:
            print(__doc__)
    except Refuse as e:
        print('拒絕執行：', e); sys.exit(2)
