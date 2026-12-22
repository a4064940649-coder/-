"""N07 可行性檢查（輕量）：只看檔案存在、欄位、日期涵蓋、缺日、股池檔數。不讀任何報酬、不算任何訊號。
clone 只用 git cat-file 讀（GIT_NO_LAZY_FETCH=1）。"""
import os, io, sys, json, gzip, hashlib, subprocess
from pathlib import Path
import pandas as pd

BASE = Path('/home/user/-/research/tw_stock_selection')
RAW = BASE / 'raw/jb7k6295r7-bot_tw-stock-data'
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1')
CAL = BASE / 'agents/data02_collect/trading_days_twse_2004_2026.txt'
A, B = '2015-01-05', '2026-10-22'      # 面板範圍（P0 終點）；檢查 2015 起（12-1 月回看需暖機一年）
out = {}

def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()

cal = [l.strip() for l in open(CAL) if l.strip()]
calw = [d for d in cal if A <= d <= B]
out['calendar'] = dict(file=str(CAL.relative_to(BASE)), sha256=sha(CAL), first=cal[0], last=cal[-1], n_in_window=len(calw))

# 1. 官方日 K（clone）：檔名日期、blob 是否在本機、表頭欄位
tree = subprocess.run(['git', '-C', str(RAW), 'cat-file', '-p', 'HEAD:data/universe/daily'], capture_output=True, text=True, check=True, env=ENV).stdout
items = []
for l in tree.strip().split('\n'):
    meta, name = l.split('\t'); _, typ, s = meta.split()
    if typ == 'blob' and name.endswith('.csv'):
        items.append((name[:10], s))
dates = sorted(d for d, _ in items)
inwin = [d for d in dates if A <= d <= B]
miss = sorted(set(calw) - set(inwin)); extra = sorted(set(inwin) - set(calw))
chk = subprocess.run(['git', '-C', str(RAW), 'cat-file', '--batch-check'], input='\n'.join(s for _, s in items) + '\n',
                     capture_output=True, text=True, env=ENV).stdout.strip().split('\n')
blob_missing = sum(1 for l in chk if l.endswith('missing'))
out['daily_k'] = dict(clone=str(RAW.relative_to(BASE)), tree_path='HEAD:data/universe/daily', n_files=len(dates), first=dates[0], last=dates[-1],
                      n_in_window=len(inwin), cal_days_missing=len(miss), missing_list=miss[:50], non_cal_days=extra[:50], blobs_missing_locally=blob_missing)

# 表頭與股池檔數：每月最後一個交易日的檔（只看欄位、列數、成交金額 ≥1 千萬且收盤 ≥10 的普通股檔數＝流動性池粗估）
smap = dict(items)
me = pd.Series(pd.to_datetime(inwin)).groupby(pd.to_datetime(inwin).to_period('M')).max()
need = {'date', 'stock_id', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change'}
p = subprocess.Popen(['git', '-C', str(RAW), 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, env=ENV)
pool = {}; hdr_bad = []
for m, d in me.items():
    ds = str(d.date()); p.stdin.write((smap[ds] + '\n').encode()); p.stdin.flush()
    h = p.stdout.readline().decode().split(); n = int(h[2]); data = p.stdout.read(n); p.stdout.read(1)
    df = pd.read_csv(io.BytesIO(data), dtype={'stock_id': str})
    if not need <= set(df.columns):
        hdr_bad.append(ds); continue
    df = df[df['stock_id'].str.fullmatch(r'[1-9]\d{3}') & df['market'].isin(['twse', 'tpex'])]
    c = pd.to_numeric(df['close'], errors='coerce'); a = pd.to_numeric(df['amount'], errors='coerce')
    pool[ds] = dict(n_common=int(len(df)), n_close_ge10_amt_ge1e7=int(((c >= 10) & (a >= 1e7)).sum()),
                    n_ohlc_nan=int(df[['open', 'high', 'low', 'close']].apply(pd.to_numeric, errors='coerce').isna().any(axis=1).sum()))
p.stdin.close(); p.wait()
pp = pd.DataFrame(pool).T
tr = pp[(pp.index >= '2016-01-01') & (pp.index <= '2021-12-31')]; va = pp[pp.index >= '2022-01-01']
out['pool_month_end'] = dict(columns_required=sorted(need), header_bad=hdr_bad, n_month_ends=len(pp),
    liquid_proxy_min_train=int(tr['n_close_ge10_amt_ge1e7'].min()), liquid_proxy_median_train=float(tr['n_close_ge10_amt_ge1e7'].median()),
    liquid_proxy_min_valid=int(va['n_close_ge10_amt_ge1e7'].min()), liquid_proxy_median_valid=float(va['n_close_ge10_amt_ge1e7'].median()),
    common_min=int(pp['n_common'].min()), common_max=int(pp['n_common'].max()))

# 2. 加權指數（D_MA200B 訊號）
for nm, f in [('taiex_n04', BASE / 'agents/integrate_o6/data/taiex_twii.csv'), ('taiex_cslib', Path('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv'))]:
    t = pd.read_csv(f, usecols=['date', 'close'])
    ds = set(t['date'].astype(str).str[:10]); w = [d for d in calw if d not in ds]
    out[nm] = dict(file=str(f), sha256=sha(f), first=str(t['date'].min())[:10], last=str(t['date'].max())[:10],
                   cal_days_missing_2015_2026=len(w), missing_list=w[:30], close_nan=int(t['close'].isna().sum()))

# 3. 0050 官方含息
f = BASE / 'raw/e50_tr_official/etf_0050_tr.csv'; e = pd.read_csv(f)
ds = set(e['date'].astype(str).str[:10]); w = [d for d in calw if d not in ds]
out['e50_official'] = dict(file=str(f.relative_to(BASE)), sha256=sha(f), columns=list(e.columns), first=str(e['date'].min()), last=str(e['date'].max()),
                           cal_days_missing=len(w), missing_list=w[:30])

# 4. 定存牌告
f = next((BASE / 'raw/ext_macro/cbc').glob('10359_*/A13Rate.csv.gz'))
with gzip.open(f, 'rt', encoding='utf-8', errors='replace') as fh:
    lines = fh.read().splitlines()
out['a13rate'] = dict(file=str(f.relative_to(BASE)), sha256=sha(f), n_lines=len(lines), header=lines[0][:200], last_line_head=lines[-1][:40])

# 5. 引擎其他輸入（只看存在與大小）
for nm, f in [('twt49u_dir', BASE / 'raw/twt49u/twse-exright'), ('reduce_csv', BASE / 'raw/twse_reduce/twse_reduce_events.csv'),
              ('rev_long', BASE / 'agents/o_pead_margin_surprise_low_attention/data/rev_long.parquet'),
              ('long_timing_results', BASE / 'agents/long_timing/results.json'), ('benchlib', BASE / 'benchmark/benchlib.py'),
              ('n04lib', BASE / 'agents/n04_regime_base/n04lib.py'), ('s140lib', BASE / 'agents/s140_sbl_signal/s140lib.py')]:
    if f.is_dir():
        yrs = sorted(x.name for x in f.iterdir() if x.is_dir()); out[nm] = dict(path=str(f.relative_to(BASE)), years=[yrs[0], yrs[-1]], n_years=len(yrs))
    else:
        out[nm] = dict(path=str(f.relative_to(BASE)), exists=f.exists(), bytes=f.stat().st_size if f.exists() else None)
lt = BASE / 'agents/long_timing/results.json'
if lt.exists():
    j = json.loads(lt.read_text()); d = j.get('main', {}).get('D_MA200B', {})
    out['long_timing_results']['has_main_D_MA200B_events'] = isinstance(d, dict) and 'events' in d   # 只看鍵是否存在，不讀內容

json.dump(out, open(sys.argv[1], 'w'), ensure_ascii=False, indent=1)
print(json.dumps({k: {kk: vv for kk, vv in v.items() if kk not in ('missing_list', 'non_cal_days', 'columns_required')} for k, v in out.items()}, ensure_ascii=False, indent=1))
