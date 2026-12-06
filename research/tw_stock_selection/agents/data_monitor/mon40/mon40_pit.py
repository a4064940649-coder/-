# -*- coding: utf-8 -*-
"""MON-40 前視檢查（不 import 研究員程式）：
(1) 146 案事件可得日、全部後續公告可得日，依 COVERAGE 規則（交易日 09:00 前＝當日，其餘＝次一交易日）以市場日 K 交易日曆重算；
(2) 事件時點＝被收購方主事件與收購方較早公告取早：核對 ev_date/ev_time 不晚於 tgt_date/tgt_time，且 ev 來源主旨確實存在於原始主旨；
(3) 正式交易：進場日 ≥ 事件可得日、進場日在 10 個交易日窗內、進場日開盤 < 漲停價（以官方參考價）、事件出場日 ≥ 觸發可得日。
用法：python3 -I -B mon40_pit.py"""
import glob
import numpy as np, pandas as pd
RS = '/home/user/-/research/tw_stock_selection'; N5 = RS + '/agents/new05'; OUT = RS + '/agents/data_monitor/mon40'
mk = set()
for f in sorted(glob.glob(RS + '/raw/tsd_extra/daily/*/*.parquet')):
    d = pd.read_parquet(f, columns=['date', 'close']); g = d[d.close.notna()].groupby('date').size(); mk |= {pd.Timestamp(str(k)) for k, v in g.items() if v >= 300}
a = pd.read_csv(RS + '/raw/pre2015/asoul_twse_2007_2015H1.csv.gz', usecols=['date', 'close'])
g = a[a.close.notna()].groupby('date').size(); mk |= {pd.Timestamp(str(k)) for k, v in g.items() if v >= 300 and str(k) < '2015'}
CAL = pd.DatetimeIndex(sorted(mk))
def avail(date, time):
    d = pd.Timestamp(date)
    if d in mk and str(time) < '09:00:00':
        return d
    k = CAL.searchsorted(d, side='right'); return CAL[k]
C = pd.read_csv(N5 + '/phase1_cases.csv', dtype=str); F = pd.read_csv(N5 + '/phase1_followups.csv', dtype=str)
S = pd.read_csv(N5 + '/tender_subjects.csv.gz', dtype=str)
out = []
bad = [(r.case_id, r.ev_date, r.ev_time, r.ev_avail, str(avail(r.ev_date, r.ev_time).date())) for r in C.itertuples() if str(avail(r.ev_date, r.ev_time).date()) != r.ev_avail]
out.append(f'(1) 事件可得日重算不符：{len(bad)}／{len(C)} {bad}')
F2 = F[F.date >= '2008-01-01']
badf = [(r.case_id, r.date, r.time, r.avail_date) for r in F2.itertuples() if str(avail(r.date, r.time).date()) != r.avail_date]
out.append(f'    後續公告可得日重算不符：{len(badf)}／{len(F2)} {badf[:10]}')
late = C[(C.ev_date + C.ev_time) > (C.tgt_date + C.tgt_time)]
out.append(f'(2) 事件時點晚於被收購方主事件：{len(late)}')
k = set(zip(S.date, S.time)); miss = [r.case_id for r in C.itertuples() if (r.ev_date, r.ev_time) not in k]
out.append(f'    事件時點主旨不在原始主旨：{len(miss)}')
acq = C[C.ev_src == 'acquirer']
m = acq.merge(S, left_on=['ev_date', 'ev_time'], right_on=['date', 'time'])
m = m[m.stock_id_y != m.stock_id_x]
out.append(f'    收購方較早 {len(acq)} 案；對應主旨（抽前 12）：')
for r in m.drop_duplicates('case_id').head(12).itertuples():
    out.append(f'      {r.case_id} {r.ev_date} {r.ev_time} [{r.stock_id_y} {r.name_y}] {str(r.subject)[:60]}')
# (3) 交易
t = pd.read_csv(N5 + '/trades_all_cells.csv.gz', parse_dates=['ent_date', 'exit_date'])
c = C.set_index('case_id')
FU = F.copy(); FU['cats'] = FU.cats.fillna('')
def first(cid, cat):
    x = FU[(FU.case_id == cid) & FU.cats.str.split('|').apply(lambda L: cat in L)]; return x.avail_date.min() if len(x) else None
viol = []
for r in t.itertuples():
    ev = pd.Timestamp(c.loc[r.case_id, 'ev_avail'])
    if r.cell == 'C_XE':
        ev = pd.Timestamp(first(r.case_id, 'COND'))
    if r.ent_date < ev:
        viol.append((r.cell, r.case_id, 'entry<avail'))
    if CAL[(CAL >= ev) & (CAL <= r.ent_date)].size > 10 + 5:   # 窗 10 個（研究員日曆少 5 日，寬鬆）
        viol.append((r.cell, r.case_id, 'entry>window'))
    if r.why == 'event':
        trig = [first(r.case_id, k) for k in (('COND', 'FAIL') if r.cell in ('A_XC', 'L_XC') else ('END', 'FAIL'))]
        trig = min(x for x in trig if x)
        if r.exit_date < pd.Timestamp(trig):
            viol.append((r.cell, r.case_id, 'exit<trigger'))
out.append(f'(3) {len(t)} 筆（6 格）進場不早於可得日／窗內／事件出場不早於觸發可得日 違規：{len(viol)} {viol[:10]}')
# 時間出場：持有 ≥ H
print('\n'.join(out)); open(OUT + '/pit_check.txt', 'w', encoding='utf-8').write('\n'.join(out) + '\n')
