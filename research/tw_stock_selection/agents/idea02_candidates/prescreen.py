#!/usr/bin/env python3
"""IDEA-02 誠實初篩（粗算，不是驗證）。執行：python3 -I -B prescreen.py
硬性邊界：
  * 只讀 2015-01-05～2021-12-30 的資料（2015 只當暖身；交易的進場日 2016-01-04 起、出場日不得晚於 2021-12-30）。
    tsd_extra 以檔名挑檔，2022 以後的分檔不會被打開；期貨與指數 CSV 讀入當下就丟掉 2022 以後的列。
    例外（只當事件表、不取報酬）：TWT49U／減資事件封存 cslib 會整包讀入，但只對面板內日期生效。
  * 時點：凡收盤後才公布的資料（融資、成交筆數、重大訊息、財報）一律「訊號日 t → t+1 開盤」成交。
  * 成本：買 0.1425%、賣 0.4425%（手續費＋證交稅），每邊滑價 0.1%；TX 每邊 2 點。
  * 進場日開盤漲停（買不到）→ 放棄；出場日開盤跌停或無成交 → 順延到下一個可賣的開盤；順延超出資料尾 → 丟掉。
  * 統計：每筆淨報酬、相對 0050（含息、同一進出開盤、0050 不扣成本）超額、相對同日股池等權超額、按進場月叢集 t。"""
import sys, json, re
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent; ROOT = AG.parent
sys.path.insert(0, str(ROOT / 'raw' / 'tsd_extra')); sys.path.insert(0, str(AG / 'o_ext_canslim_xs'))
import tsd_extra_load as XL   # noqa
import cslib                  # noqa  只用 load_twt49u／exright_fix_chg／load_reduce／reduce_fix_chg／tick
S, E = '2015-01-01', '2021-12-31'
T0 = pd.Timestamp('2016-01-01')
BUY, SELL, SLIP = 0.001425, 0.004425, 0.001
MIN_V60, MIN_PX = 2e7, 10.0

class P: pass

def build():
    d = XL.load('daily', S, E, columns=['date', 'code', 'market', 'open', 'close', 'volume', 'amount', 'change', 'transactions'])
    d['date'] = pd.to_datetime(d['date']); assert d['date'].max() <= pd.Timestamp(E)
    e50 = d[d['code'] == '0050'].set_index('date').sort_index()
    d = d[(d['market'] == 'twse') & d['code'].str.fullmatch(r'[1-9]\d{3}')].drop_duplicates(['date', 'code'], keep='last')
    idx = pd.DatetimeIndex(sorted(d['date'].unique())); cols = np.array(sorted(d['code'].unique()))
    di = pd.Series(np.arange(len(idx)), idx); ci = pd.Series(np.arange(len(cols)), cols)
    r, c = di[d['date']].to_numpy(), ci[d['code']].to_numpy()
    p = P(); p.IDX, p.COLS, p.T, p.N, p.di, p.ci = idx, cols, len(idx), len(cols), di, ci
    for k, col in (('O', 'open'), ('C', 'close'), ('AMT', 'amount'), ('CHG', 'change'), ('TRX', 'transactions')):
        a = np.full((p.T, p.N), np.nan); a[r, c] = pd.to_numeric(d[col], errors='coerce').to_numpy(float); setattr(p, k, a)
    MK = np.zeros((p.T, p.N), np.int8); MK[r, c] = 1; p.MK = MK
    del d
    p.CHG, _ = cslib.exright_fix_chg(idx, cols, p.C, p.CHG, MK, cslib.load_twt49u())
    p.CHG, _ = cslib.reduce_fix_chg(idx, cols, p.C, p.CHG, MK, cslib.load_reduce())
    C = p.C; p.has = np.isfinite(C) & (C > 0)
    ref = C - p.CHG; ref[~(ref > 0)] = np.nan
    R = C / ref - 1; R[np.abs(R) > 0.5] = np.nan
    CF = pd.DataFrame(np.where(p.has, C, np.nan)).ffill().to_numpy()
    prevC = np.vstack([np.full((1, p.N), np.nan), CF[:-1]])
    R = np.where(np.isfinite(R), R, np.where(p.has, C / prevC - 1, 0.0)); R = np.where(np.isfinite(R), R, 0.0)
    p.R, p.CF = R, CF; p.G = np.cumprod(1 + R, axis=0)
    REF = np.where(np.isfinite(ref), ref, prevC)
    t = np.vectorize(cslib.tick)(np.nan_to_num(REF * 1.10, nan=10.0)); p.LIMUP = np.floor(REF * 1.10 / t + 1e-9) * t
    t = np.vectorize(cslib.tick)(np.nan_to_num(REF * 0.90, nan=10.0)); p.LIMDN = np.ceil(REF * 0.90 / t - 1e-9) * t
    p.hasO = p.has & np.isfinite(p.O) & (p.O > 0)
    with np.errstate(invalid='ignore', divide='ignore'):
        p.AO = np.where(p.hasO, p.O * p.G / C, np.nan)
    amt = np.where(MK == 1, np.nan_to_num(p.AMT), np.nan)
    p.V60 = pd.DataFrame(amt).rolling(60, min_periods=60).mean().to_numpy()
    fd = XL.load('fulldelivery_twse', S, E, columns=['date', 'code']); fd['date'] = pd.to_datetime(fd['date'])
    fd = fd[fd['code'].isin(ci.index) & fd['date'].isin(di.index)]
    FD = np.zeros((p.T, p.N), bool); FD[di[fd['date']].to_numpy(), ci[fd['code']].to_numpy()] = True
    p.UNI = np.isfinite(p.V60) & (p.V60 >= MIN_V60) & p.has & (C >= MIN_PX) & ~FD     # 訊號日 t 收盤可判定
    # 0050 含息開盤
    tr = pd.read_csv(ROOT / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv', parse_dates=['date']).set_index('date')['adj']
    tr = tr[tr.index <= pd.Timestamp(E)].reindex(idx).ffill()
    p.E50O = (e50['open'].reindex(idx) * tr / e50['close'].reindex(idx)).to_numpy(float)
    # 股池等權：開盤到開盤報酬
    with np.errstate(invalid='ignore', divide='ignore'):
        oo = p.AO[1:] / p.AO[:-1] - 1
    oo = np.where(p.UNI[:-1] & np.isfinite(oo) & (np.abs(oo) < 0.5), oo, np.nan)
    p.EWO = np.concatenate([[1.0], np.cumprod(1 + np.nan_to_num(np.nanmean(oo, axis=1)))])   # EWO[t]=t 日開盤的等權指數
    return p

def trade(p, t_sig, j, H, entry_lag=1):
    """訊號列 t_sig → 進場列 te＝t_sig+entry_lag 開盤；出場列 te+H 開盤。回傳 dict 或 None。"""
    te = t_sig + entry_lag
    if te >= p.T or te + H >= p.T or p.IDX[te] < T0: return None
    if not p.hasO[te, j] or p.O[te, j] >= p.LIMUP[te, j] - 1e-9: return None          # 開盤漲停或無成交＝買不到
    tx = te + H
    while tx < p.T and (not p.hasO[tx, j] or p.O[tx, j] <= p.LIMDN[tx, j] + 1e-9): tx += 1
    if tx >= p.T: return None
    g = p.AO[tx, j] / p.AO[te, j]
    net = g * (1 - SELL - SLIP) / (1 + BUY + SLIP) - 1
    net2 = g * (1 - SELL - 2 * SLIP - 0.001425) / (1 + 2 * BUY + 2 * SLIP) - 1          # 手續費、滑價加倍（稅不變）
    b = p.E50O[tx] / p.E50O[te] - 1; ew = p.EWO[tx] / p.EWO[te] - 1
    return dict(code=p.COLS[j], sig=str(p.IDX[t_sig].date()), entry=str(p.IDX[te].date()), exit=str(p.IDX[tx].date()),
                gross=g - 1, net=net, net2x=net2, ex50=net - b, exew=net - ew, ym=p.IDX[te].strftime('%Y-%m'), yr=int(p.IDX[te].year))

def ct(x, g):
    """按群（進場月）叢集的 t 值。"""
    x = np.asarray(x, float); n = len(x)
    if n < 3: return None
    m = x.mean(); s = pd.Series(x - m).groupby(np.asarray(g)).sum().to_numpy(); G = len(s)
    if G < 3: return None
    v = G / (G - 1) * (s ** 2).sum() / n ** 2
    return float(m / np.sqrt(v)) if v > 0 else None

def summ(tr):
    if len(tr) < 3: return dict(n=len(tr))
    d = pd.DataFrame(tr); net = d['net'].to_numpy()
    top5 = np.sort(net)[:-5].mean() if len(net) > 10 else None
    return dict(n=len(d), months=int(d['ym'].nunique()), net_mean_pct=round(net.mean() * 100, 3), net_median_pct=round(float(np.median(net)) * 100, 3),
                win_pct=round((net > 0).mean() * 100, 1), gross_mean_pct=round(d['gross'].mean() * 100, 3),
                t_net_month_cluster=None if ct(net, d['ym']) is None else round(ct(net, d['ym']), 2),
                excess_vs_0050_pct=round(d['ex50'].mean() * 100, 3), t_ex50=None if ct(d['ex50'], d['ym']) is None else round(ct(d['ex50'], d['ym']), 2),
                excess_vs_pool_ew_pct=round(d['exew'].mean() * 100, 3), t_exew=None if ct(d['exew'], d['ym']) is None else round(ct(d['exew'], d['ym']), 2),
                net_drop_top5_pct=None if top5 is None else round(top5 * 100, 3), net_cost2x_pct=round(d['net2x'].mean() * 100, 3),
                by_year_net_pct={int(k): round(v * 100, 2) for k, v in d.groupby('yr')['net'].mean().items()},
                by_year_ex50_pct={int(k): round(v * 100, 2) for k, v in d.groupby('yr')['ex50'].mean().items()},
                by_year_n={int(k): int(v) for k, v in d.groupby('yr')['net'].size().items()})

def run_events(p, ev, H, lag=1):
    """ev：(t_sig, j) 清單。"""
    return [x for x in (trade(p, t, j, H, lag) for t, j in ev) if x]

def next_row(p, dates):
    """日曆日 → 「嚴格晚於該日」的第一個交易列（公告日當天收盤後才知道 → 隔日開盤）。回傳訊號列＝該列−1（供 lag=1）。"""
    pos = np.searchsorted(p.IDX.values, pd.to_datetime(dates).values.astype('datetime64[ns]'), side='right')
    return pos - 1                                                         # 訊號列 t_sig：最後一個 ≤ 公告日的交易列；進場 t_sig+1 > 公告日

def cooldown(ev, k):
    last = {}; out = []
    for t, j in sorted(ev):
        if j in last and t - last[j] < k: continue
        last[j] = t; out.append((t, j))
    return out

# ------------------------------------------------------------------ 各題
def c_exdiv(p):
    """N01 除息日後填息：TWT49U 現金股利事件。主規格（保守）＝除息日次日開盤進；對照＝除息日當天開盤進（須查證除息日事前公告）。"""
    e = cslib.load_twt49u(); e = e[(e['date'] <= pd.Timestamp(E)) & (e['type'].astype(str) == '息')]
    e = e[e['code'].isin(p.ci.index) & e['date'].isin(p.di.index)]
    e['y'] = pd.to_numeric(e['value'], errors='coerce') / pd.to_numeric(e['prev_close'], errors='coerce')
    out = {}
    for ymin in (0.0, 0.03, 0.05):
        x = e[e['y'] >= ymin]
        ev = [(int(p.di[d]), int(p.ci[c])) for d, c in zip(x['date'], x['code'])]
        ev = [(t, j) for t, j in ev if t >= 1 and p.UNI[t - 1, j]]           # 股池用除息日前一日判定
        for H in (5, 10, 20):
            out[f'Y{int(ymin*100)}|H{H}|D+1open'] = summ(run_events(p, ev, H, 1))
            out[f'Y{int(ymin*100)}|H{H}|D0open'] = summ(run_events(p, ev, H, 0))
    return out, '殖利率＝息值÷除息前收盤（除息日前已知）。D+1 版完全不依賴除息日當天任何資訊；D0 版假設除息日與股利金額事前已公告（制度上如此，本機沒有公告日可逐筆核對）。'

def c_contract_liab(p):
    """N02 合約負債季增：fs_xbrl（2018Q1 起才有此科目）＋filing_dates 上傳時戳；上傳日的次一交易日開盤進。"""
    f = XL.load('fs_xbrl', '2018', '2021', columns=['code', 'period', 'report', 'industry_template', 'contract_liabilities_current', 'total_assets'])
    f = f[f['code'].isin(p.ci.index)].copy()
    f['cl'] = pd.to_numeric(f['contract_liabilities_current'], errors='coerce'); f['ta'] = pd.to_numeric(f['total_assets'], errors='coerce')
    f = f.dropna(subset=['cl', 'ta']).sort_values(['code', 'period']).drop_duplicates(['code', 'period'], keep='last')
    f['q'] = f['period'].str[:4].astype(int) * 4 + f['period'].str[-1].astype(int)
    f['dcl'] = (f['cl'] - f.groupby('code')['cl'].shift(1)) / f['ta']; f['dq'] = f['q'] - f.groupby('code')['q'].shift(1)
    f = f[(f['dq'] == 1)]
    g = XL.load('filing_dates', '2018', '2021', columns=['code', 'year', 'season', 'doc_type', 'uploaded_at'])
    g = g[g['doc_type'].astype(str).str.contains('合併財報|個體財報|個別財報') & ~g['doc_type'].astype(str).str.contains('英文')]
    g['up'] = pd.to_datetime(g['uploaded_at'], errors='coerce'); g = g.dropna(subset=['up'])
    g['period'] = g['year'].astype(int).astype(str) + 'Q' + g['season'].astype(int).astype(str)
    first = g.groupby(['code', 'period'])['up'].min().reset_index()
    f = f.merge(first, on=['code', 'period']); f = f[f['up'] <= pd.Timestamp('2021-12-30')]
    f['ts'] = next_row(p, f['up'].dt.normalize())
    out = {}
    for thr in (0.02, 0.05):
        x = f[f['dcl'] >= thr]
        ev = [(int(t), int(p.ci[c])) for t, c in zip(x['ts'], x['code']) if t >= 0 and p.UNI[int(t), int(p.ci[c])]]
        for H in (20, 40):
            out[f'dCL>={int(thr*100)}%TA|H{H}'] = summ(run_events(p, ev, H, 1))
    return out, '財報上傳日（filing_dates.uploaded_at 的日期）當天不交易，嚴格晚於上傳日的第一個交易日開盤進。fs_xbrl 是現在看到的數字（若事後重編會有輕微前視，未逐筆排除）；科目 2018Q1 才有，季增訊號 2018Q2 財報（2018-08）起，樣本只有 14 季。'

def c_buyback(p):
    """N03 庫藏股董事會決議公告：上市重大訊息主旨（2011～2020-10 的本機快照）；公告日次一交易日開盤進。"""
    t = pd.read_parquet(AG / 'o_cb_board_runup' / 'mops_titles.parquet', columns=['code', 'date', 'tm', 'title'])
    t['date'] = pd.to_datetime(t['date']); t = t[(t['date'] >= '2015-12-01') & (t['date'] <= pd.Timestamp('2021-12-30'))]
    ti = t['title'].astype(str)
    m = ti.str.contains('買回') & ti.str.contains('庫藏股|公司股份|本公司股份') & ti.str.contains('董事會|決議|通過') \
        & ~ti.str.contains('屆滿|完畢|註銷|變更|轉讓|減資|執行情形|未執行|基準日|累積|期間內|公司債|可轉換|更正|私募|特別股|子公司|補充')
    x = t[m & t['code'].isin(p.ci.index)].copy(); x['ts'] = next_row(p, x['date'])
    ev = cooldown([(int(a), int(p.ci[c])) for a, c in zip(x['ts'], x['code']) if a >= 0], 40)
    ev = [(a, j) for a, j in ev if p.UNI[a, j]]
    out = {f'H{H}': summ(run_events(p, ev, H, 1)) for H in (10, 20, 40)}
    out['_n_titles'] = int(m.sum()); out['_last_title_date'] = str(t['date'].max().date())
    return out, '主旨時戳 87% 在 13:30 後；一律用「嚴格晚於公告日的第一個交易日開盤」（盤中公告的也延到隔日）。資料只到 2020-10，且只有上市約 930 檔。同一檔 40 個交易日內只取第一則。'

def c_trade_size(p):
    """N04 平均每筆成交金額暴增（大單進場）：t 日收盤後算，t+1 開盤進。"""
    with np.errstate(invalid='ignore', divide='ignore'):
        ats = np.where((p.TRX > 0) & p.has, p.AMT / p.TRX, np.nan)
    med = pd.DataFrame(ats).shift(1).rolling(60, min_periods=40).median().to_numpy()
    with np.errstate(invalid='ignore', divide='ignore'):
        ratio = ats / med
    out = {}
    for k in (2.0, 3.0):
        for up in (True, False):
            sig = p.UNI & (ratio >= k) & ((p.R > 0) if up else (p.R <= 0))
            ev = cooldown([(int(a), int(b)) for a, b in zip(*np.nonzero(sig))], 10)
            for H in (5, 10):
                out[f'ATS>={k:g}x|{"up" if up else "down"}|H{H}'] = summ(run_events(p, ev, H, 1))
    return out, '成交筆數、成交金額都是 t 日收盤後的日 K 欄位；t+1 開盤成交。up＝當日收紅、down＝當日收黑或平（對照）。同一檔 10 日冷卻。'

def c_margin_flush(p):
    """N05 融資大減而股價守在高檔（散戶下車、籌碼換手）：t 日融資餘額（當晚公布）→ t+1 開盤進。"""
    m = XL.load('margin_twse', S, E, columns=['date', 'code', 'm_balance']); m['date'] = pd.to_datetime(m['date'])
    m = m[m['code'].isin(p.ci.index) & m['date'].isin(p.di.index)].drop_duplicates(['date', 'code'], keep='last')
    MB = np.full((p.T, p.N), np.nan); MB[p.di[m['date']].to_numpy(), p.ci[m['code']].to_numpy()] = pd.to_numeric(m['m_balance'], errors='coerce').to_numpy(float)
    del m
    MB20 = np.vstack([np.full((20, p.N), np.nan), MB[:-20]])
    with np.errstate(invalid='ignore', divide='ignore'):
        chg = MB / MB20 - 1
    hi60 = pd.DataFrame(p.G).rolling(60, min_periods=60).max().to_numpy()
    near = p.G >= 0.95 * hi60
    out = {}
    for d in (0.10, 0.20):
        for nm, cond in (('nearHigh', near), ('notNear', ~near)):
            sig = p.UNI & (MB20 >= 1000) & (chg <= -d) & cond
            ev = cooldown([(int(a), int(b)) for a, b in zip(*np.nonzero(sig))], 20)
            for H in (10, 20):
                out[f'M-{int(d*100)}%|{nm}|H{H}'] = summ(run_events(p, ev, H, 1))
    return out, '融資餘額是交易所當晚公布（約 21:00），t 日餘額只在 t+1 開盤後使用。nearHigh＝還原收盤在 60 日高點的 95% 以上；notNear 是對照。20 日前融資餘額 ≥1,000 張；20 日冷卻。'

def third_wed(y, mth):
    d = pd.Timestamp(y, mth, 1); w = d + pd.Timedelta(days=(2 - d.weekday()) % 7)
    return w + pd.Timedelta(days=14)

def c_tx_basis(p):
    """N06 台指期逆價差極端 → 做多 TX：t 日 13:45 期貨收盤對 13:30 加權收盤的價差，t+1 日 08:45 開盤進。"""
    a = pd.read_csv('/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv', encoding='utf-8-sig', parse_dates=['date'])
    a = a[a['date'] <= pd.Timestamp(E)]; a = a[a['contract'].str.fullmatch(r'TX\d{6}')]
    a['exp'] = [third_wed(int(c[2:6]), int(c[6:8])) for c in a['contract']]
    a = a[a['date'] <= a['exp']]
    ix = pd.read_csv('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv', parse_dates=['date']); ix = ix[ix['date'] <= pd.Timestamp(E)].set_index('date')['close']
    days = pd.DatetimeIndex(sorted(a['date'].unique()))
    near = a.sort_values(['date', 'exp']).groupby('date').first()
    b = pd.DataFrame({'fut': near['close'], 'exp': near['exp']}).join(ix.rename('spot'), how='inner')
    b['dte'] = (b['exp'] - b.index).dt.days
    b = b[b['dte'] >= 1]                                                   # 結算日當天的近月價差無意義
    b['basis'] = b['fut'] / b['spot'] - 1
    b['pct'] = b['basis'].rolling(120, min_periods=120).apply(lambda w: (w[:-1] < w[-1]).mean(), raw=True)
    px = {(d, c): (o, cl) for d, c, o, cl in zip(a['date'], a['contract'], a['open'], a['close'])}
    exp = dict(zip(a['contract'], a['exp'])); pos = {d: i for i, d in enumerate(days)}
    e50 = pd.Series(p.E50O, p.IDX)
    def tr(d, H):
        i = pos[d] + 1
        if i + H >= len(days): return None
        de, dx = days[i], days[i + H]
        cands = sorted(c for (dd, c) in px if dd == de and exp[c] >= dx and (dx, c) in px)
        if not cands: return None
        c = min(cands, key=lambda k: exp[k]); oe, ox = px[(de, c)][0], px[(dx, c)][0]
        if not (oe > 0 and ox > 0): return None
        net = (ox - 2) / (oe + 2) - 1; net2 = (ox - 4) / (oe + 4) - 1
        b50 = e50.get(dx, np.nan) / e50.get(de, np.nan) - 1
        return dict(code=c, sig=str(d.date()), entry=str(de.date()), exit=str(dx.date()), gross=ox / oe - 1, net=net, net2x=net2,
                    ex50=net - b50, exew=np.nan, ym=de.strftime('%Y-%m'), yr=int(de.year))
    out = {}
    for H in (1, 3, 5):
        allr = [x for x in (tr(d, H) for d in b.index[b['pct'].notna()]) if x]
        base = np.mean([x['net'] for x in allr])
        for q, lab in ((0.10, 'basis<=P10'), (0.20, 'basis<=P20'), (0.90, 'basis>=P90')):
            sel = b.index[(b['pct'] <= q)] if q < 0.5 else b.index[(b['pct'] >= q)]
            # 不重疊：上一筆出場前不再進場
            trs = []; busy = None
            for d in sel:
                if busy is not None and d < busy: continue
                x = tr(d, H)
                if x: trs.append(x); busy = pd.Timestamp(x['exit'])
            s = summ(trs); s['unconditional_same_H_net_pct'] = round(base * 100, 3)
            if trs: s['net_minus_unconditional_pct'] = round((np.mean([x['net'] for x in trs]) - base) * 100, 3)
            s.pop('excess_vs_pool_ew_pct', None); s.pop('t_exew', None)
            out[f'{lab}|H{H}'] = s
    out['_first_signal'] = str(b.index[b['pct'].notna()][0].date()); out['_n_days'] = int(b['pct'].notna().sum())
    return out, '期貨日盤 13:45 收、加權 13:30 收，價差 t 日 13:45 已知；保守起見 t+1 日 08:45 開盤才進、H 日後開盤出，每邊 2 點。分位數只用過去 120 日（不含當日比較基準以外的未來）。近月＝未到期最近月；持有期跨結算就改用次月合約。未扣預期股利點，除息季（6～8 月）逆價差天然偏大，粗篩沒有校正。資料 2016-10 起，訊號 2017-04 起。'

if __name__ == '__main__':
    p = build()
    meta = dict(id='IDEA-02', kind='初篩粗算（非驗證）', data_window=[str(p.IDX[0].date()), str(p.IDX[-1].date())], entry_from='2016-01-04',
                n_days=p.T, n_stocks=p.N, universe='上市四碼普通股；60 日均成交值 ≥2,000 萬、收盤 ≥10 元、非全額交割（訊號日判定）',
                costs=dict(buy=BUY, sell=SELL, slip_each_side=SLIP, tx_points_each_side=2), cost2x='手續費與滑價加倍、證交稅不變；TX 每邊 4 點',
                benchmark='0050 含息（官方封存）同一進出日開盤到開盤，不扣成本',
                t_stat='按進場月叢集（cluster-robust）；同月多筆不當獨立樣本')
    res = {}
    for name, fn in (('N01_exdiv_fill', c_exdiv), ('N02_contract_liab', c_contract_liab), ('N03_buyback_announce', c_buyback),
                     ('N04_avg_trade_size', c_trade_size), ('N05_margin_flush_near_high', c_margin_flush), ('N06_tx_basis_extreme', c_tx_basis)):
        r, note = fn(p); res[name] = dict(timing_check=note, cells=r); print(name, 'done', flush=True)
    json.dump(dict(meta=meta, results=res), open(HERE / 'prescreen_results.json', 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for k, v in res.items():
        print('\n==', k)
        for c, s in v['cells'].items():
            if isinstance(s, dict) and s.get('n', 0) >= 3:
                print(f"{c:28s} n={s['n']:5d} net={s['net_mean_pct']:+.2f}% med={s['net_median_pct']:+.2f}% t={s['t_net_month_cluster']} ex50={s['excess_vs_0050_pct']:+.2f}% t={s['t_ex50']} exEW={s.get('excess_vs_pool_ew_pct')} t={s.get('t_exew')} drop5={s['net_drop_top5_pct']} 2x={s['net_cost2x_pct']}")
            else: print(c, s)
