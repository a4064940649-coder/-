# N01 TAX-SWAP 資料盤點（零試驗）：只數日期、筆數、配息金額與成交值；不算任何報酬、價差、稅後金額。
# 用法：python3 -I -B agents/n01_tax_swap/inventory.py   （工作目錄 research/tw_stock_selection；只讀，輸出 inventory.json）
import glob, gzip, io, json, os, re
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
out = {}
# 1. 日 K
fs = sorted(glob.glob(os.path.join(ROOT, 'raw/tsd_extra/daily/*/*.parquet')))
rows = []
ndays = {}
for f in fs:
    d = pd.read_parquet(f, columns=['date', 'code', 'open', 'close', 'volume', 'amount', 'price_basis'])
    for dt in d['date'].unique():
        ndays[str(dt)] = 1
    rows.append(d[d['code'].isin(['0050', '006208'])])
k = pd.concat(rows); k['date'] = k['date'].astype(str)
cal = sorted(ndays)
out['daily_files'] = {'n': len(fs), 'first': os.path.basename(fs[0]), 'last': os.path.basename(fs[-1]), 'calendar_days': len(cal), 'cal_first': cal[0], 'cal_last': cal[-1]}
for c in ['0050', '006208']:
    x = k[k['code'] == c].sort_values('date')
    have = set(x['date'])
    miss = [d for d in cal if d not in have]
    x['y'] = x['date'].str[:4]
    out['daily_' + c] = {
        'rows': int(len(x)), 'first': x['date'].iloc[0], 'last': x['date'].iloc[-1],
        'calendar_days_missing': len(miss), 'missing_list_head': miss[:15],
        'no_open': int(x['open'].isna().sum()), 'no_close': int(x['close'].isna().sum()),
        'zero_or_nan_volume_days': int((x['volume'].fillna(0) <= 0).sum()),
        'price_basis_counts': x['price_basis'].fillna('').value_counts().to_dict(),
        'amount_median_by_year_million': {y: round(float(g['amount'].median()) / 1e6, 1) for y, g in x.groupby('y')},
        'amount_min_by_year_million': {y: round(float(g['amount'].min()) / 1e6, 2) for y, g in x.groupby('y')},
    }
# 2. TWT49U
ev = []
tf = sorted(glob.glob(os.path.join(ROOT, 'raw/twt49u/twse-exright/*/*.csv.gz')))
for f in tf:
    d = pd.read_csv(f, dtype=str)
    d['file'] = os.path.basename(f)
    ev.append(d)
ev = pd.concat(ev)
out['twt49u'] = {'files': len(tf), 'first_file': os.path.basename(tf[0]), 'last_file': os.path.basename(tf[-1]), 'rows': int(len(ev)),
                 'date_min': ev['date'].min(), 'date_max': ev['date'].max(), 'columns': [c for c in ev.columns if c != 'file'],
                 'type_counts': ev['type'].value_counts().to_dict()}
etf = ev[ev['code'].str.match(r'^00')]
out['twt49u']['etf_like_rows_code_starts_00'] = int(len(etf))
out['twt49u']['etf_like_codes'] = int(etf['code'].nunique())
out['twt49u']['etf_rows_by_year'] = etf.groupby(etf['date'].str[:4]).size().to_dict()
for c in ['0050', '006208']:
    x = ev[ev['code'] == c].sort_values('date')
    out['twt49u_' + c] = x[['date', 'prev_close', 'ref_price', 'value', 'type']].to_dict('records')
    # 與日 K 核對：除息日前一成交日收盤是否等於 prev_close（只比對，不算報酬）
    kk = k[k['code'] == c].sort_values('date').reset_index(drop=True)
    ok = 0; bad = []
    for _, r in x.iterrows():
        prev = kk[kk['date'] < r['date']]
        if len(prev) and abs(float(prev['close'].iloc[-1]) - float(r['prev_close'])) < 1e-6:
            ok += 1
        else:
            bad.append(r['date'])
    out['twt49u_' + c + '_prev_close_match_daily'] = {'ok': ok, 'n': int(len(x)), 'not_matched': bad}
a = pd.DataFrame(out['twt49u_0050']); b = pd.DataFrame(out['twt49u_006208'])
ma = sorted(set(a['date'].str[:7])); mb = sorted(set(b['date'].str[:7]))
out['exdiv_month_of_year'] = {'0050': a['date'].str[5:7].value_counts().sort_index().to_dict(), '006208': b['date'].str[5:7].value_counts().sort_index().to_dict()}
out['exdiv_same_calendar_month'] = sorted(set(ma) & set(mb))
# 每次除息，另一檔最近一次除息相隔的日曆天數（只看日期）
gaps = []
for d0 in a['date']:
    dd = [(pd.Timestamp(x) - pd.Timestamp(d0)).days for x in b['date']]
    if dd:
        j = min(dd, key=abs); gaps.append({'0050_exdate': d0, 'nearest_006208_exdate_offset_days': int(j)})
out['exdate_gap'] = gaps
# 3. e50 事件檔
e = pd.read_csv(os.path.join(ROOT, 'raw/e50_tr_official/etf_0050_events.csv'), dtype=str)
out['e50_events'] = {'rows': int(len(e)), 'div_rows': int((e['kind'] == '息').sum()), 'first': e['date'].min(), 'last': e['date'].max(),
                     'div_dates_equal_twt49u_0050': sorted(e[e['kind'] == '息']['date']) == sorted(a['date'])}
# 4. 2015 以前
p = os.path.join(ROOT, 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz')
try:
    h = pd.read_csv(p, dtype=str, nrows=5)
    out['pre2015_columns'] = h.columns.tolist()
    idc = [c for c in h.columns if c.lower() in ('code', 'stock_id', 'sid', 'symbol')]
    if idc:
        full = pd.read_csv(p, dtype=str, usecols=[idc[0], [c for c in h.columns if 'date' in c.lower()][0]])
        dc = [c for c in full.columns if c != idc[0]][0]
        for c in ['0050', '006208']:
            x = full[full[idc[0]] == c]
            out['pre2015_' + c] = {'rows': int(len(x)), 'first': x[dc].min() if len(x) else None, 'last': x[dc].max() if len(x) else None}
except Exception as ex:
    out['pre2015_error'] = repr(ex)
json.dump(out, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'inventory.json'), 'w'), ensure_ascii=False, indent=1)
print(json.dumps(out, ensure_ascii=False, indent=1))
