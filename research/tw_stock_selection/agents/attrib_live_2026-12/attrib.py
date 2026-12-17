#!/usr/bin/env python3
"""2026-12 換股後的月度報酬歸因（每日排程章程第 4 點；口徑照 s24 報酬歸因、s25 扣同業）。
模擬帳戶 2026-11-12 開盤起算至 2026-12-16 收盤：
  A. 逐元重建帳戶淨值（只讀 state 的持股檔、現金檔、rebalance_2026-12.json 與官方日 K），和 live.json 逐日比對；
  B. 損益拆成 0050 底倉／0050 閒置資金部位／個股逐檔／現金／交易成本，分第一段（11/12 開盤～12/14 開盤賣出前，另拆 12/11 收盤）與第二段（12/14 開盤換股後～12/16 收盤）；
     對 0050 同期（含息；期間 0050 無除息事件，逐檔查官方事件檔）拆主動貢獻；
  C. s24 口徑 CAPM（超額報酬對 0050 超額報酬，Newey-West 落後 4 期，無風險 1%／年）與自建日頻因子（上市普通股、月底形成、2×3 市值加權：SMB、HML、MOM 12-1、RMOM）；
     加上持股特徵百分位與 s25 口徑扣同業（同產業上市普通股等權，排除自己與產業最大市值股，同業 ≥ 5 家）；
  D. 核對 status.json。
只讀；輸出 attrib.json（同資料夾）。不連網：git 設 protocol.allow=never。python3 -I -B attrib.py"""
import os, io, json, subprocess, re
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
ROOT = Path('/home/user/-')
ST = ROOT / 'xq_scripts/site/state'
SD = ROOT / 'xq_scripts/site/data'
AG = ROOT / 'research/tw_stock_selection/agents'
TSD = '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd'
REV = '/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'
ENV = dict(os.environ, GIT_CONFIG_COUNT='1', GIT_CONFIG_KEY_0='protocol.allow', GIT_CONFIG_VALUE_0='never')
D0, D1 = '2026-11-12', '2026-12-16'
SW = '2026-12-14'
RF_D = 1.01 ** (1 / 252) - 1
LAG = 4


def git(*a, binary=False):
    r = subprocess.run(['git', '-C', TSD, *a], capture_output=True, env=ENV, check=True)
    return r.stdout if binary else r.stdout.decode()


def ls(path):
    out = {}
    for l in git('ls-tree', 'HEAD', path + '/').split('\n'):
        if l:
            meta, p = l.split('\t'); out[p.rsplit('/', 1)[1]] = meta.split()[2]
    return out


def cat(shas):
    p = subprocess.Popen(['git', '-C', TSD, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=ENV)
    out = {}
    for s in shas:
        p.stdin.write((s + '\n').encode()); p.stdin.flush()
        hdr = p.stdout.readline().split()
        assert hdr[1] != b'missing', s
        n = int(hdr[2]); out[s] = p.stdout.read(n); p.stdout.read(1)
    p.stdin.close(); p.wait()
    return out


R = {'tsd_head': git('rev-parse', 'HEAD').strip()}

# ---------------------------------------------------------------- 日 K（2025-10-01 起，供 12-1 動能）
files = {k[:10]: v for k, v in ls('data/universe/daily').items() if k[:10] >= '2025-10-01'}
blobs = cat(list(files.values()))
frames = []
for d, s in sorted(files.items()):
    x = pd.read_csv(io.BytesIO(blobs[s]), dtype={'stock_id': str}, usecols=['date', 'stock_id', 'market', 'open', 'close', 'change', 'shares'])
    frames.append(x)
del blobs
K = pd.concat(frames, ignore_index=True)
K['date'] = pd.to_datetime(K['date'])
for c in ('open', 'close', 'change', 'shares'):
    K[c] = pd.to_numeric(K[c], errors='coerce')
O = K.pivot(index='date', columns='stock_id', values='open')
C = K.pivot(index='date', columns='stock_id', values='close')
CH = K.pivot(index='date', columns='stock_id', values='change')
SH = K.pivot(index='date', columns='stock_id', values='shares').ffill()
MKT = K.drop_duplicates('stock_id', keep='last').set_index('stock_id')['market']
del K, frames
DAYS = C.index
REF = C - CH                                         # 官方參考價（已扣除權息）
RET = (C / REF - 1).where(C.notna() & REF.gt(0), 0.0)  # 日報酬（含息口徑同 audit_0050；停牌 0）
OVN = (O / REF)                                      # 前收（除權息調整後）→ 開盤
G = (1 + RET).cumprod()                              # 含息指數（收盤）


def px(code, d, f='close'):
    return float((C if f == 'close' else O).at[pd.Timestamp(d), code])


def hold_ret(code, d_in, d_out, out_at):
    """d_in 開盤買進 → d_out 開盤（out_at='open'）或收盤（'close'）的含息報酬。"""
    di, do = pd.Timestamp(d_in), pd.Timestamp(d_out)
    o_in = O.at[di, code]
    if not np.isfinite(o_in) or o_in <= 0:
        return np.nan
    v = C.at[di, code] / o_in                         # 買進當天開盤→收盤
    mid = (DAYS > di) & (DAYS < do)
    v *= float((1 + RET.loc[mid, code]).prod())
    if out_at == 'open':
        v *= float(OVN.at[do, code])
    else:
        v *= float(1 + RET.at[do, code])
    return v - 1


# ---------------------------------------------------------------- 除權息事件（期間、持股與 0050）
ev = {}; nfiles = {}
for fd in ('exright', 'etfsplit', 'parvalue', 'reduce'):
    try:
        L = {k: v for k, v in ls('data/universe/' + fd).items() if '2026-11-13' <= k[:10] <= D1}
    except subprocess.CalledProcessError:
        L = {}
    nfiles[fd] = sorted(x[:10] for x in L)
    b = cat(list(L.values()))
    for k, s in L.items():
        txt = b[s].decode('utf-8', 'replace')
        for code in ('0050', '3311', '4938', '2480', '1802', '6614'):
            if re.search(r'(^|,)' + code + r',', txt, re.M):
                ev.setdefault(code, []).append(f'{fd}/{k}')
R['events_in_window'] = dict(window='2026-11-13～2026-12-16', event_files=nfiles, hits=ev, note='hits 空＝期間持股與 0050 都沒有除權息／分割／減資事件，0050 含息＝價格報酬')

# ---------------------------------------------------------------- A. 帳戶重建
h1 = pd.read_csv(ST / 'holdings_after_2026-11.csv', dtype={'代號': str}).set_index('代號')['股數'].astype(float)
h2 = pd.read_csv(ST / 'holdings_after_2026-12.csv', dtype={'代號': str}).set_index('代號')['股數'].astype(float)
num = lambda p: float([l for l in open(p, encoding='utf-8') if l.strip() and not l.startswith('#')][0])
c1, c2 = num(ST / 'cash_after_2026-11.txt'), num(ST / 'cash_after_2026-12.txt')
rb = json.load(open(ST / 'rebalance_2026-12.json', encoding='utf-8'))
BASE = 1995.0
open0 = sum(h1[c] * px(c, D0, 'open') for c in h1.index) + c1
k = 1e6 / open0
pre_sw = sum(h1[c] * px(c, SW, 'open') for c in h1.index) + c1
post_sw = sum(h2[c] * px(c, SW, 'open') for c in h2.index) + c2
cost_h = pre_sw - post_sw
R['account'] = dict(open_1112_holdings_scale=open0, k=k, pre_switch=pre_sw, post_switch=post_sw, cost_holdings_scale=cost_h,
                    check_rebalance_json=dict(pre=rb['換股前開盤總值'], post=rb['換股後開盤總值'], cost=rb['交易成本'],
                                              d_pre=pre_sw - rb['換股前開盤總值'], d_post=post_sw - rb['換股後開盤總值']))
win = DAYS[(DAYS >= D0) & (DAYS <= D1)]
nav = pd.Series(index=win, dtype=float); bench = pd.Series(index=win, dtype=float)
b_sh = 1e6 / px('0050', D0, 'open')
for d in win:
    h, c = (h1, c1) if d < pd.Timestamp(SW) else (h2, c2)
    nav[d] = (sum(h[x] * C.at[d, x] for x in h.index) + c) * k
    bench[d] = b_sh * C.at[d, '0050']
live = pd.DataFrame(json.load(open(SD / 'live.json', encoding='utf-8'))['rows'])
live['日期'] = pd.to_datetime(live['日期']); live = live.set_index('日期')
cmp_ = pd.DataFrame(dict(mine=nav.round(0), site=live['策略'], mine50=bench.round(0), site50=live['0050'])).dropna()
R['live_check'] = dict(n_days=int(len(cmp_)), max_abs_diff_strategy=float((nav - live['策略']).abs().max()),
                       max_abs_diff_0050=float((bench - live['0050']).abs().max()))

# ---------------------------------------------------------------- B. 損益拆解（帳戶元）
sw_prev = win[win < pd.Timestamp(SW)][-1]                       # 12/11


def leg(code, sh, d_a, f_a, d_b, f_b):
    return sh * (px(code, d_b, f_b) - px(code, d_a, f_a)) * k


rows1 = {}
for c in h1.index:
    lab = c
    parts = [(c, h1[c])] if c != '0050' else [('0050底倉', BASE), ('0050閒置資金部位', h1[c] - BASE)]
    for nm, sh in parts:
        cc = '0050' if nm.startswith('0050') else c
        a = leg(cc, sh, D0, 'open', sw_prev, 'close'); g = leg(cc, sh, sw_prev, 'close', SW, 'open')
        cap = sh * px(cc, D0, 'open') * k
        rows1[nm] = dict(shares=sh, cap_start=cap, pnl_to_1211close=a, pnl_gap_1211close_to_1214open=g, pnl=a + g,
                         ret=(px(cc, SW, 'open') / px(cc, D0, 'open') - 1))
rows1['現金'] = dict(shares=None, cap_start=c1 * k, pnl_to_1211close=0.0, pnl_gap_1211close_to_1214open=0.0, pnl=0.0, ret=0.0)
seg1_sum = sum(v['pnl'] for v in rows1.values())
r50_1 = px('0050', SW, 'open') / px('0050', D0, 'open') - 1
for v in rows1.values():
    v['active_vs_0050'] = v['pnl'] - v['cap_start'] * r50_1      # 主動貢獻＝損益 − 同金額買 0050 的損益
R['seg1'] = dict(window='2026-11-12 開盤 → 2026-12-14 開盤（換股賣出前；含 12/11 收盤→12/14 開盤跳空）', rows=rows1, total_pnl=seg1_sum,
                 nav_end=1e6 + seg1_sum, nav_1211_close=float(nav[sw_prev]), ret=seg1_sum / 1e6, ret_to_1211close=float(nav[sw_prev] / 1e6 - 1),
                 ret_0050=r50_1, ret_0050_to_1211close=px('0050', sw_prev) / px('0050', D0, 'open') - 1,
                 bench_end=b_sh * px('0050', SW, 'open'))

# 交易成本：逐筆（研究中心嚴成本；sells value − est_proceeds、buys est_cost − 股數×開盤；0050 用差額）
pl = rb['plan']; costs = {}
for s in pl['sells']:
    assert abs(s['value'] - s['shares'] * px(s['code'], SW, 'open')) < 0.01
    costs['賣出 ' + s['code']] = (s['value'] - s['est_proceeds']) * k
for b_ in pl['buys']:
    costs['買進 ' + b_['code']] = (b_['est_cost'] - b_['shares'] * px(b_['code'], SW, 'open')) * k
costs['買進 0050（%d 股）' % (h2['0050'] - h1['0050'])] = cost_h * k - sum(costs.values())
R['cost'] = dict(total=cost_h * k, by_leg=costs, pct_of_start=cost_h * k / 1e6, turnover=rb['成交金額合計'] * k)

rows2 = {}
r50_2 = px('0050', D1) / px('0050', SW, 'open') - 1
for c in h2.index:
    parts = [(c, h2[c])] if c != '0050' else [('0050底倉', BASE), ('0050閒置資金部位', h2[c] - BASE)]
    for nm, sh in parts:
        cc = '0050' if nm.startswith('0050') else c
        cap = sh * px(cc, SW, 'open') * k
        p = leg(cc, sh, SW, 'open', D1, 'close')
        rows2[nm] = dict(shares=sh, cap_start=cap, pnl=p, ret=px(cc, D1) / px(cc, SW, 'open') - 1, active_vs_0050=p - cap * r50_2)
rows2['現金'] = dict(shares=None, cap_start=c2 * k, pnl=0.0, ret=0.0, active_vs_0050=-c2 * k * r50_2)
seg2_sum = sum(v['pnl'] for v in rows2.values())
R['seg2'] = dict(window='2026-12-14 開盤（換股後）→ 2026-12-16 收盤', rows=rows2, total_pnl=seg2_sum, nav_start=post_sw * k, nav_end=post_sw * k + seg2_sum,
                 ret=seg2_sum / (post_sw * k), ret_0050=r50_2)
total = seg1_sum - cost_h * k + seg2_sum
B_end = b_sh * px('0050', D1)
lead = (1e6 + total) - B_end
# 領先拆解：段一主動＋成本＋段二主動＋「段二開始時的領先 × 0050 段二報酬」（複利項）
lead_s2start = post_sw * k - R['seg1']['bench_end']
R['total'] = dict(pnl=total, nav_end=1e6 + total, ret=total / 1e6, bench_end=B_end, bench_ret=B_end / 1e6 - 1, lead_amt=lead, lead_pp=lead / 1e6 * 100,
                  lead_decomp=dict(seg1_active=sum(v['active_vs_0050'] for v in rows1.values()), cost=-cost_h * k,
                                   seg2_active=sum(v['active_vs_0050'] for v in rows2.values()), compounding=lead_s2start * r50_2),
                  by_bucket=dict(base_0050=rows1['0050底倉']['pnl'] + rows2['0050底倉']['pnl'],
                                 idle_0050=rows1['0050閒置資金部位']['pnl'] + rows2['0050閒置資金部位']['pnl'],
                                 stocks={c: rows1.get(c, {}).get('pnl', 0) + rows2.get(c, {}).get('pnl', 0) for c in list(h1.index) + list(h2.index) if c != '0050'},
                                 cash=0.0, cost=-cost_h * k))
R['total']['lead_decomp']['sum'] = sum(R['total']['lead_decomp'].values())

# ---------------------------------------------------------------- C1. 日頻因子（s24 口徑，日頻化）
elig_code = lambda c: bool(re.fullmatch(r'[1-9]\d{3}', c)) and not c.startswith('91') and MKT.get(c) == 'twse'
codes = [c for c in C.columns if elig_code(c)]
me = pd.Series(DAYS, index=DAYS).groupby(DAYS.to_period('M')).max()
# 帳面淨值（PIT 同 s24：最近一季已可得，2026Q2；2026Q3 不在 fin_long → 12 月形成仍用 Q2，寫明限制）
PEAD = AG / 'o_pead_margin_surprise_low_attention' / 'data'
f = pd.read_parquet(PEAD / 'fin_long.parquet', columns=['code', 'y', 'q', 'industry', 'equity_parent'])
FIN_IND = {'bd', 'basi', 'ins', 'fh', 'mim'}
fin_codes = set(f.groupby('code')['industry'].last().pipe(lambda s: s[s.isin(FIN_IND)]).index)
f = f[(f['y'] == 2026) & (f['q'] == 2)].drop_duplicates('code', keep='last').set_index('code')['equity_parent']
BE = f
# 營收年增率：10/30 形成 → 2026-09（tw_revenue.csv）；11/30 形成 → 2026-10（官方倉庫 revenue_hist 彙總表）
rv = pd.read_csv(REV, dtype={'code': str}, parse_dates=['month'])
rv = rv[rv['market'] == 'sii']
p9 = rv[rv['month'] == '2026-09-01'].set_index('code')['revenue_k_twd']; p9l = rv[rv['month'] == '2025-09-01'].set_index('code')['revenue_k_twd']
Y9 = (p9 / p9l - 1).replace([np.inf, -np.inf], np.nan)
L = ls('data/mops/revenue_hist'); b10 = cat([L['2026-10_twse.csv']])[L['2026-10_twse.csv']]
o10 = pd.read_csv(io.BytesIO(b10), dtype={'stock_id': str}).set_index('stock_id')
Y10 = (pd.to_numeric(o10['當月營收'], errors='coerce') / pd.to_numeric(o10['去年當月營收'], errors='coerce') - 1).replace([np.inf, -np.inf], np.nan)
RY = {'2026-10': Y9, '2026-11': Y10}


def sort23(mc, ch, ret_mat, elig):
    e = elig & ch.notna()
    med = mc[elig].median(); lo, hi = ch[e].quantile([0.3, 0.7])
    small = mc <= med
    port = {}; nmin = 10 ** 9
    for sz, sm in (('S', small), ('B', ~small)):
        for cg, cm in (('L', ch <= lo), ('M', (ch > lo) & (ch < hi)), ('H', ch >= hi)):
            m = (e & sm & cm); idx = m[m].index; nmin = min(nmin, len(idx))
            V = (1 + ret_mat[idx]).cumprod().mul(mc[idx], axis=1).sum(axis=1)       # 買進持有、形成日市值加權
            V0 = pd.concat([pd.Series([mc[idx].sum()]), V.reset_index(drop=True)]).to_numpy()
            port[sz + cg] = pd.Series(V0[1:] / V0[:-1] - 1, index=V.index)
    smb = (port['SL'] + port['SM'] + port['SH']) / 3 - (port['BL'] + port['BM'] + port['BH']) / 3
    hml = (port['SH'] + port['BH']) / 2 - (port['SL'] + port['BL']) / 2
    return smb, hml, nmin


facs = []; chars = {}
for fm, nm in (('2026-10', '2026-11'), ('2026-11', '2026-12')):
    t = me[pd.Period(fm, 'M')]
    days = DAYS[(DAYS.to_period('M') == pd.Period(nm, 'M')) & (DAYS <= D1)]
    mc = (C.loc[t, codes] * SH.loc[t, codes])
    elig = mc.notna() & (mc > 0)
    rm = RET.loc[days, codes].fillna(0.0)
    bm = (BE.reindex(codes) / (mc / 1000)).where(lambda s: s > 0)                   # equity_parent 單位千元
    bm[[c for c in codes if c in fin_codes]] = np.nan
    pm = lambda p: me[pd.Period(p, 'M')]
    m_ = pd.Period(fm, 'M')
    mom = G.loc[pm(str(m_ - 1)), codes] / G.loc[pm(str(m_ - 12)), codes] - 1
    ry = RY[fm].reindex(codes)
    s1, hml, n1 = sort23(mc, bm, rm, elig)
    s2, mo, n2 = sort23(mc, mom, rm, elig)
    s3, rmo, n3 = sort23(mc, ry, rm, elig)
    w = mc[elig]
    V = (1 + rm[w.index]).cumprod().mul(w, axis=1).sum(axis=1)
    V0 = np.r_[w.sum(), V.to_numpy()]
    mkt_vw = pd.Series(V0[1:] / V0[:-1] - 1, index=days)
    facs.append(pd.DataFrame(dict(SMB=(s1 + s2 + s3) / 3, HML=hml, MOM=mo, RMOM=rmo, MKT_VW=mkt_vw)))
    # 持股特徵百分位（形成日、股池內；1＝最高）
    pct = lambda s: s[elig].rank(pct=True)
    held = [c for c in (h1.index if nm == '2026-11' else h2.index) if c != '0050']
    P_ = dict(size=pct(mc), bm=pct(bm), mom=pct(mom), rmom=pct(ry))
    chars[f'形成 {fm} 月底（{str(t.date())}）'] = {c: {kk: (None if c not in vv.index or pd.isna(vv.get(c)) else round(float(vv[c]), 3)) for kk, vv in P_.items()} for c in held}
    R.setdefault('factor_build', {})[nm] = dict(formation=str(t.date()), n_elig=int(elig.sum()), n_bm=int((elig & bm.notna()).sum()),
                                                n_mom=int((elig & mom.notna()).sum()), n_rmom=int((elig & ry.notna()).sum()), min_corner=dict(HML=n1, MOM=n2, RMOM=n3))
FD = pd.concat(facs)
R['holding_chars_pct'] = chars


def ols(y, X, lag=LAG):
    y = np.asarray(y, float); X = np.column_stack([np.ones(len(y)), np.asarray(X, float)])
    n, kk = X.shape; XtXi = np.linalg.inv(X.T @ X); b = XtXi @ X.T @ y; e = y - X @ b
    u = X * e[:, None]; S = u.T @ u
    for l in range(1, lag + 1):
        G_ = u[l:].T @ u[:-l]; S += (1 - l / (lag + 1)) * (G_ + G_.T)
    V = XtXi @ S @ XtXi; se = np.sqrt(np.diag(V))
    return dict(b=b, t=b / se, r2=float(1 - e @ e / np.sum((y - y.mean()) ** 2)), n=int(n))


ra = nav.pct_change().dropna()                      # 11/13 起收盤對收盤（11/12 開盤→收盤不在因子日頻內，另列）
r50 = C.loc[ra.index, '0050'] / C['0050'].shift(1).loc[ra.index] - 1
df = pd.DataFrame(dict(Y=ra - RF_D, MKT=r50 - RF_D)).join(FD)
df['MKTVW'] = df['MKT_VW'] - RF_D
reg = {}
for lab, sub in (('全期 11/13～12/16', df), ('第一段 11/13～12/11', df[df.index < pd.Timestamp(SW)])):
    out = {}
    for mn, xs in (('CAPM', ['MKT']), ('CAPM_VW市場', ['MKTVW']), ('主模型 MKT+SMB+HML+MOM+RMOM', ['MKT', 'SMB', 'HML', 'MOM', 'RMOM'])):
        r = ols(sub['Y'], sub[xs])
        out[mn] = dict(n=r['n'], alpha_daily_pct=float(r['b'][0] * 100), alpha_t=float(r['t'][0]),
                       betas={x: float(r['b'][i + 1]) for i, x in enumerate(xs)}, t={x: float(r['t'][i + 1]) for i, x in enumerate(xs)}, r2=r['r2'])
        if mn.startswith('主模型'):
            m = sub[xs].sum()                         # 期間因子累計（算術加總）× 曝險＝各因子貢獻（算術、個百分點）
            out[mn]['contrib_pp_arith'] = {**{x: float(r['b'][i + 1] * m[x] * 100) for i, x in enumerate(xs)}, 'alpha': float(r['b'][0] * len(sub) * 100),
                                           'rf': float(RF_D * len(sub) * 100), 'resid': 0.0, 'sum_Y_plus_rf': float((sub['Y'].sum() + RF_D * len(sub)) * 100)}
    reg[lab] = out
R['regression'] = reg
R['factor_cum_pct'] = {c: float(((1 + FD[c]).prod() - 1) * 100) for c in FD.columns}
R['day1_open_to_close'] = dict(strategy=float(nav.iloc[0] / 1e6 - 1), e50=float(bench.iloc[0] / 1e6 - 1))
R['beta_holdings_view'] = dict(seg1_0050_weight_start=float((rows1['0050底倉']['cap_start'] + rows1['0050閒置資金部位']['cap_start']) / 1e6),
                               seg2_0050_weight_start=float((rows2['0050底倉']['cap_start'] + rows2['0050閒置資金部位']['cap_start']) / (post_sw * k)))

# ---------------------------------------------------------------- C2. s25 口徑扣同業
ind = pd.read_csv(AG / 'o_lc_sector_rotation_pit' / 'raw' / 'industry_pit.csv', dtype=str, keep_default_na=False)
ind = ind[ind['end'] == ''].drop_duplicates('code', keep='last').set_index('code')['industry'].str.strip()
peer = {}
for code, d_in, d_out, out_at, sig in [(c, D0, SW, 'open', '2026-11-11') for c in h1.index if c != '0050'] + [('6614', SW, D1, 'close', '2026-12-11')]:
    g = ind.get(code, '')
    cand = [c for c in codes if ind.get(c, '') == g and np.isfinite(C.at[pd.Timestamp(sig), c] if c in C.columns else np.nan)]
    mcs = (C.loc[sig, cand] * SH.loc[sig, cand]).fillna(-1)
    big = mcs.idxmax()
    peers = [c for c in cand if c not in (code, big)]
    pr = pd.Series({c: hold_ret(c, d_in, d_out, out_at) for c in peers}).dropna()
    r_own = hold_ret(code, d_in, d_out, out_at); r_e = hold_ret('0050', d_in, d_out, out_at)
    peer[code] = dict(industry=g, window=f'{d_in} 開盤 → {d_out} {"開盤" if out_at == "open" else "收盤"}', ret=r_own, ret_0050=r_e,
                      n_peers=int(len(pr)), excluded_biggest=big, peer_ew=float(pr.mean()) if len(pr) >= 5 else None,
                      peer_median=float(pr.median()) if len(pr) else None,
                      ex_0050=r_own - r_e, ex_peer=(r_own - pr.mean()) if len(pr) >= 5 else None,
                      peer_minus_0050=(pr.mean() - r_e) if len(pr) >= 5 else None)
R['peer_s25'] = peer

# ---------------------------------------------------------------- D. 核對 status.json
st = json.load(open(SD / 'status.json', encoding='utf-8'))['rows'][0]
mine = {'目前總資產': 1e6 + total, '累計損益金額': total, '累計損益%': total / 1e4, '同期只買0050總資產': B_end, '同期只買0050損益%': (B_end / 1e6 - 1) * 100,
        '領先0050_個百分點': lead / 1e4, '0050市值': h2['0050'] * px('0050', D1) * k, '個股市值合計': sum(h2[c] * px(c, D1) * k for c in h2.index if c != '0050'),
        '現金': c2 * k, '累計交易成本': cost_h * k, '本月以來損益金額': seg2_sum, '帳戶換算倍數': k, '持股檔起始日開盤總值': open0,
        '0050最新收盤': px('0050', D1),
        '累計已實現價差': sum(rows1[c]['pnl'] for c in h1.index if c != '0050'),
        '累計已實現損益': sum(rows1[c]['pnl'] for c in h1.index if c != '0050') - cost_h * k,
        '目前持股損益': sum(R['total']['by_bucket']['stocks'][c] for c in h2.index if c != '0050') + R['total']['by_bucket']['base_0050'] + R['total']['by_bucket']['idle_0050']}
chk = {}
for kk, v in mine.items():
    s = st.get(kk); tol = 0.01 if ('%' in kk or '個百分點' in kk) else (1e-6 if kk == '帳戶換算倍數' else (0.05 if kk in ('持股檔起始日開盤總值', '0050最新收盤') else 1.0))
    dd = None if s is None else float(v - s)
    chk[kk] = dict(site=s, mine=round(float(v), 6), diff=None if dd is None else round(dd, 6), tol=tol, pass_=None if dd is None else bool(abs(dd) <= tol))
R['status_check'] = chk
R['status_check_note'] = '我的值不四捨五入；網站金額到元、百分比到 0.01。門檻：金額 |差| ≤ 1 元、百分比／個百分點 ≤ 0.01；判定欄 pass_'
(H / 'attrib.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=lambda o: float(o) if isinstance(o, (np.floating, np.integer)) else str(o)))
print(json.dumps({k_: R[k_] for k_ in ('account', 'live_check', 'total', 'status_check')}, ensure_ascii=False, indent=1, default=float))
