#!/usr/bin/env python3
"""S154-E 資料盤點（SPEC 第六節）：只看日期、筆數、來源間是否一致；不算任何策略報酬、不跑引擎、不連網。→ results_e.json"""
import json, gzip, glob, io, os, subprocess
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; RS = HERE.parent.parent
OUT = {}
# 1 月營收
r = pd.read_csv('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', dtype={'code': str})
OUT['rev_strategy_file'] = dict(path='/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv', first=r['month'].min(), last=r['month'].max(), n=len(r),
                                sii_codes_2005=int(r[(r['month'] < '2006') & (r['market'] == 'sii')]['code'].nunique()))
ED = RS / 'raw/tsd_extra/revenue_raw/first/early/revenue'
fs = sorted(glob.glob(str(ED / '*_twse.csv.gz')))
ea = pd.concat([pd.read_csv(f, dtype={'stock_id': str}) for f in fs], ignore_index=True)
ea = ea.rename(columns={'stock_id': 'code', '當月營收': 'rev'})
ea['month'] = ea['period'] + '-01'
cnt = ea.groupby(ea['period'].str[:4])['code'].nunique()
OUT['rev_early_twse'] = dict(dir=str(ED), first=ea['period'].min(), last=ea['period'].max(), n_files=len(fs), codes_per_year={k: int(v) for k, v in cnt.items()},
                             rows_per_month_2003_2005={p: int(n) for p, n in ea.groupby('period').size().items() if p < '2006'})
# 重疊期一致性（2005-01～2012-12，上市）
m = r[r['market'] == 'sii'].merge(ea[['code', 'month', 'rev']], on=['code', 'month'], how='outer', indicator=True)
ov = m[(m['month'] >= '2005-01-01') & (m['month'] <= '2012-12-01')]
both = ov[ov['_merge'] == 'both']; rel = (both['rev'] / both['revenue_k_twd'] - 1).abs()
OUT['rev_overlap_2005_2012'] = dict(n_both=int(len(both)), n_only_strategy_file=int((ov['_merge'] == 'left_only').sum()), n_only_early=int((ov['_merge'] == 'right_only').sum()),
                                    share_exact=float((both['rev'] == both['revenue_k_twd']).mean()), share_within_0p1pct=float((rel < 1e-3).mean()), share_diff_gt_5pct=float((rel > 0.05).mean()),
                                    by_year_share_exact={y: float((g['rev'] == g['revenue_k_twd']).mean()) for y, g in both.groupby(both['month'].str[:4])},
                                    by_year_only_strategy={y: int(n) for y, n in ov[ov['_merge'] == 'left_only'].groupby(ov['month'].str[:4]).size().items()},
                                    by_year_only_early={y: int(n) for y, n in ov[ov['_merge'] == 'right_only'].groupby(ov['month'].str[:4]).size().items()})
# 2 日 K
dp = RS / 'data_panel/panel'
c = pd.read_parquet(dp / 'close_raw.parquet'); src = pd.read_parquet(dp / 'src.parquet')
OUT['daily_data_panel'] = dict(path=str(dp), first=str(c.index[0].date()), last=str(c.index[-1].date()), n_codes=int(c.shape[1]),
                               files=sorted(os.listdir(dp)), codes_with_price_by_year={int(y): int(c[c.index.year == y].notna().any().sum()) for y in range(2004, 2010)},
                               trading_days_by_year={int(y): int((c.index.year == y).sum()) for y in range(2004, 2010)},
                               src_codes=json.loads((dp / 'meta.json').read_text()).get('src_share_by_year', {}).get('2006'))
a = pd.read_csv(RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz', dtype={'code': str}, usecols=['date', 'code', 'close', 'open', 'amount'])
a['date'] = pd.to_datetime(a['date']); a07 = a[a['date'].dt.year == 2007]
OUT['daily_pre2015_asoul'] = dict(path='raw/pre2015/asoul_twse_2007_2015H1.csv.gz', first=str(a['date'].min().date()), last=str(a['date'].max().date()), codes_2007=int(a07[a07['close'] > 0]['code'].nunique()))
# 2007 年兩來源比對（用來評估 2005～2006 只能靠 data_panel 時的品質）
pa = a07[a07['close'] > 0].pivot(index='date', columns='code', values='close'); c07 = c[c.index.year == 2007]
com = sorted(set(pa.columns) & set(c07.columns[c07.notna().any()])); x = pa[com].reindex(c07.index); y = c07[com]
bothm = x.notna() & y.notna()
o = pd.read_parquet(dp / 'open.parquet'); po = a07[a07['close'] > 0].pivot(index='date', columns='code', values='open')[com].reindex(c07.index); yo = o.loc[c07.index, com]; bo = po.notna() & yo.notna()
v = pd.read_parquet(dp / 'value.parquet'); pv = a07[a07['close'] > 0].pivot(index='date', columns='code', values='amount')[com].reindex(c07.index); yv = v.loc[c07.index, com]; bv = pv.notna() & yv.notna() & (pv > 0)
OUT['daily_2007_crosscheck'] = dict(codes_asoul=int(pa.shape[1]), codes_data_panel=int(c07.notna().any().sum()), codes_common=len(com), codes_asoul_only=sorted(set(pa.columns) - set(com))[:400],
                                    n_codes_asoul_only=int(len(set(pa.columns) - set(com))), n_codes_dp_only=int(len(set(c07.columns[c07.notna().any()]) - set(com))),
                                    close_cells_both=int(bothm.sum().sum()), close_share_exact=float(((x - y).abs() < 1e-6)[bothm].sum().sum() / bothm.sum().sum()),
                                    close_share_within_0p5pct=float(((x / y - 1).abs() < 0.005)[bothm].sum().sum() / bothm.sum().sum()),
                                    open_share_exact=float(((po - yo).abs() < 1e-6)[bo].sum().sum() / bo.sum().sum()),
                                    amount_share_within_1pct=float(((yv / pv - 1).abs() < 0.01)[bv].sum().sum() / bv.sum().sum()), amount_ratio_median=float(np.nanmedian((yv / pv)[bv].to_numpy())),
                                    cells_asoul_only=int((x.notna() & y.isna()).sum().sum()), cells_dp_only=int((x.isna() & y.notna()).sum().sum()))
# 3 官方日 K 倉庫（只看清單與本機是否有內容）
G = ['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(RS / 'raw/jb7k6295r7-bot_tw-stock-data')]; env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
def tree(sub):
    ls = subprocess.run(G + ['ls-tree', 'HEAD', sub + '/'], capture_output=True, text=True, env=env).stdout.strip().split('\n')
    it = [(l.split()[2], l.split('\t')[1]) for l in ls if l]
    chk = subprocess.run(G + ['cat-file', '--batch-check'], input='\n'.join(s for s, _ in it), capture_output=True, text=True, env=env).stdout
    names = sorted(os.path.basename(p) for _, p in it if p.endswith('.csv'))
    return dict(n_listed=len(it), n_local=int(sum('missing' not in l for l in chk.strip().split('\n'))), first=names[0] if names else None, last=names[-1] if names else None)
OUT['official_repo'] = {s: tree(s) for s in ('data/early/daily', 'data/early/exright', 'data/early/reduce', 'data/early/revenue', 'data/universe/daily', 'data/universe/exright')}
OUT['official_repo']['head'] = subprocess.run(G + ['rev-parse', 'HEAD'], capture_output=True, text=True, env=env).stdout.strip()
# 4 0050、加權指數、除權息、期限例外、利率
e = pd.read_csv('/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv'); tw = pd.read_csv('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv')
es = pd.read_csv(RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'); eo = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv')
OUT['e50'] = dict(jonatw_first=e['date'].min(), jonatw_last=e['date'].max(), spliced_first=es['date'].min(), official_tr_first=eo['date'].min(), e50_ohlc='2015-01-05 起（之前引擎退路：開盤÷收盤＝1）')
OUT['twii'] = dict(first=tw['date'].min(), last=tw['date'].max())
tx = sorted(glob.glob(str(RS / 'raw/twt49u/twse-exright/*/*.csv.gz'))); OUT['twt49u'] = dict(n_files=len(tx), first=os.path.basename(tx[0]) if tx else None, last=os.path.basename(tx[-1]) if tx else None)
try:
    de = pd.read_csv(RS / 'raw/rev_deadline_exceptions/deadline_exceptions.csv', dtype=str); OUT['deadline_exceptions'] = dict(n=len(de), cols=list(de.columns), first=str(de.iloc[:, 0].min()), last=str(de.iloc[:, 0].max()))
except Exception as ex: OUT['deadline_exceptions'] = repr(ex)
rt = pd.read_csv(RS / 'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'); OUT['rate'] = dict(first=str(rt.iloc[0, 0]), last=str(rt.iloc[-1, 0]), n=len(rt))
bd = pd.read_csv(RS / 'benchmark/out/bench_daily.csv', usecols=['date']); OUT['bench_daily'] = dict(first=bd['date'].min(), last=bd['date'].max())
td = RS / 'data_official/calendar'; OUT['calendar_files'] = sorted(os.listdir(td))
json.dump(OUT, open(HERE / 'results_e.json', 'w'), ensure_ascii=False, indent=1)
OUT['daily_2007_crosscheck']['codes_asoul_only'] = OUT['daily_2007_crosscheck']['codes_asoul_only'][:30]
print(json.dumps(OUT, ensure_ascii=False, indent=1))
