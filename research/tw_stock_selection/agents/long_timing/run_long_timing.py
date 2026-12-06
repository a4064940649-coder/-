#!/usr/bin/env python3
"""LONG-TIMING：timing_daily＋timing_switch（加權指數均線擇時開關）合成一題，疊在 SURGE 長期基底 V_BRIDGE（long_base_v3）上，2008-01～2026-10。
用法：python3 -I -B run_long_timing.py --dry   乾跑：只做結構檢查（不載入面板、不算任何真實報酬／切換次數）
      python3 -I -B run_long_timing.py         正式：只跑一次（results.json 已存在就拒跑；啟動時核對 PREREG.txt 與本檔 sha256）
規格、判定見 PREREG.txt。只讀 import longtool／longlib，不改任何既有檔；只寫本資料夾。"""
import sys, json, time, hashlib, gc, math, resource
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
DRY = '--dry' in sys.argv
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
assert sha(HERE / 'PREREG.txt') == (HERE / 'PREREG.sha256').read_text().split()[0], 'PREREG.txt 與登記的 sha256 不符'
_code = dict(l.split()[::-1] for l in (HERE / 'CODE.sha256').read_text().splitlines() if l.strip())
assert _code.get('run_long_timing.py') == sha(Path(__file__)), '程式與 CODE.sha256 不符'
if not DRY:
    assert not (HERE / 'results.json').exists(), 'results.json 已存在：本題正式 run 只跑一次'
rss_mb = lambda: round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)
t_start = time.time()

sys.path.insert(0, str(AG / 'long_base_v3'))
import longlib as LB                                           # noqa: E402

N_LEDGER, N_CELLS = 4375, 7
N_TRIALS = N_LEDGER + N_CELLS                                  # 4,382（PREREG 第八節）
_last = (AG / 'data_monitor' / 'trial_ledger.csv').read_text().strip().splitlines()[-1].split(',')
print('trial_ledger 最後一列：', _last[:3], '→ 本題 N＝', N_TRIALS)
if int(_last[2]) != N_LEDGER:
    print(f'  注意：ledger 最後一列累計 {_last[2]} ≠ PREREG 寫的 {N_LEDGER}（PREREG 以寫檔當下為準；記錄、不停）')

SEL = ['M_MA200', 'D_MA200', 'D_MA200B', 'M_F10', 'D_MA120']   # 選格候選（CASH）
DESC = ['M_MA200_E50', 'M_MA200_SAT']                          # 描述格
CELLS = SEL + DESC
SIG_OF = {'M_MA200': 'S1', 'D_MA200': 'S2', 'D_MA200B': 'S3', 'M_F10': 'S4', 'D_MA120': 'S5', 'M_MA200_E50': 'S1', 'M_MA200_SAT': 'S1'}
KIND_OF = {c: 'CASH' for c in SEL}; KIND_OF.update({'M_MA200_E50': 'E50', 'M_MA200_SAT': 'SAT'})
E50_OPEN_FROM = pd.Timestamp('2015-01-05')

# ---------------------------------------------------------------- 切換成本（PREREG 第四節）
FEE, TAX, TAX_ETF = 0.000399, 0.003, 0.001
SLIP_STK, SLIP_ETF = 0.004, 0.0005
C_STK_SELL, C_STK_BUY = FEE + TAX + SLIP_STK, FEE + SLIP_STK          # 0.7399%、0.4399%
C_ETF_SELL, C_ETF_BUY = FEE + TAX_ETF + SLIP_ETF, FEE + SLIP_ETF      # 0.1899%、0.0899%
C_ETF_AVG = (C_ETF_SELL + C_ETF_BUY) / 2

# ---------------------------------------------------------------- 加權指數與訊號
TX_FILE = AG / 'integrate_o6' / 'data' / 'taiex_twii.csv'
base_v3 = LB.load_base('v3', 'strict')
BIDX = base_v3.index
tx_raw = pd.read_csv(TX_FILE, parse_dates=['date']).set_index('date')['close'].sort_index()
drop = tx_raw.index[(tx_raw.index >= BIDX[0]) & ~tx_raw.index.isin(BIDX)]
tx = tx_raw.drop(drop)
print(f'TAIEX {TX_FILE.name} sha256 {sha(TX_FILE)[:12]}…：{len(tx_raw)} 列 {tx_raw.index[0].date()}～{tx_raw.index[-1].date()}；刪掉 2008 起不在基底日曆的 {[str(d.date()) for d in drop]}')
assert (BIDX.isin(tx.index)).all(), '基底有 TAIEX 沒有的交易日'
assert tx.index.is_monotonic_increasing and not tx.index.duplicated().any() and np.isfinite(tx.values).all()

TXD = tx.index
ma200 = tx.rolling(200, min_periods=200).mean()
ma120 = tx.rolling(120, min_periods=120).mean()


def signals():
    """回傳 dict：S1～S5 → pd.Series(bool, index＝TAIEX 日)，True＝on（持有策略）。只用 ≤ t 的收盤。"""
    c = tx.values; m2 = ma200.values; m1 = ma120.values
    ok2 = np.isfinite(m2)
    # S2 日頻 MA200；S5 日頻 MA120（均線缺值的 1999 年暖機期視為 on，2008 起全部有值，K4 檢查）
    s2 = np.where(ok2, c >= m2, True)
    s5 = np.where(np.isfinite(m1), c >= m1, True)
    # S1：每月第一個日期 ≥ 11 的 TAIEX 交易日檢查
    ym = TXD.year * 100 + TXD.month
    chk = np.zeros(len(TXD), bool)
    df = pd.DataFrame({'ym': ym, 'd': TXD.day, 'i': np.arange(len(TXD))})
    first11 = df[df.d >= 11].groupby('ym')['i'].min().values
    chk[first11] = True
    s1 = np.ones(len(TXD), bool); cur = True
    for i in range(len(TXD)):
        if chk[i] and ok2[i]:
            cur = bool(c[i] >= m2[i])
        s1[i] = cur
    # S3：2% 緩衝帶，從 MA200 第一次有值那天起算（起始＝收盤 ≥ MA200）
    s3 = np.ones(len(TXD), bool); cur = None
    for i in range(len(TXD)):
        if not ok2[i]:
            s3[i] = True; continue
        if cur is None:
            cur = bool(c[i] >= m2[i])
        elif cur and c[i] < m2[i] * 0.98:
            cur = False
        elif (not cur) and c[i] > m2[i] * 1.02:
            cur = True
        s3[i] = cur
    # S4：Faber 10 個月——月底收盤 < 最近 10 個月底收盤平均（含當月）→ off，次月沿用
    me = df.groupby('ym')['i'].max().values
    mec = pd.Series(c[me]); mavg = mec.rolling(10, min_periods=10).mean().values
    s4 = np.ones(len(TXD), bool); cur = True; mpos = {int(i): k for k, i in enumerate(me)}
    for i in range(len(TXD)):
        if i in mpos and np.isfinite(mavg[mpos[i]]):
            cur = bool(c[i] >= mavg[mpos[i]])
        s4[i] = cur
    out = {k: pd.Series(v, index=TXD) for k, v in dict(S1=s1, S2=s2, S3=s3, S4=s4, S5=s5).items()}
    meta = dict(n_check_S1=int(chk.sum()), n_monthend_S4=int(len(me)), chk_idx=first11, me_idx=me, mavg=mavg)
    return out, meta


SIG, SMETA = signals()
# K4：2008 起均線都有值；每月恰一個 S1 檢查日、一個月底
k4 = dict(ma200_nan_2008=int(np.isnan(ma200[ma200.index >= BIDX[0]]).sum()), ma120_nan_2008=int(np.isnan(ma120[ma120.index >= BIDX[0]]).sum()))
_ymc = pd.Series(TXD[SMETA['chk_idx']]).dt.to_period('M')
_ymm = pd.Series(TXD[SMETA['me_idx']]).dt.to_period('M')
_allm = pd.Series(TXD).dt.to_period('M').unique()
k4['one_check_per_month'] = bool(_ymc.is_unique and set(_ymc) == set(_allm))
k4['one_monthend_per_month'] = bool(_ymm.is_unique and set(_ymm) == set(_allm))
_mavg_first = [str(TXD[i].date()) for i, v in zip(SMETA['me_idx'], SMETA['mavg']) if np.isfinite(v)][0]
k4['faber_first_valid_monthend'] = _mavg_first
k4['pass'] = bool(k4['ma200_nan_2008'] == 0 and k4['ma120_nan_2008'] == 0 and k4['one_check_per_month'] and k4['one_monthend_per_month'] and _mavg_first < '2008-01-01')
print('K4 訊號結構：', k4)
assert k4['pass'], 'K4 不過'


def target_on(idx, s, mode='main'):
    """基底第 i 天（收盤成交）的目標狀態。main：最後一個嚴格早於第 i 天的 TAIEX 日；ideal：≤ 第 i 天（t 日收盤成交）。"""
    side = 'left' if mode == 'main' else 'right'
    pos = np.searchsorted(TXD.values, idx.values, side=side) - 1
    assert (pos >= 0).all()
    return s.values[pos].astype(bool)


# ---------------------------------------------------------------- 帳戶（疊加）
def overlay(b, tgt, kind, cm=1.0, cash_rate=0.0, exec_mode='close'):
    """b：基底 DataFrame（navC、stockfrac、e50C，open 版另需 navO、e50O）；tgt：每天收盤成交的目標狀態（bool 陣列，長度＝len(b)）。
    回傳 (nav Series, events list)。on 日＝基底報酬；off 日＝CASH 現金／E50 0050／SAT 現金袋＋0050 袋。成本在成交時從帳戶扣。"""
    navC = b['navC'].to_numpy(float); e50 = b['e50C'].to_numpy(float)
    sf = np.nan_to_num(b['stockfrac'].to_numpy(float), nan=0.0)
    n = len(b); idx = b.index
    days = np.r_[0, np.diff(idx.values).astype('timedelta64[D]').astype(float)]
    rc = (1 + cash_rate) ** (days / 365.25) - 1
    use_open = exec_mode == 'open'
    if use_open:
        navO = b['navO'].to_numpy(float); e50O = b['e50O'].to_numpy(float)
        open_ok = idx >= E50_OPEN_FROM
    tgt = np.asarray(tgt, bool); assert len(tgt) == n
    nav = np.empty(n); state = bool(tgt[0]); V = navC[0]; nav[0] = V
    kf = 1.0                                                   # on 時 V＝kf×navC（恆開時 kf＝1，與基底逐位相同）
    cashp, e50p = V * sf[0], V * (1 - sf[0])                   # SAT 兩袋（只在 off 時使用）；起始 off：現金 sf、0050 1−sf
    ev = []

    def cost_exit(s):
        if kind == 'CASH':
            return cm * (s * C_STK_SELL + (1 - s) * C_ETF_SELL)
        if kind == 'E50':
            return cm * s * (C_STK_SELL + C_ETF_BUY)
        return cm * s * C_STK_SELL                                 # SAT

    def cost_entry(s, w50=None):
        if kind == 'CASH':
            return cm * (s * C_STK_BUY + (1 - s) * C_ETF_BUY)
        if kind == 'E50':
            return cm * s * (C_ETF_SELL + C_STK_BUY)
        return cm * (s * C_STK_BUY + abs(w50 - (1 - s)) * C_ETF_AVG)  # SAT

    def off_growth(i, a, bb):
        """off 狀態從價格 a 期到 bb 期（以 0050 比值 e50 ratio＝bb/a、現金 rc）"""
        nonlocal V, cashp, e50p
        if kind == 'CASH':
            V *= (1 + rc_cur)
        elif kind == 'E50':
            V *= bb / a
        else:
            cashp *= (1 + rc_cur); e50p *= bb / a; V = cashp + e50p

    def do_switch(i, s_now):
        nonlocal V, state, cashp, e50p
        if state:                                                  # on → off
            c = cost_exit(s_now); V *= (1 - c)
            if kind == 'SAT':
                cashp, e50p = V * s_now, V * (1 - s_now)
            ev.append(dict(i=i, date=str(idx[i].date()), dir='exit', cost=c, sf=float(s_now)))
        else:                                                      # off → on
            w50 = e50p / V if kind == 'SAT' and V > 0 else None
            c = cost_entry(s_now, w50); V *= (1 - c)
            ev.append(dict(i=i, date=str(idx[i].date()), dir='entry', cost=c, sf=float(s_now)))
        state = not state

    for i in range(1, n):
        rc_cur = rc[i]
        if use_open and open_ok[i] and tgt[i] != state:
            # 開盤成交：前一日收盤→今日開盤用舊部位，開盤扣成本並切換（sf 用前一日收盤），開盤→收盤用新部位
            if state:
                V = kf * navO[i]
            else:
                rc_cur = 0.0; off_growth(i, e50[i - 1], e50O[i])
            do_switch(i, sf[i - 1])
            if state:
                kf = V / navO[i]; V = kf * navC[i]
            else:
                rc_cur = rc[i]
                off_growth(i, e50O[i], e50[i])
            nav[i] = V; continue
        if state:
            V = kf * navC[i]
        else:
            off_growth(i, e50[i - 1], e50[i])
        if tgt[i] != state:                                        # 收盤成交（開盤版在 2015-01-05 前也走這裡）
            do_switch(i, sf[i])
            if state:
                kf = V / navC[i]
        nav[i] = V
    return pd.Series(nav, index=idx), ev


def episodes(ev, b, last_i):
    """off 段：出場成交日→回場成交日（未回場的到期末）。基底在段內報酬＝錯過（正）或避開（負）。"""
    navC = b['navC'].to_numpy(float); out = []; cur = None
    for e in ev:
        if e['dir'] == 'exit':
            cur = e
        elif cur is not None:
            out.append(dict(start=cur['date'], end=e['date'], days=int(e['i'] - cur['i']), base_ret=float(navC[e['i']] / navC[cur['i']] - 1),
                            cost=float(cur['cost'] + e['cost'])))
            cur = None
    if cur is not None:
        out.append(dict(start=cur['date'], end=None, days=int(last_i - cur['i']), base_ret=float(navC[last_i] / navC[cur['i']] - 1), cost=float(cur['cost'])))
    return out


def ep_summary(eps):
    short = [e for e in eps if e['days'] <= 20]
    return dict(n_off_episodes=len(eps), n_short_le20=len(short),
                short_cost_sum_pct=100 * sum(e['cost'] for e in short), short_base_ret_sum_pct=100 * sum(e['base_ret'] for e in short),
                all_cost_sum_pct=100 * sum(e['cost'] for e in eps),
                pos_sum_pct=100 * sum(e['base_ret'] for e in eps if e['base_ret'] > 0), neg_sum_pct=100 * sum(e['base_ret'] for e in eps if e['base_ret'] <= 0))


def underwater(nav, thr=0.15):
    s = nav.to_numpy(float); idx = nav.index; out = []; pk = 0; i = 1
    while i < len(s):
        if s[i] >= s[pk]:
            pk = i; i += 1; continue
        j = i; tr = i
        while j < len(s) and s[j] < s[pk]:
            if s[j] < s[tr]:
                tr = j
            j += 1
        depth = s[tr] / s[pk] - 1
        if depth <= -thr:
            out.append(dict(peak=str(idx[pk].date()), trough=str(idx[tr].date()), recovered=(str(idx[j].date()) if j < len(s) else None), depth=float(depth),
                            days_to_recover=(int(j - pk) if j < len(s) else None)))
        pk = j if j < len(s) else pk; i = j + 1 if j < len(s) else j
    return out


def monthly_mdd(nav):
    m = nav.groupby([nav.index.year, nav.index.month]).last()
    m = pd.concat([pd.Series([nav.iloc[0]]), m.reset_index(drop=True)])
    return float((m / m.cummax() - 1).min())


# ================================================================ 乾跑：結構檢查
if DRY:
    print('== 乾跑（結構檢查）==')
    for v, c in (('v3', 'strict'), ('v3', 'x2'), ('v2', 'strict')):
        bb = LB.load_base(v, c)
        print(f'  基底 {v}/{c}：{len(bb)} 列 {bb.index[0].date()}～{bb.index[-1].date()}，欄 {list(bb.columns)}；navC 缺值 {int(bb.navC.isna().sum())}、stockfrac 缺值 {int(bb.stockfrac.isna().sum())}')
        assert bb.index.equals(BIDX)
    for k in SIG:
        tg = target_on(BIDX, SIG[k]); print(f'  {k}：目標陣列長度 {len(tg)}、dtype {tg.dtype}（不印狀態內容）')
    # 合成淨值上的恆開驗收與機制測試（不是真實資料）
    rng = np.random.default_rng(20261206)
    syn = pd.DataFrame(index=BIDX)
    syn['navC'] = 1e6 * np.cumprod(1 + rng.normal(0.0005, 0.01, len(BIDX))); syn['navO'] = syn['navC'].shift(1) * (1 + rng.normal(0, 0.003, len(BIDX)))
    syn['stockfrac'] = rng.uniform(0.3, 0.7, len(BIDX)); syn['e50C'] = 50 * np.cumprod(1 + rng.normal(0.0003, 0.01, len(BIDX)))
    syn['e50O'] = syn['e50C'].shift(1).bfill()
    for kind in ('CASH', 'E50', 'SAT'):
        for em in ('close', 'open'):
            nv, ev = overlay(syn, np.ones(len(BIDX), bool), kind, exec_mode=em)
            d = float(np.max(np.abs(nv.values / syn.navC.values - 1)))
            rt = rng.random(len(BIDX)) < 0.02; tg = np.cumsum(rt) % 2 == 0
            nv2, ev2 = overlay(syn, tg, kind, exec_mode=em)
            nchg = int((tg[1:] != tg[:-1]).sum())
            print(f'  合成 {kind}/{em}：恆開最大相對差 {d:.1e}；隨機開關 切換 {len(ev2)}（目標變化 {nchg}）、淨值全正 {bool((nv2 > 0).all())}')
            assert d < 1e-12 and len(ev2) == nchg and (nv2 > 0).all()
    print(f'  峰值記憶體 {rss_mb()}MB；乾跑結束（{time.time() - t_start:.1f} 秒）。沒有載入面板、沒有算任何真實報酬。')
    print('  以下乾跑用「合成基底＋隨機開關」走完整個正式流程（驗證程式不當掉；輸出寫 scratchpad，不寫本資料夾）')

# ================================================================ 正式（乾跑時換成合成基底）
COLS = ['navC', 'navO', 'stockfrac', 'e50C', 'e50O', 'exec_day', 'sig_day']
acc = {}
OUT = HERE if not DRY else Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/long_timing_dry')
OUT.mkdir(parents=True, exist_ok=True)


def eq_cents(a, b):
    return int((np.round(np.asarray(a, float), 2) != np.round(np.asarray(b, float), 2)).sum())


plab = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
if not DRY:
    sys.path.insert(0, str(AG / 'long_tool'))
    import longtool as T                                           # noqa: E402
    T.COSTS['strict_x125'] = dict(cmult=1.25, xslip=0.003, oddx=0.0)   # 記憶體內加鍵（LONG-S72 先例），不改檔
    T.COST_KEYS['x125'] = 'strict_x125'
    P, U = T.panel()
    assert str(P.IDX[P.t0].date()) == '2008-01-02'
    SHIFTS, CAPS = T.K.SHIFTS, T.K.CAPS


    def base_run(**kw):
        r = T.run(**kw)
        d = r.daily[COLS].copy(); d.index = pd.DatetimeIndex(d.index)
        d = d.loc[BIDX[0]:]
        hw = dict(r.hook_warning_counts); del r; gc.collect()
        return d, hw


    # K0：無掛勾 run＝long_base_v3 檔
    K0 = {}
    B = {}
    for key, kw, (v, c) in (('v3_strict', dict(), ('v3', 'strict')), ('v3_x2', dict(cost='x2'), ('v3', 'x2')), ('v2_strict', dict(version='v2'), ('v2', 'strict'))):
        d, hw = base_run(**kw); f = LB.load_base(v, c)
        assert d.index.equals(f.index)
        rel = {'e50C': float(np.max(np.abs(d['e50C'].to_numpy(float) / f['e50C'].to_numpy(float) - 1)))}
        sfm = np.isfinite(f.stockfrac.to_numpy(float)) & (f.stockfrac.to_numpy(float) != 0)
        rel['stockfrac'] = float(np.max(np.abs(d.stockfrac.to_numpy(float)[sfm] / f.stockfrac.to_numpy(float)[sfm] - 1)))
        K0[key] = dict(navC_cent_diff_days=eq_cents(d.navC, f.navC), rel=rel, hook_warnings=hw)
        B[key] = f                                                 # 主分析用登錄的基底檔
        print('K0', key, K0[key])
        assert K0[key]['navC_cent_diff_days'] == 0 and all(x < 1e-12 for x in rel.values())
    d, hw = base_run(cost='x125'); B['v3_x125'] = d
    K0['v3_x125'] = dict(final=float(d.navC.iloc[-1]), hook_warnings=hw)
    acc['K0'] = K0
    K3 = dict(strict=float(B['v3_strict'].navC.iloc[-1]), x125=float(B['v3_x125'].navC.iloc[-1]), x2=float(B['v3_x2'].navC.iloc[-1]))
    K3['pass'] = bool(K3['x2'] < K3['x125'] < K3['strict']); acc['K3'] = K3; print('K3', K3); assert K3['pass']

    # 20 條路徑基底
    PATHS = [(cap, s) for s in SHIFTS for cap in CAPS]
    BP = {}
    for cap, s in PATHS:
        d, hw = base_run(capital=cap, shift=s); BP[plab(cap, s)] = d
        assert not hw
    s54p = pd.read_csv(AG / 'long_s54' / 'nav_paths_v3.csv.gz', parse_dates=['date']).set_index('date')
    K2 = {lab: eq_cents(BP[lab].navC, s54p[f'NONE|{lab}'].reindex(BIDX)) for lab in BP}
    acc['K2'] = dict(cent_diff_days_by_path=K2, pass_=bool(all(v == 0 for v in K2.values())))
    print('K2 20 條路徑對 S54 NONE：', acc['K2']['pass_'], 'max', max(K2.values()))
    assert acc['K2']['pass_']
    assert eq_cents(BP['100萬|+0'].navC, B['v3_strict'].navC) == 0

    s54m = pd.read_csv(AG / 'long_s54' / 'nav_main.csv.gz', parse_dates=['date']).set_index('date').reindex(BIDX)
    E = pd.Series(np.asarray(P.E50, float), index=pd.DatetimeIndex(P.IDX))
else:
    SHIFTS, CAPS = (0, 1, 2, 3), (6e5, 8e5, 1e6, 1.5e6, 2e6)
    rng = np.random.default_rng(7)
    # 隨機開關取代真實訊號（不算真實切換次數）
    SIG = {k: pd.Series(np.cumsum(rng.random(len(TXD)) < 0.01) % 2 == 0, index=TXD) for k in SIG}

    def synb(seed):
        g = np.random.default_rng(seed); d = pd.DataFrame(index=BIDX)
        d['navC'] = 1e6 * np.cumprod(1 + g.normal(0.0005, 0.01, len(BIDX))); d['navO'] = d['navC'].shift(1) * (1 + g.normal(0, 0.003, len(BIDX)))
        d['stockfrac'] = g.uniform(0.3, 0.7, len(BIDX)); d['e50C'] = 50 * np.cumprod(1 + g.normal(0.0003, 0.01, len(BIDX)))
        d['e50O'] = d['e50C'].shift(1).bfill(); d['exec_day'] = False; d['sig_day'] = (np.arange(len(BIDX)) % 21) == 5
        return d
    B = {'v3_strict': synb(1), 'v3_x2': synb(2), 'v2_strict': synb(3), 'v3_x125': synb(4)}
    BP = {plab(cap, s): synb(100 + i) for i, (cap, s) in enumerate([(c_, s_) for s_ in SHIFTS for c_ in CAPS])}
    BP['100萬|+0'] = B['v3_strict']
    acc['K0'] = acc['K2'] = acc['K3'] = 'dry（合成）'
    s54p = pd.DataFrame({f'{c_}|{l}': synb(500 + j).navC for j, (c_, l) in enumerate([(c_, l) for c_ in ('NONE', 'MA120_CASH', 'MA200_CASH') for l in BP])})
    s54m = pd.DataFrame({'NONE|v3_strict_B2': B['v3_strict'].navC, 'MA120_CASH|v3_strict_B2': synb(901).navC, 'MA200_CASH|v3_strict_B2': synb(902).navC})
    E = pd.Series(50 * np.cumprod(1 + rng.normal(0.0003, 0.01, len(TXD))), index=TXD)

# K1：開關恆開＝基底
ON = np.ones(len(BIDX), bool)
K1 = {}
for kind in ('CASH', 'E50', 'SAT'):
    for key, bb in list(B.items()) + [(f'path_{k}', v) for k, v in BP.items()]:
        for em in (('close', 'open') if key == 'v3_strict' else ('close',)):
            nv, ev = overlay(bb, ON, kind, exec_mode=em)
            r = float(np.max(np.abs(nv.values / bb.navC.values - 1)))
            K1[f'{kind}|{key}|{em}'] = dict(max_rel=r, cent_diff_days=eq_cents(nv, bb.navC), exact_equal=bool((nv.values == bb.navC.values).all()), daily_ret_maxdiff=float(np.max(np.abs(nv.pct_change().values[1:] - bb.navC.pct_change().values[1:]))), n_switch=len(ev))
            assert r < 1e-12 and K1[f'{kind}|{key}|{em}']['cent_diff_days'] == 0 and not ev, (kind, key, em)
acc['K1'] = dict(n_checks=len(K1), all_pass=True, worst_max_rel=max(v['max_rel'] for v in K1.values()), worst_daily_ret_diff=max(v['daily_ret_maxdiff'] for v in K1.values()))
acc['K4'] = k4
print('K1 恆開＝基底：', acc['K1'])
print(f'驗收全過（{time.time() - t_start:.0f} 秒，峰值 {rss_mb()}MB）')

# ---------------------------------------------------------------- 主跑與 20 條路徑
TG = {k: target_on(BIDX, SIG[k], 'main') for k in SIG}
TGI = {k: target_on(BIDX, SIG[k], 'ideal') for k in SIG}


def stats_block(nav, bench=None):
    rep = LB.report(nav, N_TRIALS, bench=bench)
    for nm, (a, b_) in (('2009-01～2018-12', ('2009-01', '2018-12')), ('2009-01～2026-10', ('2009-01', '2026-10'))):
        rep['seg'][nm] = LB.window(nav, a, b_, N_TRIALS)
        if bench is not None:
            rb = LB.window(bench, a, b_, N_TRIALS)
            rep['vs_bench']['seg'][nm] = dict(CAGR_pp=(rep['seg'][nm]['CAGR'] - rb['CAGR']) * 100, maxDD_pp=(rep['seg'][nm]['maxDD'] - rb['maxDD']) * 100,
                                              calmar=rep['seg'][nm]['calmar'] - rb['calmar'])
            rep['bench']['seg'][nm] = rb
    rep['monthly_mdd'] = monthly_mdd(nav)
    rep['underwater_ge15'] = underwater(nav)
    return rep


NAVM = {'BASE': B['v3_strict'].navC.copy()}
MAIN = {}
REP = {'BASE': stats_block(NAVM['BASE'])}
for c in CELLS:
    k = SIG_OF[c]; kind = KIND_OF[c]
    nv, ev = overlay(B['v3_strict'], TG[k], kind)
    nv0, _ = overlay(B['v3_strict'], TG[k], kind, cm=0.0)
    NAVM[c] = nv; NAVM[c + '|zero_cost'] = nv0
    eps = episodes(ev, B['v3_strict'], len(BIDX) - 1)
    tgt = TG[k]
    yrs = (BIDX[-1] - BIDX[0]).days / 365.25
    MAIN[c] = dict(signal=k, kind=kind, n_switch=len(ev), n_exit=sum(e['dir'] == 'exit' for e in ev), off_frac=float(1 - tgt[1:].mean()),
                   switches_per_year=len(ev) / yrs, start_state_on=bool(tgt[0]),
                   cost_drag_pp_full=(LB.window(nv0, '2008-01', '2026-10')['CAGR'] - LB.window(nv, '2008-01', '2026-10')['CAGR']) * 100,
                   cost_drag_pp_train=(LB.window(nv0, '2008-01', '2018-12')['CAGR'] - LB.window(nv, '2008-01', '2018-12')['CAGR']) * 100,
                   cost_drag_pp_valid=(LB.window(nv0, '2019-01', '2026-10')['CAGR'] - LB.window(nv, '2019-01', '2026-10')['CAGR']) * 100,
                   episodes_summary=ep_summary(eps), episodes=eps, events=ev,
                   n_switch_train=sum(e['date'] <= '2018-12-31' for e in ev), n_switch_valid=sum(e['date'] >= '2019-01-01' for e in ev))
    REP[c] = stats_block(nv, NAVM['BASE'])
    print(f'主跑 {c}：切換 {len(ev)}、off {MAIN[c]["off_frac"]:.3f}；訓練 {REP[c]["train_valid"]["訓練_2008-01～2018-12"]["CAGR"]:.4f} 驗證 {REP[c]["train_valid"]["驗證_2019-01～2026-10"]["CAGR"]:.4f}')
print('主跑 BASE：訓練', round(REP['BASE']['train_valid']['訓練_2008-01～2018-12']['CAGR'], 4), '驗證', round(REP['BASE']['train_valid']['驗證_2019-01～2026-10']['CAGR'], 4))

# 20 條路徑
TV_KEYS = {'train': ('2008-01', '2018-12'), 'valid': ('2019-01', '2026-10'), 'pre2015H1': ('2008-01', '2015-06'), 'mid': ('2015-07', '2018-12'),
           'full': ('2008-01', '2026-10'), 'train_ex2008': ('2009-01', '2018-12'), 'full_ex2008': ('2009-01', '2026-10')}
PS = {}                                                        # PS[cfg][path] = dict(seg→(CAGR, MDD, calmar), bears→mdd)
NAVP = {}


def path_stats(nav):
    o = {}
    for nm, (a, b_) in TV_KEYS.items():
        w = LB.window(nav, a, b_)
        o[nm] = dict(CAGR=w['CAGR'], maxDD=w['maxDD'], calmar=w['calmar'])
    o['bears'] = {k: v['mdd'] for k, v in LB.bears(nav).items()}
    return o


for lab, bb in BP.items():
    NAVP[f'BASE|{lab}'] = bb.navC
    PS.setdefault('BASE', {})[lab] = path_stats(bb.navC)
    for c in CELLS:
        nv, ev = overlay(bb, TG[SIG_OF[c]], KIND_OF[c])
        NAVP[f'{c}|{lab}'] = nv
        st = path_stats(nv); st['n_switch'] = len(ev)
        PS.setdefault(c, {})[lab] = st
print(f'20 條路徑完成（{time.time() - t_start:.0f} 秒，峰值 {rss_mb()}MB）')

LABS = list(BP)
REPB = {'valid': '2024-07～2025-04', 'train': '2008', 'pre2015H1': '2008'}


def judge(c, seg):
    dc = np.array([PS[c][l][seg]['calmar'] - PS['BASE'][l][seg]['calmar'] for l in LABS])
    dg = np.array([(PS[c][l][seg]['CAGR'] - PS['BASE'][l][seg]['CAGR']) * 100 for l in LABS])
    dm = np.array([(PS[c][l][seg]['maxDD'] - PS['BASE'][l][seg]['maxDD']) * 100 for l in LABS])
    o = dict(calmar_med=float(np.median([PS[c][l][seg]['calmar'] for l in LABS])), base_calmar_med=float(np.median([PS['BASE'][l][seg]['calmar'] for l in LABS])),
             cagr_med=float(np.median([PS[c][l][seg]['CAGR'] for l in LABS])), base_cagr_med=float(np.median([PS['BASE'][l][seg]['CAGR'] for l in LABS])),
             mdd_med=float(np.median([PS[c][l][seg]['maxDD'] for l in LABS])), base_mdd_med=float(np.median([PS['BASE'][l][seg]['maxDD'] for l in LABS])),
             dC_med=float(np.median(dc)), dC_pos=int((dc > 0).sum()), dCAGR_med_pp=float(np.median(dg)), dCAGR_pos=int((dg > 0).sum()),
             dMDD_med_pp=float(np.median(dm)), dMDD_shallower=int((dm > 0).sum()))
    if o['dC_med'] >= 0.10 and o['dC_pos'] >= 15:
        lab = '較好'
    elif o['dC_med'] <= -0.10 and o['dC_pos'] <= 5:
        lab = '較差'
    else:
        lab = '差不多'
    o['label'] = lab
    if seg in REPB:
        bk = REPB[seg]
        db = np.array([(PS[c][l]['bears'][bk] - PS['BASE'][l]['bears'][bk]) * 100 for l in LABS])
        o['rep_bear'] = bk; o['rep_bear_diff_med_pp'] = float(np.median(db)); o['rep_bear_shallower'] = int((db > 0).sum())
        o['clearly_better'] = bool(lab == '較好' and o['dCAGR_med_pp'] >= -3 and o['rep_bear_shallower'] >= 15)
    # 原題判定式（Calmar > 基底 且 年化 ≥ 基底 − 3pp）：20 條中幾條成立
    o['orig_rule_paths'] = int(sum((PS[c][l][seg]['calmar'] > PS['BASE'][l][seg]['calmar']) and ((PS[c][l][seg]['CAGR'] - PS['BASE'][l][seg]['CAGR']) * 100 >= -3) for l in LABS))
    return o


JUDGE = {c: {seg: judge(c, seg) for seg in TV_KEYS} for c in CELLS}
train_cal = {c: (JUDGE[c]['train']['calmar_med'], JUDGE[c]['train']['cagr_med']) for c in SEL}
SELECTED = max(SEL, key=lambda c: train_cal[c])
jv = JUDGE[SELECTED]['valid']
if jv['clearly_better']:
    VERDICT = '長期通過：選中格列為後續候選（仍不改 SURGE 預設，要另經總監）'
elif jv['label'] == '較好':
    VERDICT = '不通過；屬於減回撤的風險偏好選項（年化代價超過門檻或空頭條件不足）'
else:
    VERDICT = '不通過'
CONC = {}
for c in CELLS:
    full, ex = JUDGE[c]['full']['dC_med'], JUDGE[c]['full_ex2008']['dC_med']
    CONC[c] = dict(full_dC_med=full, full_ex2008_dC_med=ex, concentrated_in_2008=bool(full > 0 and ex <= 0),
                   train_ex2008_dC_med=JUDGE[c]['train_ex2008']['dC_med'], train_ex2008_dCAGR_med_pp=JUDGE[c]['train_ex2008']['dCAGR_med_pp'])
    yc, yb = REP[c]['yearly'], REP['BASE']['yearly']
    tot = math.log(NAVM[c].iloc[-1] / NAVM[c].iloc[0]) - math.log(NAVM['BASE'].iloc[-1] / NAVM['BASE'].iloc[0])
    d08 = math.log(1 + yc[2008]) - math.log(1 + yb[2008])
    CONC[c].update(logdiff_total=tot, logdiff_2008=d08, share_2008=(d08 / tot if tot != 0 else None))
print('選格（訓練 Calmar 中位數）：', {c: round(v[0], 4) for c, v in train_cal.items()}, '→', SELECTED)
print('驗證段：', {k: jv[k] for k in ('label', 'dC_med', 'dC_pos', 'dCAGR_med_pp', 'rep_bear_shallower', 'clearly_better')})
print('主判定：', VERDICT)

# ---------------------------------------------------------------- 敏感度（主跑一條）
SENS = {}


def sens(name, bb, c, **kw):
    mode = kw.pop('tmode', 'main')
    tg = (TG if mode == 'main' else TGI)[SIG_OF[c]]
    nv, ev = overlay(bb, tg, KIND_OF[c], **kw)
    NAVM[f'{c}|{name}'] = nv
    bench = bb.navC
    r = LB.report(nv, N_TRIALS, bench=bench)
    SENS.setdefault(name, {})[c] = dict(n_switch=len(ev), train=r['train_valid']['訓練_2008-01～2018-12'], valid=r['train_valid']['驗證_2019-01～2026-10'],
                                        full=r['seg']['全期'], vs_bench_tv=r['vs_bench']['train_valid'], vs_bench_full=r['vs_bench']['seg']['全期'],
                                        bears_pp=r['vs_bench']['bears_pp'])


for c in CELLS:
    sens('x125', B['v3_x125'], c, cm=1.25)
    sens('x2', B['v3_x2'], c, cm=2.0)
    sens('v2', B['v2_strict'], c)
    sens('cash1pct', B['v3_strict'], c, cash_rate=0.01)
    sens('ideal_tclose', B['v3_strict'], c, tmode='ideal')
    sens('open_t1', B['v3_strict'], c, exec_mode='open')
for nm, bb in (('x125', B['v3_x125']), ('x2', B['v3_x2']), ('v2', B['v2_strict'])):
    NAVM[f'BASE|{nm}'] = bb.navC
    rb = LB.report(bb.navC, N_TRIALS)
    SENS.setdefault(nm, {})['BASE'] = dict(train=rb['train_valid']['訓練_2008-01～2018-12'], valid=rb['train_valid']['驗證_2019-01～2026-10'], full=rb['seg']['全期'])
print(f'敏感度完成（{time.time() - t_start:.0f} 秒）')

# ---------------------------------------------------------------- 與 LONG-S54 比較
assert eq_cents(s54m['NONE|v3_strict_B2'], NAVM['BASE']) == 0
CMP = {'S54_main': {}, 'paired_vs_S54': {}}
S54W = {(s, l, seg): LB.window(s54p[f'{s}|{l}'].reindex(BIDX), *TV_KEYS[seg]) for s in ('MA120_CASH', 'MA200_CASH') for l in LABS for seg in ('train', 'valid', 'full')}
S54B = {(s, l): LB.bears(s54p[f'{s}|{l}'].reindex(BIDX)) for s in ('MA120_CASH', 'MA200_CASH') for l in LABS}
CMP['S54_paths_median'] = {s: {seg: {m: float(np.median([S54W[(s, l, seg)][m] for l in LABS])) for m in ('CAGR', 'maxDD', 'calmar')} for seg in ('train', 'valid', 'full')} for s in ('MA120_CASH', 'MA200_CASH')}
for s in ('MA120_CASH', 'MA200_CASH'):
    nv = s54m[f'{s}|v3_strict_B2']
    r = LB.report(nv, N_TRIALS, bench=NAVM['BASE'])
    CMP['S54_main'][s] = dict(train=r['train_valid']['訓練_2008-01～2018-12'], valid=r['train_valid']['驗證_2019-01～2026-10'], full=r['seg']['全期'],
                              bears={k: v['mdd'] for k, v in r['bears'].items()})
    for c in CELLS:
        o = {}
        for seg in ('train', 'valid', 'full'):
            a, b_ = TV_KEYS[seg]
            arr = np.array([((PS[c][l][seg]['CAGR'] - S54W[(s, l, seg)]['CAGR']) * 100, PS[c][l][seg]['calmar'] - S54W[(s, l, seg)]['calmar'],
                             (PS[c][l][seg]['maxDD'] - S54W[(s, l, seg)]['maxDD']) * 100) for l in LABS])
            o[seg] = dict(dCAGR_med_pp=float(np.median(arr[:, 0])), dCAGR_pos=int((arr[:, 0] > 0).sum()), dC_med=float(np.median(arr[:, 1])), dC_pos=int((arr[:, 1] > 0).sum()),
                          dMDD_med_pp=float(np.median(arr[:, 2])), dMDD_shallower=int((arr[:, 2] > 0).sum()))
        bd = np.array([[(PS[c][l]['bears'][bk] - S54B[(s, l)][bk]['mdd']) * 100 for bk in LB.BEARS] for l in LABS])
        o['bears_diff_med_pp'] = dict(zip(LB.BEARS, np.median(bd, axis=0).tolist())); o['bears_shallower'] = dict(zip(LB.BEARS, (bd > 0).sum(axis=0).tolist()))
        CMP['paired_vs_S54'][f'{c}_vs_{s}'] = o
# 訊號重疊（SURGE 訊號日，位移 0）
sigd = BIDX[B['v3_strict']['sig_day'].to_numpy(bool)]
ov = {}
for n_ in (200, 120):
    m = E.rolling(n_, min_periods=n_).mean()
    weak = ~(E.reindex(sigd).values > m.reindex(sigd).values)
    for k in ('S1', 'S2'):
        onx = SIG[k].reindex(sigd).values if k == 'S2' else SIG['S1'].reindex(sigd).values
        ov[f'0050MA{n_}_weak_vs_TAIEX_{k}_off'] = dict(n_sig=int(len(sigd)), n_weak_0050=int(weak.sum()), n_off_taiex=int((~onx).sum()),
                                                      both=int((weak & ~onx).sum()), agree_frac=float((weak == ~onx).mean()))
CMP['signal_overlap_sigdays'] = ov
print('S54 比較完成；訊號重疊：', {k: round(v['agree_frac'], 3) for k, v in ov.items()})

# ---------------------------------------------------------------- 寫檔
def jsonable(x):
    if isinstance(x, dict):
        return {str(k): jsonable(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [jsonable(v) for v in x]
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.floating, float)):
        return None if not np.isfinite(x) else float(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


path_medians = {c: {seg: {m: float(np.median([PS[c][l][seg][m] for l in LABS])) for m in ('CAGR', 'maxDD', 'calmar')} for seg in TV_KEYS} for c in ['BASE'] + CELLS}
for c in ['BASE'] + CELLS:
    path_medians[c]['bears'] = {bk: float(np.median([PS[c][l]['bears'][bk] for l in LABS])) for bk in LB.BEARS}
    if c != 'BASE':
        path_medians[c]['n_switch'] = sorted(set(PS[c][l]['n_switch'] for l in LABS))
orig = {}
try:
    orig['timing_daily_PREREG_sha256'] = json.loads((AG / 'timing_daily' / 'results.json').read_text())['PREREG_sha256']
except Exception as e:                                         # noqa: BLE001
    orig['timing_daily_PREREG_sha256'] = f'讀取失敗 {e}'
res = dict(
    title='LONG-TIMING：加權指數均線擇時開關（timing_daily＋timing_switch）套 SURGE 長期基底 V_BRIDGE',
    prereg_sha256=sha(HERE / 'PREREG.txt'), code_sha256=sha(Path(__file__)), taiex_sha256=sha(TX_FILE), taiex_dropped_dates=[str(d.date()) for d in drop],
    n_trials=N_TRIALS, n_trials_note='trial_ledger 最後一列 4,375（LONG-S10）＋本題 7 格；與 S54 無逐位相同格，不扣',
    costs=dict(C_STK_SELL=C_STK_SELL, C_STK_BUY=C_STK_BUY, C_ETF_SELL=C_ETF_SELL, C_ETF_BUY=C_ETF_BUY),
    acceptance=acc, cells=dict(select=SEL, describe=DESC, signal=SIG_OF, kind=KIND_OF),
    selection=dict(train_calmar_med={c: v[0] for c, v in train_cal.items()}, train_cagr_med={c: v[1] for c, v in train_cal.items()}, selected=SELECTED),
    verdict=VERDICT, judge=JUDGE, concentration_2008=CONC, main=MAIN, reports=REP, path_medians=path_medians,
    paths_detail=PS, sensitivity=SENS, compare_s54=CMP, original_refs=orig,
    runtime_sec=time.time() - t_start, peak_rss_mb=rss_mb())
(OUT / 'results.json').write_text(json.dumps(jsonable(res), ensure_ascii=False, indent=1), encoding='utf-8')
pd.DataFrame(NAVM).rename_axis('date').to_csv(OUT / 'nav_main.csv.gz', float_format='%.4f')
pd.DataFrame(NAVP).rename_axis('date').to_csv(OUT / 'nav_paths_v3.csv.gz', float_format='%.4f')
print(f'完成：{time.time() - t_start:.0f} 秒，峰值 {rss_mb()}MB；寫 results.json、nav_main.csv.gz、nav_paths_v3.csv.gz')
