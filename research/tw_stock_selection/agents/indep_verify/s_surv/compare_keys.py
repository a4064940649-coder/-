import sys, json, pandas as pd
RS = sys.argv[1]; K = RS + '/agents/s_surv_bias/series/keys/'; M = RS + '/agents/indep_verify/s_surv/'
rd = lambda p, **k: pd.read_csv(p, dtype=str, keep_default_na=False, **k)
out = {}
rdel = rd(K + 'del_added_keys.csv'); mine = rd(M + 'L1_added_A.csv.gz'); mdel = mine[mine['del'] == '1']
a = set(zip(rdel.month, rdel.code)); b = set(zip(mdel.month, mdel.code))
out['L1'] = {'researcher': len(a), 'mine': len(b), 'only_researcher': sorted(a - b)[:20], 'only_mine': sorted(b - a)[:20], 'identical': a == b, 'researcher_dup_rows': int(rdel.duplicated().sum())}
T = rd(M + 'SB_table_A.csv.gz')
r1 = rd(K + 'sb1_delay.csv'); a1 = set(zip(r1.month, r1.code)); b1 = set(zip(T[T.sb1_delay == '1'].month, T[T.sb1_delay == '1'].code))
out['Sb1'] = {'researcher': len(a1), 'mine': len(b1), 'only_researcher': sorted(a1 - b1)[:20], 'only_mine': sorted(b1 - a1)[:20], 'identical': a1 == b1}
lt = rd(K + 'last_trade_day.csv'); myL = T.groupby('code').L.first().to_dict()
dL = [(c, l, myL.get(c)) for c, l in zip(lt.code, lt.L) if myL.get(c) != l]
out['L_last_trade_day'] = {'researcher_codes': len(lt), 'mine_codes': len(myL), 'diff': dL[:20], 'identical': (not dL) and set(lt.code) == set(myL)}
r2 = rd(K + 'sb2_table.csv')
j = r2.merge(T, on=['month', 'code'], how='outer', indicator=True, suffixes=('_r', '_m'))
both = j[j._merge == 'both']
cols = {'y': ('y_r', 'y_m'), 'q': ('q_r', 'q_m'), 'status': ('code_sb2', 'sb2'), 'delay': ('delay', 'sb2_delay'), 'D': ('D_r', 'D_m'), 'U': ('U_r', 'U_m'), 'L': ('L_r', 'L_m')}
cmp = {}
for k, (x, y) in cols.items():
    bad = both[both[x] != both[y]]
    cmp[k] = {'diff': len(bad), 'examples': bad[['month', 'code', x, y]].head(8).values.tolist()}
out['Sb2'] = {'researcher_rows': len(r2), 'mine_rows': len(T), 'only_one_side': int((j._merge != 'both').sum()), 'fields': cmp,
              'identical': int((j._merge != 'both').sum()) == 0 and all(v['diff'] == 0 for v in cmp.values())}
out['availability_dates'] = '研究員四個鍵檔沒有可用訊號日欄；本表 SB_table_A 的 sig_date、avail_sb1、avail_sb2 無對照可比'
print(json.dumps(out, ensure_ascii=False, indent=1))
