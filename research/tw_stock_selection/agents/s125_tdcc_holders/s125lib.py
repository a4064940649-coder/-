#!/usr/bin/env python3
"""S125 共用程式庫：集保股權分散表——股東人數減／大戶持股比增，當獨立選股策略（週一開盤進，抱 2～8 週）。

資料（只讀、全部本機）：
  raw/tsd_extra/tdcc_summary：每週每檔 holders（股東人數）、pct_ge400（400 張以上占比 %）、shares_total（集保庫存股數）。
  raw/tsd_extra/daily：上市（twse）＋上櫃（tpex）未還原日 K。
  除權息／減資／面額變更參考價：raw/twt49u、raw/twse_reduce、tsd_extra 的 otc_exright／otc_reduce／otc_parvalue。
  0050 含息：raw/e50_tr_official/etf_0050_tr.csv。
時點：集保資料日 d（通常週五）→ 假設週末公布 → 進場日＝「d 之後第一個週一（含）起的第一個交易日」開盤。
      訊號只用資料日 ≤ d 的集保資料；股池與流動性只用「≤ d 的最後一個交易日」收盤前的日 K。
「L 週前」＝資料日 ≤ d − 7L 天的最新一筆，且間隔 ≤ 7L＋10 天（缺週太久＝無訊號）。
股池：上市櫃普通股（代號 4 碼、1～9 開頭、排除 91 開頭 TDR）；訊號日有成交；近 20 個交易日平均成交額 ≥ 3,000 萬（至少 15 日有成交）；
      本週與 L 週前都有集保資料、人數 > 0；|集保庫存股數變化| ≤ 2%（排除增資、減資、配股、可轉債大量轉換造成的機械變化）。
訊號：dH＝人數 L 週變化率；dB＝pct_ge400 L 週變化（百分點）。
  A（人數減幅）＝dH 最小的前 N 檔（且 dH < 0）；B（大戶增幅）＝dB 最大的前 N 檔（且 dB > 0）；
  C（合併）＝要求 dH < 0 且 dB > 0，分數＝股池內 −dH 百分位與 dB 百分位的平均，取前 N 檔。同分以代號排序。
組合：H 個分批（tranche），每個資料週一批；每批把該批資金平均分給 N 檔（不足 N 檔或買不到的份額留現金）；抱 H 個資料週後在
  「第 H 個之後資料週的進場日」開盤賣出並換成新名單（即使新舊名單重複也全額賣出再買，成本照算——偏保守）。
成交：進場日開盤 ≥ 漲停價或無開盤價＝買不到（該份額留現金到下次換批）；出場日開盤 ≤ 跌停價或無成交＝賣不掉，順延到下一個可賣的交易日開盤；
      連續 60 個交易日沒有任何成交＝視為下市，以最後市值再打 5 折認列（保守）並計數。
成本：買 0.1425%、賣 0.1425%＋0.3% 證交稅；滑價每邊 0.3%（主）／0.1%（另報）；「成本加倍」＝手續費、稅、滑價全部 ×2。
基準：(1) 0050 含息收盤對收盤；(2) 同股池等權＝同一個資料週的股池全部成分、同樣的分批與開盤進出、不扣成本（成分在訊號日就已決定，無前視）。
一律 python3 -I -B；不修改任何既有檔。"""
import glob, hashlib, math, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
REPO = ROOT.parent.parent
TSD = ROOT / 'raw' / 'tsd_extra'
E50 = ROOT / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv'
SURGE_NAV = REPO / 'xq_scripts/site/navs_official.csv.gz'
SURGE_COL = 'E0|W10_70'
SURGE_TRADES = AG / 'official_nav' / 'out_v2' / 'trades_E0.csv'
sys.path.insert(0, str(TSD))
from tsd_extra_load import load  # noqa: E402

COMM_B = 0.001425
COMM_S = 0.001425
TAX = 0.003
SLIP_MAIN = 0.003
SLIP_ALT = 0.001
MIN_ADV = 3e7
ADV_N = 20
ADV_MINOBS = 15
MAX_SHARE_CHG = 0.02
TOPN = 20
TRAIN = ('2019-10-01', '2021-12-30')     # 訓練期評估窗（集保 2019-06-28 起才連續；見 data_check.json）
TRAIN_DATA_END = '2021-12-31'            # 訓練程式只載入到這一天
VALID = ('2022-01-03', '2026-10-30')
CELLS = {
    'G1': dict(sig='C', L=4, H=2, text='合併（人數減＋400 張大戶比增）、回看 4 週、抱 2 週'),
    'G2': dict(sig='C', L=4, H=4, text='合併、回看 4 週、抱 4 週（草案主格）'),
    'G3': dict(sig='C', L=4, H=8, text='合併、回看 4 週、抱 8 週'),
    'G4': dict(sig='A', L=4, H=4, text='只看人數減幅、回看 4 週、抱 4 週'),
    'G5': dict(sig='B', L=4, H=4, text='只看 400 張大戶比增幅、回看 4 週、抱 4 週'),
    'G6': dict(sig='C', L=1, H=4, text='合併、回看 1 週（單週變化）、抱 4 週'),
}


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def up_price(ref):
    t = float(tick(ref * 1.1))
    return math.floor(round(ref * 1.1 / t, 6)) * t


def dn_price(ref):
    t = float(tick(ref * 0.9))
    return math.ceil(round(ref * 0.9 / t, 6)) * t


def load_prices(end, start='2019-01-01'):
    """日 K 面板（上市＋上櫃普通股）。end＝含。回傳 dict。"""
    d = load('daily', start, end, columns=['date', 'code', 'market', 'open', 'close', 'amount', 'change'])
    d = d[d.code.str.match(r'^[1-9]\d{3}$') & ~d.code.str.startswith('91') & d.market.isin(['twse', 'tpex'])].copy()
    d['date'] = pd.to_datetime(d['date'].astype(str))
    d = d.drop_duplicates(['date', 'code'], keep='last')
    d.loc[~(d.close > 0), ['open', 'close', 'change']] = np.nan
    d.loc[~(d.open > 0), 'open'] = np.nan
    mkt = d.drop_duplicates('code', keep='last').set_index('code').market
    dates = pd.DatetimeIndex(sorted(d.date.unique()))
    P = {}
    for k in ('open', 'close', 'amount', 'change'):
        P[k] = d.pivot(index='date', columns='code', values=k).reindex(dates)
    codes = P['close'].columns
    for k in P:
        P[k] = P[k].reindex(columns=codes)
    del d
    C = P['close']
    ex_tw = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(ROOT / 'raw/twt49u/twse-exright/*/*.csv.gz')))])
    red_tw = pd.read_csv(ROOT / 'raw/twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    ev = pd.concat([ex_tw[['date', 'code', 'ref_price']], load('otc_exright', columns=['date', 'code', 'ref_price']),
                    red_tw[['date', 'code', 'ref_price']], load('otc_reduce', columns=['date', 'code', 'ref_price']),
                    load('otc_parvalue', columns=['date', 'code', 'ref_price'])])
    ev['date'] = pd.to_datetime(ev['date'].astype(str)); ev['code'] = ev['code'].astype(str)
    ev['ref_price'] = pd.to_numeric(ev['ref_price'], errors='coerce')
    ev = ev[(ev.ref_price > 0) & ev.code.isin(codes) & ev.date.isin(dates)].drop_duplicates(['date', 'code'], keep='last')
    PREV = C.ffill().shift(1)
    EVR = ev.pivot(index='date', columns='code', values='ref_price').reindex(index=dates, columns=codes)
    REF = EVR.combine_first(PREV)
    # 後備：沒有事件表參考價、但「收盤÷前收」超出漲跌停（>10.6%）而「收盤−漲跌」給出的參考價在漲跌停內 → 用交易所日報自己的參考價（收盤−漲跌）
    alt = C - P['change']
    r0 = C / REF - 1; r1 = C / alt - 1
    use_alt = EVR.isna() & (r0.abs() > 0.106) & (r1.abs() <= 0.106) & (alt > 0)
    REF = REF.where(~use_alt, alt)
    adv = P['amount'].fillna(0).rolling(ADV_N, min_periods=ADV_N).mean()
    nobs = C.notna().rolling(ADV_N, min_periods=ADV_N).sum()
    e = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
    e = e[e.index <= pd.Timestamp(end)]
    E5 = e.reindex(dates.union(e.index)).ffill().reindex(dates)
    E5[dates > e.index.max()] = np.nan
    return dict(dates=dates, codes=codes, mkt=mkt.reindex(codes), O=P['open'].to_numpy(), C=C.to_numpy(), AMT=P['amount'].to_numpy(),
                REF=REF.to_numpy(), ADV=adv.to_numpy(), NOBS=nobs.to_numpy(), E5=E5, n_alt_ref=int(use_alt.to_numpy().sum()),
                n_event_ref=int(EVR.notna().to_numpy().sum()), col=pd.Series(np.arange(len(codes)), index=codes))


def load_tdcc(end, codes):
    t = load('tdcc_summary', '2017-01-01', end, columns=['date', 'code', 'holders', 'pct_ge400', 'pct_ge1000', 'shares_total'])
    t['date'] = pd.to_datetime(t['date'].astype(str))
    t = t[t.date <= pd.Timestamp(end)]
    t = t[t.code.isin(codes)].drop_duplicates(['date', 'code'], keep='last')
    wd = pd.DatetimeIndex(sorted(t.date.unique()))
    out = {'wdates': wd}
    for k in ('holders', 'pct_ge400', 'pct_ge1000', 'shares_total'):
        out[k] = t.pivot(index='date', columns='code', values=k).reindex(index=wd, columns=codes).to_numpy(float).copy()
    out['holders'][out['holders'] <= 0] = np.nan
    return out


def entry_date(d):
    """資料日 d 之後第一個週一（含）＝最早可成交的日曆日（之後再對到交易日）。"""
    d = pd.Timestamp(d)
    return d + pd.Timedelta(days=(7 - d.weekday()))        # 週五→+3、週六→+2、週四→+4、週三→+5、週二→+6


def schedule(D, T, delay=0):
    """每個資料週 → dict(w, d, sig_row＝≤d 的最後交易日列, ent_row＝進場列)。同一進場日有兩份資料時只留較新的一份。delay＝進場再延後幾個交易日（穩健性）。"""
    dates = D['dates']; n = len(dates); out = []
    for w, d in enumerate(T['wdates']):
        s = int(np.searchsorted(dates.values, np.datetime64(d), side='right')) - 1
        e = int(np.searchsorted(dates.values, np.datetime64(entry_date(d)), side='left')) + delay
        if s < ADV_N or e >= n:
            continue
        out.append(dict(w=w, d=d, sig_row=s, ent_row=e))
    keep = []
    for i, x in enumerate(out):
        if i + 1 < len(out) and out[i + 1]['ent_row'] <= x['ent_row']:
            continue
        keep.append(x)
    return keep


def wback(T, w, L):
    wd = T['wdates']
    b = int(np.searchsorted(wd.values, np.datetime64(wd[w] - pd.Timedelta(days=7 * L)), side='right')) - 1
    if b < 0 or (wd[w] - wd[b]).days > 7 * L + 10:
        return -1
    return b


def pool_mask(D, s):
    return (D['ADV'][s] >= MIN_ADV) & (D['NOBS'][s] >= ADV_MINOBS) & np.isfinite(D['C'][s])


def signal(D, T, sc, L):
    """回傳 (pool 欄號陣列, dH, dB)（後兩者對齊全欄；股池外為 NaN）。沒有 L 週前資料 → None。"""
    w = sc['w']; b = wback(T, w, L)
    if b < 0:
        return None
    H1, H0 = T['holders'][w], T['holders'][b]
    with np.errstate(invalid='ignore', divide='ignore'):
        dH = H1 / H0 - 1
        dB = T['pct_ge400'][w] - T['pct_ge400'][b]
        dS = T['shares_total'][w] / T['shares_total'][b] - 1
    ok = pool_mask(D, sc['sig_row']) & np.isfinite(dH) & np.isfinite(dB) & (np.abs(dS) <= MAX_SHARE_CHG)
    dH = np.where(ok, dH, np.nan); dB = np.where(ok, dB, np.nan)
    return np.flatnonzero(ok), dH, dB


def pct_rank(x):
    return pd.Series(x).rank(pct=True, method='average').to_numpy()


def pick(D, pool, dH, dB, sig, n=TOPN):
    codes = D['codes'].to_numpy()
    h = dH[pool]; b = dB[pool]
    if sig == 'A':
        score = -h; ok = h < 0
    elif sig == 'B':
        score = b; ok = b > 0
    else:
        score = (pct_rank(-h) + pct_rank(b)) / 2; ok = (h < 0) & (b > 0)
    df = pd.DataFrame(dict(j=pool, code=codes[pool], score=score, dH=h, dB=b))[ok]
    df = df.sort_values(['score', 'code'], ascending=[False, True], kind='stable').head(n)
    return df


def can_buy(D, r, j):
    O = D['O'][r, j]; ref = D['REF'][r, j]
    if not (np.isfinite(O) and O > 0 and np.isfinite(ref) and ref > 0):
        return False, 'no_open'
    if O >= up_price(ref) - 1e-9:
        return False, 'limit_up'
    return True, 'ok'


def can_sell(D, r, j):
    O = D['O'][r, j]; ref = D['REF'][r, j]
    if not (np.isfinite(O) and O > 0 and np.isfinite(ref) and ref > 0):
        return False, 'no_open'
    if O <= dn_price(ref) + 1e-9:
        return False, 'limit_down'
    return True, 'ok'


def simulate(D, sched, picks, H, slip=SLIP_MAIN, cost_mult=1.0, n_slots=TOPN, drop=None, start_row=None):
    """分批模擬。picks[i]＝第 i 個排程週的欄號 list（None＝該週無訊號→該批續抱到下次）。
    n_slots＝每批份數（None＝該週名單檔數，供股池等權基準用）；slip／cost_mult 控制成本（cost_mult=0＝零成本）。
    drop＝要剔除的交易集合 {(排程序號 i, 欄號 j)}（改留現金）。回傳 (日報酬 Series, 逐筆 DataFrame, 統計 dict)。"""
    dates = D['dates']; n = len(dates); O, C, REF = D['O'], D['C'], D['REF']
    cb = (COMM_B + slip) * cost_mult; cs = (COMM_S + TAX + slip) * cost_mult
    ent_rows = {x['ent_row']: i for i, x in enumerate(sched)}
    first = sched[0]['ent_row'] if start_row is None else start_row
    tr = [dict(cash=1.0 / H, pos={}) for _ in range(H)]          # pos[j]＝dict(v, i, alloc, er, stale, due)
    nav = np.full(n, np.nan); trades = []; st = dict(limit_up=0, no_open=0, ld_delay=0, delisted=0, turnover=0.0)
    prev_total = 1.0

    def close_pos(k, j, p, r, val, how):
        tr[k]['cash'] += val
        trades.append(dict(i=p['i'], j=j, code=D['codes'][j], ent=dates[p['er']], exit=dates[r], how=how, alloc=p['alloc'], net=val / p['alloc'] - 1,
                           delay=p.get('delay', 0)))

    for r in range(first, n):
        i = ent_rows.get(r)
        for k in range(H):
            t = tr[k]
            roll = i is not None and (i % H) == k and picks[i] is not None
            # 先處理賣出：到期部位（含之前賣不掉的）
            for j in list(t['pos']):
                p = t['pos'][j]
                if roll:
                    p['due'] = True
                if p['due']:
                    ok, why = can_sell(D, r, j)
                    if ok:
                        val = p['v'] * O[r, j] / REF[r, j] * (1 - cs)
                        st['turnover'] += val
                        del t['pos'][j]; close_pos(k, j, p, r, val, 'open')
                        continue
                    p['delay'] = p.get('delay', 0) + 1
                    if why == 'limit_down':
                        st['ld_delay'] += 1
                # 沒賣掉或未到期：照常計價
                if np.isfinite(C[r, j]) and np.isfinite(REF[r, j]):
                    p['v'] *= C[r, j] / REF[r, j]; p['stale'] = 0
                else:
                    p['stale'] += 1
                    if p['stale'] >= 60:
                        st['delisted'] += 1
                        del t['pos'][j]; close_pos(k, j, p, r, p['v'] * 0.5, 'delisted')
            if roll:
                lst = [j for j in picks[i] if not (drop and (i, j) in drop)]
                slots = n_slots if n_slots else max(len(picks[i]), 1)
                alloc = t['cash'] / slots
                for j in lst:
                    if j in t['pos']:            # 上一批賣不掉的同一檔：不加碼
                        continue
                    ok, why = can_buy(D, r, j)
                    if not ok:
                        st[why] += 1; continue
                    t['cash'] -= alloc; st['turnover'] += alloc
                    v = alloc / (1 + cb) * C[r, j] / O[r, j]
                    t['pos'][j] = dict(v=v, i=i, alloc=alloc, er=r, stale=0, due=False)
        total = sum(t['cash'] + sum(p['v'] for p in t['pos'].values()) for t in tr)
        nav[r] = total
    s = pd.Series(nav, index=dates).dropna()
    ret = s.pct_change(); ret.iloc[0] = s.iloc[0] - 1
    # 期末仍持有的部位：以最後市值記一筆（未扣賣出成本）
    for k in range(H):
        for j, p in tr[k]['pos'].items():
            trades.append(dict(i=p['i'], j=j, code=D['codes'][j], ent=dates[p['er']], exit=pd.NaT, how='open_at_end', alloc=p['alloc'], net=p['v'] / p['alloc'] - 1, delay=0))
    return ret, pd.DataFrame(trades), st


def build_picks(D, T, sched, cell, n=TOPN):
    c = CELLS[cell] if isinstance(cell, str) else cell
    P, pools, info = [], [], []
    for sc in sched:
        sg = signal(D, T, sc, c['L'])
        if sg is None:
            P.append(None); pools.append(None); info.append(None); continue
        pool, dH, dB = sg
        df = pick(D, pool, dH, dB, c['sig'], n)
        P.append(list(df['j'])); pools.append(list(pool)); info.append(df)
    return P, pools, info


def stats(r, rf=0.0):
    r = pd.Series(r).dropna()
    if len(r) < 20:
        return {}
    eq = (1 + r).cumprod(); yrs = len(r) / 252
    ann = float(eq.iloc[-1] ** (1 / yrs) - 1)
    vol = float(r.std(ddof=1) * math.sqrt(252))
    return dict(n_days=int(len(r)), total=float(eq.iloc[-1] - 1), ann=ann, vol=vol, sharpe=float(r.mean() * 252 / vol) if vol > 0 else None,
                mdd=float((eq / eq.cummax() - 1).min()))


def monthly(r):
    r = pd.Series(r).dropna()
    return (1 + r).groupby(r.index.to_period('M')).prod() - 1


def month_t(a, b):
    """月報酬差（a − b）的平均、t（每月一個觀察值＝月叢集）、勝率。"""
    x = (monthly(a) - monthly(b)).dropna()
    if len(x) < 6 or x.std(ddof=1) == 0:
        return dict(n_months=int(len(x)))
    return dict(n_months=int(len(x)), mean_month=float(x.mean()), t=float(x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))), hit=float((x > 0).mean()))


def cut(r, win):
    return r.loc[win[0]:win[1]]


def e50_ret(D):
    return D['E5'].pct_change()
