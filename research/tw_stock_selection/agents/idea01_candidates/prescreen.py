#!/usr/bin/env python3
"""IDEA-01 初篩（粗算，不是正式驗證）。期間 2016-01～2021-12。
python3 -I -B prescreen.py  → prescreen.json
五題：A 融券強制回補軋空、B 投信季底作帳、C 上櫃轉上市、D 台指期曆法效應（月初＋假日前）、E 個股融資斷頭後反彈。
成本：個股來回 0.785%（手續費 0.1425%×2 無折扣＋證交稅 0.3%＋滑價 0.1%×2）；台指期來回 0.04%。
報酬：未還原日 K，除權息日用參考價還原（上市 TWT49U、上櫃 otc_exright），|日報酬|>11% 視為公司行動剔除（設 0）。
超額：對「當日流動股（20 日均成交值 ≥ 1,000 萬）等權」日報酬累加。
t：同一日曆月的事件先平均，再對月份做 t（粗略的叢集處理）。
"""
import sys, os, glob, json
import numpy as np, pandas as pd

TSD = '/home/user/-/research/tw_stock_selection/raw/tsd_extra'
sys.path.insert(0, TSD)
from tsd_extra_load import load  # noqa

OUT = os.path.dirname(os.path.abspath(__file__))
S, E = '2015-09-01', '2022-03-31'
P0, P1 = '2016-01-01', '2021-12-31'
COST = 0.00785
FUT_COST = 0.0004

# ---------- 價格面板 ----------
d = load('daily', S, E, columns=['date', 'code', 'market', 'open', 'close', 'amount', 'shares'])
d = d[d.code.str.match(r'^[1-9]\d{3}$') & d.market.isin(['twse', 'tpex'])].copy()
d['date'] = pd.to_datetime(d['date'])
d = d.dropna(subset=['close'])
d = d[d.close > 0]
d = d.sort_values(['code', 'date'])
ex_tw = pd.concat([pd.read_csv(f) for f in glob.glob('/home/user/-/research/tw_stock_selection/raw/twt49u/twse-exright/*/*.csv.gz')])
ex_otc = load('otc_exright', '2015', '2022', columns=['date', 'code', 'ref_price'])
ex = pd.concat([ex_tw[['date', 'code', 'ref_price']], ex_otc])
ex['date'] = pd.to_datetime(ex['date']); ex['code'] = ex['code'].astype(str)
ex = ex.drop_duplicates(['date', 'code'])
d = d.merge(ex, on=['date', 'code'], how='left')
d['pc'] = d.groupby('code').close.shift(1)
base = d.ref_price.where(d.ref_price > 0, d.pc)
d['r'] = d.close / base - 1
d.loc[d.r.abs() > 0.11, 'r'] = 0.0
d['r'] = d.r.fillna(0.0)
d['adv20'] = d.groupby('code').amount.transform(lambda s: s.rolling(20, min_periods=10).mean().shift(1))
liq = d[d.adv20 >= 1e7]
ew = liq.groupby('date').r.mean()
dates = ew.index
d['ex_r'] = d.r - d.date.map(ew)
R = d.pivot(index='date', columns='code', values='r').reindex(dates)
X = d.pivot(index='date', columns='code', values='ex_r').reindex(dates)
ADV = d.pivot(index='date', columns='code', values='adv20').reindex(dates)
didx = {t: i for i, t in enumerate(dates)}
print('panel', d.shape, len(dates), flush=True)


def cum(M, code, i0, i1):
    """i0 收盤進、i1 收盤出：累加 i0+1..i1 的日報酬（超額用加總、原始用複利）。"""
    if code not in M.columns or i0 < 0 or i1 >= len(dates) or i1 <= i0:
        return np.nan
    v = M[code].values[i0 + 1:i1 + 1]
    if np.isnan(v).any():
        return np.nan
    return v.sum()


def summarize(ev, col, cost):
    ev = ev.dropna(subset=[col]).copy()
    ev = ev[(ev.date >= P0) & (ev.date <= P1)]
    if len(ev) == 0:
        return {'n': 0}
    net = ev[col] - cost
    ev['net'] = net
    ev['ym'] = ev.date.dt.to_period('M')
    mm = ev.groupby('ym').net.mean()
    t = mm.mean() / (mm.std(ddof=1) / np.sqrt(len(mm))) if len(mm) > 2 else np.nan
    yr = ev.groupby(ev.date.dt.year).net.agg(['mean', 'count']).round(4)
    return {'n': int(len(ev)), 'months': int(len(mm)), 'gross_mean_pct': round(ev[col].mean() * 100, 3),
            'net_mean_pct': round(net.mean() * 100, 3), 'net_median_pct': round(net.median() * 100, 3),
            'win_pct': round((net > 0).mean() * 100, 1), 't_month_cluster': round(float(t), 2),
            'by_year_net_mean_pct': {int(k): [round(v['mean'] * 100, 2), int(v['count'])] for k, v in yr.iterrows()}}


res = {'note': '初篩粗算（2016～2021），非正式驗證：未做 PIT 公告時點逐筆核對、未做漲跌停可成交性、未做多重檢定校正。',
       'cost': {'stock_roundtrip': COST, 'tx_roundtrip': FUT_COST}}

# ---------- A 融券強制回補（停券 4 日連續區段的第一天＝最後回補日 D0） ----------
mg = pd.concat([load('margin_twse', S, E, columns=['date', 'code', 'note', 's_balance', 'm_balance']),
                load('margin_tpex', S, E, columns=['date', 'code', 'note', 's_balance', 'm_balance'])])
mg = mg[mg.code.str.match(r'^[1-9]\d{3}$')].copy()
mg['date'] = pd.to_datetime(mg['date'])
mg['x'] = mg.note.fillna('').str.contains('X')
mg = mg.sort_values(['code', 'date'])
mg['xprev'] = mg.groupby('code').x.shift(1).fillna(False).astype(bool)
mg['run_start'] = mg.x & ~mg.xprev
# 區段長度
mg['grp'] = (mg.x != mg.groupby('code').x.shift(1)).cumsum()
mg['rlen'] = mg.groupby(['code', 'grp']).x.transform('size')
starts = mg[mg.run_start & (mg.rlen == 4)][['date', 'code']]
SB = mg.pivot_table(index='date', columns='code', values='s_balance').reindex(dates)
MB = mg.pivot_table(index='date', columns='code', values='m_balance').reindex(dates)
rows = []
for dt, c in starts.itertuples(index=False):
    if dt not in didx:
        continue
    i = didx[dt]
    if i < 12 or c not in SB.columns:
        continue
    j = i - 10  # 進場：D0 前 10 個交易日收盤
    sb, mb = SB[c].values[j], MB[c].values[j]
    adv = ADV[c].values[j] if c in ADV.columns else np.nan
    if not (adv >= 1e7):
        continue
    ratio = sb / mb if mb and mb > 0 else np.nan
    rows.append({'date': dates[j], 'code': c, 'sb': sb, 'ratio': ratio,
                 'sb_end': SB[c].values[i], 'ex_pre': cum(X, c, j, i - 1), 'ex_to_d0': cum(X, c, j, i),
                 'ex_post10': cum(X, c, i, i + 10)})
A = pd.DataFrame(rows)
A['month'] = A.date.dt.month
A['hi'] = (A.ratio >= 0.2) & (A.sb >= 300)
res['A_short_squeeze_forced_cover'] = {
    'events_total': int(len(A)), 'cover_check_median_sb_drop': round(float((1 - A.sb_end / A.sb.replace(0, np.nan)).median()), 3),
    'all_entry_D-10_exit_D0_close': summarize(A, 'ex_to_d0', COST),
    'hi_short_ratio>=20%&sb>=300_entry_D-10_exit_D0': summarize(A[A.hi], 'ex_to_d0', COST),
    'hi_exit_D-1': summarize(A[A.hi], 'ex_pre', COST),
    'hi_after_D0_hold10_(reversal_check,_long)': summarize(A[A.hi], 'ex_post10', COST),
    'hi_by_season_AprJun': summarize(A[A.hi & A.month.isin([4, 5, 6])], 'ex_to_d0', COST),
    'hi_by_season_JulSep': summarize(A[A.hi & A.month.isin([7, 8, 9])], 'ex_to_d0', COST),
}
print('A done', flush=True)
del mg

# ---------- B 投信季底作帳 ----------
ins = pd.concat([load('inst_twse', S, E, columns=['date', 'code', 'trust']),
                 load('inst_tpex', S, E, columns=['date', 'code', 'trust'])])
ins = ins[ins.code.str.match(r'^[1-9]\d{3}$')]
ins['date'] = pd.to_datetime(ins['date'])
TR = ins.pivot_table(index='date', columns='code', values='trust', aggfunc='sum').reindex(dates).fillna(0)
SH = d.pivot(index='date', columns='code', values='shares').reindex(dates).ffill()
qend = pd.Series(dates).groupby(pd.Series(dates).dt.to_period('Q')).max()
rowsB = []
for q, T in qend.items():
    if T < pd.Timestamp(P0) or T > pd.Timestamp(P1):
        continue
    iT = didx[T]
    for lag in (8,):
        j = iT - lag
        flow = TR.iloc[j - 59:j + 1].sum() / SH.iloc[j]
        adv = ADV.iloc[j]
        cand = flow[(adv >= 3e7) & flow.notna() & (flow > 0)].sort_values(ascending=False).head(30)
        for c in cand.index:
            rowsB.append({'date': dates[j], 'q': str(q), 'code': c, 'flow': cand[c],
                          'ex_hold': cum(X, c, j, iT), 'ex_next10': cum(X, c, iT, iT + 10)})
B = pd.DataFrame(rowsB)
qq = B.dropna(subset=['ex_hold']).groupby('q').ex_hold.mean() - COST
res['B_trust_quarter_end_window_dressing'] = {
    'top30_trust_60d_netbuy/shares_entry_T-8_exit_Tlast': summarize(B, 'ex_hold', COST),
    'quarter_level_t': round(float(qq.mean() / (qq.std(ddof=1) / np.sqrt(len(qq)))), 2), 'quarters': int(len(qq)),
    'quarter_mean_net_pct': round(float(qq.mean() * 100), 3),
    'by_quarter_month_net_pct': {m: round(float(v * 100), 2) for m, v in qq.groupby(qq.index.str[-1]).mean().items()},
    'after_quarter_start_10d_(reversal,_gross_excess_pct)': round(float(B.ex_next10.mean() * 100), 3),
}
print('B done', flush=True)
del ins, TR

# ---------- C 上櫃轉上市 ----------
mk = d[['date', 'code', 'market']].copy()
mk['prev'] = mk.groupby('code').market.shift(1)
sw = mk[(mk.prev == 'tpex') & (mk.market == 'twse')]
rowsC = []
for dt, c in sw[['date', 'code']].itertuples(index=False):
    i = didx.get(dt)
    if i is None or i < 25:
        continue
    rowsC.append({'date': dt, 'code': c, 'ex_pre20': cum(X, c, i - 21, i - 1), 'ex_pre10': cum(X, c, i - 11, i - 1),
                  'ex_post20': cum(X, c, i - 1, i + 19), 'ex_post60': cum(X, c, i - 1, i + 59)})
C = pd.DataFrame(rowsC)
res['C_tpex_to_twse_switch'] = {
    'n_switch_2016_2021': int(((C.date >= P0) & (C.date <= P1)).sum()),
    'pre_L-21_to_L-1': summarize(C, 'ex_pre20', COST), 'pre_L-11_to_L-1': summarize(C, 'ex_pre10', COST),
    'post_L-1_to_L+19_(long)': summarize(C, 'ex_post20', COST), 'post_L-1_to_L+59_(long)': summarize(C, 'ex_post60', COST),
}
print('C done', flush=True)

# ---------- D 台指期曆法效應 ----------
ac = pd.read_csv('/home/user/chijiun/tx-flow-trend-backtest/input/all_contracts.csv', encoding='utf-8-sig')
ac['date'] = pd.to_datetime(ac['date'])
near = pd.read_csv('/home/user/chijiun/tx-flow-trend-backtest/input/prices.csv', encoding='utf-8-sig')
near['date'] = pd.to_datetime(near['date'])
near = near.sort_values('date').reset_index(drop=True)
px = ac.set_index(['date', 'contract']).close
fr = []
for k in range(1, len(near)):
    c = near.contract[k]  # 用今天的近月合約算昨收→今收（同一合約）
    p0 = px.get((near.date[k - 1], c))
    fr.append((near.date[k], near.close[k] / p0 - 1 if p0 else np.nan))
F = pd.DataFrame(fr, columns=['date', 'r']).set_index('date').r.dropna()
F = F[(F.index >= P0) & (F.index <= P1)]
fd = pd.Series(F.index)
ym = fd.dt.to_period('M')
pos_in_m = fd.groupby(ym).cumcount()
pos_from_end = fd.groupby(ym).cumcount(ascending=False)
tom = ((pos_from_end == 0) | (pos_in_m <= 2)).values  # 月最後一日＋前 3 日（= 月倒數第 2 日收盤進、第 3 日收盤出）
gap = fd.shift(-1) - fd
nxt_wd = fd.shift(-1)
preh = ((gap.dt.days > 3) | ((gap.dt.days > 1) & (nxt_wd.dt.weekday != 0))).values  # 下一交易日前有非週末休市
preh_day = np.r_[preh[1:], False]  # 收益落在假日前那一天：前一日收盤進
preh = np.r_[False, preh[:-1]] if False else preh


def futsum(mask, label):
    r = F.values[mask]
    blocks = []  # 以「連續持有區段」為一筆交易
    cur = 0.0; on = False
    for m_, x in zip(mask, F.values):
        if m_:
            cur += x; on = True
        elif on:
            blocks.append(cur); cur = 0.0; on = False
    if on:
        blocks.append(cur)
    b = np.array(blocks) - FUT_COST
    return {'label': label, 'days': int(mask.sum()), 'trades': int(len(b)), 'daily_mean_bps_gross': round(r.mean() * 1e4, 2),
            'other_days_mean_bps': round(F.values[~mask].mean() * 1e4, 2),
            'per_trade_net_pct': round(b.mean() * 100, 3), 't_trade': round(b.mean() / (b.std(ddof=1) / np.sqrt(len(b))), 2),
            'net_annual_sum_pct': round(b.sum() / 6 * 100, 2)}


res['D_tx_calendar'] = {'TOM_[-1,+3]': futsum(tom, 'TOM'), 'pre_holiday_day': futsum(preh, 'pre-holiday'),
                        'TOM_or_preholiday': futsum(tom | preh, 'union'),
                        'note': '日報酬＝同一近月合約昨收→今收；換月日用新合約昨收。成本每筆來回 0.04%。'}
print('D done', flush=True)

# ---------- E 個股融資斷頭後反彈 ----------
mg2 = pd.concat([load('margin_twse', S, E, columns=['date', 'code', 'm_balance', 'm_limit']),
                 load('margin_tpex', S, E, columns=['date', 'code', 'm_balance', 'm_limit'])])
mg2 = mg2[mg2.code.str.match(r'^[1-9]\d{3}$')]
mg2['date'] = pd.to_datetime(mg2['date'])
MB2 = mg2.pivot_table(index='date', columns='code', values='m_balance').reindex(dates)
del mg2
codes = [c for c in MB2.columns if c in R.columns]
mb = MB2[codes]
chg5 = mb / mb.shift(5) - 1
ret5 = np.expm1(np.log1p(R[codes]).rolling(5).sum())
sh_lots = SH[codes] / 1000
usage = mb.shift(5) / sh_lots.shift(5)
sig = (chg5 <= -0.15) & (ret5 <= -0.15) & (usage >= 0.05) & (mb.shift(5) >= 1000) & (ADV[codes] >= 1e7)
rowsE = []
last = {}
for i, j in zip(*np.where(sig.values)):
    c = codes[j]
    if c in last and i - last[c] < 20:
        continue
    last[c] = i
    rowsE.append({'date': dates[i], 'code': c, 'ex5': cum(X, c, i, i + 5), 'ex10': cum(X, c, i, i + 10),
                  'ex20': cum(X, c, i, i + 20)})
Ev = pd.DataFrame(rowsE)
res['E_margin_liquidation_rebound'] = {
    'signal': '5 日融資餘額 ≤ −15% 且 5 日報酬 ≤ −15%、5 日前融資餘額/發行張數 ≥ 5%、融資 ≥ 1,000 張、20 日均成交值 ≥ 1,000 萬；同檔 20 日內只取第一次；訊號日收盤進',
    'hold5': summarize(Ev, 'ex5', COST), 'hold10': summarize(Ev, 'ex10', COST), 'hold20': summarize(Ev, 'ex20', COST)}
print('E done', flush=True)


# ---------- 備位 A2：融券回補進場日敏感度（D-5、D-15） ----------
for lag in (5, 15):
    rr = []
    for dt, c in starts.itertuples(index=False):
        if dt not in didx or c not in SB.columns:
            continue
        i = didx[dt]; j = i - lag
        if j < 1:
            continue
        sb, mbv = SB[c].values[j], MB[c].values[j]
        adv = ADV[c].values[j] if c in ADV.columns else np.nan
        if not (adv >= 1e7) or not (mbv > 0) or sb < 300 or sb / mbv < 0.2:
            continue
        rr.append({'date': dates[j], 'code': c, 'v': cum(X, c, j, i)})
    res['A_short_squeeze_forced_cover']['hi_entry_D-%d_exit_D0' % lag] = summarize(pd.DataFrame(rr), 'v', COST)

# ---------- 備位 F：借券賣出餘額大幅回補 ----------
sbl = pd.concat([load('sbl_twse', S, E, columns=['date', 'code', 'sbl_balance']),
                 load('sbl_tpex', S, E, columns=['date', 'code', 'sbl_balance'])])
sbl = sbl[sbl.code.str.match(r'^[1-9]\d{3}$')]
sbl['date'] = pd.to_datetime(sbl['date'])
SBL = sbl.pivot_table(index='date', columns='code', values='sbl_balance').reindex(dates)
del sbl
cc = [c for c in SBL.columns if c in SH.columns]
lvl = SBL[cc].shift(10) / SH[cc].shift(10)
drop = SBL[cc] / SBL[cc].shift(10) - 1
sigF = (lvl >= 0.02) & (drop <= -0.5) & (ADV[cc] >= 3e7)
rowsF = []; lastF = {}
for i, j in zip(*np.where(sigF.values)):
    c = cc[j]
    if c in lastF and i - lastF[c] < 20:
        continue
    lastF[c] = i
    rowsF.append({'date': dates[i], 'code': c, 'ex10': cum(X, c, i, i + 10), 'ex20': cum(X, c, i, i + 20)})
Fv = pd.DataFrame(rowsF)
res['F_sbl_cover_long'] = {'signal': '10 日前借券賣出餘額 ≥ 發行股數 2%，10 日內減少 ≥ 50%，20 日均成交值 ≥ 3,000 萬；訊號日收盤進',
                           'hold10': summarize(Fv, 'ex10', COST), 'hold20': summarize(Fv, 'ex20', COST)}

# ---------- 備位 G：台指期結算週（結算日前一週三收盤→結算日收盤） ----------
fd2 = pd.Series(F.index)
def third_wed(y, m):
    x = pd.Timestamp(y, m, 1); off = (2 - x.weekday()) % 7
    return x + pd.Timedelta(days=off + 14)
sett = set()
for y in range(2016, 2022):
    for m in range(1, 13):
        t = third_wed(y, m)
        cand = fd2[fd2 >= t]
        if len(cand):
            sett.add(cand.iloc[0])
pos = {t: k for k, t in enumerate(fd2)}
mk_w = np.zeros(len(fd2), bool); mk_d = np.zeros(len(fd2), bool)
for t in sett:
    k = pos[t]; mk_w[max(0, k - 4):k + 1] = True; mk_d[k] = True
res['D_tx_calendar']['settlement_week_[-4,0]'] = futsum(mk_w, 'settle-week')
res['D_tx_calendar']['settlement_day'] = futsum(mk_d, 'settle-day')

json.dump(res, open(os.path.join(OUT, 'prescreen_raw.json'), 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(res, ensure_ascii=False, indent=1, default=str)[:6000])
