import sys, json, pandas as pd
out = {}
for t in ('U1', 'N0'):
    a = pd.read_csv(f'{sys.argv[1]}/lists_{t}_B2.csv.gz', dtype=str, keep_default_na=False)
    b = pd.read_csv(f'{sys.argv[2]}/lists_{t}_B2.csv.gz', dtype=str, keep_default_na=False)
    key = ['month', 'shift', 'A', 'B', 'C']
    m = a.merge(b, on=key, how='outer', suffixes=('_r', '_m'), indicator=True)
    r = {'rows_researcher': len(a), 'rows_mine': len(b), 'only_one_side': int((m._merge != 'both').sum())}
    mb = m[m._merge == 'both']
    for c in ('sig_date', 'valid', 'k', 'n_buy', 'buy', 'hold20'):
        if c + '_r' in mb and c + '_m' in mb:
            x = mb[c + '_r']; y = mb[c + '_m']
            if c in ('buy', 'hold20'):
                bad = (x != y) & ~((mb.valid_r == '0') & (mb.valid_m == '0'))
            else:
                bad = x != y
            r[c] = {'equal': int((~bad).sum()), 'diff': int(bad.sum()), 'examples': mb[bad][key + [c + '_r', c + '_m']].head(5).values.tolist()}
    r['invalid_rows_r'] = int((mb.valid_r == '0').sum()); r['invalid_rows_m'] = int((mb.valid_m == '0').sum())
    r['invalid_buy_hold_r'] = mb[mb.valid_r == '0'][['buy_r', 'hold20_r']].drop_duplicates().values.tolist()[:3]
    r['invalid_buy_hold_m'] = mb[mb.valid_m == '0'][['buy_m', 'hold20_m']].drop_duplicates().values.tolist()[:3]
    out[t] = r
print(json.dumps(out, ensure_ascii=False, indent=1))
