"""MON 複核 D-184：(1) KY／DR 排除口徑與策略用營收檔歷史涵蓋是否一致；(2) 2026-09 revenue_hist 與策略檔營收值不同的 19 家，逐版比對找原因。
只讀檔，不改任何東西。用法：python3 -I -B rev_ky.py"""
import gzip, io, re, glob, json, hashlib, sys
from pathlib import Path
import pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
RR = RS / 'raw' / 'tsd_extra' / 'revenue_raw'
STRAT = RS / 'raw' / 'revenue_strategy' / 'tw_revenue_ae3126d.csv.gz'
EXCL = r'KY|-DR$'
MK = {'twse': 'sii', 'tpex': 'otc'}

ix = pd.read_csv(RR / '_index.tsv', sep='\t', dtype=str).set_index('#source_path')


def blob(data):
    return hashlib.sha1(b'blob %d\x00' % len(data) + data).hexdigest()


def versions(month, mk):
    """回傳 [(blob, 檔名, DataFrame)]，first 在前，rev/ 依 blob 排（時間順序未知，另以 _index 的 first/latest 標示）。"""
    out = []
    f = RR / 'first' / 'mops' / 'revenue_hist' / f'{month}_{mk}.csv.gz'
    if f.exists():
        d = gzip.decompress(f.read_bytes()); out.append((blob(d), 'first', pd.read_csv(io.BytesIO(d), dtype=str, keep_default_na=False)))
    for g in sorted(glob.glob(str(RR / 'rev' / 'mops' / 'revenue_hist' / f'{month}_{mk}.csv.*.gz'))):
        d = gzip.decompress(Path(g).read_bytes()); out.append((blob(d), Path(g).name, pd.read_csv(io.BytesIO(d), dtype=str, keep_default_na=False)))
    return out


def num(s):
    return pd.to_numeric(s.str.replace(',', '', regex=False).str.strip(), errors='coerce')


s = pd.read_csv(STRAT, dtype=str, keep_default_na=False)
res = {}
# ---- (1) 策略檔歷史涵蓋：名稱含 KY 或結尾 -DR 的列
nm = s['name'].str.strip()
hit = s[nm.str.contains(EXCL, regex=True)]
res['strategy_rows_matching_KY_DR'] = hit.groupby(['code', 'name']).size().reset_index().values.tolist()
res['strategy_months'] = [s['month'].min(), s['month'].max(), int(s['month'].nunique())]

# ---- revenue_hist 2026-09～11：被排除的名單、含 KY 但不是 -KY 結尾的名稱
for m in ('2026-09', '2026-10', '2026-11'):
    for mk in ('twse', 'tpex'):
        lat = ix.loc[f'data/mops/revenue_hist/{m}_{mk}.csv', 'latest_blob_sha']
        vv = {b: d for b, _, d in versions(m, mk)}
        h = vv[lat]; n = h['name'].str.strip()
        ex = h[n.str.contains(EXCL, regex=True)]
        odd = ex[~ex['name'].str.strip().str.contains(r'-KY|KY創$|-DR$', regex=True)]
        res[f'{m}_{mk}'] = dict(rows=int(len(h)), excluded=int(len(ex)),
                                excluded_KY=int(ex['name'].str.contains('KY').sum()), excluded_DR=int(ex['name'].str.strip().str.endswith('-DR').sum()),
                                odd_names=odd[['stock_id', 'name']].values.tolist(),
                                dr_like_not_excluded=h[n.str.contains('DR|存託', regex=True) & ~n.str.contains(EXCL, regex=True)][['stock_id', 'name']].values.tolist())

# ---- (2) 2026-09：策略檔 vs revenue_hist 各版
s9 = s[s['month'] == '2026-09-01'].copy(); s9['v'] = pd.to_numeric(s9['revenue_k_twd'], errors='coerce')
cmp = {}
for mk in ('twse', 'tpex'):
    vs = versions('2026-09', mk)
    lat = ix.loc[f'data/mops/revenue_hist/2026-09_{mk}.csv', 'latest_blob_sha']
    first = ix.loc[f'data/mops/revenue_hist/2026-09_{mk}.csv', 'first_blob_sha']
    st = s9[s9['market'] == MK[mk]].set_index('code')
    per = {}
    for b, fn, d in vs:
        d = d[~d['name'].str.strip().str.contains(EXCL, regex=True)].copy(); d['v'] = num(d['當月營收'])
        d = d.set_index(d['stock_id'].str.strip())
        common = st.index.intersection(d.index)
        diff = common[(st.loc[common, 'v'] != d.loc[common, 'v']).to_numpy()]
        per[b[:12]] = dict(file=fn, is_first=b == first, is_latest=b == lat, n_rows=int(len(d)), n_common=int(len(common)),
                           only_strategy=int(len(st.index.difference(d.index))), only_hist=int(len(d.index.difference(st.index))),
                           n_diff=int(len(diff)), diff_codes=sorted(diff.tolist()))
    # 最新版差異的逐家明細：策略值、各版值
    latd = per[lat[:12]]['diff_codes']
    rows = []
    for c in latd:
        r = dict(code=c, name=st.loc[c, 'name'], strategy=float(st.loc[c, 'v']))
        for b, fn, d in vs:
            d = d.set_index(d['stock_id'].str.strip())
            r[b[:12]] = float(num(d.loc[[c], '當月營收']).iloc[0]) if c in d.index else None
            r[b[:12] + '_prev'] = d.loc[c, '上月營收'] if c in d.index else None
        rows.append(r)
    cmp[mk] = dict(per_version=per, latest_diff_detail=rows)
res['2026-09_compare'] = cmp
json.dump(res, sys.stdout, ensure_ascii=False, indent=1, default=str)
