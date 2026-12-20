"""MON 複核 D-184：2026-09 策略檔與 revenue_hist 營收值不同的 19 家，找其他旁證；並算各月兩來源差異家數的基準（只讀）。
用法：python3 -I -B rev_19.py"""
import gzip, io, glob, json, sys
from pathlib import Path
import pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
RR = RS / 'raw' / 'tsd_extra' / 'revenue_raw'
EXCL = r'KY|-DR$'
MK = {'twse': 'sii', 'tpex': 'otc'}
ix = pd.read_csv(RR / '_index.tsv', sep='\t', dtype=str).set_index('#source_path')


def rd(p):
    return pd.read_csv(io.BytesIO(gzip.decompress(Path(p).read_bytes())), dtype=str, keep_default_na=False)


def num(s):
    return pd.to_numeric(s.astype(str).str.replace(',', '', regex=False).str.strip(), errors='coerce')


def hist(month, mk, which):
    sp = f'data/mops/revenue_hist/{month}_{mk}.csv'
    b = ix.loc[sp, f'{which}_blob_sha']
    f = RR / 'first' / 'mops' / 'revenue_hist' / f'{month}_{mk}.csv.gz' if b == ix.loc[sp, 'first_blob_sha'] else \
        RR / 'rev' / 'mops' / 'revenue_hist' / f'{month}_{mk}.csv.{b[:12]}.gz'
    d = rd(f); d = d[~d['name'].str.strip().str.contains(EXCL, regex=True)]
    return d.set_index(d['stock_id'].str.strip())


s = pd.read_csv(RS / 'raw' / 'revenue_strategy' / 'tw_revenue_ae3126d.csv.gz', dtype=str, keep_default_na=False)
s['v'] = num(s['revenue_k_twd'])
out = {}
# ---- 基準：各月策略檔 vs revenue_hist（首見版、最新版）共同公司營收值不同的家數
base = []
for m in pd.period_range('2024-01', '2026-09', freq='M'):
    for mk in ('twse', 'tpex'):
        st = s[(s['month'] == f'{m}-01') & (s['market'] == MK[mk])].set_index('code')
        r = dict(month=str(m), mk=mk)
        for w in ('first', 'latest'):
            h = hist(str(m), mk, w); c = st.index.intersection(h.index)
            r[w] = int((st.loc[c, 'v'].to_numpy() != num(h.loc[c, '當月營收']).to_numpy()).sum()); r['common'] = int(len(c))
        base.append(r)
out['monthly_diff_counts'] = base
# ---- 19 家：其他旁證
codes = {'twse': ['1220', '3593', '4426', '4739', '6283', '6443', '6472', '6504', '8101'],
         'tpex': ['3230', '3272', '3390', '3587', '4523', '4577', '6264', '6441', '7767', '8092']}
mrev = rd(RR / 'first' / 'mops' / 'revenue' / '2026-09.csv.gz')
idc = [c for c in mrev.columns if c in ('stock_id', 'code', '公司代號')][0]
mrev = mrev.set_index(mrev[idc].astype(str).str.strip())
out['mops_revenue_2026-09_columns'] = list(mrev.columns)
det = []
for mk, cs in codes.items():
    st = s[(s['month'] == '2026-09-01') & (s['market'] == MK[mk])].set_index('code')
    h9f, h9l = hist('2026-09', mk, 'first'), hist('2026-09', mk, 'latest')
    h10f, h10l = hist('2026-10', mk, 'first'), hist('2026-10', mk, 'latest')
    h8l = hist('2026-08', mk, 'latest')
    for c in cs:
        r = dict(mk=mk, code=c, name=st.loc[c, 'name'], strategy=float(st.loc[c, 'v']),
                 hist09_first=float(num(h9f.loc[[c], '當月營收']).iloc[0]), hist09_latest=float(num(h9l.loc[[c], '當月營收']).iloc[0]),
                 hist10_first_prev=float(num(h10f.loc[[c], '上月營收']).iloc[0]) if c in h10f.index else None,
                 hist10_latest_prev=float(num(h10l.loc[[c], '上月營收']).iloc[0]) if c in h10l.index else None,
                 cum_diff=float(num(h9l.loc[[c], '當月累計營收']).iloc[0] - num(h8l.loc[[c], '當月累計營收']).iloc[0]) if c in h8l.index else None,
                 mops_revenue=mrev.loc[c].to_dict() if c in mrev.index else None)
        det.append(r)
out['detail19'] = det
json.dump(out, sys.stdout, ensure_ascii=False, indent=1, default=str)
