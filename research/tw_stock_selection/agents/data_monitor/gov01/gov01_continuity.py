# -*- coding: utf-8 -*-
"""GOV-01 任務 B：交易歷史數據連續性（零缺漏）檢查（唯讀、不連網）。
執行：cd /home/user/- && python3 -I -B research/tw_stock_selection/agents/data_monitor/gov01/gov01_continuity.py
只讀 research/tw_stock_selection/raw、data_panel、agents/integrate_o6/data/taiex_twii.csv、agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv；
只寫本資料夾 B_*.csv／B_*.txt。不讀任何紅線路徑。

市場層級主日曆（MASTER）：
  2015-01-05 起：tsd_extra/daily 中 market=twse 有列的日期（上市日 K 全市場）；
  2007-01-02～2014-12-31：raw/pre2015/asoul（上市日 K 全市場）；
  2004-01-02～2006-12-29：data_panel/panel（E3 上市面板）。
交叉核對（獨立或半獨立）：加權指數檔 twii、data_panel、tw_us_alignment、breadth_twse、ext_ownership/trading_days.txt、
  marginmkt／instamt 全市場表、上櫃日 K。本機沒有 TWSE 官方休市日檔，故「平日無交易」只能用多來源一致判定為休市。
"""
import os, glob, json, collections
import numpy as np
import pandas as pd

ROOT = '/home/user/-'
RS = os.path.join(ROOT, 'research/tw_stock_selection')
RAW = os.path.join(RS, 'raw')
OUT = os.path.join(RS, 'agents/data_monitor/gov01')
TX = os.path.join(RAW, 'tsd_extra')
LOG = []


def log(s=''):
    print(s)
    LOG.append(str(s))


def D(x):
    return pd.to_datetime(pd.Series(x).astype(str).str.slice(0, 10), errors='coerce')


def load_glob(pat, cols=None):
    fs = sorted(glob.glob(pat))
    fs = [f for f in fs if f.endswith('.parquet')]
    return pd.concat([pd.read_parquet(f, columns=cols) for f in fs], ignore_index=True) if fs else pd.DataFrame()


# ---------------- 主日曆 ----------------
daily = load_glob(f'{TX}/daily/*/*.parquet', ['date', 'code', 'market', 'open', 'close', 'volume', 'amount'])
daily['date'] = D(daily['date']).values
tw = daily[daily.market == 'twse']
tp = daily[daily.market == 'tpex']
cal_tsd = set(tw.date.unique())
asoul = pd.read_csv(f'{RAW}/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str})
asoul['date'] = D(asoul['date']).values
cal_asoul = set(asoul.date.unique())
pclose = pd.read_parquet(f'{RS}/data_panel/panel/close_raw.parquet')
cal_panel = set(pclose.index)
twii = pd.read_csv(f'{RS}/agents/integrate_o6/data/taiex_twii.csv')
cal_twii = set(D(twii['date']))
al = pd.read_csv(f'{RAW}/ext_usmkt/tables/tw_us_alignment.csv.gz')
cal_align = set(D(al['tw_date']))
br = load_glob(f'{TX}/breadth_twse/*/*.parquet')
cal_breadth = set(D(br['date']))
with open(f'{RAW}/ext_ownership/trading_days.txt') as f:
    cal_tdtxt = set(D([l.strip() for l in f if l.strip()]))
mm = pd.concat([load_glob(f'{TX}/marginmkt_twse_market_early/*/*.parquet'), load_glob(f'{TX}/marginmkt_twse_market/*/*.parquet')])
mm['date'] = D(mm['date']).values
cal_mm = set(mm.date)
ia = pd.concat([load_glob(f'{TX}/instamt_twse_market_early/*/*.parquet'), load_glob(f'{TX}/instamt_twse_market/*/*.parquet')])
ia['date'] = D(ia['date']).values
cal_ia = set(ia.date)
tph = load_glob(f'{RAW}/ext_tpex_hist/tables/daily/*/*.parquet', ['date', 'code', 'market', 'open', 'close', 'volume', 'amount'])
tph['date'] = D(tph['date']).values
cal_tpex = set(tp.date.unique()) | set(tph.date.unique())

T0, T1, T2 = pd.Timestamp('2007-01-01'), pd.Timestamp('2015-01-01'), pd.Timestamp('2026-12-31')
master = sorted({d for d in cal_panel if d < T0} | {d for d in cal_asoul if T0 <= d < T1} | {d for d in cal_tsd if d >= T1})
M = pd.DatetimeIndex(master)
MS = set(master)
log(f'主日曆 MASTER：{M.min().date()}～{M.max().date()}，{len(M)} 個交易日')

srcs = {'twii': cal_twii, 'data_panel': cal_panel, 'align': cal_align, 'breadth_twse': cal_breadth, 'trading_days_txt': cal_tdtxt,
        'marginmkt_twse': cal_mm, 'instamt_twse': cal_ia, 'tpex_daily': cal_tpex, 'asoul_twse': cal_asoul, 'tsd_twse': cal_tsd}
rows = []
for name, s in srcs.items():
    s = {d for d in s if pd.notna(d)}
    lo, hi = min(s), max(s)
    inM = {d for d in MS if lo <= d <= hi}
    miss = sorted(inM - s)
    extra = sorted(d for d in s - MS if M.min() <= d <= M.max())
    rows.append([name, lo.date(), hi.date(), len(inM), len(s), len(miss), len(extra),
                 ' '.join(str(d.date()) for d in miss[:40]), ' '.join(str(d.date()) for d in extra[:40])])
cc = pd.DataFrame(rows, columns=['source', 'start', 'end', 'master_days_in_range', 'source_days', 'master_days_missing_in_source', 'source_days_not_in_master', 'missing_first40', 'extra_first40'])
cc.to_csv(f'{OUT}/B1_calendar_crosscheck.csv', index=False)
log('\n[日曆交叉核對]')
log(cc[['source', 'start', 'end', 'master_days_in_range', 'master_days_missing_in_source', 'source_days_not_in_master']].to_string(index=False))
log('來源有、主日曆沒有（可能主日曆缺）：')
for r in rows:
    if r[6]:
        log(f'  {r[0]}: {r[8][:400]}')

# 平日休市清單與週末交易日
allwd = pd.bdate_range(M.min(), M.max())
closed = [d for d in allwd if d not in MS]
wk = [d for d in M if d.weekday() >= 5]
cl = pd.DataFrame({'date': closed})
cl['year'] = cl.date.dt.year
cl['in_any_other_source'] = [','.join(n for n, s in srcs.items() if d in s) for d in closed]
cl.to_csv(f'{OUT}/B1_weekday_nontrading.csv', index=False)
pd.DataFrame({'date': wk}).to_csv(f'{OUT}/B1_weekend_trading_days.csv', index=False)
yc = cl.groupby('year').size()
log(f'\n平日無交易日（休市）共 {len(closed)} 天；每年：' + ' '.join(f'{y}:{n}' for y, n in yc.items()))
log(f'週末交易日（補班）：{len(wk)} 天：' + ' '.join(str(d.date()) for d in wk))
sus = cl[cl.in_any_other_source != '']
log(f'平日不在主日曆、但其他來源有的日子：{len(sus)}（見 B1_weekday_nontrading.csv in_any_other_source）')
# 連續 >=4 個平日休市（非春節月份）可疑
runs = []
prev = None
cur = []
for d in closed:
    if cur and (d - cur[-1]).days <= 3 and len(pd.bdate_range(cur[-1], d)) == 2:
        cur.append(d)
    else:
        if len(cur) >= 4:
            runs.append(cur)
        cur = [d]
if len(cur) >= 4:
    runs.append(cur)
log('連續 >=4 個平日休市：' + '；'.join(f'{r[0].date()}～{r[-1].date()}({len(r)})' for r in runs))

# ---------------- 各資料集 ----------------
SUM = []
MISS = []
ANOM = []


def check(name, dates, start=None, end=None, cal=None, per_stock=None, note='', dupkey=None, df=None):
    cal = cal if cal is not None else MS
    ds = pd.DatetimeIndex(sorted({d for d in dates if pd.notna(d)}))
    lo = pd.Timestamp(start) if start else ds.min()
    hi = pd.Timestamp(end) if end else ds.max()
    exp = sorted(d for d in cal if lo <= d <= hi)
    have = set(ds)
    miss = [d for d in exp if d not in have]
    extra = [d for d in ds if d not in cal and lo <= d <= hi]
    ndup = 0
    if df is not None and dupkey:
        ndup = int(df.duplicated(dupkey).sum())
    nan = 0
    if per_stock is not None and len(per_stock):
        cnt = per_stock.reindex(pd.DatetimeIndex(exp)).fillna(0)
        med = cnt.rolling(41, center=True, min_periods=5).median()
        low = cnt[(cnt < 0.5 * med) & (cnt > 0)]
        for d, v in low.items():
            ANOM.append([name, d.date(), '列數驟減', f'{int(v)} 列，前後 41 日中位數 {med[d]:.0f}'])
    for d in miss:
        MISS.append([name, d.date(), ''])
    for d in extra:
        ANOM.append([name, d.date(), '日期不在主日曆（休市日或週末有資料）', ''])
    SUM.append([name, lo.date(), hi.date(), len(exp), len(have & set(exp)), len(miss), len(extra), ndup,
                ' '.join(str(d.date()) for d in miss[:30]) + (' …' if len(miss) > 30 else ''), note])
    return miss


# 1 上市日 K（tsd 2015～）
g = tw.groupby('date')
cnt = g.size()
amt = g['amount'].sum(min_count=1)
nclose = g['close'].count()
check('上市日K tsd_extra/daily(twse)', tw.date, per_stock=cnt, df=tw, dupkey=['date', 'code'], note='主日曆本身（2015 起）')
for d in amt[(amt.fillna(0) == 0)].index:
    ANOM.append(['上市日K tsd_extra/daily(twse)', d.date(), '全市場成交金額 0 或空', ''])
for d in nclose[nclose == 0].index:
    ANOM.append(['上市日K tsd_extra/daily(twse)', d.date(), '收盤欄全空', ''])
# 2 上櫃日 K
g2 = tp.groupby('date')
check('上櫃日K tsd_extra/daily(tpex)', tp.date, start='2015-01-05', per_stock=g2.size(), df=tp, dupkey=['date', 'code'])
for d, v in g2['amount'].sum(min_count=1).items():
    if not v:
        ANOM.append(['上櫃日K tsd_extra/daily(tpex)', d.date(), '全市場成交金額 0 或空', ''])
g3 = tph.groupby('date')
check('上櫃日K ext_tpex_hist(2007-07～2014)', tph.date, per_stock=g3.size(), df=tph, dupkey=['date', 'code'], note='2007-01～06 官方無資料')
for d, v in g3['amount'].sum(min_count=1).items():
    if not v:
        ANOM.append(['上櫃日K ext_tpex_hist', d.date(), '全市場成交金額 0 或空', ''])
# 3 asoul
ga = asoul.groupby('date')
check('上市日K pre2015/asoul(2007～2015H1)', asoul.date, per_stock=ga.size(), df=asoul, dupkey=['date', 'code'], cal=MS | cal_asoul)
for d, v in ga['amount'].sum(min_count=1).items():
    if not v:
        ANOM.append(['上市日K asoul', d.date(), '全市場成交金額 0 或空', ''])
ov = sorted(d for d in cal_asoul if d >= T1)
ovt = sorted(d for d in cal_tsd if d <= max(cal_asoul))
log(f'\nasoul 與 tsd 重疊期（2015-01～06）：asoul {len(ov)} 天、tsd {len(ovt)} 天，差集 asoul-tsd={sorted(set(ov)-set(ovt))[:5]} tsd-asoul={sorted(set(ovt)-set(ov))[:5]}')
# 4 data_panel
pv = pd.read_parquet(f'{RS}/data_panel/panel/value.parquet')
nn = pclose.notna().sum(axis=1)
check('還原價面板 data_panel/panel', pclose.index, per_stock=nn, note='E3 上市面板；index 為日期')
for d in nn[nn == 0].index:
    ANOM.append(['data_panel', d.date(), '收盤欄全空', ''])
vs = pv.sum(axis=1, min_count=1)
for d in vs[vs.fillna(0) == 0].index:
    ANOM.append(['data_panel', d.date(), '全市場成交值 0 或空', ''])
if pclose.index.duplicated().any():
    ANOM.append(['data_panel', '', '重複日期', str(pclose.index[pclose.index.duplicated()].tolist()[:10])])
# 5 0050
e_tsd = tw[tw.code == '0050'].date
e_as = asoul[asoul.code.isin(['0050', '50'])].date
m0050 = check('0050 日K tsd_extra/daily（2015～；asoul 不含 ETF）', e_tsd, start='2015-01-05')
pc50 = '0050' in pclose.columns
log(f'asoul 含 ETF 代碼={bool(len(e_as))}；data_panel 含 0050 欄={pc50}；2015 年前 0050 日資料只有 e50_spliced（含息還原收盤）')
e50 = pd.read_csv(f'{RAW}/e50_tr_official/etf_0050_tr.csv')
check('0050 官方含息累積報酬 e50_tr_official', D(e50['date']), df=e50, dupkey=['date'])
sp = pd.read_csv(f'{RS}/agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv')
check('0050 e50_spliced（s75 v2）', D(sp['date']), start='2004-01-02', df=sp, dupkey=['date'], note='2003-07 起；2004 前主日曆未涵蓋')
# 6 除權息、減資（事件表）
ex = pd.concat([pd.read_csv(f) for f in sorted(glob.glob(f'{RAW}/twt49u/twse-exright/*/*.csv.gz'))], ignore_index=True)
ex['date'] = D(ex['date']).values
rd = pd.read_csv(f'{RAW}/twse_reduce/twse_reduce_events.csv')
rd['date'] = D(rd['date']).values
ox = load_glob(f'{TX}/otc_exright/*/*.parquet')
ox['date'] = D(ox['date']).values
orr = load_glob(f'{TX}/otc_reduce/*/*.parquet')
opv = load_glob(f'{TX}/otc_parvalue/*/*.parquet')
EV = []
for name, df in [('TWT49U 上市除權息', ex), ('上市減資 twse_reduce', rd), ('上櫃除權息 otc_exright', ox), ('上櫃減資 otc_reduce', orr), ('上櫃面額變更 otc_parvalue', opv)]:
    if not len(df):
        continue
    dd = D(df['date'])
    bad = sorted(set(d for d in dd if d not in MS and pd.notna(d)))
    yr = dd.dt.year.value_counts().sort_index()
    months = pd.period_range(dd.min(), dd.max(), freq='M')
    have_m = set(dd.dt.to_period('M'))
    nom = [str(m) for m in months if m not in have_m]
    dup = int(df.duplicated(['date', 'code'] + (['type'] if 'type' in df else [])).sum())
    log(f'{name}：記在休市日的列數 {int(dd.isin(bad).sum())}')
    EV.append([name, dd.min().date(), dd.max().date(), len(df), dup, len(bad), ' '.join(str(d.date()) for d in bad[:50]),
               ' '.join(f'{y}:{n}' for y, n in yr.items()), ' '.join(nom)])
ev = pd.DataFrame(EV, columns=['table', 'start', 'end', 'rows', 'dup_date_code', 'n_dates_not_trading', 'dates_not_trading', 'rows_per_year', 'months_without_event'])
ev.to_csv(f'{OUT}/B3_event_tables.csv', index=False)
log('\n[除權息／減資事件表]')
log(ev[['table', 'start', 'end', 'rows', 'dup_date_code', 'n_dates_not_trading', 'months_without_event']].to_string(index=False))
# 7 三大法人、融資融券、借券、本益比
for nm, pat, start, cal in [('三大法人 上市 inst_twse_early', 'inst_twse_early', None, MS), ('三大法人 上市 inst_twse', 'inst_twse', None, MS),
                            ('三大法人 上櫃 inst_tpex', 'inst_tpex', None, MS), ('融資融券 上市 margin_twse', 'margin_twse', None, MS),
                            ('融資融券 上櫃 margin_tpex_early', 'margin_tpex_early', None, MS), ('融資融券 上櫃 margin_tpex', 'margin_tpex', None, MS),
                            ('借券 上市 sbl_twse', 'sbl_twse', None, MS), ('借券 上櫃 sbl_tpex', 'sbl_tpex', None, MS),
                            ('本益比 上市 per_twse_early', 'per_twse_early', None, MS), ('本益比 上市 per_twse', 'per_twse', None, MS),
                            ('本益比 上櫃 per_tpex_early', 'per_tpex_early', None, MS), ('本益比 上櫃 per_tpex', 'per_tpex', None, MS)]:
    df = load_glob(f'{TX}/{pat}/*/*.parquet', ['date', 'code'])
    if not len(df):
        continue
    df['date'] = D(df['date']).values
    check(nm, df.date, per_stock=df.groupby('date').size(), df=df, dupkey=['date', 'code'])
for nm, df, key in [('融資融券 全市場 marginmkt_twse(2004～)', mm, ['date', 'item']), ('三大法人 全市場金額 instamt_twse(2004～)', ia, ['date', 'investor'])]:
    check(nm, df.date, df=df, dupkey=key)
iat = load_glob(f'{TX}/instamt_tpex_market/*/*.parquet')
iat['date'] = D(iat['date']).values
check('三大法人 全市場金額 instamt_tpex(2017～)', iat.date, df=iat, dupkey=['date', 'investor'])
log('instamt_tpex investor 標籤（2018-01-15 前後格式改變）：前 ' + str(sorted(iat[iat.date < '2018-01-15'].investor.unique())) + '；後 ' + str(sorted(iat[iat.date >= '2018-01-15'].investor.unique())))
check('漲跌家數 breadth_twse', D(br['date']), df=br, dupkey=['date'])
# 8 外資持股
q1 = pd.read_parquet(f'{RAW}/ext_tpex_hist/tables/tpex_qfii_daily_early.parquet', columns=['date', 'code'])
q2 = pd.read_parquet(f'{RAW}/ext_ownership/derived/tpex_qfii_daily.parquet', columns=['date', 'code'])
for nm, q in [('外資持股 上櫃 tpex_qfii_daily_early', q1), ('外資持股 上櫃 tpex_qfii_daily(derived)', q2)]:
    q['date'] = D(q['date']).values
    check(nm, q.date, per_stock=q.groupby('date').size(), df=q, dupkey=['date', 'code'])
qq = pd.concat([q1, q2])
ovq = q1.date.max() >= q2.date.min()
log(f'\n上櫃外資持股 early 迄 {q1.date.max().date()}、derived 起 {q2.date.min().date()}；兩段接縫重疊={ovq}；合併後重複(date,code)={int(qq.duplicated(["date","code"]).sum())}')
fh_dir = f'{RAW}/ext_ownership/upstream_tsd/data/meta/foreign_holding'
if os.path.isdir(fh_dir):
    fh = pd.concat([pd.read_csv(f, usecols=['date', 'market', 'stock_id']) for f in sorted(glob.glob(f'{fh_dir}/foreign_holding_*.csv.gz'))])
    fh['date'] = D(fh['date']).values
    for mk in ['twse', 'tpex']:
        x = fh[fh.market == mk]
        ms = sorted(x.date.unique())
        pm = pd.period_range(min(ms), max(ms), freq='M')
        have = set(pd.DatetimeIndex(ms).to_period('M'))
        nom = [str(p) for p in pm if p not in have]
        SUM.append([f'外資持股 月底快照 upstream foreign_holding({mk})（本機、不進 git）', pd.Timestamp(min(ms)).date(), pd.Timestamp(max(ms)).date(), len(pm), len(have), len(nom), 0,
                    int(x.duplicated(['date', 'stock_id']).sum()), ' '.join(nom[:30]), '月資料：應有＝月數'])
# 9 集保（週）
for nm in ['tdcc', 'tdcc_summary']:
    t = load_glob(f'{TX}/{nm}/*/*.parquet', ['date', 'code'] if nm == 'tdcc_summary' else None)
    t['date'] = D(t['date']).values
    ds = sorted(t.date.unique())
    wks = pd.period_range(min(ds), max(ds), freq='W-SUN')
    have = set(pd.DatetimeIndex(ds).to_period('W-SUN'))
    nw = [w for w in wks if w not in have]
    key = ['date', 'code'] + (['level'] if 'level' in t.columns else [])
    key = [k for k in key if k in t.columns]
    SUM.append([f'集保股權分散 {nm}（週）', pd.Timestamp(min(ds)).date(), pd.Timestamp(max(ds)).date(), len(wks), len(have), len(nw), 0,
                int(t.duplicated(key).sum()), ' '.join(str(w.start_time.date()) for w in nw[:30]) + (' …' if len(nw) > 30 else ''), '週資料：應有＝週數；缺週列週一日期'])
    for w in nw:
        MISS.append([f'集保 {nm}（週）', w.start_time.date(), '整週缺'])
    # 2019-06 以後的缺週
    late = [w for w in nw if w.start_time >= pd.Timestamp('2019-06-01')]
    log(f'{nm}: 缺週 {len(nw)}，其中 2019-06 以後 {len(late)}：' + ' '.join(str(w.start_time.date()) for w in late[:20]))
th = f'{RAW}/ext_ownership/upstream_tsd/data/tdcc_hist'
if os.path.isdir(th):
    log('tdcc_hist（本機）檔案數：' + str(sum(len(f) for _, _, f in os.walk(th))))

# ---------------- 已知缺口專查 ----------------
K = []
# K1 0050 2025-06-11～17
win = pd.bdate_range('2025-06-09', '2025-06-20')
for d in win:
    K.append(['K1 0050 分割停牌', d.date(), 'master' if d in MS else '非交易日', int(cnt.get(d, 0)),
              int(((tw.date == d) & (tw.code == '0050')).sum()), int(d in set(D(e50['date']))), int(d in set(D(sp['date'])))])
k1 = pd.DataFrame(K, columns=['item', 'date', 'market_open', 'twse_rows', '0050_rows_in_tsd', 'in_e50_tr_official', 'in_e50_spliced'])
log('\n[K1] 0050 2025-06-11～17：')
log(k1.to_string(index=False))
e50ev = pd.read_csv(f'{RAW}/e50_tr_official/etf_0050_events.csv')
log('e50 事件表 2025 年：\n' + e50ev[e50ev.date.astype(str).str.startswith('2025')].to_string(index=False))
# 0050 停牌其他來源
sus_f = f'{RAW}/ext_ownership/upstream_tsd/data/meta/suspend_twse.csv.gz'
if os.path.exists(sus_f):
    s = pd.read_csv(sus_f, dtype=str)
    hit = s[s.apply(lambda r: r.astype(str).str.fullmatch('0050').any(), axis=1)]
    log(f'suspend_twse 中 0050 列（本機上游）：\n{hit.to_string(index=False)[:1500]}')
# K2 A13Rate
a13 = pd.read_csv(f'{RAW}/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz', encoding='utf-8-sig')
a13m = a13.groupby('銀行')['年月'].agg(['min', 'max', 'count'])
log('\n[K2] A13Rate 各銀行起訖（民國年月）：\n' + a13m.to_string())
land = a13[(a13['銀行'] == '土地銀行') & (a13['年月'] >= 11409)][['年月', '定存利率-一個月-機動', '定存利率-一年期-機動']]
first = a13[(a13['銀行'] == '第一銀行') & (a13['年月'] >= 11409)][['年月', '定存利率-一個月-機動', '定存利率-一年期-機動']]
log('土地銀行 11409 起：\n' + land.to_string(index=False))
log('第一銀行 11409 起：\n' + first.to_string(index=False))
# 每家銀行月份缺口
for b, x in a13.groupby('銀行'):
    ym = sorted(x['年月'].astype(int))
    pm = pd.period_range(pd.Period(year=ym[0] // 100 + 1911, month=ym[0] % 100, freq='M'), pd.Period(year=ym[-1] // 100 + 1911, month=ym[-1] % 100, freq='M'), freq='M')
    have = {pd.Period(year=v // 100 + 1911, month=v % 100, freq='M') for v in ym}
    gaps = [str(p) for p in pm if p not in have]
    log(f'  {b}: 月份缺 {len(gaps)} {gaps[:12]}；重複 {len(ym) - len(set(ym))}')
# K3 重貼現率
w1 = pd.read_csv(f'{RAW}/ext_macro/cbc/6022_央行貼放利率/webF1.csv.gz', encoding='big5')
e28 = pd.read_csv(f'{RAW}/ext_macro/cbc/10783_中央銀行利率/EG28D01.csv.gz')
log(f'\n[K3] 重貼現率：webF1 最新調整日 {w1.iloc[0, 0]}（{w1.iloc[0, 1]}%），列數 {len(w1)}；EG28D01 最新 {e28.iloc[-1, 0]}（{e28.iloc[-1, 1]}%），列數 {len(e28)}')
fl = f'{RAW}/ext_macro/cbc/fetch_log.jsonl'
if os.path.exists(fl):
    with open(fl, encoding='utf-8') as f:
        for ln in f:
            if 'EG28D01' in ln or 'webF1' in ln or 'A13Rate' in ln:
                log('  fetch_log: ' + ln.strip()[:300])
# K4 DATA-05：data_panel 有、asoul 沒有的上市股（2007-01～2015-06）
pc = pclose.loc['2007-01-01':'2015-06-30']
as_set = asoul.groupby('code').date.agg(['min', 'max', 'count'])
K4 = []
asg = asoul.groupby('date').code.apply(set)
for code in pc.columns:
    s = pc[code].dropna()
    if not len(s):
        continue
    ad = set(asoul.date[asoul.code == code]) if code in as_set.index else set()
    miss = [d for d in s.index if d not in ad and d in cal_asoul]
    if len(miss) >= 5:
        K4.append([code, len(s), len(ad), len(miss), miss[0].date(), miss[-1].date()])
k4 = pd.DataFrame(K4, columns=['code', 'panel_days_2007_2015H1', 'asoul_days', 'missing_in_asoul', 'first_missing', 'last_missing'])
k4.to_csv(f'{OUT}/B4_data05_panel_vs_asoul.csv', index=False)
k4a = k4[(pd.to_datetime(k4.first_missing) >= '2007-05-01') & (pd.to_datetime(k4.first_missing) <= '2009-12-31')]
log(f'\n[K4 DATA-05] data_panel 有收盤、asoul 缺 >=5 天的上市股：{len(k4)} 檔，缺 {int(k4.missing_in_asoul.sum())} 股日；首缺日在 2007-05～2009-12 的 {len(k4a)} 檔、{int(k4a.missing_in_asoul.sum())} 股日；最後缺日分布：{k4.last_missing.astype(str).str.slice(0,7).value_counts().head(8).to_dict()}')
# 0050 在 asoul 的代碼格式
log(f'asoul 0050 列數：{len(e_as)}；tsd 0050 列數：{len(e_tsd)}')

# ---------------- 輸出 ----------------
sm = pd.DataFrame(SUM, columns=['dataset', 'start', 'end', 'expected_days', 'actual_days', 'n_missing', 'n_extra_not_in_master', 'n_dup_rows', 'missing_first30', 'note'])
sm.to_csv(f'{OUT}/B2_continuity_summary.csv', index=False)
pd.DataFrame(MISS, columns=['dataset', 'date', 'note']).to_csv(f'{OUT}/B2_missing_dates.csv', index=False)
pd.DataFrame(ANOM, columns=['dataset', 'date', 'kind', 'detail']).to_csv(f'{OUT}/B2_anomalies.csv', index=False)
k1.to_csv(f'{OUT}/B4_known_gap_0050.csv', index=False)
log('\n[連續性總表]')
log(sm[['dataset', 'start', 'end', 'expected_days', 'actual_days', 'n_missing', 'n_extra_not_in_master', 'n_dup_rows']].to_string(index=False))
log('\n[缺漏日（前 30）]')
for r in SUM:
    if r[5]:
        log(f'  {r[0]}: {r[8]}')
an = pd.DataFrame(ANOM, columns=['dataset', 'date', 'kind', 'detail'])
log('\n[異常統計]')
log(an.groupby(['dataset', 'kind']).size().to_string() if len(an) else '無')
with open(f'{OUT}/B_continuity_log.txt', 'w', encoding='utf-8') as f:
    f.write('\n'.join(LOG) + '\n')
