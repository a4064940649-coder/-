"""NEW-10 US23-01 共用函式：美股 23 小時交易新制（台北 2026-12-07 10:00 上路）事件研究。

只用本機台股資料（已登錄於 data_catalog/DATA_MAP.md）：
  加權指數日K  raw/ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz（1986～2026-12-04；DATA_MAP 第九節，台股端核對 99.96%）
  上市櫃日K    raw/tsd_extra/daily/<年>/<年-月>.parquet（2015～）
  上市日K舊    raw/pre2015/asoul_twse_2007_2015H1.csv.gz（2007～2015H1，只取 2008～2014；無 0050）
  除權息參考價 raw/twt49u/twse-exright/（2014-01-16～）
  減資參考價   raw/twse_reduce/twse_reduce_events.csv（2015-08～）
  0050 分割    raw/e50_tr_official/etf_0050_events.csv（2025-06-18 一拆四）
  PIT 產業別   agents/o_lc_sector_rotation_pit/raw/industry_pit.csv（上市；2015-05 起有日期快照，之前回溯）

交易日曆：加權指數有值的日子（市場層級；不用 0050 日期，MON-40）。
嚴禁讀取 >= 2026-12-07 的真實資料：所有讀檔函式都帶 max_date，dryrun／baseline 一律設 BASE_END，
讀入後立刻丟掉 > max_date 的列並記錄丟掉幾列（現在檔案中不存在這些日期）。
"""
from __future__ import annotations

import glob
import hashlib
import math
from datetime import date, datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

ROOT = Path('/home/user/-/research/tw_stock_selection')
RAW = ROOT / 'raw'
OUT = ROOT / 'agents' / 'new10'

BREAK = pd.Timestamp('2026-12-07')        # 新制第一個台股交易日（夜盤台北 10:00 起）
BASE_END = pd.Timestamp('2026-12-04')     # 新制前最後一個台股交易日
MAIN_BASE_START = pd.Timestamp('2023-12-07')   # 主檢定基準窗＝新制前 3 年
WIN_END = {'3m': pd.Timestamp('2027-03-06'), '6m': pd.Timestamp('2027-06-06')}
MIN_POST_DAYS = {'3m': 55, '6m': 110}

TAIEX_FILE = RAW / 'ext_usmkt/tables/by_source/TAIEX__cnyes.csv.gz'
TSD_DIR = RAW / 'tsd_extra/daily'
ASOUL_FILE = RAW / 'pre2015/asoul_twse_2007_2015H1.csv.gz'
TWT49U_DIR = RAW / 'twt49u/twse-exright'
REDUCE_FILE = RAW / 'twse_reduce/twse_reduce_events.csv'
E50_EVENTS = RAW / 'e50_tr_official/etf_0050_events.csv'
INDUSTRY_PIT = ROOT / 'agents/o_lc_sector_rotation_pit/raw/industry_pit.csv'

# 產業分組（證交所官方產業別；AI 供應鏈＝伺服器／晶片／零組件三大類的代理，非官方 AI 名單）
AI_INDUSTRIES = {'半導體業', '電腦及週邊設備業', '電子零組件業'}
ELEC_INDUSTRIES = {'半導體業', '電腦及週邊設備業', '光電業', '通信網路業', '電子零組件業',
                   '電子通路業', '資訊服務業', '其他電子業', '數位雲端'}
EXCLUDE_INDUSTRIES = {'未分類'}
LIQ_AMT = 5e7      # 前 20 日平均成交值 >= 5,000 萬
LIQ_PX = 10.0      # 前一日收盤 >= 10 元

NY = ZoneInfo('America/New_York')

# 美股休市（平日）：當天台北時段沒有夜盤（夜盤交易日＝美東日期 d 的 session 從 d-1 21:00 開始）。
# 假設：夜盤沿用 NYSE／Nasdaq 交易日曆（待日後以交易所公告確認）。
US_HOLIDAYS_POST = ['2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26',
                    '2027-05-31', '2027-06-18']

READ_LOG: list[str] = []


def sha256(p) -> str:
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _cut(df: pd.DataFrame, max_date: pd.Timestamp, name: str) -> pd.DataFrame:
    n0 = len(df)
    df = df[df['date'] <= max_date]
    READ_LOG.append(f'{name}: 讀 {n0} 列，丟掉 > {max_date.date()} 的 {n0 - len(df)} 列')
    return df


def is_us_dst(d: pd.Timestamp) -> bool:
    """台北 d 日 09:00（UTC 01:00）時美東是否為夏令時間。"""
    t = datetime(d.year, d.month, d.day, 1, 0, tzinfo=timezone.utc).astimezone(NY)
    return bool(t.dst() and t.dst().total_seconds() > 0)


# ----------------------------------------------------------------- 讀檔
def load_taiex(max_date: pd.Timestamp, start='2007-01-01') -> pd.DataFrame:
    t = pd.read_csv(TAIEX_FILE)
    t['date'] = pd.to_datetime(t['date'])
    t = _cut(t, max_date, 'TAIEX')
    t = t[t['date'] >= pd.Timestamp(start)].sort_values('date').reset_index(drop=True)
    return t[['date', 'open', 'high', 'low', 'close']]


def calendar(max_date: pd.Timestamp) -> pd.DatetimeIndex:
    return pd.DatetimeIndex(load_taiex(max_date)['date'])


def load_tsd(max_date: pd.Timestamp, start='2015-01-01', codes=None, twse_only=True) -> pd.DataFrame:
    files = []
    for f in sorted(glob.glob(str(TSD_DIR / '*' / '*.parquet'))):
        ym = Path(f).stem  # YYYY-MM
        if ym < start[:7] or ym > max_date.strftime('%Y-%m'):
            continue
        files.append(f)
    cols = ['date', 'code', 'market', 'open', 'high', 'low', 'close', 'amount']
    parts = []
    for f in files:
        d = pd.read_parquet(f, columns=cols)
        if twse_only:
            d = d[d['market'] == 'twse']
        if codes is not None:
            d = d[d['code'].isin(codes)]
        parts.append(d)
    d = pd.concat(parts, ignore_index=True)
    d['date'] = pd.to_datetime(d['date'])
    d = _cut(d, max_date, 'tsd_daily')
    return d.drop(columns=['market'])


def load_asoul(start='2008-01-01', end='2014-12-31', codes=None) -> pd.DataFrame:
    a = pd.read_csv(ASOUL_FILE, dtype={'code': str})
    a['date'] = pd.to_datetime(a['date'])
    a = a[(a['date'] >= pd.Timestamp(start)) & (a['date'] <= pd.Timestamp(end))]
    if codes is not None:
        a = a[a['code'].isin(codes)]
    READ_LOG.append(f'asoul: {len(a)} 列 {start}～{end}')
    return a[['date', 'code', 'open', 'high', 'low', 'close', 'amount', 'xflag']]


def load_events(max_date: pd.Timestamp) -> pd.DataFrame:
    """回傳 date, code, ref（當日參考價；除權息、減資、0050 分割）。"""
    ex = pd.concat([pd.read_csv(f, dtype=str) for f in sorted(glob.glob(str(TWT49U_DIR / '*' / '*.csv.gz')))],
                   ignore_index=True)
    ex = ex[['date', 'code', 'ref_price']].rename(columns={'ref_price': 'ref'})
    rd = pd.read_csv(REDUCE_FILE, dtype=str)[['date', 'code', 'ref_price']].rename(columns={'ref_price': 'ref'})
    e5 = pd.read_csv(E50_EVENTS, dtype=str)
    e5 = e5[e5['kind'] == '分割'][['date', 'ref_price']].rename(columns={'ref_price': 'ref'})
    e5['code'] = '0050'
    ev = pd.concat([ex, rd, e5], ignore_index=True)
    ev['date'] = pd.to_datetime(ev['date'])
    ev['ref'] = pd.to_numeric(ev['ref'], errors='coerce')
    ev = _cut(ev, max_date, 'events')
    ev = ev.dropna().drop_duplicates(['date', 'code'], keep='last')
    return ev


# ----------------------------------------------------------------- 指標
def add_metrics(px: pd.DataFrame, cal: pd.DatetimeIndex, events: pd.DataFrame | None,
                limit_filter=True) -> pd.DataFrame:
    """px: date, code, open, high, low, close (+xflag)。逐檔計算：
    ref＝前一市場交易日收盤（若有除權息／減資／分割事件，用官方參考價）；前一市場交易日沒成交 → 不算。
    g＝ln(開/ref)；i＝ln(收/開)；r＝g+i；rng＝(高−低)/ref。"""
    px = px[(px['open'] > 0) & (px['close'] > 0) & (px['high'] > 0) & (px['low'] > 0)].copy()
    px = px[px['date'].isin(cal)]
    pos = pd.Series(np.arange(len(cal)), index=cal)
    px['k'] = pos.reindex(px['date']).values
    px = px.sort_values(['code', 'date'])
    grp = px.groupby('code', sort=False)
    px['prev_close'] = grp['close'].shift()
    px['prev_k'] = grp['k'].shift()
    px['ref'] = px['prev_close']
    px['event'] = False
    if events is not None and len(events):
        m = px.merge(events, on=['date', 'code'], how='left', suffixes=('', '_ev'))
        has = m['ref_ev'].notna().values
        px.loc[has, 'ref'] = m.loc[has, 'ref_ev'].values
        px.loc[has, 'event'] = True
    ok = (px['prev_k'] == px['k'] - 1)
    if 'xflag' in px.columns:   # 2014 前沒有官方參考價的除權息日 → 不算
        ok &= ~((px['xflag'] == 1) & (~px['event']))
    px = px[ok].copy()
    px['g'] = np.log(px['open'] / px['ref'])
    px['i'] = np.log(px['close'] / px['open'])
    px['r'] = px['g'] + px['i']
    px['rng'] = (px['high'] - px['low']) / px['ref']
    px['limit_drop'] = False
    if limit_filter:
        lim = np.where(px['date'] < pd.Timestamp('2015-06-01'), 0.075, 0.105)
        bad = (px['g'].abs() > np.log1p(lim)) | (px['r'].abs() > np.log1p(lim) + 0.001)
        px['limit_drop'] = bad
    return px.drop(columns=['k', 'prev_k'])


def index_metrics(t: pd.DataFrame) -> pd.DataFrame:
    t = t.sort_values('date').copy()
    t['ref'] = t['close'].shift()
    t['g'] = np.log(t['open'] / t['ref'])
    t['i'] = np.log(t['close'] / t['open'])
    t['r'] = t['g'] + t['i']
    t['rng'] = (t['high'] - t['low']) / t['ref']
    t['code'] = 'TAIEX'
    return t.dropna(subset=['g'])


def finish_series(s: pd.DataFrame) -> pd.DataFrame:
    """逐日序列加 share、RV20（前 20 日，不含當日）、夏令旗標。"""
    s = s.sort_values('date').reset_index(drop=True).copy()
    den = s['g'] ** 2 + s['i'] ** 2
    s['share'] = np.where(den > 0, s['g'] ** 2 / den.replace(0, np.nan), np.nan)
    s['absg'] = s['g'].abs()
    rv = (s['r'] ** 2).rolling(20, min_periods=15).mean().shift()
    s['ln_rv20'] = np.log(np.sqrt(rv))
    # 主檢定控制變數：以 t 日為中心、不含 t 日的前後各 10 日收盤對收盤實現波動（假說下全日資訊總量不變，
    # 收盤對收盤波動是合法的「市場波動水準」控制；前 20 日落後版在波動劇變時衰減偏誤大，見 FINDINGS 設計紀錄）
    s['ln_rvc'] = np.nan
    for seg in [s['date'] < BREAK, s['date'] >= BREAK]:   # 不跨新制斷點：基準日不用新制後資料
        if seg.sum() == 0:
            continue
        s.loc[seg, 'ln_rvc'] = _rvc(s.loc[seg, 'r']).values
    s['ln_rng'] = np.log(s['rng'].where(s['rng'] > 0))
    s['summer'] = [is_us_dst(d) for d in s['date']]
    s['month'] = s['date'].dt.month
    return s


def _rvc(r: pd.Series) -> pd.Series:
    r2 = r ** 2
    back = r2.rolling(10, min_periods=1).sum().shift(1)
    fwd = r2[::-1].rolling(10, min_periods=1).sum()[::-1].shift(-1)
    nb = r2.notna().astype(float).rolling(10, min_periods=1).sum().shift(1)
    nf = r2.notna().astype(float)[::-1].rolling(10, min_periods=1).sum()[::-1].shift(-1)
    tot = back.fillna(0) + fwd.fillna(0)
    nn = nb.fillna(0) + nf.fillna(0)
    return pd.Series(np.where(nn >= 12, np.log(np.sqrt(tot / nn.replace(0, np.nan))), np.nan), index=r.index)


def load_industry_pit() -> pd.DataFrame:
    T = pd.read_csv(INDUSTRY_PIT, dtype=str)
    T['start'] = pd.to_datetime(T['start'])
    T['end'] = pd.to_datetime(T['end']).fillna(pd.Timestamp('2100-01-01'))
    return T


def group_series(m: pd.DataFrame, ind: pd.DataFrame, cal: pd.DatetimeIndex) -> dict:
    """m: add_metrics 結果（上市四碼普通股，含 amount）。回傳 {'AI': df, 'NE': df}：
    每日等權組合的 g、i、rng(橫斷面中位數)、|g| 中位數、檔數。成分＝當日 PIT 產業別、前 20 日均成交值、前收門檻。"""
    m = m[m['code'].str.match(r'^[1-9]\d{3}$')].copy()
    m = m.sort_values(['code', 'date'])
    # 流動性（前 20 個有成交日的平均成交值，不含當日）— 用完整日K另算，避免被 add_metrics 篩掉的日子影響
    j = m.merge(ind, on='code', how='inner')
    j = j[(j['date'] >= j['start']) & (j['date'] < j['end'])]
    j = j[~j['industry'].isin(EXCLUDE_INDUSTRIES)]
    j['grp'] = np.where(j['industry'].isin(AI_INDUSTRIES), 'AI',
                        np.where(j['industry'].isin(ELEC_INDUSTRIES), 'ELEC_OTHER', 'NE'))
    j = j[(j['liq20'] >= LIQ_AMT) & (j['prev_close'] >= LIQ_PX) & (~j['limit_drop'])]
    out = {}
    for gname in ['AI', 'NE']:
        x = j[j['grp'] == gname]
        a = x.groupby('date').agg(g=('g', 'mean'), i=('i', 'mean'), rng=('rng', 'median'),
                                  absg_med=('g', lambda v: float(np.median(np.abs(v)))), n=('code', 'size'))
        a = a[a['n'] >= 10].reset_index()
        a['r'] = a['g'] + a['i']
        a['code'] = gname
        out[gname] = a
    return out


def add_liq(px_all: pd.DataFrame) -> pd.DataFrame:
    px_all = px_all.sort_values(['code', 'date']).copy()
    px_all['liq20'] = px_all.groupby('code')['amount'].transform(lambda v: v.rolling(20, min_periods=15).mean().shift())
    return px_all


# ----------------------------------------------------------------- 描述統計
def describe(s: pd.DataFrame) -> dict:
    g, i, r = s['g'], s['i'], s['r']
    vg, vi, vr = g.var(), i.var(), r.var()
    return dict(
        n=int(len(s)),
        absg_mean_bp=float(g.abs().mean() * 1e4), absg_med_bp=float(g.abs().median() * 1e4),
        absg_p90_bp=float(g.abs().quantile(0.9) * 1e4),
        rng_mean_pct=float(s['rng'].mean() * 100), rng_med_pct=float(s['rng'].median() * 100),
        vr_intraday_over_gap=float(vi / vg) if vg > 0 else None,
        gap_var_share=float(vg / vr) if vr > 0 else None,
        gap_sq_share=float((g ** 2).sum() / ((g ** 2).sum() + (i ** 2).sum())),
        share_daily_mean=float(s['share'].mean()) if 'share' in s else None,
        corr_g_i=float(np.corrcoef(g, i)[0, 1]),
        sd_r_daily_pct=float(r.std() * 100),
    )


# ----------------------------------------------------------------- 檢定
def hac_ols(y, X, lag=10):
    import statsmodels.api as sm
    res = sm.OLS(y, X, missing='drop').fit(cov_type='HAC', cov_kwds={'maxlags': lag})
    return res


def design(df: pd.DataFrame, post_col='post', extra=None, rv_col='ln_rvc', trend=False):
    X = pd.DataFrame(index=df.index)
    X['const'] = 1.0
    X['post'] = df[post_col].astype(float)
    if extra:
        for c in extra:
            X[c] = df[c].astype(float)
    X['ln_rv'] = df[rv_col]
    md = pd.get_dummies(df['month'], prefix='m', drop_first=True, dtype=float)
    X = pd.concat([X, md], axis=1)
    if trend:
        X['trend'] = (df['date'] - df['date'].min()).dt.days / 365.25
    return X


def run_test(df: pd.DataFrame, y: str, base_start, brk, post_end, rv_col='ln_rvc', did=False,
             trend=False, drop_dates=None, first_k_drop=0, lag=10):
    """回傳 dict(b, se, t, n_base, n_post)。did=True 時 b＝post×summer 交互作用。"""
    d = df[(df['date'] >= base_start) & (df['date'] <= post_end)].copy()
    d = d.dropna(subset=[y, rv_col])
    d['post'] = (d['date'] >= brk).astype(float)
    if first_k_drop:
        pdays = d.loc[d['post'] == 1, 'date'].sort_values().iloc[:first_k_drop]
        d = d[~d['date'].isin(pdays)]
    if drop_dates is not None:
        d = d[~d['date'].isin(pd.to_datetime(drop_dates))]
    n_post = int(d['post'].sum())
    if n_post < 5:
        return dict(b=np.nan, se=np.nan, t=np.nan, n_base=int((d['post'] == 0).sum()), n_post=n_post)
    extra = None
    if did:
        d['summer_f'] = d['summer'].astype(float)
        d['post_x_summer'] = d['post'] * d['summer_f']
        ns = d.loc[d['post'] == 1, 'summer_f'].sum()
        if ns < 5 or (n_post - ns) < 5:   # 新制段須同時有 >=5 個夏令日與 >=5 個冬令日，否則交互作用無法辨識
            return dict(b=np.nan, se=np.nan, t=np.nan, n_base=int((d['post'] == 0).sum()), n_post=n_post)
        extra = ['summer_f', 'post_x_summer']
    X = design(d, extra=extra, rv_col=rv_col, trend=trend)
    # 去掉全零欄（某些月份不在樣本）
    keep = [c for c in X.columns if c in ('const',) or X[c].abs().sum() > 0]
    X = X[keep]
    res = hac_ols(d[y].values, X.values, lag=lag)
    k = list(X.columns).index('post_x_summer' if did else 'post')
    return dict(b=float(res.params[k]), se=float(res.bse[k]), t=float(res.tvalues[k]),
                n_base=int((d['post'] == 0).sum()), n_post=n_post)


def block_boot(df: pd.DataFrame, y: str, base_start, brk, post_end, rv_col='ln_rvc', did=False,
               reps=999, block=10, seed=20261207):
    """移動區塊拔靴：基準段、新制段各自以 10 日區塊重抽，重估係數；回傳係數分布。"""
    rng = np.random.default_rng(seed)
    d = df[(df['date'] >= base_start) & (df['date'] <= post_end)].dropna(subset=[y, rv_col]).copy()
    d['post'] = (d['date'] >= brk).astype(float)
    if did:
        d['summer_f'] = d['summer'].astype(float)
        d['post_x_summer'] = d['post'] * d['summer_f']
    extra = ['summer_f', 'post_x_summer'] if did else None
    X = design(d, extra=extra, rv_col=rv_col)
    keep = [c for c in X.columns if c == 'const' or X[c].abs().sum() > 0]
    X = X[keep]
    k = list(X.columns).index('post_x_summer' if did else 'post')
    Xv, yv = X.values, d[y].values
    idx_b = np.where(d['post'].values == 0)[0]
    idx_p = np.where(d['post'].values == 1)[0]

    def draw(idx):
        n = len(idx)
        nb = int(math.ceil(n / block))
        starts = rng.integers(0, max(n - block + 1, 1), nb)
        sel = np.concatenate([idx[s:s + block] for s in starts])[:n]
        return sel
    bs = []
    for _ in range(reps):
        sel = np.concatenate([draw(idx_b), draw(idx_p)])
        Xs, ys = Xv[sel], yv[sel]
        cols = np.where(np.abs(Xs).sum(0) > 0)[0]
        kk = int(np.where(cols == k)[0][0]) if k in cols else None
        if kk is None:
            continue
        beta, *_ = np.linalg.lstsq(Xs[:, cols], ys, rcond=None)
        bs.append(beta[kk])
    return np.array(bs)


# ----------------------------------------------------------------- 假說（定版內容，PREREG 第三節）
HYPOTHESES = [
    # id, series, y, 預期方向(-1 下降 / +1 上升), did, 評估窗
    dict(id='H1', series='2330', y='share', sign=-1, did=False, windows=['3m', '6m'],
         text='2330 開盤跳空占日變異比重（每日 g²/(g²+i²)）下降'),
    dict(id='H2', series='2330', y='ln_rng', sign=+1, did=False, windows=['3m', '6m'],
         text='2330 盤中振幅 ln((高−低)/前收) 上升（控制前 20 日實現波動）'),
    dict(id='H3', series='0050', y='share', sign=-1, did=False, windows=['3m', '6m'],
         text='0050（大盤可交易代理）開盤跳空占日變異比重下降'),
    dict(id='H4', series='0050', y='ln_rng', sign=+1, did=False, windows=['3m', '6m'],
         text='0050 盤中振幅上升（控制前 20 日實現波動）'),
    dict(id='H5', series='AI_minus_NE', y='share_diff', sign=-1, did=False, windows=['3m', '6m'],
         text='AI 供應鏈等權組合的開盤跳空比重 − 非電子組合的，差距下降（控制加權指數 RV20）'),
    dict(id='H6', series='2330', y='share', sign=-1, did=True, windows=['6m'],
         text='2330 開盤跳空比重的下降在夏令（夜盤覆蓋整個台股盤）比冬令更大：post×summer 交互作用 < 0'),
]
N_CELLS = sum(len(h['windows']) for h in HYPOTHESES)   # 11
ALPHA = 0.05
ALPHA_ADJ = ALPHA / N_CELLS


def build_frame(series: dict) -> dict:
    """series: {'2330': df, 'TAIEX': df, 'AI': df, 'NE': df} → 加上 AI_minus_NE。"""
    out = {k: finish_series(v) for k, v in series.items()}
    a, n = out['AI'][['date', 'share']], out['NE'][['date', 'share']]
    j = a.merge(n, on='date', suffixes=('_ai', '_ne'))
    j['share_diff'] = j['share_ai'] - j['share_ne']
    t = out['TAIEX'][['date', 'ln_rv20', 'ln_rvc', 'summer', 'month']]
    out['AI_minus_NE'] = j.merge(t, on='date', how='inner')
    return out


def placebo_dates(cal: pd.DatetimeIndex, win: str, first='2018-01-01', last_end=BASE_END):
    """每月第一個交易日當假斷點；假新制窗須整段落在 BASE_END 之前。"""
    months = 3 if win == '3m' else 6
    res = []
    c = cal[(cal >= pd.Timestamp(first)) & (cal <= last_end)]
    for (y, m), grp in pd.Series(c, index=c).groupby([c.year, c.month]):
        f = grp.iloc[0]
        end = f + pd.DateOffset(months=months) - pd.Timedelta(days=1)
        if end <= last_end:
            res.append((f, end))
    return res


def placebo_t(frame: dict, h: dict, win: str, cal: pd.DatetimeIndex) -> pd.DataFrame:
    rows = []
    df = frame[h['series']]
    for f, end in placebo_dates(cal, win):
        bs = f - pd.DateOffset(years=3)
        r = run_test(df, h['y'], bs, f, end, did=h['did'])
        rows.append(dict(fake_break=f.date(), t=r['t'], b=r['b'], se=r['se'], n_post=r['n_post']))
    return pd.DataFrame(rows)


def decide(h, main, r1, boot, thr):
    """判定規則（PREREG 第四節）。"""
    s = h['sign']
    if not np.isfinite(main['t']):
        return '無法評估'
    ts = s * main['t']
    if ts <= -thr:
        return '反向'
    ok_main = ts >= thr
    ok_r1 = np.isfinite(r1['t']) and s * r1['t'] >= 1.645
    p_boot = float(np.mean(s * boot <= 0)) if len(boot) else 1.0
    ok_boot = p_boot < 0.05
    return '支持' if (ok_main and ok_r1 and ok_boot) else '不支持'
