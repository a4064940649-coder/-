#!/usr/bin/env python3
"""S127 共用程式庫：庫藏股董事會決議公告後買進（個股波段）。一律 python3 -I -B；不改任何既有檔。

資料（全部只讀）：
* 事件名單：官方資料倉庫 tw-stock-data 的 data/meta/treasury_buyback.csv（MOPS「買回自己公司股份彙總統計表」，只有董事會決議日、沒有公告時間）。
  只用 market、stock_id、board_date 三欄；「*_now」結果欄是今天的最終狀態，一律不用。
* 公告時間：同倉庫 data/mops/news/2010～2026.csv（MOPS 重大訊息主旨，含日期與時間）。本資料夾 mops_news_buyback.csv.gz＝主旨含「買回」的列。
* 價格：正式面板 data_panel/panel（上市普通股，2004-01-02～2026-10-22；adj＝還原收盤、open／close_raw＝原始價、value＝成交金額）。
* 0050：raw/e50_tr_official/etf_0050_tr.csv（含息還原收盤，2015-01-05 起）＋raw/tsd_extra/daily 的 0050 原始開收盤（2015 起）。
* SURGE：agents/official_nav/out_v2（navs_official_v2 的 E0|W10_70、trades_E0.csv），只讀。
"""
import math, sys
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
AG = HERE.parent
ROOT = AG.parent
PANEL = ROOT / 'data_panel' / 'panel'
TSD = ROOT / 'raw' / 'tsd_extra'
E50 = ROOT / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv'
SURGE_TRADES = AG / 'official_nav' / 'out_v2' / 'trades_E0.csv'
SURGE_NAV = AG / 'official_nav' / 'out_v2' / 'navs_official_v2.csv.gz'
SURGE_COL = 'E0|W10_70'
NEWS = HERE / 'mops_news_buyback.csv.gz'
TREAS = HERE / 'treasury_buyback.csv.gz'

BUY = 0.001425            # 買進手續費（不打折）
SELL = 0.001425 + 0.003   # 賣出手續費＋證交稅
SLIP_MAIN, SLIP_ALT = 0.003, 0.001
E50_BUY = 0.001425 + 0.001            # 0050 買：手續費＋滑價 0.1%
E50_SELL = 0.001425 + 0.001 + 0.001   # 0050 賣：手續費＋ETF 證交稅 0.1%＋滑價 0.1%
POOL_V20 = 3e7
DEDUP = 60
NSLOT = 20
TRAIN = ('2011-01-01', '2019-12-31')     # 以公告日計
VALID = ('2020-11-01', '2026-10-31')
CELLS = {
    'G1': dict(H=20, drop=False), 'G2': dict(H=40, drop=False), 'G3': dict(H=60, drop=False),
    'G4': dict(H=20, drop=True), 'G5': dict(H=40, drop=True), 'G6': dict(H=60, drop=True),
}
# 公告主旨比對規則（事前寫死）
INC = '買回'
INC2 = '董事會|決議|通過'
EXC = '屆滿|完畢|執行情形|執行狀況|執行結果|累積|累計|基準日|未執行|轉讓辦法|百分之|％|%|億元|一定標準'
MATCH_DAYS = 5     # 公告日須落在 [董事會決議日, 決議日＋5 個日曆日]


def tick(p):
    p = np.asarray(p, float)
    return np.select([p < 10, p < 50, p < 100, p < 500, p < 1000], [0.01, 0.05, 0.1, 0.5, 1.0], 5.0)


def cluster_t(v, g):
    """月叢集穩健 t（CR0 × G/(G−1)）。"""
    v = np.asarray(v, float); g = np.asarray(g)
    ok = np.isfinite(v); v = v[ok]; g = g[ok]
    n = len(v)
    if n < 3:
        return None
    m = v.mean()
    s = pd.Series(v - m).groupby(g).sum().to_numpy()
    G = len(s)
    if G < 3:
        return None
    var = (s ** 2).sum() / n ** 2 * G / (G - 1)
    return float(m / math.sqrt(var)) if var > 0 else None


# ---------------------------------------------------------------- 事件
def build_events():
    """庫藏股彙總表（上市 sii）每一列 → 找公告時間。回傳 (events DataFrame, 診斷 dict)。不碰任何價格。"""
    t = pd.read_csv(TREAS, dtype=str)
    t = t[t['market'] == 'sii'].copy()
    t['bd'] = pd.to_datetime(t['board_date'], errors='coerce')
    t = t[(t['bd'] >= '2010-06-01')].dropna(subset=['bd']).sort_values(['stock_id', 'bd']).reset_index(drop=True)
    n = pd.read_csv(NEWS, dtype=str)
    n['d'] = pd.to_datetime(n['date']); s = n['subject'].astype(str)
    n['hit'] = s.str.contains(INC) & s.str.contains(INC2) & ~s.str.contains(EXC)
    g = {k: v.sort_values(['d', 'time']) for k, v in n[n['hit']].groupby('stock_id')}
    rows = []
    for r in t.itertuples():
        v = g.get(r.stock_id)
        hit = None
        if v is not None:
            w = v[(v['d'] >= r.bd) & (v['d'] <= r.bd + pd.Timedelta(days=MATCH_DAYS))]
            if len(w):
                hit = w.iloc[0]
        rows.append(dict(code=r.stock_id, name=r.name, board_date=r.bd, purpose=r.purpose,
                         ann_date=None if hit is None else hit['d'], ann_time=None if hit is None else hit['time'],
                         subject=None if hit is None else hit['subject']))
    ev = pd.DataFrame(rows)
    ev['ann_date'] = pd.to_datetime(ev['ann_date'])
    return ev, dict(n_table_rows_sii=int(len(t)), n_news_rows_with_buyback=int(len(n)), n_news_hit=int(n['hit'].sum()))


# ---------------------------------------------------------------- 價格面板
class Px:
    def __init__(self):
        D = {k: pd.read_parquet(PANEL / f'{k}.parquet') for k in ('adj', 'close_raw', 'open', 'value')}
        self.idx = D['adj'].index
        cols = [c for c in D['adj'].columns if not str(c).startswith('91')]
        self.cols = np.array(cols); self.ci = {c: i for i, c in enumerate(cols)}
        A = D['adj'][cols].to_numpy(float); C = D['close_raw'][cols].to_numpy(float)
        O = D['open'][cols].to_numpy(float); V = D['value'][cols].to_numpy(float)
        self.A, self.C, self.O, self.V = A, C, O, V
        self.T, self.N = A.shape
        self.has = np.isfinite(C) & (C > 0) & np.isfinite(A)
        self.hasO = self.has & np.isfinite(O) & (O > 0)
        with np.errstate(invalid='ignore', divide='ignore'):
            self.AO = np.where(self.hasO, O * A / C, np.nan)            # 還原開盤
        self.AF = pd.DataFrame(np.where(self.has, A, np.nan)).ffill().to_numpy()   # 還原收盤（往後補）
        CFp = pd.DataFrame(np.where(self.has, C, np.nan)).ffill().shift(1).to_numpy()
        AFp = pd.DataFrame(self.AF).shift(1).to_numpy()
        with np.errstate(invalid='ignore', divide='ignore'):
            f = (C / CFp) / (A / AFp)                                   # 除權息因子（當日有成交才算得出）
        f = np.where(np.isfinite(f) & (f > 0.3) & (f <= 1 + 1e-9), f, 1.0)
        ref = CFp * f
        lr = np.where(self.idx < pd.Timestamp('2015-06-01'), 0.07, 0.10)[:, None]
        tu = tick(np.nan_to_num(ref * (1 + lr), nan=10.0)); td = tick(np.nan_to_num(ref * (1 - lr), nan=10.0))
        self.LIMUP = np.floor(np.round(ref * (1 + lr) / tu, 6)) * tu
        self.LIMDN = np.ceil(np.round(ref * (1 - lr) / td, 6)) * td
        with np.errstate(invalid='ignore'):
            self.upO = self.hasO & (O >= self.LIMUP - 1e-9)
            self.dnO = self.hasO & (O <= self.LIMDN + 1e-9)
        v = pd.DataFrame(np.where(self.has, V, np.nan))
        self.V20 = v.rolling(20, min_periods=15).mean().to_numpy()
        self.POOL = self.has & np.isfinite(self.V20) & (self.V20 >= POOL_V20)     # t 日收盤可判定
        with np.errstate(invalid='ignore', divide='ignore'):
            self.R20 = self.AF / pd.DataFrame(self.AF).shift(20).to_numpy() - 1
        self.last = np.array([np.flatnonzero(self.has[:, j])[-1] if self.has[:, j].any() else -1 for j in range(self.N)])
        # 0050
        e = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
        self.E50C = e.reindex(self.idx).ffill().to_numpy(float)          # 2015-01-05 起
        sys.path.insert(0, str(TSD))
        import tsd_extra_load as XL
        d = XL.load('daily', '2015-01-01', '2026-12-31', columns=['date', 'code', 'open', 'close'])
        d = d[d['code'] == '0050']; d['date'] = pd.to_datetime(d['date']); d = d.drop_duplicates('date', keep='last').set_index('date')
        o = pd.to_numeric(d['open'], errors='coerce').reindex(self.idx); c = pd.to_numeric(d['close'], errors='coerce').reindex(self.idx)
        self.E50O = np.where((o > 0) & (c > 0), self.E50C * (o / c).to_numpy(float), np.nan)   # 含息還原開盤

    def entry_row(self, ann_date):
        """嚴格晚於公告日（日曆日）的第一個交易列。"""
        return int(np.searchsorted(self.idx.values, np.datetime64(pd.Timestamp(ann_date)), side='right'))

    def pool_ret(self, e, x):
        """同日同股池等權（買進持有）：成分＝e−1 日收盤時的股池（不前視）；e 日開盤買、x 日開盤賣（x 日無開盤用前一日還原收盤）。不扣成本。"""
        m = self.POOL[e - 1] & np.isfinite(self.AO[e])
        px = np.where(np.isfinite(self.AO[x]), self.AO[x], self.AF[x - 1])
        r = px[m] / self.AO[e][m] - 1
        r = r[np.isfinite(r)]
        return float(r.mean()), int(len(r))

    def trade(self, j, e, H):
        """e 列開盤買、e+H 列開盤賣。回傳 dict；status：ok／limit_up／no_open／open（出場超出面板尾）。"""
        if e >= self.T:
            return dict(status='beyond')
        if not self.hasO[e, j]:
            return dict(status='no_open')
        if self.upO[e, j]:
            return dict(status='limit_up')
        x = e + H; how = 'open'; delay = 0
        if x >= self.T:
            return dict(status='open', e=e)
        while True:
            if x >= self.T:
                how = 'panel_end'; break
            if self.hasO[x, j] and not self.dnO[x, j]:
                break
            if self.dnO[x, j]:
                delay += 1
            if x > self.last[j]:
                how = 'delisted'; break
            x += 1
        if how == 'open':
            px = self.AO[x, j]
        elif how == 'delisted':
            x = int(self.last[j]); px = self.AF[x, j]
        else:
            return dict(status='open', e=e)
        return dict(status='ok', e=e, x=int(x), x_nom=e + H, how=how, ld_delay=delay, gross=float(px / self.AO[e, j] - 1))


def net(gross, slip):
    return (1 + gross) * (1 - SELL - slip) / (1 + BUY + slip) - 1


def candidates(P, ev):
    """事件 → 候選（已定進場列、去重、股池）。不計算任何報酬。"""
    x = ev.dropna(subset=['ann_date']).copy()
    x = x[x['code'].isin(P.ci)]
    x['e'] = [P.entry_row(d) for d in x['ann_date']]
    x = x[(x['e'] >= 21) & (x['e'] < P.T)].sort_values(['code', 'e', 'ann_time']).reset_index(drop=True)
    keep = []; last = {}
    for r in x.itertuples():
        if r.code in last and r.e - last[r.code] < DEDUP:
            keep.append(False); continue
        last[r.code] = r.e; keep.append(True)
    x['first60'] = keep
    j = np.array([P.ci[c] for c in x['code']]); s = x['e'].to_numpy() - 1
    x['j'] = j
    x['pool'] = P.POOL[s, j]
    x['v20'] = P.V20[s, j]
    x['r20'] = P.R20[s, j]
    x['entry_date'] = P.idx[x['e'].to_numpy()]
    return x


def run_cell(P, cand, cell, period):
    """回傳逐筆 DataFrame（含未完成者 status=open，供組合用）。period 以公告日計。"""
    c = CELLS[cell]; H = c['H']
    x = cand[cand['first60'] & cand['pool'] & (cand['ann_date'] >= period[0]) & (cand['ann_date'] <= period[1])]
    if c['drop']:
        x = x[x['r20'] < -0.10]
    out = []
    for r in x.itertuples():
        t = P.trade(int(r.j), int(r.e), H)
        d = dict(code=r.code, ann_date=str(r.ann_date.date()), ann_time=r.ann_time, entry=str(P.idx[r.e].date()), ym=P.idx[r.e].strftime('%Y-%m'),
                 yr=int(P.idx[r.e].year), v20=float(r.v20), r20=float(r.r20), **t)
        if t['status'] == 'ok':
            d['exit'] = str(P.idx[t['x']].date())
            d['net'] = net(t['gross'], SLIP_MAIN); d['net_s01'] = net(t['gross'], SLIP_ALT)
            xb = t['x_nom']
            pr, pn = P.pool_ret(t['e'], xb)
            d['pool'] = pr; d['pool_n'] = pn
            d['ex_pool'] = d['net'] - pr                                   # 判定用：策略扣成本、基準不扣（偏嚴）
            d['ex_pool_samecost'] = d['net'] - net(pr, SLIP_MAIN)          # 參考：基準也扣同樣成本
            b = P.E50O[xb] / P.E50O[t['e']] - 1 if np.isfinite(P.E50O[xb]) and np.isfinite(P.E50O[t['e']]) else np.nan
            d['e50'] = b; d['ex50'] = d['net'] - b
        out.append(d)
    return pd.DataFrame(out)


def summ(T):
    if T is None or len(T) == 0:
        return dict(n=0)
    st = T['status'].value_counts().to_dict()
    d = T[T['status'] == 'ok']
    o = dict(n_candidates=int(len(T)), status=st, n=int(len(d)))
    if len(d) < 3:
        return o
    r = lambda v: None if v is None or not np.isfinite(v) else round(float(v), 3)
    netv = d['net'].to_numpy()
    o.update(months=int(d['ym'].nunique()), net_mean_pct=r(netv.mean() * 100), net_median_pct=r(np.median(netv) * 100), win_pct=r((netv > 0).mean() * 100),
             gross_mean_pct=r(d['gross'].mean() * 100), t_net=r(cluster_t(netv, d['ym'])),
             net_slip01_mean_pct=r(d['net_s01'].mean() * 100), t_net_slip01=r(cluster_t(d['net_s01'], d['ym'])),
             ex50_mean_pct=r(d['ex50'].mean() * 100), t_ex50=r(cluster_t(d['ex50'], d['ym'])), n_ex50=int(d['ex50'].notna().sum()),
             pool_mean_pct=r(d['pool'].mean() * 100), ex_pool_mean_pct=r(d['ex_pool'].mean() * 100), t_ex_pool=r(cluster_t(d['ex_pool'], d['ym'])),
             ex_pool_samecost_mean_pct=r(d['ex_pool_samecost'].mean() * 100), t_ex_pool_samecost=r(cluster_t(d['ex_pool_samecost'], d['ym'])),
             ex_pool_median_pct=r(d['ex_pool'].median() * 100),
             net_drop_top5_pct=r(np.sort(netv)[:-5].mean() * 100) if len(netv) > 10 else None,
             ex_pool_drop_top5_pct=r(d['ex_pool'].sort_values().iloc[:-5].mean() * 100) if len(d) > 10 else None,
             ld_delayed=int((d['ld_delay'] > 0).sum()), delisted_exit=int((d['how'] == 'delisted').sum()),
             by_year={int(k): dict(n=int(len(g)), net_pct=r(g['net'].mean() * 100), ex50_pct=r(g['ex50'].mean() * 100), ex_pool_pct=r(g['ex_pool'].mean() * 100))
                      for k, g in d.groupby('yr')})
    return o


def sha(p):
    import hashlib
    return hashlib.sha256(open(p, 'rb').read()).hexdigest()
