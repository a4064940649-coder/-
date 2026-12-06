#!/usr/bin/env python3
"""MON-20：VIS 遮罩格（A10、位移 0～3）有幾格本來就被基底 INS15_MASK（cslib.ins15_hidden_cols 規則）遮掉。只用交易日曆，不載面板。python3 -I -B m5_vis_overlap.py"""
from pathlib import Path
import numpy as np, pandas as pd
AG = Path(__file__).resolve().parents[2]; RAW = AG.parent / 'raw' / 'rev_deadline_exceptions'
days = pd.read_csv(AG / 'long_base_v3' / 'base_daily_v3.csv.gz', index_col=0, parse_dates=True).index
VC = pd.read_csv(AG / 's40_revenue_deadline_pit' / 'data' / 'visibility_cells.csv', dtype={'code': str})
VC = VC[VC['cat'].isin(['LATE_SURE', 'UNSEEN_LATE', 'LATE_LEGAL', 'LATE_GAP'])]
CAL = pd.read_csv(AG / 's40_revenue_deadline_pit' / 'data' / 'deadline_calendar.csv').set_index('rev_month')['deadline_ins15']
ins = pd.read_csv(RAW / 'ins15_list.csv', dtype={'code': str})
fk = lambda d: int(np.searchsorted(days.values, np.datetime64(d), side='left'))
for s in range(4):
    n = 0; both = 0; only_vis = []
    for _, r in VC.iterrows():
        m = pd.Period(r['rev_month'], 'M')
        k = fk((m + 1).to_timestamp() + pd.Timedelta(days=9)) + 1 + s
        if k >= len(days):
            continue
        sd = days[k]
        if pd.notna(r['T']) and pd.Timestamp(r['T']).tz_convert('Asia/Taipei').date() <= sd.date():
            continue
        if pd.isna(r['T']) and bool(r['ins15']) and pd.notna(CAL.get(r['rev_month'])) and pd.Timestamp(str(CAL[r['rev_month']])[:10]) <= sd:
            continue
        n += 1
        hit = ins[(ins['code'] == r['code'])]
        e = False
        for h in hit.itertuples():
            if m >= pd.Period(h.start_month, 'M') and (pd.isna(h.end_month) or m <= pd.Period(h.end_month, 'M')):
                kd = fk((m + 1).to_timestamp() + pd.Timedelta(days=int(h.deadline_day) - 1))
                e = e or (kd > k)
        both += e
        if not e:
            only_vis.append((str(m), r['code'], r['cat'], str(sd.date())))
    print(f'位移{s}: VIS 遮罩 {n} 格，其中已被 INS15_MASK 遮 {both} 格；只有 VIS 遮的：{only_vis}')
