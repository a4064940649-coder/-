#!/usr/bin/env python3
"""NEW-05 共用程式庫：公開收購事件（被收購方）市場買進、公開收購後續公告或固定天數後市場賣出。一律 python3 -I -B。
引擎 simulate_ta() 改寫自 agents/new04/evlib.py 的 simulate()（new05/evlib_orig_copy.py 為原檔複本，sha256 4a00b18e…；new04/ 原檔未動）。
逐字複製（未改一字）：tick 規則（改為本檔內建，不 import cslib）、limits、_bounds／win／bears／yearly／trade_stats（成績單）、load_e50 的開盤處理。
NEW-05 改動：
  (1) 價格：不用研究中心共用面板（panel_cs／cslib），自建「事件股」面板：2015 起 raw/tsd_extra/daily（上市＋上櫃，含已下市）、
      2007-07～2014 上櫃 raw/ext_tpex_hist/tables/daily、2007～2014 上市 raw/pre2015/asoul（X 漲跌價差日 change＝0）、asoul 缺的上市列以 data_panel 補
      （參考價＝收盤÷(1＋ret)）。日報酬＝收盤÷參考價−1（參考價＝收盤−漲跌價差）；無成交日 0。
  (2) 事件與後續公告：讀第一階段產出 phase1_cases.csv／phase1_followups.csv（只用主旨與發布時間，avail_date＝可交易日）。
  (3) 引擎：每案只進場一次（進場窗內可買日的第一個開盤）；出場旗標由「後續公告可得日」或持有天數觸發；閒置資金計定存利息（或 0050，描述格）。
  (4) 比較基準：30% 0050 含息＋70% 定存，每月第一個交易日收盤再平衡（同 NEW-01 bench_mix）。
只讀既有檔；不寫檔（寫檔由 run.py／dryrun_checks.py 決定）。不連網、不呼叫 git。規則全文在 PREREG.txt。"""
import sys, math, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CACHE = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
E50_SPLICED = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
SURGE_BASE = AG / 'long_base_v3/base_daily_v3.csv.gz'
RATE_FILE = RAW / 'ext_macro' / 'cbc' / '10359_五大銀行存放款利率歷史月資料' / 'A13Rate.csv.gz'
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402  只用 dsr()

END = pd.Timestamp('2026-10-22')
LIM_CUT = pd.Timestamp('2015-06-01')
ODD_DATE = pd.Timestamp('2020-10-26')
T_START = pd.Timestamp('2007-12-31')
TRAIN = ('2008-01', '2019-03'); VALID = ('2019-04', '2026-10'); FULL = ('2008-01', '2026-10')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ANN = 245
FEE, TAX, MINFEE, TAX_ETF, XSLIP = 0.001425 * 0.28, 0.003, 20.0, 0.001, 0.003
COSTS = {'strict': 1.0, 'x2': 2.0, 'zero': 0.0}
SLOTS = 5
CAP_PCT = 0.05
CAPITAL = 1e7
BENCH_W_E50 = 0.30
ENTRY_WIN = 10        # 進場窗：可得日起 10 個交易日內第一個「有開盤且開盤 < 漲停價」的交易日
HMAX = 60             # 事件出場格的最長持有（交易日）
LIQ_PRE = 5e6         # LIQ 格：公告前 20 日均成交值 ≥ 500 萬
MIN_TRAIN_TRADES = 40
# 格：(進場, 出場, 持有上限, 股池)
CELLS = {'A_XC': ('ann', 'cond', HMAX, 'all'), 'A_XE': ('ann', 'end', HMAX, 'all'), 'A_T20': ('ann', 'time', 20, 'all'),
         'A_T40': ('ann', 'time', 40, 'all'), 'C_XE': ('cond', 'end', HMAX, 'all'), 'L_XC': ('ann', 'cond', HMAX, 'liq')}


def tick(p):
    p = np.asarray(p, dtype=float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def etf_tick(p):
    return np.where(np.asarray(p) < 50, 0.01, 0.05)


def limits(ref, pct):
    u = ref * (1 + pct); t = tick(u); u = np.floor(u / t + 1e-9) * t
    d = ref * (1 - pct); t = tick(d); d = np.ceil(d / t - 1e-9) * t
    return u, d


# ================================================================ 價格（真實）
def load_calendar():
    s = pd.read_csv(E50_SPLICED, parse_dates=['date'])['date']
    s = s[(s >= pd.Timestamp('2007-01-02')) & (s <= END)]
    return pd.DatetimeIndex(sorted(s))


def load_px_long(codes):
    """事件股長表：date、code、mkt、open、close、ref、amount、src。"""
    codes = set(codes); P = []
    for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/20*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change', 'amount'])
        d = d[d.code.isin(codes) & d.market.isin(['twse', 'tpex'])].copy(); d['src'] = 'tsd'; P.append(d)
    for f in sorted(glob.glob(str(RAW / 'ext_tpex_hist/tables/daily/20*/*.parquet'))):
        d = pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'close', 'change', 'amount'])
        d = d[d.code.isin(codes) & (d.market == 'tpex')].copy(); d['src'] = 'tpexh'; P.append(d)
    a = pd.read_csv(RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'open', 'close', 'change', 'amount'])
    a = a[a.code.isin(codes)].copy(); a['market'] = 'twse'; a['src'] = 'asoul'; P.append(a)
    P = pd.concat(P, ignore_index=True)
    P['date'] = pd.to_datetime(P.date.astype(str))
    P = P[~((P.src == 'asoul') & (P.date >= pd.Timestamp('2015-01-01')))]
    P = P[~((P.src == 'tpexh') & (P.date >= pd.Timestamp('2015-01-01')))]
    pr = P.src.map({'tsd': 0, 'tpexh': 1, 'asoul': 2})
    P = P.assign(pr=pr).sort_values(['code', 'date', 'pr']).drop_duplicates(['code', 'date'], keep='first')
    P['ref'] = P.close - P.change
    # data_panel 補 asoul 缺的上市列（2015 前）
    dp = RS / 'data_panel/panel'
    cr = pd.read_parquet(dp / 'close_raw.parquet'); op = pd.read_parquet(dp / 'open.parquet'); vl = pd.read_parquet(dp / 'value.parquet'); rt = pd.read_parquet(dp / 'ret.parquet')
    add = []
    have = set(zip(P.code, P.date))
    for c in sorted(codes & set(cr.columns)):
        s = cr[c]; s = s[(s.index >= pd.Timestamp('2007-01-01')) & (s.index < pd.Timestamp('2015-01-01'))].dropna()
        for d in s.index:
            if (c, d) in have:
                continue
            r = rt[c].get(d, np.nan)
            ref = s[d] / (1 + r) if np.isfinite(r) and r > -0.99 else np.nan
            add.append((d, c, 'twse', op[c].get(d, np.nan), s[d], np.nan, vl[c].get(d, np.nan), 'dpanel', 3, ref))
    if add:
        A = pd.DataFrame(add, columns=['date', 'code', 'market', 'open', 'close', 'change', 'amount', 'src', 'pr', 'ref'])
        P = pd.concat([P, A], ignore_index=True).sort_values(['code', 'date'])
    P = P.rename(columns={'market': 'mkt'})
    return P[['date', 'code', 'mkt', 'open', 'close', 'ref', 'amount', 'src']].reset_index(drop=True)


def build_panel(P, IDX, COLS):
    T, N = len(IDX), len(COLS)
    di = {d: i for i, d in enumerate(IDX)}; ci = {c: j for j, c in enumerate(COLS)}
    O = np.full((T, N), np.nan); C = np.full((T, N), np.nan); REF0 = np.full((T, N), np.nan); AMT = np.full((T, N), np.nan); ROW = np.zeros((T, N), bool)
    P = P[P.date.isin(di)]
    ti = P.date.map(di).to_numpy(); tj = P.code.map(ci).to_numpy()
    O[ti, tj] = P.open.to_numpy(float); C[ti, tj] = P.close.to_numpy(float); REF0[ti, tj] = P.ref.to_numpy(float)
    AMT[ti, tj] = P.amount.to_numpy(float); ROW[ti, tj] = True
    O[~(O > 0)] = np.nan; C[~(C > 0)] = np.nan
    # 掛牌：第一列到最後一列之間（中間缺列＝停牌）
    MK = np.zeros((T, N), np.int8)
    for j in range(N):
        r = np.flatnonzero(ROW[:, j])
        if len(r):
            MK[r[0]:r[-1] + 1, j] = 1
    return finish(dict(IDX=IDX, COLS=np.array(COLS), O=O, C=C, REF0=REF0, AMT=AMT, MK=MK, ROW=ROW))


def finish(D):
    O, C, REF0, MK = D['O'], D['C'], D['REF0'], D['MK']
    T, N = C.shape
    has = np.isfinite(C)
    CF = pd.DataFrame(C).ffill().to_numpy()
    prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    ref = np.where(np.isfinite(REF0) & (REF0 > 0), REF0, prevC)
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(has, C / ref - 1, 0.0)
    bad = ~np.isfinite(R) | (np.abs(R) > 0.5)
    with np.errstate(invalid='ignore', divide='ignore'):
        R = np.where(bad & has, C / prevC - 1, R)
    R = np.where(np.isfinite(R), R, 0.0)
    REF = np.where(np.isfinite(ref), ref, prevC)
    cut = int(np.searchsorted(D['IDX'].values, np.datetime64(LIM_CUT), side='left'))
    LU = np.full((T, N), np.nan); LD = np.full((T, N), np.nan)
    LU[:cut], LD[:cut] = limits(REF[:cut], 0.07)
    LU[cut:], LD[cut:] = limits(REF[cut:], 0.10)
    D.update(has=has, R=R, CF=CF, REF=REF, LIMUP=LU, LIMDN=LD, n_bad_ref=int((bad & has).sum()))
    D['ci'] = {c: j for j, c in enumerate(D['COLS'])}
    return D


def load_e50(IDX):
    """同 evlib.load_e50（逐字邏輯）：含息收盤；開盤＝官方開盤÷收盤×含息收盤；2015-01-05 前開盤＝前一日含息收盤。"""
    s = pd.read_csv(E50_SPLICED, parse_dates=['date']).set_index('date')['adj'].sort_index()
    Cx = s.reindex(IDX.union(s.index)).ffill().reindex(IDX).to_numpy()
    e = pd.read_csv(CACHE / 'e50_ohlc.csv', parse_dates=['date']).set_index('date').reindex(IDX)
    ratio = (e['open'] / e['close']).to_numpy()
    prevC = np.r_[np.nan, Cx[:-1]]
    Ox = np.where(np.isfinite(ratio), Cx * ratio, prevC)
    return Cx, Ox, e['open'].to_numpy()


def load_rate(IDX):
    """同 cblib.load_rate（NEW-01）：第一銀行一年期定存機動利率，當月牌告，缺月往前帶；日報酬＝(1＋年率)^(1/245)−1。"""
    a = pd.read_csv(RATE_FILE)
    a = a[a['銀行'] == '第一銀行'][['年月', '定存利率-一年期-機動']].dropna()
    ym = a['年月'].astype(int)
    per = pd.PeriodIndex([pd.Period(year=int(x // 100) + 1911, month=int(x % 100), freq='M') for x in ym])
    s = pd.Series(a['定存利率-一年期-機動'].to_numpy(dtype=float), index=per).sort_index()
    mp = pd.PeriodIndex(IDX, freq='M')
    r = s.reindex(s.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100.0
    return (1 + r) ** (1 / ANN) - 1


def load_surge():
    return pd.read_csv(SURGE_BASE, parse_dates=['date']).set_index('date')['navC']


# ================================================================ 事件
def load_cases():
    C = pd.read_csv(HERE / 'phase1_cases.csv', dtype=str)
    F = pd.read_csv(HERE / 'phase1_followups.csv', dtype=str)
    return C, F


def first_avail(F, case_id, cats):
    x = F[(F.case_id == case_id) & F.cats.fillna('').str.contains('|'.join(cats))]
    return x.avail_date.min() if len(x) else None


def build_case_panels(D, C, F):
    """每案：進場窗起點 t_ev（可得日的交易日索引）、COND／END／FAIL 可得日索引。回傳案表（含 j、各索引）。"""
    IDX = D['IDX']; ci = D['ci']
    def ti(d):
        if d is None or (isinstance(d, float) and np.isnan(d)) or d == '':
            return -1
        k = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(d)), side='left'))
        return k if k < len(IDX) else -1
    rows = []
    for _, r in C.iterrows():
        if r.stock_id not in ci:
            continue
        rows.append(dict(case_id=r.case_id, code=r.stock_id, j=ci[r.stock_id], t_ev=ti(r.ev_avail),
                         t_cond=ti(first_avail(F, r.case_id, ['COND'])), t_end=ti(first_avail(F, r.case_id, ['END'])),
                         t_fail=ti(first_avail(F, r.case_id, ['FAIL'])), tv20_pre=float(r.tv20_pre) if r.tv20_pre not in (None, '', 'nan') else np.nan))
    return pd.DataFrame(rows)


def make_entries(K, cell, T):
    """回傳進場清單：每案 (j, case_id, 第一個可進場日 t_a, 最後可進場日 t_b, 出場觸發日 t_x)。
    進場：ann＝可得日 t_ev 起 ENTRY_WIN 日；cond＝條件成就可得日 t_cond 起 ENTRY_WIN 日（須在 END、FAIL 可得日之前，否則不進場）。
    出場觸發日 t_x（在 t_x 開盤賣；旗標於 t_x−1 收盤後掛）：cond＝min(COND, FAIL)；end＝min(END, FAIL)；time＝無（只看持有天數）。"""
    ent, ex, H, pool = CELLS[cell]
    out = []
    for _, k in K.iterrows():
        if pool == 'liq' and not (k.tv20_pre >= LIQ_PRE):
            continue
        if ent == 'ann':
            ta = k.t_ev
        else:
            if k.t_cond < 0:
                continue
            stop = [x for x in (k.t_end, k.t_fail) if x >= 0]
            if stop and min(stop) <= k.t_cond:
                continue
            ta = k.t_cond
        if ta < 0:
            continue
        tb = min(ta + ENTRY_WIN - 1, T - 1)
        if ex == 'cond':
            xs = [x for x in (k.t_cond, k.t_fail) if x >= 0]
        elif ex == 'end':
            xs = [x for x in (k.t_end, k.t_fail) if x >= 0]
        else:
            xs = []
        out.append(dict(j=int(k.j), case_id=k.case_id, t_a=int(ta), t_b=int(tb), t_x=int(min(xs)) if xs else -1, H=int(H)))
    return pd.DataFrame(out)


# ================================================================ 引擎（改寫自 evlib.simulate）
def simulate_ta(D, E, capital=CAPITAL, cost='strict', slots=SLOTS, cap_pct=CAP_PCT, idle='dep', ban=None, t_end=None):
    """E：make_entries() 的進場清單。每個交易日 t 開盤：先賣（旗標＝前一日收盤後掛），再買（進場窗 [t_a, t_b] 內、尚未進場的案，依 t_a 先後、
    同日依前 20 日成交值大者），開盤 ≥ 漲停價或無開盤價不買（窗內之後再試）；買到一次後該案不再進場。
    出場旗標（收盤後檢查）：t+1 ≥ t_x（出場觸發日）或持有滿 H 個交易日（t − 進場日 + 1 ≥ H）。開盤 ≤ 跌停或無開盤價延後；單筆 ≤ 當日成交值 5%。
    閒置資金：idle='dep' 計定存日利息（D['RATE']）；idle='e50' 全放 0050（同 evlib）；idle='zero' 不計息。
    ban：{(j, t)} 禁買（D4：原持有期間全程禁買）。"""
    cm = COSTS[cost]
    assert idle in ('dep', 'e50', 'zero')
    use50 = idle == 'e50'
    IDX = D['IDX']; T = t_end if t_end is not None else len(IDX)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left'))
    O, C, R, REF, AMT, MK = D['O'], D['CF'], D['R'], D['REF'], D['AMT'], D['MK']
    LU, LD = D['LIMUP'], D['LIMDN']
    RATE = D['RATE']
    E50C, E50O, E50raw = D['E50C'], D['E50O'], D['E50O_raw']
    fee, tax, minfee, xs = FEE * cm, TAX * cm, MINFEE * cm, XSLIP * cm
    odd_t = int(np.searchsorted(IDX.values, np.datetime64(ODD_DATE), side='left'))
    cash = 0.0 if use50 else float(capital); v50 = float(capital) if use50 else 0.0; pos = {}
    nav = np.full(T, np.nan); nav[t0] = capital
    log = []; done = set()
    st = dict(n_buy=0, blk_limup=0, blk_noopen=0, blk_lot=0, blk_cap=0, blk_nocash=0, noslot=0, miss_window=0, sell_defer_limdn=0, sell_defer_noopen=0,
              sell_partial_cap=0, n_delist=0, buy_val=0.0, sell_val=0.0, fee=0.0, tax=0.0, slip=0.0, e50_cost=0.0, interest=0.0, npos_sum=0, stockfrac_sum=0.0)
    AMTs = pd.DataFrame(np.nan_to_num(AMT, nan=0.0)).rolling(20, min_periods=1).mean().to_numpy()
    byday = {}
    for k, e in E.iterrows():
        for t in range(int(e.t_a), int(e.t_b) + 1):
            byday.setdefault(t, []).append(k)
    tried = {}
    for t in range(t0 + 1, T):
        po = E50raw[t] if np.isfinite(E50raw[t]) and E50raw[t] > 0 else 100.0
        sl50 = 0.5 * cm * float(etf_tick(po)) / po
        if use50:
            v50 *= E50O[t] / E50C[t - 1]
        sold = set()
        # ---- 開盤：賣
        for j in list(pos):
            p = pos[j]
            if MK[t, j] == 0 and not MK[t:, j].any():
                cash += p['v']; st['n_delist'] += 1
                log.append((j, p['case'], p['e'], t, p['cost'], p['proc'] + p['v'], 'delist', p['buyv']))
                del pos[j]; sold.add(j); continue
            if not p['flag']:
                continue
            o = O[t, j]
            if not (np.isfinite(o) and o > 0):
                st['sell_defer_noopen'] += 1; continue
            if o <= LD[t, j] + 1e-9:
                st['sell_defer_limdn'] += 1; continue
            vopen = p['v'] * o / REF[t, j]
            frac = 1.0
            if cap_pct and np.isfinite(AMT[t, j]) and vopen > cap_pct * AMT[t, j]:
                frac = cap_pct * AMT[t, j] / vopen; st['sell_partial_cap'] += 1
            sl = 0.5 * cm * float(tick(o)) / o + xs
            gross = vopen * frac * (1 - sl)
            f = max(minfee, gross * fee) if fee > 0 else 0.0
            tx = gross * tax
            net = max(gross - f - tx, 0.0)
            f = gross - tx - net if net == 0.0 else f
            cash += net; sold.add(j)
            st['sell_val'] += vopen * frac; st['fee'] += f; st['tax'] += tx; st['slip'] += vopen * frac * sl
            if frac >= 1.0:
                log.append((j, p['case'], p['e'], t, p['cost'], p['proc'] + net, p['why'], p['buyv']))
                del pos[j]
            else:
                p['proc'] += net; p['v'] *= (1 - frac)
        # ---- 開盤：買
        cand = [k for k in byday.get(t, []) if E.at[k, 'case_id'] not in done]
        if cand:
            cand.sort(key=lambda k: (E.at[k, 't_a'], -AMTs[t - 1, E.at[k, 'j']], E.at[k, 'case_id']))
            free = slots - len(pos)
            eq = cash + v50 + sum(p['v'] * (O[t, k2] / REF[t, k2] if np.isfinite(O[t, k2]) and O[t, k2] > 0 else 1.0) for k2, p in pos.items())
            target = eq / slots
            avail = cash + v50 * (1 - sl50 - fee - TAX_ETF * cm) if use50 else cash
            for k in cand:
                j = int(E.at[k, 'j']); cid = E.at[k, 'case_id']
                last = t == int(E.at[k, 't_b'])
                if j in pos or j in sold:
                    if last:
                        st['miss_window'] += 1
                    continue
                if ban is not None and (j, t) in ban:
                    continue
                if free <= 0:
                    st['noslot'] += 1
                    if last:
                        st['miss_window'] += 1
                    continue
                o = O[t, j]
                if not (np.isfinite(o) and o > 0):
                    st['blk_noopen'] += 1
                    if last:
                        st['miss_window'] += 1
                    continue
                if o >= LU[t, j] - 1e-9:
                    st['blk_limup'] += 1
                    if last:
                        st['miss_window'] += 1
                    continue
                sl = 0.5 * cm * float(tick(o)) / o + xs
                px = o * (1 + sl)
                budget = min(target, avail)
                sh = int(budget / (px * (1 + fee)))
                if t < odd_t:
                    sh = (sh // 1000) * 1000
                if sh <= 0:
                    st['blk_lot' if budget >= 0.5 * target else 'blk_nocash'] += 1; continue
                if cap_pct and np.isfinite(AMT[t, j]):
                    mx = int(cap_pct * AMT[t, j] / o)
                    if t < odd_t:
                        mx = (mx // 1000) * 1000
                    if sh > mx:
                        sh = mx; st['blk_cap'] += 1
                        if sh <= 0:
                            if last:
                                st['miss_window'] += 1
                            continue
                f = max(minfee, sh * px * fee) if fee > 0 else 0.0
                cst = sh * px + f
                if cst > avail + 1e-6:
                    st['blk_nocash'] += 1; continue
                avail -= cst; cash -= cst
                st['buy_val'] += sh * o; st['fee'] += f; st['slip'] += sh * o * sl; st['n_buy'] += 1
                pos[j] = dict(v=sh * o, buyv=sh * o, e=t, case=cid, cost=cst, flag=False, why='', proc=0.0, new=True,
                              tx=int(E.at[k, 't_x']), H=int(E.at[k, 'H']))
                done.add(cid); free -= 1
        # ---- 閒置資金
        if use50:
            if cash < 0:
                g = -cash / (1 - sl50 - fee - TAX_ETF * cm)
                v50 -= g; st['e50_cost'] += g * (sl50 + fee + TAX_ETF * cm); cash = 0.0
            elif cash > 0:
                v50 += cash * (1 - sl50 - fee); st['e50_cost'] += cash * (sl50 + fee); cash = 0.0
            v50 *= E50C[t] / E50O[t]
        elif idle == 'dep' and cash > 0:
            it = cash * RATE[t]; cash += it; st['interest'] += it
        # ---- 收盤估值
        tot = 0.0
        for j, p in pos.items():
            if p['new']:
                p['v'] = p['v'] * (C[t, j] / O[t, j]); p['new'] = False
            else:
                p['v'] *= (1 + R[t, j])
            tot += p['v']
        nav[t] = v50 + cash + tot
        st['npos_sum'] += len(pos); st['stockfrac_sum'] += tot / nav[t]
        # ---- 盤後：出場旗標
        for j, p in pos.items():
            if p['flag']:
                continue
            if p['tx'] >= 0 and t + 1 >= p['tx']:
                p['flag'] = True; p['why'] = 'event'
            elif t - p['e'] + 1 >= p['H']:
                p['flag'] = True; p['why'] = 'time'
    for j, p in pos.items():
        log.append((j, p['case'], p['e'], T - 1, p['cost'], p['proc'] + p['v'], 'open_end', p['buyv']))
    navs = pd.Series(nav[t0:T], index=IDX[t0:T])
    lg = pd.DataFrame(log, columns=['j', 'case_id', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'buyv'])
    if len(lg):
        lg['code'] = D['COLS'][lg['j'].to_numpy()]; lg['ret'] = lg['proceeds'] / lg['cost'] - 1; lg['pnl'] = lg['proceeds'] - lg['cost']
        lg['ent_date'] = IDX[lg['ent_t'].to_numpy()]; lg['exit_date'] = IDX[lg['exit_t'].to_numpy()]
        lg['hold_days'] = lg['exit_t'] - lg['ent_t']
    nd = T - 1 - t0
    st['avg_npos'] = st.pop('npos_sum') / nd; st['avg_stockfrac'] = st.pop('stockfrac_sum') / nd
    return navs, lg, st


# ================================================================ 基準
def bench_mix(D, w=BENCH_W_E50, capital=CAPITAL):
    """同 cblib.bench_mix（NEW-01）：30% 0050 含息＋70% 定存，每月第一個交易日收盤再平衡；不扣成本。"""
    IDX = D['IDX']
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left'))
    E = D['E50C']; Rr = D['RATE']
    ve, vc = capital * w, capital * (1 - w)
    out = np.full(len(IDX), np.nan); out[t0] = capital
    mon = IDX.to_period('M')
    for t in range(t0 + 1, len(IDX)):
        ve *= E[t] / E[t - 1]; vc *= 1 + Rr[t]
        v = ve + vc; out[t] = v
        if mon[t] != mon[t - 1]:
            ve, vc = v * w, v * (1 - w)
    return pd.Series(out[t0:], index=IDX[t0:])


def cash_nav(D, capital=CAPITAL):
    IDX = D['IDX']; t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left'))
    return pd.Series(capital * np.r_[1.0, np.cumprod(1 + D['RATE'][t0 + 1:])], index=IDX[t0:])


def e50_nav(D, capital=CAPITAL):
    IDX = D['IDX']; t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left'))
    e = D['E50C'][t0:]
    return pd.Series(capital * e / e[0], index=IDX[t0:])


# ---- 以下邏輯逐字複製自 evlib_orig_copy.py：_bounds、win、bears、yearly；trade_stats 改以 ent_date 欄（同名）
def _bounds(idx, a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]
    return (pre[-1] if len(pre) else w[0]), w[0], w[-1]


def win(nav, a, b, n_trials=1):
    nav = pd.Series(nav).dropna().astype(float)
    d0, w0, w1 = _bounds(nav.index, a, b)
    s = nav.loc[d0:w1]; r = s.pct_change().iloc[1:]; n = len(r)
    g = float((1 + r).prod()); cagr = g ** (ANN / n) - 1 if g > 0 else -1.0
    dd = s / s.cummax() - 1; tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    sd = float(r.std(ddof=1)); sh = float(r.mean() / sd * math.sqrt(ANN)) if sd > 0 else float('nan')
    sk, ku = float(r.skew()), float(r.kurt() + 3)
    return dict(base=str(d0.date()), end=str(w1.date()), n_days=n, total_ret=g - 1, CAGR=cagr, maxDD=float(dd.min()), dd_peak=str(pk.date()),
                dd_trough=str(tr.date()), sharpe=sh, vol=sd * math.sqrt(ANN), skew=sk, kurt=ku, dsr=LB.dsr(sh, n, n_trials, sk, ku), n_trials=int(n_trials))


def bears(nav):
    nav = pd.Series(nav).dropna().astype(float); o = {}
    for k, w in BEARS.items():
        if nav.index[0] > pd.Timestamp(w[0]):
            o[k] = None; continue
        s = nav.loc[w[0]:w[1]]; dd = s / s.cummax() - 1
        o[k] = dict(mdd=float(dd.min()), seg_ret=float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def yearly(nav):
    nav = pd.Series(nav).dropna().astype(float); ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; out = {}
    for y, v in ye.items():
        out[int(y)] = float(v / prev - 1); prev = v
    return out


def trade_stats(lg, a, b):
    if lg is None or not len(lg):
        return dict(n=0)
    x = lg[(lg['ent_date'] >= pd.Period(a, 'M').to_timestamp()) & (lg['ent_date'] <= pd.Period(b, 'M').to_timestamp(how='end'))]
    if not len(x):
        return dict(n=0)
    pn = x['pnl'].sort_values(ascending=False)
    tot = float(x['pnl'].sum()); top10 = float(pn.iloc[:10].sum())
    rr = x['ret'].sort_values(ascending=False); rtot = float(x['ret'].sum()); rtop = float(rr.iloc[:10].sum())
    return dict(n=int(len(x)), n_closed=int((x['why'] != 'open_end').sum()), win_rate=float((x['ret'] > 0).mean()), mean_ret=float(x['ret'].mean()),
                median_ret=float(x['ret'].median()), avg_hold_days=float(x['hold_days'].mean()), total_pnl=tot, top10_pnl=top10,
                top10_share=(top10 / tot) if tot > 0 else float('nan'), why=x['why'].value_counts().to_dict(),
                ret_sum=rtot, top10_ret_sum=rtop, top10_share_ret=(rtop / rtot) if rtot > 0 else float('nan'),
                worst=float(x['ret'].min()), best=float(x['ret'].max()))


def cell_report(nav, lg, st, bench, n_trials):
    rep = dict(train=win(nav, *TRAIN, n_trials), valid=win(nav, *VALID, n_trials), full=win(nav, *FULL, n_trials),
               bears=bears(nav), yearly=yearly(nav), trades=dict(train=trade_stats(lg, *TRAIN), valid=trade_stats(lg, *VALID), full=trade_stats(lg, *FULL)))
    yrs = len(nav) / ANN; avgnav = float(nav.mean())
    costs = st['fee'] + st['tax'] + st['slip'] + st['e50_cost']
    rep['turnover_per_year'] = st['buy_val'] / avgnav / yrs
    rep['cost_pct_nav_per_year'] = costs / avgnav / yrs
    rep['cost_total'] = costs
    rep['engine'] = {k: (float(v) if isinstance(v, (float, np.floating)) else int(v)) for k, v in st.items()}
    yb = yearly(bench.loc[nav.index[0]:]); yy = rep['yearly']
    rep['yearly_vs_bench_pp'] = {y: (yy[y] - yb[y]) * 100 for y in yy if y in yb}
    return rep


# ================================================================ 合成資料（乾跑）
def make_synth(seed=7, N=40):
    """合成事件股面板＋合成公開收購案：公告日價格跳升到「收購價×(1−價差)」附近，期間內收斂；部分案失敗（價格跌回）。
    含漲停鎖住數日、停牌、下市、除息。乾跑只檢查程式與不變式，不代表真實。"""
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range('2007-01-02', END); T = len(IDX)
    COLS = np.array([str(3001 + k) for k in range(N)])
    r = rng.normal(0.0002, 0.02, (T, N))
    C = np.round(20 * np.exp(np.cumsum(r, 0)) * rng.uniform(0.5, 3, N), 2); C = np.maximum(C, 1.0)
    cases, fol = [], []
    k = 0
    for y in range(2008, 2027):
        for j in rng.choice(np.arange(N), 4, replace=False):
            d = IDX[int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(f'{y}-{rng.integers(1, 12):02d}-{rng.integers(1, 28):02d}'))))]
            t = int(np.searchsorted(IDX.values, np.datetime64(d)))
            if t + 90 >= T:
                continue
            k += 1; cid = f'{COLS[j]}_{k}'
            prem = rng.uniform(0.1, 0.4); offer = C[t, j] * (1 + prem)
            fail = rng.random() < 0.15
            for s in range(1, 41):
                C[t + s, j] = np.round(min(offer * (1 - 0.05 * (40 - s) / 40), C[t + s - 1, j] * 1.07), 2)
            if fail:
                C[t + 41:, j] = np.round(C[t + 41:, j] / C[t + 41, j] * offer / (1 + prem) * 0.95, 2)
            else:
                C[t + 41:, j] = np.round(C[t + 41:, j] / C[t + 41, j] * offer * 0.98, 2)
            ev = IDX[t + 1]
            tc = IDX[t + 25]; te = IDX[t + 41]
            cases.append(dict(case_id=cid, stock_id=COLS[j], ev_avail=str(ev.date()), tv20_pre=str(rng.choice([1e6, 2e7]))))
            if fail:
                fol.append(dict(case_id=cid, avail_date=str(IDX[t + 30].date()), cats='FAIL'))
            else:
                fol.append(dict(case_id=cid, avail_date=str(tc.date()), cats='COND'))
            fol.append(dict(case_id=cid, avail_date=str(te.date()), cats='END'))
    C = np.round(C, 2)
    CF0 = pd.DataFrame(C).ffill().to_numpy()
    O = np.round(np.vstack([CF0[:1], CF0[:-1]]) * (1 + rng.normal(0, 0.005, (T, N))), 2)
    O = np.minimum(O, np.round(np.vstack([CF0[:1], CF0[:-1]]) * 1.07, 2))
    halt = rng.random((T, N)) < 0.003
    MK = np.ones((T, N), np.int8); MK[4000:, 3] = 0
    C[halt] = np.nan; O[halt] = np.nan; C[MK == 0] = np.nan; O[MK == 0] = np.nan
    CF = pd.DataFrame(C).ffill().to_numpy(); prevC = np.vstack([np.full((1, N), np.nan), CF[:-1]])
    REF0 = prevC.copy()
    exd = (rng.random((T, N)) < 0.002) & np.isfinite(C)
    REF0[exd] = prevC[exd] * 0.95
    AMT = rng.uniform(5e6, 1e8, (T, N)); AMT[~np.isfinite(C)] = np.nan
    ROW = MK.astype(bool)
    D = finish(dict(IDX=IDX, COLS=COLS, O=O, C=C, REF0=REF0, AMT=AMT, MK=MK, ROW=ROW))
    e = 50 * np.exp(np.cumsum(rng.normal(0.0003, 0.012, T)))
    D['E50C'] = e; D['E50O'] = np.r_[e[0], e[:-1]] * (1 + rng.normal(0, 0.003, T)); D['E50O_raw'] = D['E50O'] / 2
    D['RATE'] = np.full(T, (1.012) ** (1 / ANN) - 1)
    Cs = pd.DataFrame(cases); Fs = pd.DataFrame(fol)
    return D, Cs, Fs


def synth_surge(IDX, seed=11):
    rng = np.random.default_rng(seed)
    return pd.Series(1e7 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, len(IDX)))), index=IDX)
