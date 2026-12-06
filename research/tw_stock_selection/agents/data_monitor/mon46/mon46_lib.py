#!/usr/bin/env python3
"""MON-46 監控員自寫程式庫（只依 MIX-02 PREREG.txt 文字與 DATA_MAP 寫成；不 import mixlib／run／dryrun_checks／swinglib／cslib／longlib
或任何研究員程式）。除權息修正規則 (a)(b)(c) 依 PREREG 第三節與 DATA_MAP 描述自寫。只讀資料，不寫被檢查的檔。一律 python3 -I -B。"""
import glob, math, itertools
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection'); RAW = RS / 'raw'; AG = RS / 'agents'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
REV_CSV = Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv')
END = pd.Timestamp('2026-10-22'); T0 = pd.Timestamp('2007-12-31'); ODD = pd.Timestamp('2020-10-26'); LIMCUT = pd.Timestamp('2015-06-01')
ANN = 245; CAP0 = 1e7
FEE, TAX, MINFEE, XS = 0.001425 * 0.28, 0.003, 20.0, 0.003
EXPO = {'E1': (1, 1, 1), 'E2': (1, 1, .5), 'E3': (1, .5, 0), 'E4': (1, 1, 0)}
FAC = 'TMVGX'


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def limits(ref, pct):
    u = ref * (1 + pct); u = np.floor(u / tick(u) + 1e-9) * tick(u)
    d = ref * (1 - pct); d = np.ceil(d / tick(d) - 1e-9) * tick(d)
    return u, d


def rmean(a, n):
    return pd.DataFrame(a).rolling(n, min_periods=n).mean().to_numpy()


def ffill2(a):
    return pd.DataFrame(a).ffill().to_numpy()


# =================================================================== 資料
def load(drop_g01=False):
    z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
    idx = pd.DatetimeIndex(z['IDX']); k = idx <= END
    IDX = idx[k]; COLS = np.array(z['COLS']).astype(str); T, N = len(IDX), len(COLS)
    O, C, AMT, MK = z['O'][k].astype(float), z['C'][k].astype(float), z['AMT'][k].astype(float), z['MK'][k]
    CHG = z['CHG'][k].astype(float).copy()
    ci = {c: j for j, c in enumerate(COLS)}; di = {d: i for i, d in enumerate(IDX)}
    has = np.isfinite(C) & (C > 0)
    CF = ffill2(np.where(has, C, np.nan)); prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    prev_tr = np.vstack([np.zeros((1, N), bool), has[:-1]])
    zero = np.nan_to_num(CHG) == 0
    # (a) TWT49U：上市、當日在表、漲跌價差 0／缺 → 收盤 − 參考價（收盤在參考價 ±10.1% 外 → 前一成交收盤）
    tw = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))], ignore_index=True)
    tw['date'] = pd.to_datetime(tw['date']); tw = tw[tw['code'].str.fullmatch(r'[1-9]\d{3}', na=False)].drop_duplicates(['date', 'code'], keep='last')
    tw = tw[tw['code'].isin(ci) & tw['date'].isin(di)]
    RX = np.full((T, N), np.nan); RX[tw['date'].map(di).to_numpy(), tw['code'].map(ci).to_numpy()] = tw['ref_price'].to_numpy(float)
    inx = np.isfinite(RX) & (MK == 1)
    with np.errstate(invalid='ignore', divide='ignore'):
        ma = has & inx & zero
        rr = C / RX
        RX2 = np.where(ma & ~((rr >= 0.899) & (rr <= 1.101)), prevC, RX)
        mb = has & np.isfinite(prevC) & zero & (np.abs(C - prevC) > 1e-9) & ~inx & ~prev_tr & (MK == 1) & (np.abs(C / prevC - 1) <= 0.105)
    CHG = np.where(ma, C - RX2, CHG); CHG = np.where(mb, C - prevC, CHG)
    # (c) 減資／面額變更恢復日
    rd = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    rd['date'] = pd.to_datetime(rd['date']); rd['ref_price'] = pd.to_numeric(rd['ref_price'], errors='coerce')
    rd = rd.drop_duplicates(['date', 'code'], keep='last'); rd = rd[rd['ref_price'] > 0]
    nred = 0
    for d, c, r in zip(rd['date'], rd['code'], rd['ref_price']):
        if d in di and c in ci:
            t, j = di[d], ci[c]
            if MK[t, j] == 1 and has[t, j]:
                CHG[t, j] = C[t, j] - r; nred += 1
    info = dict(rule_a=int(ma.sum()), rule_a_fallback=int((ma & (RX2 != RX)).sum()), rule_b=int(mb.sum()), rule_c=nred)
    ref = C - CHG; ref[~(ref > 0)] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = C / ref - 1
    R[np.abs(R) > 0.5] = np.nan
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(np.isfinite(R), R, np.where(has, C / prevC - 1, 0.0))
    R = np.where(np.isfinite(R), R, 0.0)
    REF = np.where(np.isfinite(ref), ref, prevC)
    INN = np.load(CACHE / 'innov.npz', allow_pickle=False)['A'].astype(bool)
    assert INN.shape == C.shape, (INN.shape, C.shape)
    # 0050 含息（市場日曆前值帶）
    e = pd.read_csv(AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv', parse_dates=['date']).set_index('date')['adj'].sort_index()
    E50 = e.reindex(IDX.union(e.index)).ffill().reindex(IDX).to_numpy()
    # 本益比／淨值比／殖利率
    pf = sorted(glob.glob(str(RAW / 'tsd_extra/per_twse_early/*/*.parquet'))) + sorted(glob.glob(str(RAW / 'tsd_extra/per_twse/*/*.parquet')))
    pe = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'per', 'pbr', 'yield_pct']) for f in pf], ignore_index=True)
    pe['date'] = pd.to_datetime(pe['date']); pe['code'] = pe['code'].astype(str)
    ndup = int(pe.duplicated(['date', 'code']).sum())
    pe = pe.drop_duplicates(['date', 'code'], keep='last'); pe = pe[pe['code'].isin(ci) & pe['date'].isin(di)]
    pt, pj = pe['date'].map(di).to_numpy(), pe['code'].map(ci).to_numpy()
    PER = np.full((T, N), np.nan); PBR = PER.copy(); YLD = PER.copy()
    PER[pt, pj] = pe['per'].to_numpy(float); PBR[pt, pj] = pe['pbr'].to_numpy(float); YLD[pt, pj] = pe['yield_pct'].to_numpy(float)
    info['per_first'] = str(pe['date'].min().date()); info['per_dups'] = ndup
    # 處置、全額交割
    dp = pd.read_csv(RAW / 'ext_ownership/upstream_tsd/data/meta/disposal.csv.gz', dtype={'stock_id': str})
    dp = dp[(dp['market'] == 'twse') & dp['stock_id'].isin(ci)].dropna(subset=['announce_date', 'start_date', 'end_date'])
    DX = np.zeros((T, N), bool); iv = IDX.values
    for c, a_, s_, e_ in zip(dp['stock_id'], dp['announce_date'], dp['start_date'], dp['end_date']):
        ia = np.searchsorted(iv, np.datetime64(pd.Timestamp(a_)), 'left'); i0 = np.searchsorted(iv, np.datetime64(pd.Timestamp(s_)), 'left')
        i1 = np.searchsorted(iv, np.datetime64(pd.Timestamp(e_)), 'right')
        DX[i0:i1, ci[c]] = True; DX[ia:i0, ci[c]] = True
    fd = pd.concat([pd.read_parquet(f, columns=['date', 'code']) for f in glob.glob(str(RAW / 'tsd_extra/fulldelivery_twse/*/*.parquet'))])
    fd['date'] = pd.to_datetime(fd['date']); fd['code'] = fd['code'].astype(str); fd = fd[fd['code'].isin(ci) & fd['date'].isin(di)]
    FD = np.zeros((T, N), bool); FD[fd['date'].map(di).to_numpy(), fd['code'].map(ci).to_numpy()] = True
    FDX = FD.copy(); FDX[:-1] |= FD[1:]
    # 定存（第一銀行一年期機動）
    a = pd.read_csv(RAW / 'ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz')
    a = a[a['銀行'] == '第一銀行'][['年月', '定存利率-一年期-機動']].dropna()
    per = pd.PeriodIndex([pd.Period(year=int(x) // 100 + 1911, month=int(x) % 100, freq='M') for x in a['年月']])
    rs = pd.Series(a['定存利率-一年期-機動'].to_numpy(float), index=per).sort_index()
    mp = pd.PeriodIndex(IDX, freq='M')
    rate = rs.reindex(rs.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100
    RATE = (1 + rate) ** (1 / ANN) - 1; info['rate_last'] = str(rs.index.max())
    D = dict(IDX=IDX, COLS=COLS, ci=ci, O=O, C=C, AMT=AMT, MK=MK, R=R, REF=REF, has=has, INN=INN, E50=E50, PER=PER, PBR=PBR, YLD=YLD,
             DX=DX, FDX=FDX, RATE=RATE, info=info)
    if drop_g01:
        D = _drop_g01(D)
    return _finish(D)


def _drop_g01(D):
    """反事實：模擬 G01（data_panel 缺 2024-01-02～02-05 共 25 日、2024-02-15 報酬為 25 日累積）的面板。"""
    IDX = D['IDX']
    gap = (IDX >= '2024-01-02') & (IDX <= '2024-02-05')
    t15 = int(np.where(IDX == pd.Timestamp('2024-02-15'))[0][0])
    blk = np.where(gap)[0].tolist() + [t15]
    Rc = np.prod(1 + D['R'][blk], axis=0) - 1
    keep = ~gap
    out = {}
    for k, v in D.items():
        if isinstance(v, np.ndarray) and v.shape[:1] == (len(IDX),):
            out[k] = v[keep]
        else:
            out[k] = v
    out['IDX'] = IDX[keep]
    t = int(np.where(out['IDX'] == pd.Timestamp('2024-02-15'))[0][0])
    out['R'] = out['R'].copy(); out['R'][t] = Rc
    out['REF'] = out['REF'].copy()
    with np.errstate(invalid='ignore', divide='ignore'):
        out['REF'][t] = np.where(out['has'][t], out['C'][t] / (1 + Rc), out['REF'][t])
    out['info'] = dict(D['info'], g01_sim=True)
    return out


def _finish(D):
    IDX = D['IDX']; T = len(IDX)
    REF = D['REF']
    cut = int(np.searchsorted(IDX.values, np.datetime64(LIMCUT), 'left'))
    LU = np.full(REF.shape, np.nan); LD = LU.copy()
    LU[:cut], LD[:cut] = limits(REF[:cut], 0.07); LU[cut:], LD[cut:] = limits(REF[cut:], 0.10)
    D['LU'], D['LD'] = LU, LD
    D['G'] = np.cumprod(1 + D['R'], axis=0)
    D['AMT0'] = np.where(D['has'] & np.isfinite(D['AMT']), D['AMT'], 0.0)
    D['nbar'] = np.cumsum(D['MK'] > 0, axis=0)
    return D


def load_revenue(COLS):
    r = pd.read_csv(REV_CSV, dtype={'code': str}, parse_dates=['month'])
    r['p'] = (r['market'] != 'sii').astype(int)
    r = r.sort_values(['month', 'code', 'p']).drop_duplicates(['month', 'code'], keep='first')
    W = r.pivot(index='month', columns='code', values='revenue_k_twd')
    W.index = pd.PeriodIndex(W.index, freq='M')
    W = W.reindex(pd.period_range(W.index.min(), W.index.max(), freq='M')).reindex(columns=list(COLS))
    return W.where(W > 0)


def load_fin(D):
    IDX, ci = D['IDX'], D['ci']
    f = pd.read_parquet(AG / 'o_pead_margin_surprise_low_attention/data/fin_long.parquet', columns=['code', 'y', 'q', 'opi_s', 'assets'])
    f['code'] = f['code'].astype(str); f = f[f['code'].isin(ci)]
    fd = pd.concat([pd.read_parquet(x, columns=['code', 'year', 'season', 'doc_type', 'uploaded_at'])
                    for x in sorted(glob.glob(str(RAW / 'tsd_extra/filing_dates/*/*.parquet')))], ignore_index=True)
    fd['code'] = fd['code'].astype(str); fd = fd[~fd['doc_type'].astype(str).str.contains('英文')]
    up = fd.groupby(['code', 'year', 'season'], as_index=False)['uploaded_at'].min().rename(columns={'year': 'y', 'season': 'q'})
    ly = f[['code', 'y', 'q', 'opi_s']].rename(columns={'opi_s': 'ly'}); ly['y'] = ly['y'] + 1
    ev = f.merge(ly, on=['code', 'y', 'q'], how='left').merge(up, on=['code', 'y', 'q'], how='inner')
    ev = ev.dropna(subset=['opi_s', 'ly', 'assets', 'uploaded_at']); ev = ev[ev['assets'] > 0].copy()
    s = np.searchsorted(IDX.values, pd.to_datetime(ev['uploaded_at']).dt.normalize().values, side='right')
    ev = ev[s < len(IDX)].copy(); ev['avail'] = s[s < len(IDX)]
    ev['j'] = ev['code'].map(ci).astype(int); ev['g'] = (ev['opi_s'] - ev['ly']) / ev['assets']
    return ev[['j', 'y', 'q', 'avail', 'g', 'uploaded_at']].reset_index(drop=True)


# =================================================================== 訊號日、股池、因子、環境
def signal_days(IDX):
    s = pd.Series(np.arange(len(IDX)), index=IDX)
    s = s[IDX >= T0]
    last = s.groupby(s.index.to_period('M')).max()
    return last[last.index < pd.Period(END, 'M')].to_numpy()


def prank(X, U):
    return pd.DataFrame(np.where(U, X, np.nan)).rank(axis=1, pct=True).to_numpy()


def factors(D):
    IDX, G = D['IDX'], D['G']; S = signal_days(IDX); Tn, N = G.shape
    with np.errstate(invalid='ignore'):
        U = ((D['MK'] == 1) & D['common'][None, :] & ~D['INN'] & D['has'] & (np.nan_to_num(D['C']) >= 10)
             & (np.nan_to_num(rmean(D['AMT0'], 60)) >= 3e7) & (D['nbar'] >= 240) & ~D['DX'] & ~D['FDX'])[S]
    adv20 = rmean(D['AMT0'], 20)[S]
    Gs = G[S]
    def lag(k):
        out = np.full(G.shape, np.nan); out[k:] = G[:-k]; return out[S]
    raw = {f'T{L}': Gs / rmean(G, L)[S] - 1 for L in (60, 120, 200)}
    raw['M52'] = Gs / pd.DataFrame(G).rolling(250, min_periods=240).max().to_numpy()[S]
    raw['M61'] = lag(21) / lag(126) - 1
    raw['X20'] = -(Gs / lag(20) - 1)
    PER, PBR, YLD = D['PER'][S], D['PBR'][S], D['YLD'][S]
    av = np.isfinite(PER) | np.isfinite(PBR) | np.isfinite(YLD)
    with np.errstate(invalid='ignore', divide='ignore'):
        EP = np.where(np.isfinite(PER) & (PER > 0), 1 / PER, np.where(av, 0.0, np.nan))
        BP = np.where(np.isfinite(PBR) & (PBR > 0), 1 / PBR, np.where(av, 0.0, np.nan))
    DY = np.where(np.isfinite(YLD), YLD, np.where(av, 0.0, np.nan))
    Uv = U & av
    V = (prank(EP, Uv) + prank(BP, Uv) + prank(DY, Uv)) / 3
    # 營收成長
    W = D['REV']; Wa = W.to_numpy(float); pos = {p: i for i, p in enumerate(W.index)}
    gr = np.full(Gs.shape, np.nan)
    for k, s in enumerate(S):
        p = pd.Period(IDX[s], 'M'); ms = [p - 1, p - 2, p - 3]; ls = [m - 12 for m in ms]
        if any(m.year == 2013 for m in ms) or not all(m in pos for m in ms + ls):
            continue
        a = Wa[[pos[m] for m in ms]]; b = Wa[[pos[m] for m in ls]]
        ok = np.isfinite(a).all(0) & np.isfinite(b).all(0)
        with np.errstate(invalid='ignore', divide='ignore'):
            gr[k] = np.where(ok, np.log(a.sum(0) / b.sum(0)), np.nan)
    # 財報成長
    F = D['FIN'].sort_values('avail', kind='stable')
    gf = np.full(Gs.shape, np.nan)
    av_ = F['avail'].to_numpy(); jj = F['j'].to_numpy(); gg = F['g'].to_numpy()
    for k, s in enumerate(S):
        m = (av_ <= s) & (av_ > s - 200)
        if m.any():
            gf[k, jj[m]] = gg[m]      # 依 avail 排序，後寫覆蓋＝最新一季
    raw['GR'] = gr; raw['GF'] = gf
    Rk = {k: prank(v, U) for k, v in raw.items()}
    Rk['V'] = np.where(U, V, np.nan)
    e = D['E50']; ma = pd.Series(e).rolling(200, min_periods=200).mean().to_numpy()
    r60 = np.full(len(e), np.nan); r60[60:] = e[60:] / e[:-60] - 1
    reg = np.full(len(e), 1)
    reg[(e > ma) & (r60 > 0)] = 0; reg[(e < ma) & (r60 < 0)] = 2
    Tpos = {L: np.nan_to_num(Gs / rmean(G, L)[S] - 1 > 0, nan=0).astype(bool) for L in (60, 120, 200)}
    return dict(S=S, U=U, Rk=Rk, adv20=adv20, reg=reg[S], reg_daily=reg, Tpos=Tpos, raw=raw)


def key(f, cfg):
    return {'T': f"T{cfg.get('L', 120)}", 'M': cfg.get('mom', 'M52'), 'V': 'V', 'G': cfg.get('gr', 'GR'), 'X': 'X20'}[f]


def comp_score(F, facs, cfg):
    acc = 0
    for f in facs:
        r = F['Rk'][key(f, cfg)]; acc = acc + np.where(np.isfinite(r), r, 0.5)
    return np.where(F['U'], acc / len(facs), np.nan)


def casc_score(F, cfg):
    U = F['U']; keep = U & F['Tpos'][cfg['L']]
    V = F['Rk']['V']; Gk = F['Rk'][cfg.get('gr', 'GR')]
    if cfg['screen'] == 'V':
        sc = V
    elif cfg['screen'] == 'G':
        sc = Gk
    else:
        sc = (np.where(np.isfinite(V), V, .5) + np.where(np.isfinite(Gk), Gk, .5)) / 2
    keep = keep & (np.where(np.isfinite(sc), sc, .5) >= 0.5)
    m = F['Rk'][cfg['mom']]
    return np.where(keep & np.isfinite(m), m, np.nan)


def cells():
    C = {}; d = dict(L=120, mom='M52', gr='GR')
    for nm, f, cfg in (('REF_T120', 'T', d), ('REF_M52', 'M', d), ('REF_M61', 'M', dict(d, mom='M61')), ('REF_V', 'V', d), ('REF_GR', 'G', d), ('REF_X20', 'X', d)):
        C[nm] = dict(fam='G1', kind='c', facs=f, cfg=cfg, N=20, reb='M', E='E1')
    for k in (2, 3, 4, 5):
        for sub in itertools.combinations(FAC, k):
            C['C_' + ''.join(sub)] = dict(fam='G2', kind='c', facs=''.join(sub), cfg=d, N=20, reb='M', E='E1')
    for s in ('TMVG', 'MVG', 'TMV', 'TMG'):
        for L in ((60, 120, 200) if 'T' in s else (120,)):
            for mom in ('M52', 'M61'):
                for N in (10, 20):
                    for reb in 'MQ':
                        if (L, mom, N, reb) != (120, 'M52', 20, 'M'):
                            C[f'P_{s}_L{L}_{mom}_N{N}{reb}'] = dict(fam='G3', kind='c', facs=s, cfg=dict(L=L, mom=mom, gr='GR'), N=N, reb=reb, E='E1')
    for L in (60, 120, 200):
        for sc in ('V', 'G', 'VG'):
            for mom in ('M52', 'M61'):
                C[f'K_L{L}_{sc}_{mom}'] = dict(fam='G4', kind='k', cfg=dict(L=L, screen=sc, mom=mom, gr='GR'), N=20, reb='M', E='E1')
    for s in ('TMVG', 'MVG', 'TMV', 'TMG'):
        for E in ('E2', 'E3', 'E4'):
            C[f'X_{s}_{E}'] = dict(fam='G5', kind='c', facs=s, cfg=d, N=20, reb='M', E=E)
    for E in ('E1', 'E2', 'E3', 'E4'):
        C[f'RS_{E}'] = dict(fam='G5', kind='rs', cfg=d, N=20, reb='M', E=E)
    return C


def score_of(F, sp, rsmap=None, gr=None):
    cfg = dict(sp['cfg'])
    if gr:
        cfg['gr'] = gr
    if sp['kind'] == 'c':
        return comp_score(F, sp['facs'], cfg)
    if sp['kind'] == 'k':
        return casc_score(F, cfg)
    cs = {s: comp_score(F, s, cfg) for s in set(rsmap.values())}
    return np.vstack([cs[rsmap[int(F['reg'][k])]][k] for k in range(len(F['S']))])


# =================================================================== 引擎（PREREG 第六節）
def run(D, F, sc, N, reb='M', expo=(1, 1, 1), ck=1.0, capital=CAP0, ban=None, cap_pct=0.05, band=0.25, start=None):
    IDX = D['IDX']; Tn = len(IDX)
    O, C, REF, R, has, LU, LD, RATE = D['O'], D['C'], D['REF'], D['R'], D['has'], D['LU'], D['LD'], D['RATE']
    S = F['S']
    ex = {}
    for k, s in enumerate(S):
        if (reb == 'M' or IDX[s].month in (3, 6, 9, 12)) and s + 1 < Tn:
            ex[s + 1] = k
    lastt = np.where(has.any(0), Tn - 1 - np.argmax(has[::-1], axis=0), -1)
    t0 = int(np.where(IDX == (T0 if start is None else pd.Timestamp(start)))[0][0])
    fk, mf, tk = FEE * ck, MINFEE * ck, TAX * ck
    cash = float(capital); pos = {}; book = {}; stuck = set(); trades = []
    nav = np.full(Tn, np.nan); nav[t0] = capital; frac = np.full(Tn, np.nan); frac[t0] = 0.0
    cday = np.zeros(Tn); bday = np.zeros(Tn)
    acc = dict(cost=0.0, buy=0.0)

    def slp(o):
        return (0.5 * float(tick(o)) / o + XS) * ck

    def lot(t):
        return 1 if IDX[t] >= ODD else 1000

    def okbuy(t, j):
        o = O[t, j]
        if not (o > 0):
            return False
        if np.isfinite(LU[t, j]) and o >= LU[t, j] - 1e-9:
            return False
        if ban and j in ban and any(a <= t <= b for a, b in ban[j]):
            return False
        return True

    def oksell(t, j):
        o = O[t, j]
        return bool(o > 0) and not (np.isfinite(LD[t, j]) and o <= LD[t, j] + 1e-9)

    def do_sell(t, j, val, part=None):
        nonlocal cash
        o = O[t, j]; v = val
        if part is not None:
            sh = math.floor(part / o / lot(t)) * lot(t); v = min(val, sh * o)
            if v <= 0:
                return val
        g = v * (1 - slp(o)); net = max(0.0, g - max(mf, g * fk) - g * tk)
        cash += net; acc['cost'] += v - net; book[j][2] += net
        left = val - v
        if left <= 1e-6:
            b = book.pop(j); trades.append((b[0], t, j, b[1], b[2], True)); return 0.0
        return left

    def do_buy(t, j, amt):
        nonlocal cash
        o = O[t, j]; px = o * (1 + slp(o)); lt = lot(t)
        sh = math.floor(amt / px / lt) * lt
        if sh <= 0:
            return 0.0
        nt = sh * px; fee = max(mf, nt * fk)
        if nt + fee > cash:
            sh = math.floor((cash - mf) / px / (1 + fk) / lt) * lt
            if sh <= 0:
                return 0.0
            nt = sh * px; fee = max(mf, nt * fk)
        cash -= nt + fee; acc['cost'] += nt + fee - sh * o; acc['buy'] += nt
        book.setdefault(j, [t, 0.0, 0.0]); book[j][1] += nt + fee
        return sh * o

    for t in range(t0 + 1, Tn):
        c0, b0 = acc['cost'], acc['buy']
        vo = {}
        for j, v in pos.items():
            o, rf = O[t, j], REF[t, j]
            vo[j] = v * o / rf if (o > 0 and rf > 0) else v
        for j in [j for j in vo if t > lastt[j]]:
            v = vo.pop(j); net = max(0.0, v - max(mf, v * fk) - v * tk)
            cash += net; acc['cost'] += v - net; book[j][2] += net; b = book.pop(j); trades.append((b[0], t, j, b[1], b[2], True)); stuck.discard(j)
        for j in list(stuck):
            if j not in vo:
                stuck.discard(j)
            elif oksell(t, j):
                do_sell(t, j, vo.pop(j)); stuck.discard(j)
        if t in ex:
            k = ex[t]; f = expo[int(F['reg'][k])]; s_ = sc[k]
            cand = np.where(np.isfinite(s_))[0]; cand = cand[np.argsort(-s_[cand], kind='stable')]
            want = []
            for j in cand:
                if len(want) >= N:
                    break
                if (j in vo and j not in stuck) or okbuy(t, j):
                    want.append(j)
            ws = set(want)
            tgt = f * (cash + sum(vo.values())) / N
            for j in list(vo):
                if j not in ws or tgt <= 0:
                    if oksell(t, j):
                        do_sell(t, j, vo.pop(j))
                    else:
                        stuck.add(j)
            for j in list(vo):
                if j not in stuck and vo[j] > (1 + band) * tgt and oksell(t, j):
                    vo[j] = do_sell(t, j, vo[j], part=vo[j] - tgt)
                    if vo[j] <= 0:
                        vo.pop(j)
            orders = []
            for j in want:
                cur = vo.get(j, 0.0)
                if j in stuck:
                    continue
                if (cur == 0.0 or cur < (1 - band) * tgt) and okbuy(t, j):
                    lim = cap_pct * F['adv20'][k, j] if np.isfinite(F['adv20'][k, j]) else 0.0
                    a = min(tgt - cur, lim)
                    if a > 0:
                        orders.append((j, a))
            need = sum(a for _, a in orders) * (1 + 0.01 * ck)
            sca = min(1.0, max(0.0, cash) / need) if need > 0 else 1.0
            for j, a in orders:
                v = do_buy(t, j, a * sca)
                if v > 0:
                    vo[j] = vo.get(j, 0.0) + v
        pos = {}
        for j, v in vo.items():
            o = O[t, j]
            if o > 0:
                pos[j] = v * C[t, j] / o if has[t, j] else v
            else:
                pos[j] = v * (1 + R[t, j])
        cash *= 1 + RATE[t]
        sv = sum(pos.values()); nav[t] = cash + sv; frac[t] = sv / nav[t] if nav[t] > 0 else 0.0
        cday[t] = acc['cost'] - c0; bday[t] = acc['buy'] - b0
    for j, b in book.items():
        trades.append((b[0], Tn - 1, j, b[1], b[2] + pos.get(j, 0.0), False))
    tr = pd.DataFrame(trades, columns=['t_in', 't_out', 'j', 'cost', 'proceeds', 'closed'])
    ix = IDX[t0:]
    return dict(nav=pd.Series(nav[t0:], ix), frac=pd.Series(frac[t0:], ix), trades=tr, cost=pd.Series(cday[t0:], ix), buy=pd.Series(bday[t0:], ix))


# =================================================================== 成績
def win(nav, a, b):
    ix = nav.index
    w = np.where((ix >= pd.Period(a, 'M').start_time) & (ix <= pd.Period(b, 'M').end_time))[0]
    return nav.iloc[max(w[0] - 1, 0):w[-1] + 1]


def dsr(sr_ann, n, nt, sk, ku, srv=0.25):
    nd = NormalDist(); sr = sr_ann / math.sqrt(ANN)
    em = math.sqrt(srv / ANN) * ((1 - 0.5772156649) * nd.inv_cdf(1 - 1 / nt) + 0.5772156649 * nd.inv_cdf(1 - 1 / (nt * math.e))) if nt > 1 else 0.0
    return nd.cdf((sr - em) * math.sqrt(n - 1) / math.sqrt(max(1e-12, 1 - sk * sr + (ku - 1) / 4 * sr * sr)))


def st(nav, a, b, nt=None):
    x = win(nav, a, b); r = x.pct_change().dropna(); n = len(r)
    o = dict(cagr=float((x.iloc[-1] / x.iloc[0]) ** (ANN / n) - 1), mdd=float((x / x.cummax() - 1).min()),
             sharpe=float(r.mean() / r.std() * math.sqrt(ANN)), n=n)
    if nt:
        o['dsr'] = dsr(o['sharpe'], n, nt, float(r.skew()), float(r.kurt() + 3))
    return o


def sh(r):
    r = np.asarray(r, float); r = r[np.isfinite(r)]
    return float(r.mean() / r.std(ddof=1) * math.sqrt(ANN)) if len(r) > 2 and r.std(ddof=1) > 0 else float('nan')


def pbo(Mx, S=16):
    Mx = np.asarray(Mx, float); T, K = Mx.shape; bl = np.array_split(np.arange(T), S); lam = []
    for cb in itertools.combinations(range(S), S // 2):
        a = np.concatenate([bl[i] for i in cb]); b = np.concatenate([bl[i] for i in range(S) if i not in cb])
        A, B = Mx[a], Mx[b]
        sa = A.mean(0) / A.std(0, ddof=1); sb = B.mean(0) / B.std(0, ddof=1)
        i = int(np.argmax(sa))
        rk = (sb < sb[i]).sum() + 0.5 * ((sb == sb[i]).sum() - 1) + 1
        w = rk / (K + 1); lam.append(math.log(w / (1 - w)))
    lam = np.array(lam)
    return dict(pbo=float((lam <= 0).mean()), logit_median=float(np.median(lam)), n=len(lam), T=T, K=K)


def load_all(drop_g01=False):
    D = load(drop_g01)
    cs = pd.Series(D['COLS'])
    D['common'] = (cs.str.fullmatch(r'[1-9]\d{3}') & ~cs.str.startswith('91')).to_numpy()
    D['REV'] = load_revenue(D['COLS'])
    D['FIN'] = load_fin(D)
    return D
