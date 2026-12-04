#!/usr/bin/env python3
"""S122 資料與時點檢查（不算任何策略報酬）。python3 -I -B data_check.py"""
import json, sys, resource
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import numpy as np, pandas as pd
import s122lib as L

M = L.load_market()
idx = M['idx']
out = {'generated': '2026-12-04', 'note': '本檔不含任何策略報酬。'}
out['price'] = dict(start=str(idx[0].date()), end=str(idx[-1].date()), n_days=len(idx), n_codes=len(M['codes']), seam=str(L.SEAM.date()),
                    pre2015='data_panel/panel（只有上市）', post2015='raw/tsd_extra/daily（上市＋上櫃）',
                    n_listed_pre2015=int(M['C'].iloc[:M['npre']].notna().any().sum()))
# 還原價與面板比對（上市、2015-01-05～2023-12-29；面板 2024-01-02～02-05 缺日）
pa = pd.read_parquet(L.PANEL / 'adj.parquet')
com = [c for c in M['codes'] if c in pa.columns]
d0 = idx[(idx >= '2015-01-05') & (idx <= '2023-12-29')]
d0 = d0.intersection(pa.index)
a = M['A'].loc[d0, com]; b = pa.loc[d0, com]
ra = a.iloc[::60].pct_change(fill_method=None); rb = b.iloc[::60].pct_change(fill_method=None)
df = (ra - rb).abs().stack()
out['adj_vs_panel_60d_returns'] = dict(n=int(len(df)), share_diff_gt_0p5pct=float((df > 0.005).mean()), share_diff_gt_2pct=float((df > 0.02).mean()),
                                       corr=float(pd.concat([ra.stack(), rb.stack()], axis=1).dropna().corr().iloc[0, 1]),
                                       note='自算還原（除權息＋減資事件）對面板還原價的 60 日報酬差')
rd = (a.pct_change(fill_method=None) - b.pct_change(fill_method=None)).abs()
bad = rd > 0.004
Fm = M['F'].loc[d0, com]
out['adj_vs_panel_daily'] = dict(n_days_diff_gt_0p4pct=int(bad.sum().sum()), share_of_those_on_ex_days=float(((Fm != 1.0) & bad).sum().sum() / max(1, bad.sum().sum())),
                                 share_of_those_where_panel_return_is_0=float(((b.pct_change(fill_method=None).abs() < 1e-9) & bad).sum().sum() / max(1, bad.sum().sum())),
                                 by_year={int(y): int(v) for y, v in bad.sum(axis=1).groupby(d0.year).sum().items()},
                                 note='差異幾乎都在除權息日：面板 2015～2021 那段在除權息日的還原報酬是 0（面板的做法），本研究用官方除權息參考價算。'
                                      '2014 以前只能用面板，同樣問題會留在訓練期 2013～2014 的上市股報酬裡（每檔每年一天、幅度數個百分點、方向不定）。')
del pa, a, b, rd, bad, Fm
pidx = pd.read_parquet(L.PANEL / 'close_raw.parquet', columns=['2330']).index
out['panel_missing_days_note'] = {'panel_days_2024-01-02_to_2024-02-05': int(((pidx >= '2024-01-02') & (pidx <= '2024-02-05')).sum()),
                                 'note': '面板 2024-01-02～02-05 沒有資料列，所以 2015 起改用官方日 K。'}
Y, DY = L.load_yield(idx, M['codes'])
cov = {}
for y in range(2012, 2027):
    m = (idx.year == y)
    mk = M['MK'].reindex(idx).loc[m]
    yy = Y.loc[m]
    cov[y] = dict(codes_with_yield=int(yy.notna().any().sum()), codes_yield_pos=int((yy > 0).any().sum()),
                  dividend_year_filled_share=float(DY.loc[m].notna().sum().sum() / max(1, yy.notna().sum().sum())),
                  tpex_codes_with_yield=int((yy.notna() & (mk == 'tpex')).any().sum()) if y >= 2015 else 0)
out['yield_table_coverage_by_year'] = cov
out['dividend_year_column'] = dict(
    twse='上市表的「股利年度」欄 2012～2017 年 4 月前後都是空的，2017 年中才開始有值；所以 2013～2017 無法用「股利年度換新」定事件。',
    tpex='上櫃表的「股利年度」每年第一個交易日全體一起加 1（日曆翻年），不是公告日。',
    decision='事件改用題目允許的第二種定義：表上每股股利（殖利率×收盤）相對前一日的跳動。股利年度欄只拿來做 2018 年起上市的對照。')
EV = L.build_events(M, Y, DY)
EV['year'] = EV['T'].dt.year; EV['mon'] = EV['T'].dt.month
mk = M['MK']
EV['market'] = [mk.at[r.T, r.code] if r.T in mk.index else 'twse' for r in EV.itertuples()]
EV['market'] = EV['market'].fillna('twse')
ev = {}
for y, g in EV.groupby('year'):
    vc = g['T'].dt.strftime('%m-%d').value_counts()
    ev[int(y)] = dict(n=int(len(g)), twse=int((g['market'] == 'twse').sum()), tpex=int((g['market'] == 'tpex').sum()), n_days=int(len(vc)),
                      by_month={int(k): int(v) for k, v in g['mon'].value_counts().sort_index().items()},
                      top_days={k: int(v) for k, v in vc.head(4).items()},
                      n_S_ge_20=int((g['S'] >= 0.2).sum()), n_S_ge_50=int((g['S'] >= 0.5).sum()), n_S_neg=int((g['S'] < 0).sum()),
                      share_top_day=float(vc.iloc[0] / len(g)))
out['events_by_year'] = ev
# 批次更新：上市在大批次日換新的比例
out['batch'] = {}
for mkt in ('twse', 'tpex'):
    g = EV[(EV['market'] == mkt) & (EV['year'] >= 2015) & EV['mon'].between(2, 6)]
    cnt = g.groupby('T').size()
    out['batch'][mkt] = dict(n_events=int(len(g)), n_days=int(len(cnt)), share_on_days_with_ge_100=float(cnt[cnt >= 100].sum() / len(g)),
                             share_on_days_with_ge_50=float(cnt[cnt >= 50].sum() / len(g)), max_day=str(cnt.idxmax().date()), max_n=int(cnt.max()))
# 換新後隔天又變回去（疑似表的錯誤）
C = M['C']; dps = (Y * C / 100).where((Y > 0) & (C > 0)); dv = dps.to_numpy(); ci = {c: i for i, c in enumerate(M['codes'])}
rev = []
for r in EV.itertuples():
    j = ci[r.code]; nx = dv[r.t + 1:r.t + 4, j]; nx = nx[np.isfinite(nx)]
    rev.append(bool(len(nx) and abs(nx[0] / r.old - 1) < 0.03 and abs(r.S) >= 0.05))
EV['reverts_next'] = rev
big = EV[EV['S'] >= 0.2]
out['reversal_check'] = dict(note='T 日換新後下一個有值的交易日又回到舊值（|差| < 3%）的比例；只用表的數字，不看股價報酬。交易規則不使用這個欄位（用了就是偷看 T+1）。',
                             all_events=float(EV['reverts_next'].mean()), S_ge_20=float(big['reverts_next'].mean()), n_S_ge_20=int(len(big)),
                             S_ge_20_by_year={int(y): [int(g['reverts_next'].sum()), int(len(g))] for y, g in big.groupby('year')})
# 股利年度換新與事件是否同日（上市 2018 起）
g = EV[(EV['market'] == 'twse') & (EV['year'] >= 2018) & EV['mon'].between(1, 7)]
out['dividend_year_vs_event_twse_2018on'] = dict(n=int(len(g)), share_dividend_year_changed_same_day=float(g['dy_changed'].mean()),
                                                 share_S_ge_20_dy_changed=float(g[g['S'] >= 0.2]['dy_changed'].mean()))
# 時點：相對年報（第 4 季財報）首次上傳時間
fd = L.load('filing_dates')
fd = fd[fd['season'] == 4].groupby(['code', 'year'])['uploaded_at'].min().reset_index()
fd['evy'] = fd['year'] + 1
m = EV[EV['mon'].between(1, 7)].merge(fd, left_on=['code', 'year'], right_on=['code', 'evy'], how='left')
iv = idx.values
def lag(r):
    if pd.isna(r['uploaded_at']):
        return np.nan
    u = r['uploaded_at']
    # 上傳時間在 13:30 前算當日可見，否則下一個交易日
    k = int(np.searchsorted(iv, np.datetime64(u.normalize()), side='left'))
    if u.hour * 60 + u.minute > 13 * 60 + 30:
        k += 1
    return r['t'] - k
m['lag'] = m.apply(lag, axis=1)
tm = {}
for mkt in ('twse', 'tpex'):
    for lab, lo, hi in (('2013-2019', 2013, 2019), ('2020-2026', 2020, 2026)):
        x = m[(m['market'] == mkt) & m['year_x'].between(lo, hi)]['lag'].dropna()
        if len(x):
            tm[f'{mkt}_{lab}'] = dict(n=int(len(x)), median=float(x.median()), p10=float(x.quantile(.1)), p25=float(x.quantile(.25)), p75=float(x.quantile(.75)),
                                      p90=float(x.quantile(.9)), share_table_before_filing=float((x < 0).mean()), share_same_or_next_day=float(x.between(0, 1).mean()),
                                      share_ge_5d=float((x >= 5).mean()))
out['timing_vs_annual_report_upload'] = dict(
    note='lag＝T（表換新日）的交易日序 − 年報（第 4 季財報）最早上傳後市場可見的交易日序。負值＝表比年報上傳還早（董事會決議當天發重大訊息，財報晚幾天上傳）。'
         '本機沒有「董事會決議股利」重大訊息的時間，所以這只是近似。', stats=tm)
out['timing_rule'] = dict(
    table_published='官方本益比／殖利率表用當日收盤價計算，盤後才公布；T 日收盤不可成交。',
    entry='T+1 開盤買（T＝表上每股股利第一天換新的交易日）。',
    stale='表不是公告日：上市 2018～2023 多在 3 月下旬某一兩天整批更新（例如 2022-03-29 一天換 524 檔），離董事會公告可能已過數天到數週。'
          '所以本題測的是「表更新後」的漂移，進場比真正公告晚，沒有偷看未來，但可能錯過最前面一段。',
    examples_2330=[(str(r.T.date()), round(r.old, 2), round(r.new, 2)) for r in EV[EV['code'] == '2330'].itertuples()])
out['e50'] = dict(official_from='2015-01-05（raw/e50_tr_official）', before='2015 以前用 /home/user/jonatw/finlab-txd/data/raw/etf_0050.csv 的含息序列接上（只影響訓練期 2013～2014）')
out['git_autofetch'] = '本研究沒有執行會觸發 git 補抓的指令（只做 git status／log 讀取）。'
out['events_total'] = int(len(EV))
out['peak_rss_mb'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)
(HERE / 'data_check.json').write_text(json.dumps(L.rnd(out), ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(L.rnd(out), ensure_ascii=False, indent=1)[:9000])
