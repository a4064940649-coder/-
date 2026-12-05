#!/usr/bin/env python3
"""S138 SOXMA_200 開關的「實作可行性」：避險工具由台指期（S135）換成台灣 50 反 1（00632R）。程式庫。一律 python3 -I -B。

只讀重用：S135 s135lib（base_daily、訊號 build_signal('SOXMA_200')、TX 近月 tx_frame、overlay2［S135 期貨版與現金版］）、
S134 s134lib（metrics、dsr、成本常數）。訊號完全不改。

帳戶（每天）：總值 T＝X＋Y＋V＋C
  X＝正式 SURGE 帳戶（照 base_daily navO／navC 漲跌；內含個股 stockfrac 與 0050 底倉）
  Y＝對 X 內 0050 底倉的扣減（≤0，用 e50O／e50C 含息計價；fund='e50' 時＝賣掉的 0050）
  V＝避險工具市值（U 單位 × 工具價格；00632R、合成工具）
  C＝現金帳（fund='mgn' 時：工具損益與成本累積在 C，同 S135 期貨的保證金假設；fund='e50' 時只放成本以外的 0）
每日順序：隔夜（X、Y、V 用前收→今開）→ 若為調整日，開盤調整 → 盤中（今開→今收）。
調整日：期初第一天與每個 SURGE 換股執行日（exec_day）開盤（月頻，同 S135 M）。工具當天停牌（00632R 2024-12-04～12-10 反分割）
       則順延到工具恢復交易的第一天開盤；fund='e50' 時 0050 也要有交易（0050 2025-06-11～06-17 分割停牌，
       換股日 2025-06-12 落在其中，順延到 2025-06-18）。
目標：風險高時 V*＝sign × k × stockfrac[t−1] × X（開盤）；風險低 V*＝0。sign＝+1（反向 ETF、理想反向）、−1（放空 0050 價格）。
  fund='e50'：同步令 Y＝−|V*|（賣 0050 買反向 ETF；風險低時賣反向 ETF 買回 0050）；|V*| 上限＝(1−stockfrac[t−1])×X（底倉賣光為止）。
             每個調整日先把上一段累積的避險盈虧 V＋Y 掃回 X（成本同 S135 掃 C），再重設（v3 修正）。
  fund='mgn'：只持有 U 單位、損益進 C；每個換股日先把 C 掃回 X（成本同 S135：按 stockfrac 加權個股／0050 單邊成本），再重設 U。
ETF 成本（本題嚴成本）：買＝手續費 0.0399%＋滑價 0.1%；賣＝手續費 0.0399%＋證交稅 0.1%＋滑價 0.1%。0050 與 00632R 同一套。
"""
import sys, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
S135 = HERE.parent / 's135_hedge_switch'
sys.path.insert(0, str(S135))
import s135lib as L5                      # noqa: E402  只讀
L4 = L5.L4
TW = HERE.parents[1]
DAILY = TW / 'raw/tsd_extra/daily'
TRAIN = ('2015-07-02', '2021-12-31')
VALID = ('2022-01-01', '2026-10-31')
ANN = L4.ANN
FEE = 0.001425 * 0.28                     # 0.0399%
ETF_BUY = FEE + 0.001
ETF_SELL = FEE + 0.001 + 0.001
INV_RSPLIT = ('2024-12-11', 7.0)          # 00632R 反分割 7 合 1：此日之前價格 ×7
E50_SPLIT = ('2025-06-18', 0.25)          # 0050 分割 1 拆 4：此日之前價格 ×0.25
metrics, dsr = L4.metrics, L4.dsr
SIG = 'SOXMA_200'


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def grid():
    return [dict(cell='INV_e50_k0.5', kind='etf', inst='inv', fund='e50', k=0.5, select=True),
            dict(cell='INV_e50_k1.0', kind='etf', inst='inv', fund='e50', k=1.0, select=True),
            dict(cell='INV_mgn_k1.0', kind='etf', inst='inv', fund='mgn', k=1.0, select=False),
            dict(cell='CASH_h1.0', kind='s135cash', h=1.0, select=False)]


def load_raw_etf(cache=None):
    """抽 00632R、0050 日 K（raw/tsd_extra/daily 月檔 parquet）。"""
    if cache is not None and Path(cache).exists():
        return pd.read_csv(cache, parse_dates=['date'])
    L = []
    for f in sorted(DAILY.glob('*/*.parquet')):
        x = pd.read_parquet(f, columns=['date', 'code', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change', 'shares'])
        L.append(x[x['code'].isin(['00632R', '0050'])])
    d = pd.concat(L)
    d['date'] = pd.to_datetime(d['date'])
    if cache is not None:
        d.to_csv(cache, index=False)
    return d


def adj_series(d, code, split, dates):
    """回傳以 dates 為索引的 DataFrame：o、c（分割調整後；停牌日沿用前收）、trade（當天有成交）、raw 量值。"""
    x = d[d['code'] == code].set_index('date').sort_index()
    f = np.where(x.index < pd.Timestamp(split[0]), split[1], 1.0)
    o = x['open'] * f; c = x['close'] * f
    o = o.where(o > 0, c)
    out = pd.DataFrame(dict(o=o, c=c, volume=x['volume'], amount=x['amount'], close_raw=x['close'], chg=x['change'])).reindex(dates)
    out['trade'] = out['c'].notna()
    out['c'] = out['c'].ffill()
    out['o'] = out['o'].fillna(out['c'])
    return out


def ideal_inverse(tw50):
    """理想每日重設 −1×：以 0050 價格（分割調整，不含息＝台灣 50 價格指數的代理）建指數。"""
    c = tw50['c'].values; o = tw50['o'].values
    Ic = np.ones(len(c)); Io = np.ones(len(c))
    for i in range(1, len(c)):
        Io[i] = Ic[i - 1] * (1 - (o[i] / c[i - 1] - 1))
        Ic[i] = Ic[i - 1] * (1 - (c[i] / c[i - 1] - 1))
    return pd.DataFrame(dict(o=Io, c=Ic, trade=tw50['trade'].values), index=tw50.index)


def overlay_etf(base, risk, ins, sign, fund, k, start, end, cost_mult=1.0, log=False):
    """ins：DataFrame(o, c, trade)，與 base 同索引。回傳 dict(ret, hedge［|V|/T 收盤］, n_switch, cost_sum, mean_hedge, minC,
    cap_days［底倉不夠、被上限截掉的調整次數］, trades［log=True 時的交易紀錄］)。"""
    b = base.loc[:end]
    idx = b.index
    i0 = max(int(np.searchsorted(idx.values, np.datetime64(pd.Timestamp(start)), side='left')), 1)
    i1 = len(idx)
    navC, navO, sf = b['navC'].values, b['navO'].values, b['stockfrac'].values
    eC, eO, ex = b['e50C'].values, b['e50O'].values, b['exec_day'].values.astype(bool)
    ins = ins.reindex(idx)
    po, pc, trd = ins['o'].values, ins['c'].values, ins['trade'].values.astype(bool)
    rk = risk.reindex(idx).fillna(0.0).values > 0.5
    X, Y, U, C = 1.0, 0.0, 0.0, 0.0
    cur = 0.0; prev = 1.0; n_sw = 0; pending = False; cap_n = 0; n_adj = 0
    out_r = np.full(i1, np.nan); HED = np.full(i1, np.nan); cday = np.zeros(i1); minC = 0.0; trades = []
    deferred = []
    own = 1.0 if fund == 'e50' else 0.0       # e50：V 是帳戶真正持有的資產；mgn：V 是借錢買的，只有損益（在 C）算進淨值（v1 漏了這點，見 PREREG_ADDENDUM）
    for t in range(i0, i1):
        X *= navO[t] / navC[t - 1]; Y *= eO[t] / eC[t - 1]
        if fund == 'mgn' and U != 0.0:
            C += U * (po[t] - pc[t - 1])
        do = bool(ex[t]) or t == i0 or pending
        cost = 0.0
        if do and not trd[t]:
            pending = True; deferred.append(str(idx[t].date())); do = False
        if do:
            pending = False
            sfp = sf[t - 1] if np.isfinite(sf[t - 1]) else 0.0
            ht = k if rk[t] else 0.0
            if fund == 'mgn' and ex[t] and abs(C) > 1e-12:
                cost += C * (sfp * L4.C_STOCK_BUY + (1 - sfp) * L4.C_E50_BUY) if C > 0 else -C * (sfp * L4.C_STOCK_SELL + (1 - sfp) * L4.C_E50_SELL)
                X += C; C = 0.0
            sw = 0.0
            if fund == 'e50' and abs(U * po[t] + Y) > 1e-12:   # 換股日先把避險部位累積的盈虧（V＋Y）掃回 X（成本同 S135 掃 C）；v2 漏了這步
                sw = U * po[t] + Y
                cost += sw * (sfp * L4.C_STOCK_BUY + (1 - sfp) * L4.C_E50_BUY) if sw > 0 else -sw * (sfp * L4.C_STOCK_SELL + (1 - sfp) * L4.C_E50_SELL)
                X += sw; Y -= sw
            tgt = ht * sfp * X
            if fund == 'e50':
                cap = max(1.0 - sfp, 0.0) * X
                if tgt > cap + 1e-12:
                    tgt = cap; cap_n += 1
            Vcur = U * po[t]
            Vt = sign * tgt
            dV = Vt - Vcur
            if abs(dV) > 1e-12:
                cost += (dV * ETF_BUY) if dV > 0 else (-dV * ETF_SELL)
                n_adj += 1
            d50 = 0.0
            if fund == 'e50':
                Yt = -abs(Vt)
                d50 = Yt - Y
                if abs(d50) > 1e-12:
                    cost += (d50 * ETF_BUY) if d50 > 0 else (-d50 * ETF_SELL)
                Y = Yt
            elif fund == 'mgn':
                pass
            U = Vt / po[t]
            if ht != cur:
                n_sw += 1
            cur = ht
            if log and (abs(dV) > 1e-12 or abs(d50) > 1e-12):
                trades.append(dict(date=str(idx[t].date()), T=float(X + Y + own * U * po[t] + C), dV=float(dV), d0050=float(d50), sweep=float(sw), px_open=float(po[t]),
                                   sfp=float(sfp), risk=int(rk[t])))
        if cost > 0:
            cost *= cost_mult
            tot = X + Y + own * U * po[t] + C
            cday[t] = cost / tot
            C -= cost
            if fund == 'e50':                     # 沒有現金帳：成本從 SURGE 帳戶扣（等比例）
                X += C; C = 0.0
        X *= navC[t] / navO[t]; Y *= eC[t] / eO[t]
        if fund == 'mgn' and U != 0.0:
            C += U * (pc[t] - po[t])
        tot = X + Y + own * U * pc[t] + C
        out_r[t] = tot / prev - 1; prev = tot
        HED[t] = abs(U * pc[t]) / tot
        minC = min(minC, C / tot)
    r = pd.Series(out_r[i0:], index=idx[i0:])
    return dict(ret=r, hedge=pd.Series(HED[i0:], index=idx[i0:]), n_switch=int(n_sw), n_adj=int(n_adj), cost_sum=float(cday[i0:].sum()),
                risk_frac=float(rk[i0:].mean()), mean_hedge=float(np.nanmean(HED[i0:])), minC=float(minC), cap_n=int(cap_n),
                deferred=deferred, trades=trades)


class World:
    """一次載入全部序列。"""
    def __init__(self, cache=None):
        self.base = L5.load_base()
        self.dates = self.base.index
        self.risk = L5.build_signal(SIG, self.dates)
        self.tx = L5.tx_frame(self.dates)
        d = load_raw_etf(cache)
        self.raw = d
        self.inv = adj_series(d, '00632R', INV_RSPLIT, self.dates)
        self.tw50 = adj_series(d, '0050', E50_SPLIT, self.dates)
        self.ideal = ideal_inverse(self.tw50)

    def run(self, c, start, end, cost_mult=1.0, log=False):
        if c['kind'] == 's135cash':
            o = L5.overlay2(self.base, self.tx, self.risk, 'cash', 'M', c['h'], start, end, cost_mult=cost_mult)
            o.update(n_adj=None, cap_n=0, deferred=[], trades=[])
            return o
        if c['kind'] == 's135fut':
            o = L5.overlay2(self.base, self.tx, self.risk, 'fut', 'M', c['h'], start, end, cost_mult=cost_mult)
            o.update(n_adj=None, cap_n=0, deferred=[], trades=[])
            return o
        ins, sign = {'inv': (self.inv, 1), 'ideal': (self.ideal, 1), 'short50': (self.tw50, -1)}[c['inst']]
        ins = ins[['o', 'c', 'trade']].copy()
        if c['fund'] == 'e50' or c['inst'] in ('ideal', 'short50'):   # 要賣買 0050（或以 0050 計價）：兩檔都要有交易才調整
            ins['trade'] = ins['trade'].values & self.tw50['trade'].values
        return overlay_etf(self.base, self.risk, ins, sign, c['fund'], c['k'], start, end, cost_mult=cost_mult, log=log)
