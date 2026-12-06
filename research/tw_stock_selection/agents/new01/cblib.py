#!/usr/bin/env python3
"""NEW-01 可轉債近平價債底組合（CB-01）共用程式庫。一律 python3 -I -B。
來源：複製自 agents/swing02/swinglib.py（sha256 d8824ab7…，原樣複本存於 new01/swinglib_orig_copy.py，swing02/ 原檔未動），在 new01/ 改寫：
  保留：成績單函式 _bounds／win／bears／yearly／trade_stats 的計算口徑（245 日年化、Sharpe×√245、DSR 用 longlib.dsr、交易集中度兩口徑）、
        「訊號日 t 盤後 → t+1 開盤成交」「同日賣出不買回」「下市以最後估值結清」「禁買遮罩（D4）」的引擎慣例。
  改寫：資料層（可轉債每日行情、生命段切分、定存利率、0050、SURGE）、可轉債交易引擎 simulate_cb（整數單位＝面額 10 萬、成交量上限、
        前一列 next_limit 當漲跌停、停利／停損／下櫃結清、閒置現金計定存利息）、比較基準（30% 0050＋70% 定存月再平衡）、CB 等權市場指數（描述）。
  刪除：股票訊號、財報、法人、0050 閒置部位等 SWING 專用部分。
只讀既有檔；不寫任何檔（寫檔由 run.py／dryrun_checks.py 決定）。不連網、不呼叫 git。規則全部寫在 PREREG.txt；本檔是它的程式實作。"""
import sys, math, glob
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
RS = Path('/home/user/-/research/tw_stock_selection')
RAW = RS / 'raw'
CB_DIR = RAW / 'ext_cb' / 'cb_daily'
RATE_FILE = RAW / 'ext_macro' / 'cbc' / '10359_五大銀行存放款利率歷史月資料' / 'A13Rate.csv.gz'
E50_SPLICED = AG / 's75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
SURGE_BASE = AG / 'long_base_v3/base_daily_v3.csv.gz'
sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB  # noqa: E402  只用 dsr()

# ---------------------------------------------------------------- 期間（PREREG 第七節）
END = pd.Timestamp('2026-10-22')
T_START = pd.Timestamp('2007-12-28')          # 帳戶起始日收盤＝本金；2008-01-02 開盤起第一次交易
TRAIN = ('2008-01', '2019-04'); VALID = ('2019-05', '2026-10'); FULL = ('2008-01', '2026-10')
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
ANN = 245

# ---------------------------------------------------------------- 成本（PREREG 第五節；嚴成本，成本×2 全部 ×2）
FEE, MINFEE, TAX_CB, XSLIP_CB = 0.001425 * 0.28, 20.0, 0.001, 0.005
COSTS = {'strict': 1.0, 'x2': 2.0, 'zero': 0.0}
UNIT_FACE = 1000.0      # 百元價 × 1000 ＝ 每單位（面額 10 萬元）金額

# ---------------------------------------------------------------- 規則參數（PREREG 第四、六節）
GAP_BREAK = 10          # 同一代號相鄰兩列相隔 > 10 個交易日 → 視為不同的債（代號重複使用）
AGE_MIN = 20            # 生命段第 20 列（含）以後才可進場
LIQ_WIN, LIQ_DAYS, LIQ_UNITS = 20, 8, 100   # 近 20 個交易日：有成交日 ≥ 8、成交單位合計 ≥ 100
P_LO = 95.0
STOP_PX = 80.0
SLOTS = 20
CAP_FRAC = 0.20         # 單日買／賣單位 ≤ 當日成交單位 × 20%（無條件捨去）
CAPITAL = 1e7
BENCH_W_E50 = 0.30
CELLS = {  # 名稱: (進場價格上限 U, 停利價 TP；None＝不停利、抱到下櫃或停損)
    'P101_TP120': (101.0, 120.0), 'P101_TP130': (101.0, 130.0), 'P101_HOLD': (101.0, None),
    'P105_TP120': (105.0, 120.0), 'P105_TP130': (105.0, 130.0), 'P105_HOLD': (105.0, None)}


def cb_tick(p):
    p = np.asarray(p, dtype=float)
    return np.where(p < 150, 0.05, np.where(p < 1000, 1.0, 5.0))


# ================================================================ 資料（真實）
def read_cb_raw(end=END):
    fs = sorted(glob.glob(str(CB_DIR / 'cb_daily_*.csv.gz')))
    cols = ['date', 'cb_id', 'trade_type', 'close', 'open', 'units', 'next_ref', 'next_limit_up', 'next_limit_down']
    d = pd.concat([pd.read_csv(f, dtype={'cb_id': str}, usecols=cols) for f in fs], ignore_index=True)
    d = d[d['trade_type'] == '等價'].drop(columns='trade_type')
    d['date'] = pd.to_datetime(d['date'])
    return d


def build_panel(d, end=END):
    """長表 → 生命段寬表。d 欄位：date, cb_id, close, open, units, next_ref, next_limit_up, next_limit_down（無成交時 close/open 為 NaN）。
    交易日曆＝全部列的日期聯集（截到 end）。代號相鄰兩列相隔 > GAP_BREAK 個交易日即切成新的生命段（代號重複使用）。
    生命段最後一列在 end 之後者，last＝無限大（期間內不會下櫃）。"""
    d = d.sort_values(['cb_id', 'date']).reset_index(drop=True)
    alld = pd.DatetimeIndex(sorted(d['date'].unique()))
    pos = pd.Series(np.arange(len(alld)), index=alld)
    d['ti'] = pos.reindex(d['date']).to_numpy()
    new = (d['cb_id'] != d['cb_id'].shift()) | ((d['ti'] - d['ti'].shift()) > GAP_BREAK)
    seg = new.cumsum() - 1
    d['life'] = seg
    first = d.groupby('life')['ti'].min(); last = d.groupby('life')['ti'].max(); cbid = d.groupby('life')['cb_id'].first()
    keep_t = alld <= end
    IDX = alld[keep_t]; T = len(IDX)
    live = first[first < T].index.to_numpy()
    d = d[d['life'].isin(live) & (d['ti'] < T)]
    lid = {l: k for k, l in enumerate(live)}
    M = len(live)
    jj = d['life'].map(lid).to_numpy(); tt = d['ti'].to_numpy().astype(int)

    def pan(col, fill=np.nan):
        A = np.full((T, M), fill, dtype=float)
        A[tt, jj] = d[col].to_numpy(dtype=float)
        return A
    C = pan('close'); O = pan('open'); U = pan('units'); NREF = pan('next_ref'); NLU = pan('next_limit_up'); NLD = pan('next_limit_down')
    ROW = np.zeros((T, M), bool); ROW[tt, jj] = True
    TR = ROW & np.isfinite(C) & (C > 0) & np.isfinite(O) & (O > 0)
    C = np.where(TR, C, np.nan); O = np.where(TR, O, np.nan)
    U = np.where(TR & np.isfinite(U), U, 0.0)
    FIRST = first.loc[live].to_numpy().astype(int)
    LAST = last.loc[live].to_numpy().astype(float)
    LAST = np.where(LAST >= T, np.inf, LAST)
    LIFE_ID = np.array([f'{cbid.loc[l]}#{(cbid.loc[:l] == cbid.loc[l]).sum()}' for l in live])
    return dict(IDX=IDX, C=C, O=O, U=U, ROW=ROW, TR=TR, NREF=NREF, NLU=NLU, NLD=NLD, FIRST=FIRST, LAST=LAST,
                LIFE_ID=LIFE_ID, CBID=cbid.loc[live].to_numpy().astype(str))


def finish_panel(D):
    """估值價 P：生命段內最後一筆成交收盤往後帶（第一次成交前為 NaN；下櫃後為 NaN）；近 20 日流動性；前一列的漲跌停價（給次一交易日用）。"""
    C, TR, ROW = D['C'], D['TR'], D['ROW']
    T, M = C.shape
    P = pd.DataFrame(C).ffill().to_numpy()
    tt = np.arange(T)[:, None]
    alive = (tt >= D['FIRST'][None, :]) & (tt <= D['LAST'][None, :])
    P = np.where(alive, P, np.nan)
    ntr = pd.DataFrame(TR.astype(float)).rolling(LIQ_WIN, min_periods=1).sum().to_numpy()
    usum = pd.DataFrame(D['U']).rolling(LIQ_WIN, min_periods=1).sum().to_numpy()
    # 前一列（同生命段最近一列）的 next_limit：成交日 t+1 的漲跌停價
    LU_prev = pd.DataFrame(np.where(ROW, D['NLU'], np.nan)).ffill().shift(1).to_numpy()
    LD_prev = pd.DataFrame(np.where(ROW, D['NLD'], np.nan)).ffill().shift(1).to_numpy()
    age = tt - D['FIRST'][None, :] + 1
    D.update(P=P, alive=alive, NTR20=ntr, U20=usum, LU_prev=LU_prev, LD_prev=LD_prev, AGE=age)
    return D


def load_rate(IDX, path=RATE_FILE):
    """第一銀行一年期定存機動利率（年率 %，月）。民國年月 yyyMM → 月份；交易日用當月牌告（牌告利率屬當時公開資訊）；缺月往前帶。
    每個交易日的現金報酬＝(1＋年率)^(1/245)−1。"""
    a = pd.read_csv(path)
    a = a[a['銀行'] == '第一銀行'][['年月', '定存利率-一年期-機動']].dropna()
    ym = a['年月'].astype(int)
    per = pd.PeriodIndex([pd.Period(year=int(x // 100) + 1911, month=int(x % 100), freq='M') for x in ym])
    s = pd.Series(a['定存利率-一年期-機動'].to_numpy(dtype=float), index=per).sort_index()
    mp = pd.PeriodIndex(IDX, freq='M')
    r = s.reindex(s.index.union(mp.unique())).sort_index().ffill().reindex(mp).to_numpy() / 100.0
    return (1 + r) ** (1 / ANN) - 1


def load_e50(IDX):
    s = pd.read_csv(E50_SPLICED, parse_dates=['date']).set_index('date')['adj'].sort_index()
    return s.reindex(IDX.union(s.index)).ffill().reindex(IDX).to_numpy()


def load_surge(IDX):
    b = pd.read_csv(SURGE_BASE, parse_dates=['date']).set_index('date')['navC']
    return b.reindex(IDX)


def load_real():
    d = read_cb_raw()
    D = finish_panel(build_panel(d))
    D['RATE'] = load_rate(D['IDX'])
    D['E50C'] = load_e50(D['IDX'])
    return D


# ================================================================ 合成資料（乾跑專用；不讀任何真實價格）
def make_synth(seed=7, M=90, start='2006-12-29', end='2026-10-22'):
    rng = np.random.default_rng(seed)
    IDX = pd.bdate_range(start, end)
    T = len(IDX)
    rows = []
    for k in range(M):
        f = int(rng.integers(0, T - 300)); L = int(rng.integers(150, 900)); l = min(f + L, T + 50)
        p = float(rng.uniform(92, 112)); ptrade = float(rng.uniform(0.3, 0.95)); scale = float(rng.uniform(3, 80))
        cid = f'{1000 + k // 2:04d}{k % 2 + 1}'
        for t in range(f, min(l, T)):
            p = max(30.0, p * math.exp(rng.normal(0.0002, 0.012)))
            if rng.random() < 0.003:
                p *= float(rng.uniform(0.7, 1.3))
            tr = rng.random() < ptrade
            if tr:
                o = round(p * math.exp(rng.normal(0, 0.004)), 2); c = round(p, 2); u = float(rng.poisson(scale)) + 1
            else:
                o = c = np.nan; u = np.nan
            rows.append((IDX[t], cid, c, o, u, p, p * 1.1, p * 0.9))
    # 代號重複使用：第 0 檔的代號在很久之後再出現一次
    d = pd.DataFrame(rows, columns=['date', 'cb_id', 'close', 'open', 'units', 'next_ref', 'next_limit_up', 'next_limit_down'])
    D = finish_panel(build_panel(d, end=pd.Timestamp(end)))
    TT = len(D['IDX'])
    D['RATE'] = np.full(TT, (1 + 0.012) ** (1 / ANN) - 1)
    D['E50C'] = 50 * np.exp(np.cumsum(rng.normal(0.0004, 0.012, TT)))
    D['synthetic'] = True
    return D


def synth_surge(IDX, seed=11):
    rng = np.random.default_rng(seed)
    return pd.Series(1e6 * np.exp(np.cumsum(rng.normal(0.0008, 0.015, len(IDX)))), index=IDX)


# ================================================================ 訊號
def signal(D, U_hi, ban=None):
    """訊號日 t 盤後：當日有成交、生命段第 AGE_MIN 列以後、近 20 日有成交日 ≥ 8 且成交單位合計 ≥ 100、P_LO ≤ 收盤 ≤ U_hi。
    排序：收盤由低到高；同價依近 20 日成交單位多者優先；再依生命段序號。"""
    C = D['C']
    with np.errstate(invalid='ignore'):
        sig = D['TR'] & (D['AGE'] >= AGE_MIN) & (D['NTR20'] >= LIQ_DAYS) & (D['U20'] >= LIQ_UNITS) & (C >= P_LO - 1e-9) & (C <= U_hi + 1e-9)
    if ban is not None:
        sig = sig & ~ban
    return sig


# ================================================================ 引擎
def simulate_cb(D, U_hi, TP, capital=CAPITAL, cost='strict', slots=SLOTS, cap_frac=CAP_FRAC, idle_rate=True, settle_mult=1.0,
                ban=None, t_start=None, t_end=None):
    """日頻可執行模擬（PREREG 第六節）。
    開盤：(1) 已過生命段最後一列的持有部位以最後估值價結清（扣賣出成本，再乘 settle_mult）；(2) 有出場旗標且當日有成交、開盤 > 前一列跌停價的部位賣出，
          單日 ≤ 當日成交單位×20%，賣不完延後；(3) 依前一日訊號排序買進：當日有成交、開盤 < 前一列漲停價；每檔目標＝開盤淨值÷slots；
          單位＝無條件捨去，且 ≤ 當日成交單位×20%；不足 1 單位不買；持有中或當日賣出者不買。
    收盤：現金計一日定存利息（idle_rate=False 時 0）；以估值價 P 估值；有成交且收盤 ≥ TP → 出場旗標 'tp'；有成交且收盤 < STOP_PX → 'stop'。"""
    cm = COSTS[cost]
    fee, minfee, tax, xs = FEE * cm, MINFEE * cm, TAX_CB * cm, XSLIP_CB * cm
    IDX = D['IDX']; T = t_end if t_end is not None else len(IDX)
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left')) if t_start is None else t_start
    O, C, P, U, TR = D['O'], D['C'], D['P'], D['U'], D['TR']
    LUp, LDp, LAST = D['LU_prev'], D['LD_prev'], D['LAST']
    RATE = D['RATE']
    sig = signal(D, U_hi, ban)
    rank_px = np.where(sig, C, np.inf)
    cash = float(capital); pos = {}
    nav = np.full(T, np.nan); nav[t0] = capital
    invested = np.zeros(T)
    log = []
    st = dict(n_sig=0, n_buy=0, n_buy_partial=0, blk_noopen=0, blk_limup=0, blk_unit=0, blk_cap0=0, blk_nocash=0, noslot=0,
              sell_defer_notrade=0, sell_defer_limdn=0, sell_partial_cap=0, n_settle=0, buy_val=0.0, sell_val=0.0, fee=0.0, tax=0.0,
              slip=0.0, interest=0.0, npos_sum=0, invfrac_sum=0.0)

    def sell_costs(gross):
        f = max(minfee, gross * fee) if fee > 0 else 0.0
        return f, gross * tax

    for t in range(t0 + 1, T):
        sold = set()
        # ---- 開盤 (1)：下櫃結清
        for j in list(pos):
            p = pos[j]
            if t > LAST[j]:
                px = p['last_px']
                sl = 0.5 * cm * float(cb_tick(px)) / px + xs
                gross = p['units'] * px * UNIT_FACE * (1 - sl)
                f, tx = sell_costs(gross)
                net = max(gross - f - tx, 0.0) * settle_mult
                cash += net
                st['n_settle'] += 1; st['sell_val'] += p['units'] * px * UNIT_FACE; st['fee'] += f; st['tax'] += tx
                st['slip'] += p['units'] * px * UNIT_FACE * sl
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'] + net, 'settle', p['units0'], p['ent_px'], px))
                del pos[j]; sold.add(j)
        # ---- 開盤 (2)：賣出
        for j in list(pos):
            p = pos[j]
            if not p['flag']:
                continue
            if not TR[t, j]:
                st['sell_defer_notrade'] += 1; continue
            o = O[t, j]
            if np.isfinite(LDp[t, j]) and o <= LDp[t, j] + 1e-9:
                st['sell_defer_limdn'] += 1; continue
            q = min(p['units'], int(math.floor(cap_frac * U[t, j] + 1e-9)))
            if q <= 0:
                st['sell_defer_notrade'] += 1; continue
            if q < p['units']:
                st['sell_partial_cap'] += 1
            sl = 0.5 * cm * float(cb_tick(o)) / o + xs
            gross = q * o * UNIT_FACE * (1 - sl)
            f, tx = sell_costs(gross)
            net = max(gross - f - tx, 0.0)
            cash += net; sold.add(j)
            st['sell_val'] += q * o * UNIT_FACE; st['fee'] += f; st['tax'] += tx; st['slip'] += q * o * UNIT_FACE * sl
            p['units'] -= q; p['proc'] += net; p['sold_amt'] += q * o
            if p['units'] == 0:
                log.append((j, p['sig'], p['e'], t, p['cost'], p['proc'], p['why'], p['units0'], p['ent_px'], p['sold_amt'] / p['units0']))
                del pos[j]
        # ---- 開盤 (3)：買進（前一日訊號）
        cand = np.flatnonzero(sig[t - 1]) if t - 1 >= 0 else []
        if len(cand):
            cand = [j for j in cand if j not in pos and j not in sold]
            st['n_sig'] += len(cand)
            if cand:
                order = sorted(cand, key=lambda j: (rank_px[t - 1, j], -D['U20'][t - 1, j], j))
                eq = cash + sum(p['units'] * (O[t, k] if TR[t, k] else p['last_px']) * UNIT_FACE for k, p in pos.items())
                target = eq / slots
                free = slots - len(pos)
                for j in order:
                    if free <= 0:
                        st['noslot'] += 1; continue
                    if not TR[t, j]:
                        st['blk_noopen'] += 1; continue
                    o = O[t, j]
                    if np.isfinite(LUp[t, j]) and o >= LUp[t, j] - 1e-9:
                        st['blk_limup'] += 1; continue
                    sl = 0.5 * cm * float(cb_tick(o)) / o + xs
                    px = o * (1 + sl)
                    budget = min(target, cash)
                    q = int(budget / (px * UNIT_FACE * (1 + fee)))
                    qcap = int(math.floor(cap_frac * U[t, j] + 1e-9))
                    if qcap <= 0:
                        st['blk_cap0'] += 1; continue
                    if q <= 0:
                        st['blk_unit' if budget >= 0.5 * target else 'blk_nocash'] += 1; continue
                    if q > qcap:
                        q = qcap; st['n_buy_partial'] += 1
                    f = max(minfee, q * px * UNIT_FACE * fee) if fee > 0 else 0.0
                    cst = q * px * UNIT_FACE + f
                    if cst > cash + 1e-6:
                        st['blk_nocash'] += 1; continue
                    cash -= cst
                    st['buy_val'] += q * o * UNIT_FACE; st['fee'] += f; st['slip'] += q * o * UNIT_FACE * sl; st['n_buy'] += 1
                    pos[j] = dict(units=q, units0=q, e=t, sig=t - 1, cost=cst, flag=False, why='', proc=0.0, ent_px=o, last_px=o, sold_amt=0.0)
                    free -= 1
        # ---- 收盤：現金利息、估值
        if idle_rate:
            it = cash * RATE[t]; cash += it; st['interest'] += it
        tot = 0.0
        for j, p in pos.items():
            if TR[t, j]:
                p['last_px'] = C[t, j]
            tot += p['units'] * p['last_px'] * UNIT_FACE
        nav[t] = cash + tot
        invested[t] = tot / nav[t] if nav[t] > 0 else 0.0
        st['npos_sum'] += len(pos); st['invfrac_sum'] += invested[t]
        # ---- 盤後：出場旗標（只看當日有成交的收盤）
        for j, p in pos.items():
            if p['flag'] or not TR[t, j]:
                continue
            c = C[t, j]
            if TP is not None and c >= TP - 1e-9:
                p['flag'] = True; p['why'] = 'tp'
            elif c < STOP_PX - 1e-9:
                p['flag'] = True; p['why'] = 'stop'
    for j, p in pos.items():
        log.append((j, p['sig'], p['e'], T - 1, p['cost'], p['proc'] + p['units'] * p['last_px'] * UNIT_FACE, 'open_end', p['units0'], p['ent_px'], p['last_px']))
    navs = pd.Series(nav[t0:T], index=IDX[t0:T])
    lg = pd.DataFrame(log, columns=['j', 'sig_t', 'ent_t', 'exit_t', 'cost', 'proceeds', 'why', 'units', 'ent_px', 'exit_px'])
    if len(lg):
        lg['code'] = D['LIFE_ID'][lg['j'].to_numpy()]
        lg['ret'] = lg['proceeds'] / lg['cost'] - 1; lg['pnl'] = lg['proceeds'] - lg['cost']
        lg['sig_date'] = IDX[lg['sig_t'].to_numpy()]; lg['ent_date'] = IDX[lg['ent_t'].to_numpy()]; lg['exit_date'] = IDX[lg['exit_t'].to_numpy()]
        lg['hold_days'] = lg['exit_t'] - lg['ent_t']
    nd = T - 1 - t0
    st['avg_npos'] = st.pop('npos_sum') / nd; st['avg_invested'] = st.pop('invfrac_sum') / nd
    return navs, lg, st, pd.Series(invested[t0:T], index=IDX[t0:T])


# ================================================================ 比較基準與描述性指數
def bench_mix(D, w=BENCH_W_E50, capital=CAPITAL, t_start=None):
    """30% 0050 含息＋70% 定存（同 RATE），每月第一個交易日收盤再平衡回 30/70；不扣成本。"""
    IDX = D['IDX']
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left')) if t_start is None else t_start
    E = D['E50C']; R = D['RATE']
    ve, vc = capital * w, capital * (1 - w)
    out = np.full(len(IDX), np.nan); out[t0] = capital
    mon = IDX.to_period('M')
    for t in range(t0 + 1, len(IDX)):
        ve *= E[t] / E[t - 1]; vc *= 1 + R[t]
        v = ve + vc; out[t] = v
        if mon[t] != mon[t - 1]:
            ve, vc = v * w, v * (1 - w)
    return pd.Series(out[t0:], index=IDX[t0:])


def cash_nav(D, capital=CAPITAL, t_start=None):
    IDX = D['IDX']
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left')) if t_start is None else t_start
    r = D['RATE'][t0 + 1:]
    return pd.Series(capital * np.r_[1.0, np.cumprod(1 + r)], index=IDX[t0:])


def e50_nav(D, capital=CAPITAL, t_start=None):
    IDX = D['IDX']
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left')) if t_start is None else t_start
    e = D['E50C'][t0:]
    return pd.Series(capital * e / e[0], index=IDX[t0:])


def cb_ew_index(D, capital=CAPITAL, t_start=None):
    """CB 市場等權指數（描述用、不扣成本、不可交易）：每日對「前一日與當日都在生命段內且估值價有值」的債，取估值價日報酬的等權平均。"""
    IDX = D['IDX']
    t0 = int(np.searchsorted(IDX.values, np.datetime64(T_START), side='left')) if t_start is None else t_start
    P = D['P']
    with np.errstate(invalid='ignore', divide='ignore'):
        r = P[1:] / P[:-1] - 1
    ok = np.isfinite(r)
    m = np.where(ok.sum(1) > 0, np.nansum(np.where(ok, r, 0), 1) / np.maximum(ok.sum(1), 1), 0.0)
    m = np.r_[0.0, m]
    return pd.Series(capital * np.cumprod(1 + m[t0:]) / (1 + m[t0]), index=IDX[t0:])


# ================================================================ 成績單（口徑沿用 swinglib）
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
                dd_trough=str(tr.date()), sharpe=sh, vol=sd * math.sqrt(ANN), skew=sk, kurt=ku,
                dsr=LB.dsr(sh, n, n_trials, sk, ku) if np.isfinite(sh) else float('nan'), n_trials=int(n_trials))


def bears(nav):
    nav = pd.Series(nav).dropna().astype(float); o = {}
    for k, w in BEARS.items():
        if w is None or nav.index[0] > pd.Timestamp(w[0]):
            o[k] = None; continue
        s = nav.loc[:w[1]]
        pre = s.loc[:pd.Timestamp(w[0]) - pd.Timedelta(days=1)]
        s = s.loc[w[0]:]
        if len(pre):
            s = pd.concat([pre.iloc[-1:], s])
        dd = s / s.cummax() - 1
        o[k] = dict(mdd=float(dd.min()), seg_ret=float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def yearly(nav):
    nav = pd.Series(nav).dropna().astype(float); ye = nav.groupby(nav.index.year).last(); prev = nav.iloc[0]; out = {}
    for y, v in ye.items():
        out[int(y)] = float(v / prev - 1); prev = v
    return out


def trade_stats(lg, a, b):
    """以進場日落在 [a 月, b 月] 的交易統計（含期末未平倉，以最後估值）。"""
    if lg is None or not len(lg):
        return dict(n=0)
    x = lg[(lg['ent_date'] >= pd.Period(a, 'M').to_timestamp()) & (lg['ent_date'] <= pd.Period(b, 'M').to_timestamp(how='end'))]
    if not len(x):
        return dict(n=0)
    pn = x['pnl'].sort_values(ascending=False)
    tot = float(x['pnl'].sum()); top10 = float(pn.iloc[:10].sum())
    rr = x['ret'].sort_values(ascending=False); rtot = float(x['ret'].sum()); rtop = float(rr.iloc[:10].sum())
    return dict(n=int(len(x)), n_closed=int((x['why'] != 'open_end').sum()), win_rate=float((x['ret'] > 0).mean()), mean_ret=float(x['ret'].mean()),
                median_ret=float(x['ret'].median()), avg_hold_days=float(x['hold_days'].mean()), median_hold_days=float(x['hold_days'].median()),
                total_pnl=tot, top10_pnl=top10, top10_share=(top10 / tot) if tot > 0 else float('nan'), why=x['why'].value_counts().to_dict(),
                ret_sum=rtot, top10_ret_sum=rtop, top10_share_ret=(rtop / rtot) if rtot > 0 else float('nan'))
