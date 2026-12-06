# MON-28 m8：LONG-S11 的 C0 與 LONG-S14 的 C0 是否逐日相同（A3 試驗數判斷用）；原 S11／S14 PREREG 的扣法
import json, pandas as pd, numpy as np
AG = '/home/user/-/research/tw_stock_selection/agents/'
a = pd.read_csv(AG + 'long_s11/nav_paths_v3.csv.gz', index_col=0); b = pd.read_csv(AG + 'long_s14/nav_paths_v3.csv.gz', index_col=0)
ca = [c for c in a.columns if c.startswith('C0|')]; cb = [c for c in b.columns if c.startswith('C0|')]
print('C0 cols', len(ca), len(cb), 'same names', sorted(ca) == sorted(cb))
print('max abs diff (yuan)', max(float(np.nanmax(np.abs(a[c].values - b[c].reindex(a.index).values))) for c in ca if c in b.columns))
s11 = json.load(open(AG + 's11_pead_second_signal/PREREG.json'))['data_snooping']; print('orig S11 data_snooping', s11)
s14 = json.load(open(AG + 's14_corporate_events/PREREG.json')) if False else None
import glob
for p in glob.glob(AG + 's14*/PREREG.json'):
    d = json.load(open(p)); print(p.split('/')[-2], d.get('data_snooping'))
