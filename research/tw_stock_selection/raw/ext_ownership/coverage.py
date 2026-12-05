#!/usr/bin/env python3
"""逐表盤點（起訖、筆數、代號數、缺值）＋抽查核對 → coverage.json。python3 -I -B coverage.py"""
import glob, json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
UP = HERE / 'upstream_tsd' / 'data'
ROOT = HERE.parent.parent
out = {}


def rd(pat, **kw):
    fs = sorted(glob.glob(str(UP / pat)))
    return pd.concat([pd.read_csv(f, dtype=str, keep_default_na=False, **kw) for f in fs], ignore_index=True), len(fs)


def prof(name, df, datecol, codecol='stock_id', nfiles=None, extra=None):
    d = df[datecol][df[datecol] != '']
    o = dict(rows=int(len(df)), first=str(d.min()), last=str(d.max()), n_dates=int(d.nunique()), n_codes=int(df[codecol].nunique()) if codecol else None, files=nfiles,
             blank_share={c: round(float((df[c] == '').mean()), 4) for c in df.columns if (df[c] == '').any()})
    if 'market' in df.columns:
        o['by_market'] = df['market'].value_counts().to_dict()
    if extra:
        o.update(extra)
    out[name] = o
    print(name, o['rows'], o['first'], o['last'], flush=True)
    return o


# ---- 外資持股（月底，官方，上游）
fh, n = rd('meta/foreign_holding/foreign_holding_*.csv.gz')
prof('foreign_holding_monthly', fh, 'date', nfiles=n, extra=dict(dates_by_market=fh.groupby('market').date.agg(['min', 'max', 'nunique']).astype(str).to_dict('index')))
# ---- 董監持股／質押月報
i110, n = rd('meta/insider_holding/irb110_*.csv.gz')
x = i110.copy()
for c in ('issued_shares', 'ds_shares', 'ds_pct_of_issued', 'ds_increase', 'ds_decrease'):
    x[c] = pd.to_numeric(x[c], errors='coerce')
bad = (np.abs(x.ds_shares / x.issued_shares * 100 - x.ds_pct_of_issued) > 0.011).sum()
lag = (pd.to_datetime(x.published) - (pd.to_datetime(x.data_ym + '-01') + pd.offsets.MonthEnd(0))).dt.days
prof('irb110_insider_holding', i110, 'data_ym', nfiles=n, extra=dict(published_first=x.published.min(), published_last=x.published.max(),
     publish_lag_days=dict(min=int(lag.min()), median=float(lag.median()), max=int(lag.max())), check_pct_identity_bad=int(bad),
     months_by_market=i110.groupby('market').data_ym.nunique().to_dict(), firms_per_month=dict(min=int(i110.groupby(['market', 'data_ym']).size().min()), max=int(i110.groupby(['market', 'data_ym']).size().max()))))
i130, n = rd('meta/insider_holding/irb130_*.csv.gz')
y = i130.copy()
for c in ('ds_shares', 'ds_pledged_cum', 'ds_pledged_pct'):
    y[c] = pd.to_numeric(y[c], errors='coerce')
m = x.merge(y, on=['data_ym', 'market', 'stock_id'], suffixes=('', '_130'))
bad2 = ((y.ds_shares > 0) & (np.abs(y.ds_pledged_cum / y.ds_shares * 100 - y.ds_pledged_pct) > 0.011)).sum()
prof('irb130_insider_pledge', i130, 'data_ym', nfiles=n, extra=dict(published_first=y.published.min(), published_last=y.published.max(), check_pledged_pct_identity_bad=int(bad2),
     check_ds_shares_equal_irb110=dict(matched=int(len(m)), differ=int((m.ds_shares != m.ds_shares_130).sum())),
     pledged_pct_ge50_share_latest=float((y[y.data_ym == y.data_ym.max()].ds_pledged_pct >= 50).mean())))
for f, nm in (('insider_transfer', 'irb140_transfer_ge1m'), ('insider_pledge_set', 'irb190_pledge_set_ge1m'), ('insider_pledge_release', 'irb200_pledge_release_ge1m')):
    t, n = rd(f'meta/insider_monthly/{f}.csv.gz')
    prof(nm, t, 'data_ym', nfiles=n, extra=dict(published_first=t.published[t.published != ''].min(), published_last=t.published.max()))
# ---- 內部人事前申報轉讓
pdc, n = rd('meta/insider_predeclare/insider_predeclare_*.csv.gz')
prof('insider_predeclare', pdc, 'declare_date', nfiles=n, extra=dict(by_year=pdc.declare_date.str[:4].value_counts().sort_index().to_dict(),
     by_method=pdc.method.value_counts().head(12).to_dict(), market_trades_rows=int(pdc.method.str.contains('general|block|afterhours|auction').sum())))
# ---- 注意／處置
at, n = rd('meta/attention.csv.gz'); prof('attention', at, 'date', nfiles=n, extra=dict(by_year=at.date.str[:4].value_counts().sort_index().to_dict(), by_source=at.source.value_counts().to_dict()))
dp, n = rd('meta/disposal.csv.gz'); prof('disposal', dp, 'announce_date', nfiles=n, extra=dict(by_year=dp.announce_date.str[:4].value_counts().sort_index().to_dict(), by_source=dp.source.value_counts().to_dict()))
try:
    loc = pd.read_csv(ROOT / 'agents/o_disposal_list_pit_audit_pkl18/data/DISP_OFFICIAL_v2.csv', dtype=str, keep_default_na=False)
    out['disposal']['crosscheck_local_DISP_OFFICIAL_v2'] = dict(local_rows=int(len(loc)), local_cols=list(loc.columns)[:12])
except Exception as e:
    out['disposal']['crosscheck_local_DISP_OFFICIAL_v2'] = repr(e)
# ---- 庫藏股／現增／私募／公開收購
tb, n = rd('meta/treasury_buyback.csv.gz'); prof('treasury_buyback', tb, 'board_date', nfiles=n, extra=dict(otc_after_2020_10=int(((tb.market == 'otc') & (tb.board_date >= '2020-11-01')).sum()),
     sii_after_2020_10=int(((tb.market == 'sii') & (tb.board_date >= '2020-11-01')).sum()), by_year=tb.board_date.str[:4].value_counts().sort_index().to_dict()))
se, n = rd('meta/seo_cb_events/seo_cb_events.csv.gz'); prof('seo_cb_events', se, 'date', nfiles=n, extra=dict(by_class=se['class'].value_counts().to_dict(), rows_after_2020_10=int((se.date >= '2020-11-01').sum())))
pl, n = rd('meta/placement_detail/placement_detail.csv.gz'); prof('placement_detail', pl, 'decide_date', nfiles=n)
tk, n = rd('meta/takeover_events/takeover_events.csv.gz'); prof('takeover_events', tk, 'date', nfiles=n)
# ---- 重大訊息主旨
nw, n = rd('mops/news/[12]*.csv.gz'); prof('mops_news', nw, 'date', nfiles=n, extra=dict(by_year=nw.date.str[:4].value_counts().sort_index().to_dict(),
     otc_rows=int((nw.market == 'otc').sum()), rows_after_2020_10=int((nw.date >= '2020-11-01').sum())))
bb = pd.read_csv(HERE / 'derived/news_buyback.csv.gz', dtype=str, keep_default_na=False)
# 抽查：彙總表（上櫃、2020-11 起）的董事會決議日，在重大訊息裡 0～5 日內有沒有同代號含「買回」的主旨
t2 = tb[(tb.board_date >= '2020-11-01')].copy(); t2['bd'] = pd.to_datetime(t2.board_date)
bb['d'] = pd.to_datetime(bb.date); g = {k: v.d.values for k, v in bb.groupby('stock_id')}
hit = [bool(((g.get(c, np.array([], 'datetime64[ns]')) >= np.datetime64(d)) & (g.get(c, np.array([], 'datetime64[ns]')) <= np.datetime64(d + pd.Timedelta(days=5)))).any()) for c, d in zip(t2.stock_id, t2.bd)]
t2['hit'] = hit
out['treasury_buyback']['check_news_match_after_2020_10'] = {k: dict(n=int(len(v)), matched=int(v.hit.sum())) for k, v in t2.groupby('market')}
del nw
ez, n = rd('meta/mops_ezsearch/20*.csv.gz'); prof('mops_ezsearch', ez, 'CDATE', codecol='COMPANY_ID', nfiles=n)
# ---- 集保
td = pd.concat([pd.read_parquet(f, columns=['date', 'stock_id']).drop_duplicates() for f in sorted(glob.glob(str(UP / 'tdcc_hist/*.parquet')))])
td['date'] = td['date'].astype(str); wk = sorted(td.date.unique())
gaps = [(a, b, (pd.Timestamp(b) - pd.Timestamp(a)).days) for a, b in zip(wk[:-1], wk[1:]) if (pd.Timestamp(b) - pd.Timestamp(a)).days > 9]
out['tdcc_hist'] = dict(n_weeks=len(wk), first=wk[0], last=wk[-1], weeks_before_2019_06_28=[w for w in wk if w < '2019-06-28'], gaps_gt9days=gaps, n_codes=int(td.stock_id.nunique()),
                        weekly_files_data_tdcc=sorted(Path(f).name[:10] for f in glob.glob(str(UP / 'tdcc/2*.csv.gz'))))
# ---- 上櫃外資逐日（官方，本次抓）
p = HERE / 'derived/tpex_qfii_daily.parquet'
if p.exists():
    q = pd.read_parquet(p); days = sorted(q.date.dt.strftime('%Y-%m-%d').unique())
    cal = [l for l in (HERE / 'trading_days.txt').read_text().split() if days[0] <= l <= days[-1]]
    o = dict(rows=int(len(q)), first=days[0], last=days[-1], n_dates=len(days), n_codes=int(q.code.nunique()), trading_days_in_range=len(cal), missing_days=sorted(set(cal) - set(days))[:50],
             rows_per_day=dict(min=int(q.groupby('date').size().min()), max=int(q.groupby('date').size().max())), null_foreign_shares=int(q.foreign_shares.isna().sum()))
    # 抽查 1：與上游月底表（同為官方、不同次抓取）逐列比對
    f2 = fh[fh.market == 'tpex'][['date', 'stock_id', 'foreign_shares', 'issued_shares']].copy(); f2['date'] = pd.to_datetime(f2.date)
    f2['foreign_shares'] = pd.to_numeric(f2.foreign_shares, errors='coerce'); f2['issued_shares'] = pd.to_numeric(f2.issued_shares, errors='coerce')
    mm = q.merge(f2, left_on=['date', 'code'], right_on=['date', 'stock_id'], suffixes=('', '_m'))
    o['check_vs_upstream_monthly'] = dict(common_dates=int(mm.date.nunique()), rows=int(len(mm)), foreign_shares_equal=int((mm.foreign_shares == mm.foreign_shares_m).sum()), issued_equal=int((mm.issued_shares == mm.issued_shares_m).sum()))
    # 抽查 2：持股比率＝持有股數÷發行股數
    o['check_pct_identity_bad'] = int((np.abs(q.foreign_shares / q.issued_shares * 100 - q.foreign_pct) > 0.011).sum())
    # 抽查 3：「月底快照＋每日外資買賣超累加」能不能近似逐日持股（上櫃，inst_tpex）
    sys.path.insert(0, str(HERE.parent / 'tsd_extra'))
    from tsd_extra_load import load
    ins = load('inst_tpex', days[0], days[-1], columns=['date', 'code', 'foreign']); ins['date'] = pd.to_datetime(ins['date'].astype(str))
    qq = q[q.code.str.match(r'^[1-9]\d{3}$')].merge(ins, on=['date', 'code'], how='left').sort_values(['code', 'date'])
    qq['d_hold'] = qq.groupby('code').foreign_shares.diff(); qq['d_iss'] = qq.groupby('code').issued_shares.diff()
    z = qq.dropna(subset=['d_hold', 'foreign'])
    z = z[z.d_iss == 0]
    err = (z.d_hold - z.foreign) / z.issued_shares * 100
    o['check_daily_change_vs_inst_netbuy'] = dict(n=int(len(z)), exact_equal_share=float((z.d_hold == z.foreign).mean()), abs_err_pct_of_issued=dict(median=float(err.abs().median()), p90=float(err.abs().quantile(.9)), p99=float(err.abs().quantile(.99))),
                                                 corr=float(np.corrcoef(z.d_hold / z.issued_shares, z.foreign / z.issued_shares)[0, 1]),
                                                 note='持股變動（今日−昨日，發行股數不變的日子）對 inst_tpex 外資買賣超（股）。若接近，上市可用「月底官方持股＋每日買賣超累加」近似逐日持股。')
    out['tpex_qfii_daily'] = o
# ---- FinMind 樣本 vs 官方月底表
p = HERE / 'derived/finmind_shareholding_sample.parquet'
if p.exists():
    fm = pd.read_parquet(p); fm['date'] = fm['date'].astype(str)
    f3 = fh[['date', 'stock_id', 'foreign_shares', 'issued_shares']].copy()
    mm = fm.merge(f3, on=['date', 'stock_id'])
    out['finmind_shareholding_sample'] = dict(codes=sorted(fm.stock_id.unique()), rows=int(len(fm)), first=fm.date.min(), last=fm.date.max(),
        check_vs_upstream_monthly=dict(rows=int(len(mm)), foreign_shares_equal=int((mm.ForeignInvestmentShares == pd.to_numeric(mm.foreign_shares)).sum()), issued_equal=int((mm.NumberOfSharesIssued == pd.to_numeric(mm.issued_shares)).sum())))
    # 上市兩檔樣本：逐日持股變動 對 inst_twse 外資買賣超（2015 起）
    sys.path.insert(0, str(HERE.parent / 'tsd_extra'))
    from tsd_extra_load import load
    it = load('inst_twse', '2015-01-01', '2026-12-31', columns=['date', 'code', 'foreign']); it = it[it.code.isin(fm.stock_id.unique())].copy()
    it['date'] = pd.to_datetime(it['date'].astype(str)).dt.strftime('%Y-%m-%d')
    g = fm.sort_values(['stock_id', 'date']).copy(); g['d_hold'] = g.groupby('stock_id').ForeignInvestmentShares.diff(); g['d_iss'] = g.groupby('stock_id').NumberOfSharesIssued.diff()
    z = g.merge(it, left_on=['date', 'stock_id'], right_on=['date', 'code']).dropna(subset=['d_hold', 'foreign']); z = z[z.d_iss == 0]
    er = ((z.d_hold - z.foreign) / z.NumberOfSharesIssued * 100).abs()
    out['finmind_shareholding_sample']['check_daily_change_vs_inst_netbuy'] = {c: dict(n=int(len(v)), exact_equal_share=float((v.d_hold == v.foreign).mean()),
        corr=float(np.corrcoef(v.d_hold, v.foreign)[0, 1]), abs_err_pct_of_issued_p90=float(er[v.index].quantile(.9)), abs_err_pct_of_issued_p99=float(er[v.index].quantile(.99))) for c, v in z.groupby('stock_id')}
    # 一個月（約 21 個交易日）累加誤差：月底到月底的持股變動 對 同期間買賣超合計
    z['ym'] = z.date.str[:7]; mth = z.groupby(['stock_id', 'ym']).agg(dh=('d_hold', 'sum'), nb=('foreign', 'sum'), iss=('NumberOfSharesIssued', 'last'))
    me = ((mth.dh - mth.nb) / mth.iss * 100).abs()
    out['finmind_shareholding_sample']['check_monthly_cum_err_pct_of_issued'] = {c: dict(median=float(v.median()), p90=float(v.quantile(.9)), max=float(v.max())) for c, v in me.groupby(level=0)}
(HERE / 'coverage.json').write_text(json.dumps(out, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print('ok')
