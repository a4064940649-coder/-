"""N07 輕量：月底檔流動性代理池（單日成交金額 ≥3,000 萬、收盤 ≥10）的收盤價分位數與一張金額（只看價格水位，不算報酬、不算訊號）。"""
import os, io, sys, json, subprocess
import numpy as np, pandas as pd
RAW = '/home/user/-/research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data'
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1')
tree = subprocess.run(['git', '-C', RAW, 'cat-file', '-p', 'HEAD:data/universe/daily'], capture_output=True, text=True, check=True, env=ENV).stdout
items = {l.split('\t')[1][:10]: l.split()[2] for l in tree.strip().split('\n') if l.endswith('.csv')}
ds = sorted(d for d in items if '2016-01-01' <= d <= '2026-10-22')
me = pd.Series(ds, index=pd.to_datetime(ds)).groupby(pd.to_datetime(ds).to_period('M')).max()
p = subprocess.Popen(['git', '-C', RAW, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=ENV)
res = {}
for m, d in me.items():
    p.stdin.write((items[d] + '\n').encode()); p.stdin.flush()
    h = p.stdout.readline().decode().split(); data = p.stdout.read(int(h[2])); p.stdout.read(1)
    df = pd.read_csv(io.BytesIO(data), dtype={'stock_id': str}, usecols=['stock_id', 'market', 'close', 'amount'])
    df = df[df['stock_id'].str.fullmatch(r'[1-9]\d{3}') & df['market'].isin(['twse', 'tpex'])]
    c = pd.to_numeric(df['close'], errors='coerce'); a = pd.to_numeric(df['amount'], errors='coerce')
    c = c[(c >= 10) & (a >= 3e7)]
    res[d] = dict(n=int(len(c)), q50=float(c.quantile(.5)), q25=float(c.quantile(.25)), share_le35=float((c <= 35).mean()), share_le20=float((c <= 20).mean()))
p.stdin.close(); p.wait()
r = pd.DataFrame(res).T
out = {}
for nm, sub in (('train_2016_2021', r[r.index <= '2021-12-31']), ('valid_2022_2026', r[r.index >= '2022-01-01'])):
    out[nm] = dict(month_ends=len(sub), pool_n_min=int(sub['n'].min()), pool_n_median=float(sub['n'].median()),
                   close_median_of_medians=round(float(sub['q50'].median()), 2), close_q25_median=round(float(sub['q25'].median()), 2),
                   share_close_le35_median=round(float(sub['share_le35'].median()), 3), share_close_le20_median=round(float(sub['share_le20'].median()), 3))
json.dump(out, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1); print(json.dumps(out, ensure_ascii=False, indent=1))
