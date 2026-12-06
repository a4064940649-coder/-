#!/usr/bin/env python3
"""MON-42 補充檢查：事件抽樣（原始申報列）、保留旗標比對、PIT、MON-39 規則(b) 擴大清單跨越、4764 價格路徑（面板內部一致性＋data_panel 第二來源）。
只 import 自己的 mon42_recompute（不 import 研究員程式）。python3 -I -B mon42_checks.py → checks_out.txt、event_sample.csv"""
import glob, sys
from pathlib import Path
import numpy as np, pandas as pd

OUT = Path(__file__).resolve().parent
sys.path.insert(0, str(OUT))
import mon42_recompute as M  # noqa: E402

AG = M.AG; RAW = M.RAW; META = M.META
f = open(OUT / 'checks_out.txt', 'w')


def P(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); f.write(s + '\n')


D = M.panel(); G = M.gifts()
IDX = D['IDX']
off = pd.read_csv(AG / 'new07/events_gift.csv.gz', dtype={'stock_id': str}, parse_dates=['declare_date', 'entry_date'])
# ---- 1. 保留旗標比對（三種條件）
for cond in ('ALL', 'BIG', 'MULTI'):
    sig, rk, kept = M.signal(D, G, cond)
    mine = set(zip(kept['stock_id'], kept['declare_date']))
    theirs = set(zip(off.loc[off['kept_' + cond], 'stock_id'], off.loc[off['kept_' + cond], 'declare_date']))
    gaps = []
    for c, g in kept.groupby('stock_id'):
        d = g['declare_date'].sort_values().diff().dt.days.dropna()
        gaps += list(d)
    P(f'{cond}: 我保留 {len(mine)}、正式 {len(theirs)}、差集 {len(mine ^ theirs)}；同公司保留間距最小 {min(gaps) if gaps else None} 日；'
      f'BIG pct 最小 {kept["pct"].min():.4f}；MULTI n30 最小 {kept["n30"].min()}')
# ---- 2. PIT：原始列 valid_start、申報星期、進場日
fs = sorted(glob.glob(str(META / 'insider_predeclare/insider_predeclare_*.csv.gz')))
Pp = pd.concat([pd.read_csv(x, dtype=str) for x in fs], ignore_index=True)
Pg = Pp[(Pp['market'] == 'sii') & (Pp['method'] == 'gift')].copy()
vs = (pd.to_datetime(Pg['valid_start']) - pd.to_datetime(Pg['declare_date'])).dt.days
vl = (pd.to_datetime(Pg['valid_end']) - pd.to_datetime(Pg['valid_start'])).dt.days
P('贈與列', len(Pg), 'valid_start−declare 分布', vs.value_counts().to_dict(), 'valid_end−valid_start 分布', vl.value_counts().to_dict())
P('申報日星期分布（0＝週一）', pd.to_datetime(Pg['declare_date']).dt.weekday.value_counts().sort_index().to_dict())
tr = pd.read_csv(AG / 'new07/trades_main.csv.gz', dtype={'code': str}, parse_dates=['ent_date', 'exit_date', 'sig_date', 'declare_date'])
P('選中格 590 筆：進場日 > 申報日', bool((tr['ent_date'] > tr['declare_date']).all()), '；進場日＝申報日後第一個面板交易日',
  bool(all(IDX[np.searchsorted(IDX.values, np.datetime64(d), 'right')] == e for d, e in zip(tr['declare_date'], tr['ent_date']))),
  '；訊號日在股池', bool(all(D['U'][IDX.get_loc(s), D['ci'][c]] for s, c in zip(tr['sig_date'], tr['code']))),
  '；n30≥2', bool((tr['n30'] >= 2).all()))
# 停牌期間跨越 2025-06-11～17 的部位（日曆）
cal = [d for d in IDX if pd.Timestamp('2025-06-11') <= d <= pd.Timestamp('2025-06-17')]
P('面板日曆 2025-06-11～17 交易日', [str(d.date()) for d in cal])
# ---- 3. 事件抽樣 24 筆（選中格保留 12、BIG 保留 6、被去重或不在股池 6）
rng = np.random.default_rng(42)
sigM, _, kM = M.signal(D, G, 'MULTI'); sigB, _, kB = M.signal(D, G, 'BIG')
pick = list(kM.sample(12, random_state=1)[['stock_id', 'declare_date']].itertuples(index=False))
pick += list(kB.sample(6, random_state=2)[['stock_id', 'declare_date']].itertuples(index=False))
oth = off[(off['n30'] >= 2) & ~off['kept_MULTI'] & (off['declare_date'] >= '2008-01-01')].sample(6, random_state=3)
pick += list(oth[['stock_id', 'declare_date']].itertuples(index=False))
sh = []
for x in sorted(glob.glob(str(META / 'foreign_holding/foreign_holding_*.csv.gz'))):
    d = pd.read_csv(x, dtype={'stock_id': str}, usecols=['date', 'market', 'stock_id', 'issued_shares'])
    sh.append(d[(d['market'] == 'twse') & (d['issued_shares'] > 0)])
sh = pd.concat(sh); sh['date'] = pd.to_datetime(sh['date'])
rows = []
for c, d in pick:
    r = Pp[(Pp['stock_id'] == c) & (pd.to_datetime(Pp['declare_date']) == d)]
    rg = r[(r['market'] == 'sii') & (r['method'] == 'gift')]
    q = (pd.to_numeric(rg['plan_own']).fillna(0) + pd.to_numeric(rg['plan_trust']).fillna(0)).sum()
    s = sh[(sh['stock_id'] == c) & (sh['date'] < d)].sort_values('date').tail(1)
    w = Pp[(Pp['stock_id'] == c) & (Pp['market'] == 'sii') & (Pp['method'] == 'gift') & (pd.to_datetime(Pp['declare_date']) <= d) &
           (pd.to_datetime(Pp['declare_date']) >= d - pd.Timedelta(days=30))]
    prior = off[(off['stock_id'] == c) & (off['kept_MULTI']) & (off['declare_date'] < d)]['declare_date']
    o = off[(off['stock_id'] == c) & (off['declare_date'] == d)].iloc[0]
    rows.append(dict(stock_id=c, declare_date=str(d.date()), rows_same_day=len(r), methods=';'.join(sorted(set(r['method_raw'].fillna('')))),
                     gift_rows=len(rg), roles=';'.join(rg['role'].fillna('')), transferee=';'.join(rg['transferee_type'].fillna('')),
                     q_raw=q, q_official=o['q'], holders_30d=w['holder_key'].nunique(), n30_official=o['n30'],
                     sh_date=str(s['date'].iloc[0].date()) if len(s) else '', issued=float(s['issued_shares'].iloc[0]) if len(s) else np.nan,
                     pct_raw=q / float(s['issued_shares'].iloc[0]) * 100 if len(s) else np.nan, pct_official=o['pct'],
                     in_universe=o['in_universe'], kept_MULTI=o['kept_MULTI'], kept_BIG=o['kept_BIG'],
                     prev_kept_MULTI=str(prior.max().date()) if len(prior) else '', days_since_prev_kept=(d - prior.max()).days if len(prior) else np.nan,
                     entry_date=str(o['entry_date'].date()) if pd.notna(o['entry_date']) else ''))
S = pd.DataFrame(rows); S.to_csv(OUT / 'event_sample.csv', index=False)
P('事件抽樣', len(S), '筆：q 全同', bool((S['q_raw'] == S['q_official']).all()), 'n30 全同', bool((S['holders_30d'] == S['n30_official']).all()),
  'pct 最大差', float((S['pct_raw'] - S['pct_official']).abs().max()), '方式全含贈與', bool(S['methods'].str.contains('贈與').all()))
for r in S.itertuples():
    P(f'  {r.stock_id} {r.declare_date} 方式[{r.methods}] 贈與列 {r.gift_rows} q {r.q_raw:,.0f} 30日人數 {r.holders_30d} 股本({r.sh_date}) pct {r.pct_raw:.4f}% '
      f'股池 {r.in_universe} 保留M {r.kept_MULTI} B {r.kept_BIG} 上次保留M {r.prev_kept_MULTI}({r.days_since_prev_kept}) 進場 {r.entry_date}')
# ---- 4. MON-39 規則(b) 擴大清單：選中格與其他格部位是否跨越
rb = pd.read_csv(AG / 'data_monitor/mon39/panel_rule_b_all_reduce.csv', dtype={'code': str}, parse_dates=['date'])
rb = rb[rb['rule_b']]
reb = pd.read_csv(AG / 'data_monitor/mon39/rebuilt_mine.csv', dtype={'code': str}, parse_dates=['date'])
cover = set(zip(reb['code'], reb['date']))
rb['covered_by_new04_fix'] = [(c, d) in cover for c, d in zip(rb['code'], rb['date'])]
P('MON-39 規則(b) 改寫的減資類恢復日', len(rb), '其中已由 NEW-04 修正涵蓋', int(rb['covered_by_new04_fix'].sum()))
for name, (cond, H) in {'ALL_H60': ('ALL', 60), 'ALL_H120': ('ALL', 120), 'ALL_H250': ('ALL', 250), 'BIG_H120': ('BIG', 120),
                        'BIG_H250': ('BIG', 250), 'MULTI_H120': ('MULTI', 120)}.items():
    sig, rk, kept = M.signal(D, G, cond)
    nv, lg, st = M.sim(D, sig, rk, H)
    hits = []
    for c, d, cv, err in zip(rb['code'], rb['date'], rb['covered_by_new04_fix'], rb['err']):
        x = lg[(lg['code'] == c) & (lg['ent_date'] < d) & (lg['exit_date'] >= d)]
        for t in x.itertuples():
            hits.append(f'{c}@{d.date()}(已修正={cv}, 誤差{err:+.4f}, 進{t.ent_date.date()} 出{t.exit_date.date()})')
    P(f'  {name} 跨越規則(b)恢復日：{len(hits)} {hits}')
# ---- 5. 4764 價格路徑
c = '4764'; j = D['ci'][c]
a = IDX.get_loc(pd.Timestamp('2025-12-10')); b = IDX.get_loc(pd.Timestamp('2026-06-16'))
z = np.load(M.CACHE / 'panel_cs.npz')
k = pd.DatetimeIndex(z['IDX']) <= M.END
H_, L_, VOL = z['H'][k][:, j], z['L'][k][:, j], z['VOL'][k][:, j]
O, C, CHG, AMT = D['O'][:, j], D['C'][:, j], z['CHG'][k][:, j], D['AMT'][:, j]
seg = slice(a, b + 1)
pc = pd.Series(C[seg], index=IDX[seg])
ok_hl = np.all((L_[seg] <= np.minimum(O[seg], C[seg]) + 1e-9) & (H_[seg] >= np.maximum(O[seg], C[seg]) - 1e-9))
vwap = AMT[seg] / VOL[seg]
ok_vwap = np.all((vwap >= L_[seg] - 1e-6) & (vwap <= H_[seg] + 1e-6))
prev = np.r_[np.nan, C[:-1]][seg]
chg_ok = np.abs((C[seg] - prev) - CHG[seg]) < 1e-6
P(f'4764 {IDX[a].date()}～{IDX[b].date()} {b - a + 1} 日：收盤 {C[a]:.2f}→{C[b]:.2f}；L≤O,C≤H 全成立 {bool(ok_hl)}；成交均價落在[L,H] {bool(ok_vwap)}；'
  f'漲跌價差＝收盤差 {int(chg_ok[1:].sum())}/{b - a}（不符日 {[str(d.date()) for d, o in zip(IDX[seg][1:], chg_ok[1:]) if not o]}）')
R = D['R'][seg, j]
P(f'  我的含息日報酬累積 {np.prod(1 + R[1:]) - 1:+.4f}（收盤比 {C[b] / C[a] - 1:+.4f}）；單日 R 最大 {R[1:].max():+.4f} 最小 {R[1:].min():+.4f}；'
  f'漲停收盤天數 {int((C[seg][1:] >= D["LU"][seg, j][1:] - 1e-9).sum())}；無成交日 {int((~D["has"][seg, j]).sum())}')
tw = pd.concat([pd.read_csv(x, dtype={'code': str}) for x in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))])
P('  TWT49U 4764 期間事件', tw[(tw['code'] == c) & (tw['date'] >= '2025-12-01') & (tw['date'] <= '2026-06-30')].to_dict('records'))
rd = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str})
P('  減資表 4764', rd[rd['code'] == c].to_dict('records'))
dp = {k2: pd.read_parquet(M.RS / f'data_panel/panel/{k2}.parquet')[c] for k2 in ('close_raw', 'open', 'high', 'value', 'src')}
x = pd.DataFrame({'pc': pc, 'po': pd.Series(O[seg], index=IDX[seg]), 'ph': pd.Series(H_[seg], index=IDX[seg]), 'pa': pd.Series(AMT[seg], index=IDX[seg])})
x = x.join(pd.DataFrame(dp), how='left')
m_ = x['close_raw'].notna()
P(f'  data_panel（build_twse_panel 來源 4：stevenhsiehsheng-ctrl/tw-stock-screener history，與 panel_cs 的上游不同倉庫）同日 {int(m_.sum())} 天，src {x["src"].value_counts().to_dict()}；'
  f'收盤最大差 {float((x.pc - x.close_raw)[m_].abs().max()):.4f}、開盤最大差 {float((x.po - x.open)[m_].abs().max()):.4f}、最高最大差 {float((x.ph - x.high)[m_].abs().max()):.4f}、'
  f'成交值相對差中位 {float(((x.value / x.pa) - 1)[m_].abs().median()):.4f}；面板有、data_panel 缺 {int((~m_).sum())} 天')
tr4 = tr[tr['code'] == c]
P('  正式交易', tr4[['ent_date', 'exit_date', 'cost', 'proceeds', 'ret', 'pnl']].to_dict('records'))
P(f'  以進場日開盤 {O[a + 1]:.2f} 與出場日開盤 {O[b]:.2f} 粗算（未含息與成本） {O[b] / O[a + 1] - 1:+.4f}')
mon = pd.Series(C[seg], index=IDX[seg]).resample('ME').last()
P('  月底收盤', {str(k2.date()): round(float(v), 2) for k2, v in mon.items()})
nw = pd.concat([pd.read_csv(x2, dtype=str, usecols=['stock_id', 'date', 'subject']) for x2 in sorted(glob.glob(str(RAW / 'ext_events/news_subjects/news_202[56]*.csv.gz')))])
nw = nw[(nw['stock_id'] == c) & (nw['date'] >= '2025-11-01') & (nw['date'] <= '2026-06-30')]
P('  4764 重大訊息主旨（2025-11～2026-06）', len(nw), '則；', [f'{a2} {s2[:40]}' for a2, s2 in zip(nw['date'], nw['subject'])][:25])
f.close()
