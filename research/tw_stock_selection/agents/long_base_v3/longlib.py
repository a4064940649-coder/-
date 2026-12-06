#!/usr/bin/env python3
"""LONG-BASE 共用小工具：2008～2026 長期帳戶基底＋overlay 成績單。一律 python3 -I -B。只讀，不寫任何檔（寫檔由呼叫者決定）。

基底（本資料夾，build_base_v3.py 產生；欄位說明見 README.txt）
  load_base(version='v3', cost='strict') -> DataFrame（index＝date；navC navO stockfrac e50C e50O exec_day sig_day）
      version：'v3'（主口徑）｜'v2'（敏感度）；cost：'strict'（嚴成本）｜'x2'（成本 ×2）
  base_nav(version='v3', cost='strict') -> Series（原版帳戶收盤淨值 navC，100 萬起）
  e50_nav(version='v3') -> Series（0050 含息收盤指數，可當基準）
  nav_from_returns(r, start_value=1e6, index=None) -> Series（日報酬→淨值；index 給基底日期時，r 之前的第一天補起始值）

成績單（給一條逐日淨值 nav，pd.Series、index＝交易日、任何起始金額皆可）
  seg_table(nav, n_trials=1, sr_var_ann=0.25) -> dict  分段：2008-01～2015-06、2015-07～2018-12、2019-01～2026-10、全期
  train_valid(nav, n_trials=1, sr_var_ann=0.25) -> dict  訓練 2008-01～2018-12／驗證 2019-01～2026-10
  bears(nav) -> dict                                     七段空頭段內跌幅（段落＝s75 FINDINGS／s75lib.BEARS）
  yearly(nav) -> dict{年: 報酬}                           年底÷前一年底−1（第一年以第一天為基底；同 s75lib.yearly_table）
  dsr(sr_ann, n_obs, n_trials, skew, kurt, sr_var_ann=0.25) -> float  Deflated Sharpe（同 s134lib.dsr）
  window(nav, a, b, n_trials=1, sr_var_ann=0.25) -> dict   任意月份區間 a、b＝'YYYY-MM'（含）
  report(nav, n_trials, bench=None, sr_var_ann=0.25) -> dict  以上全部；bench（例如 base_nav()）有給時另附同口徑的對照與差
  diff(rep_a, rep_b) -> dict                             兩份 report 的差（a−b，百分點）

口徑（每一段）
  區間：a 月第一個交易日～b 月最後一個交易日；基底＝a 月之前最後一個交易日收盤（資料第一天 2008-01-02 之前沒有資料，所以 2008-01 起的段以 2008-01-02 為基底）。
  日報酬＝區間內每天 nav[t]/nav[t−1]−1（n_days 筆）。
  CAGR（主）＝(Π(1+r))^(245/n_days)−1（年化 245 日）；CAGR_cal＝(nav 末/nav 基底)^(365.25/日曆天數)−1（s75 公布值的寫法，對帳用）。
  maxDD：含基底那一天的淨值序列峰到谷（全期＝s75 dd_info）。Sharpe＝mean/sd(ddof=1)×√245（0 利率）。Calmar＝CAGR/|maxDD|。
  skew、kurt（非超額，常態＝3）用於 DSR；DSR 試驗數由呼叫者給、年化 Sharpe 變異數預設 0.25。
  空頭段內跌幅：nav.loc[段首:段尾] 峰到谷（不含段前一天；同 s75lib.bear_block）。

範例
  import sys; sys.path.insert(0, '<repo>/research/tw_stock_selection/agents/long_base_v3'); import longlib as LB
  b = LB.load_base('v3')                      # 主口徑
  nav = my_overlay(b)                         # 自己的 overlay：回傳逐日淨值（index 同 b.index 或其子集）
  rep = LB.report(nav, n_trials=4191, bench=LB.base_nav('v3'))
  rep['seg']['全期']['CAGR'], rep['bears']['2008']['mdd'], rep['vs_bench']['seg']['全期']['CAGR_pp']
"""
import math
from pathlib import Path
from statistics import NormalDist
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
ANN = 245
SRV = 0.25
END_MONTH = '2026-10'
SEGS = {'2008-01～2015-06': ('2008-01', '2015-06'), '2015-07～2018-12': ('2015-07', '2018-12'),
        '2019-01～2026-10': ('2019-01', END_MONTH), '全期': ('2008-01', END_MONTH)}
TV = {'訓練_2008-01～2018-12': ('2008-01', '2018-12'), '驗證_2019-01～2026-10': ('2019-01', END_MONTH)}
BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018': ('2018-01-01', '2018-12-31'), '2020上半': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
FILES = {('v3', 'strict'): 'base_daily_v3.csv.gz', ('v3', 'x2'): 'base_daily_v3_x2.csv.gz',
         ('v2', 'strict'): 'base_daily_v2.csv.gz', ('v2', 'x2'): 'base_daily_v2_x2.csv.gz'}
_CACHE = {}


# ---------------------------------------------------------------- 基底
def load_base(version='v3', cost='strict'):
    cost = {'strict_x2': 'x2'}.get(cost, cost)
    k = (version, cost)
    if k not in _CACHE:
        df = pd.read_csv(HERE / FILES[k], parse_dates=['date']).set_index('date')
        df['exec_day'] = df['exec_day'].astype(bool); df['sig_day'] = df['sig_day'].astype(bool)
        _CACHE[k] = df
    return _CACHE[k].copy()


def base_nav(version='v3', cost='strict'):
    return load_base(version, cost)['navC'].rename(f'base_{version}_{cost}')


def e50_nav(version='v3'):
    s = load_base(version)['e50C']
    return (s / s.iloc[0] * 1e6).rename('e0050')


def nav_from_returns(r, start_value=1e6, index=None):
    r = pd.Series(r).dropna()
    nav = (1 + r).cumprod() * start_value
    if index is not None:
        pre = pd.DatetimeIndex(index)[pd.DatetimeIndex(index) < r.index[0]]
        if len(pre):
            nav = pd.concat([pd.Series([start_value], index=[pre[-1]]), nav])
    return nav


# ---------------------------------------------------------------- 統計
def dsr(sr_ann, n_obs, n_trials, skew=0.0, kurt=3.0, sr_var_ann=SRV):
    """Deflated Sharpe Ratio（Bailey & López de Prado 2014）；與 agents/s134_*/s134lib.dsr 同式。n_trials＝1 時不扣多重試驗。"""
    nd = NormalDist()
    sr = sr_ann / math.sqrt(ANN)
    if n_trials <= 1:
        e_max = 0.0
    else:
        v = sr_var_ann / ANN; g = 0.5772156649
        e_max = math.sqrt(v) * ((1 - g) * nd.inv_cdf(1 - 1 / n_trials) + g * nd.inv_cdf(1 - 1 / (n_trials * math.e)))
    den = math.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr * sr))
    return float(nd.cdf((sr - e_max) * math.sqrt(n_obs - 1) / den))


def _dd(s):
    dd = s / s.cummax() - 1
    tr = dd.idxmin(); pk = s.loc[:tr].idxmax()
    rec = s.loc[tr:][s.loc[tr:] >= s.loc[pk]]
    return float(dd.min()), str(pk.date()), str(tr.date()), (str(rec.index[0].date()) if len(rec) else None)


def _bounds(idx, a, b):
    pa, pb = pd.Period(a, 'M'), pd.Period(b, 'M')
    w = idx[(idx >= pa.to_timestamp()) & (idx <= pb.to_timestamp(how='end'))]
    pre = idx[idx < w[0]]
    return (pre[-1] if len(pre) else w[0]), w[0], w[-1]


def window(nav, a, b, n_trials=1, sr_var_ann=SRV):
    nav = pd.Series(nav).dropna().astype(float)
    d0, w0, w1 = _bounds(nav.index, a, b)
    s = nav.loc[d0:w1]
    r = s.pct_change().iloc[1:]
    n = len(r)
    g = float((1 + r).prod())
    cagr = g ** (ANN / n) - 1
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    cagr_cal = float((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1)
    mdd, pk, tr, rec = _dd(s)
    sd = float(r.std(ddof=1))
    sh = float(r.mean() / sd * math.sqrt(ANN)) if sd > 0 else float('nan')
    sk, ku = float(r.skew()), float(r.kurt() + 3)
    return dict(base=str(d0.date()), start=str(r.index[0].date()), end=str(r.index[-1].date()), n_days=int(n), total_ret=g - 1,
                CAGR=float(cagr), CAGR_cal=cagr_cal, maxDD=mdd, dd_peak=pk, dd_trough=tr, dd_recovered=rec,
                sharpe=sh, calmar=float(cagr / abs(mdd)) if mdd < 0 else float('nan'), vol=sd * math.sqrt(ANN), skew=sk, kurt=ku,
                dsr=dsr(sh, n, n_trials, sk, ku, sr_var_ann), n_trials=int(n_trials))


def seg_table(nav, n_trials=1, sr_var_ann=SRV):
    return {k: window(nav, a, b, n_trials, sr_var_ann) for k, (a, b) in SEGS.items()}


def train_valid(nav, n_trials=1, sr_var_ann=SRV):
    return {k: window(nav, a, b, n_trials, sr_var_ann) for k, (a, b) in TV.items()}


def bears(nav):
    nav = pd.Series(nav).dropna().astype(float)
    o = {}
    for k, (a, b) in BEARS.items():
        s = nav.loc[a:b]
        mdd, pk, tr, _ = _dd(s)
        o[k] = dict(window=[a, b], mdd=mdd, peak=pk, trough=tr, seg_ret=float(s.iloc[-1] / s.iloc[0] - 1))
    return o


def yearly(nav):
    nav = pd.Series(nav).dropna().astype(float)
    ye = nav.groupby(nav.index.year).last()
    prev = nav.iloc[0]; out = {}
    for y, v in ye.items():
        out[int(y)] = float(v / prev - 1); prev = v
    return out


def report(nav, n_trials, bench=None, sr_var_ann=SRV):
    rep = dict(seg=seg_table(nav, n_trials, sr_var_ann), train_valid=train_valid(nav, n_trials, sr_var_ann), bears=bears(nav), yearly=yearly(nav),
               n_trials=int(n_trials), sr_var_ann=sr_var_ann, ann_days=ANN)
    if bench is not None:
        rb = report(bench, n_trials, None, sr_var_ann)
        rep['bench'] = rb
        rep['vs_bench'] = diff(rep, rb)
    return rep


def diff(ra, rb):
    """a−b；CAGR／maxDD／total_ret／段內跌幅／逐年以百分點，Sharpe／Calmar／DSR 原單位。"""
    def blk(x, y):
        return dict(CAGR_pp=(x['CAGR'] - y['CAGR']) * 100, CAGR_cal_pp=(x['CAGR_cal'] - y['CAGR_cal']) * 100, maxDD_pp=(x['maxDD'] - y['maxDD']) * 100,
                    sharpe=x['sharpe'] - y['sharpe'], calmar=x['calmar'] - y['calmar'], dsr=x['dsr'] - y['dsr'])
    return dict(seg={k: blk(ra['seg'][k], rb['seg'][k]) for k in ra['seg']},
                train_valid={k: blk(ra['train_valid'][k], rb['train_valid'][k]) for k in ra['train_valid']},
                bears_pp={k: (ra['bears'][k]['mdd'] - rb['bears'][k]['mdd']) * 100 for k in ra['bears']},
                yearly_pp={y: (ra['yearly'][y] - rb['yearly'][y]) * 100 for y in ra['yearly'] if y in rb['yearly']})


def brief(rep, keys=('CAGR', 'maxDD', 'sharpe', 'calmar', 'dsr')):
    """把 report 縮成好印的小表（百分比取 2 位）。"""
    f = lambda k, v: round(v * 100, 2) if k in ('CAGR', 'CAGR_cal', 'maxDD', 'total_ret') else round(v, 3)
    return dict(seg={s: {k: f(k, x[k]) for k in keys} for s, x in rep['seg'].items()},
                train_valid={s: {k: f(k, x[k]) for k in keys} for s, x in rep['train_valid'].items()},
                bears={k: round(x['mdd'] * 100, 2) for k, x in rep['bears'].items()},
                yearly={y: round(v * 100, 2) for y, v in rep['yearly'].items()})
