import sys, json, pandas as pd
sys.path.insert(0, sys.argv[3]); import importlib.util
spec = importlib.util.spec_from_file_location('k8', sys.argv[3] + '/k8_stats.py'); k8 = importlib.util.module_from_spec(spec)
sys.argv_bak = sys.argv; spec.loader.exec_module(k8)
K, W = sys.argv[1], sys.argv[2]
w = pd.read_csv(K + '/dry_navs_U1.csv.gz', index_col=0)
code = {'-'.join(v): k for k, v in k8.CELLS.items()}
rows = []
for col in w.columns:
    cell, cap, sh = col.split('|')
    rows.append(pd.DataFrame({'cell': code[cell], 'cap': int(cap.replace('萬', '')), 'shift': int(sh.replace('+', '')), 'date': w.index, 'nav': w[col].to_numpy()}))
pd.concat(rows).to_csv(W + '/navs.csv.gz', index=False)
cap = json.load(open(K + '/dry_capflags.json'))
json.dump({code[c]: bool(v['capacity_unexecutable']) for c, v in cap['cells'].items()}, open(W + '/capflags.json', 'w'))
print(len(w.columns), len(w))
