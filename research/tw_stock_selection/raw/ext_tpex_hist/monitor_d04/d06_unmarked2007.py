# MON-D04 項目4：exmark_2007_unmarked 17 筆，直接從 raw_dl/daily/2007 原檔重算（不讀 tables/daily）
import gzip, json, glob, re
from pathlib import Path
import numpy as np, pandas as pd
H = Path('/home/user/-/research/tw_stock_selection/raw/ext_tpex_hist')
recs = []
files = sorted(glob.glob(str(H/'raw_dl/daily/2007/*.json.gz')))
for f in files:
    j = json.loads(gzip.decompress(Path(f).read_bytes())); t = j['tables'][0]
    fl = [re.sub(r'\s', '', x) for x in t['fields']]
    for r in t['data']:
        d = dict(zip(fl, r))
        code = d['代號'].strip()
        if re.fullmatch(r'7\d{4}', code): continue  # 舊權證
        def n(x):
            x = str(x).replace(',', '').replace(' ', '')
            try: return float(x)
            except: return np.nan
        vol = n(d['成交股數']); c = n(d['收盤'])
        ch = d['漲跌'].replace(' ', '')
        chv = float(ch) if re.fullmatch(r'[+-]?\d+(\.\d+)?', ch) else np.nan
        recs.append((pd.Timestamp(Path(f).name[:8]), code, d['名稱'].strip(), c if vol and vol > 0 and c > 0 else np.nan, chv if vol and vol > 0 else np.nan, d['漲跌'], n(d['次日漲停價'])))
P = pd.DataFrame(recs, columns=['date','code','name','close','chg','raw','nlu']).sort_values(['code','date'])
days = sorted(P.date.unique()); pos = {d: i for i, d in enumerate(days)}
P['pclose'] = P.groupby('code').close.shift(); P['pdate'] = P.groupby('code').date.shift()
q = P[P.close.notna() & P.chg.notna() & P.pclose.notna() & ~P.raw.str.contains('除')].copy()
q['ref'] = q.close - q.chg
b = q[~np.isclose(q.ref, q.pclose, atol=0.006)].copy()
b['gap'] = [pos[d] - pos[p] for d, p in zip(b.date, b.pdate)]
U = pd.read_parquet(H/'tables/exmark_2007_unmarked.parquet'); U['date'] = pd.to_datetime(U.date)
M = b.merge(U, on=['date','code'], how='outer', indicator=True, suffixes=('_m',''))
out = {'raw_files_2007': len(files), 'my_breaks': len(b), 'table_rows': len(U), 'merge': M._merge.value_counts().to_dict()}
bb = M[M._merge=='both']
out['diff'] = dict(prev_close=int((~np.isclose(bb.pclose, bb.prev_close)).sum()), ref=int((~np.isclose(bb.ref_m, bb.ref, atol=0.006)).sum()), gap_days=int((bb.gap != bb.gap_days).sum()))
out['cls_rule_ok'] = bool(((U.gap_days == 1) == (U.cls == 'exright_likely')).all())
out['after_gap_gap_days_range'] = [int(U[U.cls=='after_gap'].gap_days.min()), int(U[U.cls=='after_gap'].gap_days.max())]
out['after_gap_ref_up'] = int((U[U.cls=='after_gap'].ref_over_prev > 1).sum())
out['dup'] = int(U.duplicated(['date','code']).sum())
# 與 MON-D03 m06 清單一致？
m6 = json.load(open(H/'monitor/out_m06.json'))['e_2007_unmarked_ref_breaks']['list']
out['same_set_as_MON_D03'] = set((a, b_) for a, b_, *_ in m6) == set(zip(U.date.dt.strftime('%Y-%m-%d'), U.code))
# 2007 被字樣標註者 vs 未標註：比例
out['marked_2007'] = int(P.raw.str.contains('除').sum())
json.dump(out, open(Path(__file__).with_name('out_d06.json'),'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
