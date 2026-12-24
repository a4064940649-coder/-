"""N07b 面板等價獨立重算（D-344；獨立複核研究員）。只比陣列與雜湊，不算任何報酬。
對象：agents/n07b_bear_contra_cap/DATA_SOURCES_CHECK.md 二之 1 的主張——
  s140 面板快取 panel_cs.npz（fe45bc80efdb…）截到 2026-10-22 後，在與原料 eng/cache/panel_cs.npz（e88c2642…）共同的 2,142 個代號上，
  C、O、H、L、VOL、AMT、CHG、MK 八個陣列逐格相同（NaN 位置也相同）；多出的 3 個代號在 2026-10-22 前沒有資料（C 全空、MK 全 0）；IDX 前段相同。
  另核 e50_ohlc.csv 前段逐列相同。

用法：python3 -I -B n07b_panel_equiv.py <research 目錄> <s140 cache 目錄> <輸出 json> [--eng <eng cache 目錄>]
  沒給 --eng 時，從 raw/ext_vendor/scratchpad_eng_cache 的分割檔接回到暫存目錄（依 RESTORE.md 的做法：依序串接 .part.*），並核對雜湊。
記憶體：兩份面板依序逐陣列載入比對，同時只留兩個陣列（約 0.1 GB）。
"""
import sys, os, glob, json, hashlib, argparse, tempfile, resource
import numpy as np, pandas as pd

ap = argparse.ArgumentParser()
ap.add_argument('rs'); ap.add_argument('s140'); ap.add_argument('out'); ap.add_argument('--eng', default=None); ap.add_argument('--end', default='2026-10-22')
a = ap.parse_args()
EXP = {'s140_panel': 'fe45bc80efdbc054d9f1f51367679d6d7a5907805aeb16411b089a05e21b6050',
       'eng_panel': 'e88c2642758d21dbd4c8d32cedaad73dd3d3947249627fd1d5315a50c06fe1f5',
       's140_e50': 'dc32812bb2b2ad9a44e0a692f4da1348be156795f13f261e34aff64122485b20',
       'eng_e50': '81e8f9819c2a36d610c0540f7d745470e807fcd86d207180eebf8b01292cfdc8'}
def fsha(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''): h.update(b)
    return h.hexdigest()
res = {'end': a.end}
if a.eng is None:
    src = os.path.join(a.rs, 'raw/ext_vendor/scratchpad_eng_cache')
    tmp = tempfile.mkdtemp(prefix='eng_cache_')
    parts = sorted(glob.glob(os.path.join(src, 'panel_cs.npz.part.*')))
    with open(os.path.join(tmp, 'panel_cs.npz'), 'wb') as w:
        for p in parts: w.write(open(p, 'rb').read())
    for f in ('e50_ohlc.csv', 'innov.npz'):
        if os.path.exists(os.path.join(src, f)):
            open(os.path.join(tmp, f), 'wb').write(open(os.path.join(src, f), 'rb').read())
    a.eng = tmp; res['eng_restored_from'] = {'dir': src, 'n_parts': len(parts)}
P1, P2 = os.path.join(a.s140, 'panel_cs.npz'), os.path.join(a.eng, 'panel_cs.npz')
res['sha'] = {'s140_panel': fsha(P1), 'eng_panel': fsha(P2)}
for k in ('s140_e50', 'eng_e50'):
    p = os.path.join(a.s140 if k.startswith('s140') else a.eng, 'e50_ohlc.csv')
    res['sha'][k] = fsha(p) if os.path.exists(p) else None
res['sha_ok'] = {k: res['sha'][k] == EXP[k] for k in EXP}
z1 = np.load(P1, allow_pickle=True); z2 = np.load(P2, allow_pickle=True)
res['arrays'] = {'s140': z1.files, 'eng': z2.files}
I1 = pd.DatetimeIndex(z1['IDX']); I2 = pd.DatetimeIndex(z2['IDX'])
n1 = int(np.searchsorted(I1.values, np.datetime64(pd.Timestamp(a.end)), 'right'))
n2 = int(np.searchsorted(I2.values, np.datetime64(pd.Timestamp(a.end)), 'right'))
res['idx'] = {'s140_rows': len(I1), 'eng_rows': len(I2), 's140_rows_le_end': n1, 'eng_rows_le_end': n2,
              'prefix_equal': bool(n1 == n2 and (I1[:n1] == I2[:n2]).all()), 'first': str(I1[0].date()), 'last_le_end': str(I1[n1 - 1].date())}
C1 = [str(c) for c in z1['COLS']]; C2 = [str(c) for c in z2['COLS']]
common = [c for c in C1 if c in set(C2)]
only1 = [c for c in C1 if c not in set(C2)]; only2 = [c for c in C2 if c not in set(C1)]
res['cols'] = {'s140': len(C1), 'eng': len(C2), 'common': len(common), 'only_s140': only1, 'only_eng': only2,
               'common_same_order': [c for c in C1 if c in set(C2)] == [c for c in C2 if c in set(C1)]}
j1 = np.array([C1.index(c) for c in common]); j2 = np.array([C2.index(c) for c in common])
x1 = np.array([C1.index(c) for c in only1], int)
cmp = {}
for name in ('C', 'O', 'H', 'L', 'VOL', 'AMT', 'CHG', 'MK'):
    A1 = z1[name][:n1]; A2 = z2[name][:n2]
    a1 = A1[:, j1]; a2 = A2[:, j2]
    if a1.dtype.kind == 'f' or a2.dtype.kind == 'f':
        f1 = a1.astype(float); f2 = a2.astype(float)
        nan_same = bool((np.isnan(f1) == np.isnan(f2)).all())
        m = ~np.isnan(f1) & ~np.isnan(f2)
        val_same = bool((f1[m] == f2[m]).all())
        nd = int((f1[m] != f2[m]).sum())
    else:
        nan_same = True; val_same = bool((a1 == a2).all()); nd = int((a1 != a2).sum())
    r = {'dtype': [str(A1.dtype), str(A2.dtype)], 'shape_window': [list(a1.shape), list(a2.shape)], 'nan_positions_equal': nan_same,
         'values_equal': val_same, 'n_value_diff': nd, 'bytes_equal_window': bool(a1.tobytes() == a2.tobytes())}
    if len(x1):
        e = A1[:, x1]
        r['extra_codes_all_nan'] = bool(np.isnan(e.astype(float)).all()) if e.dtype.kind == 'f' else None
        r['extra_codes_all_zero'] = bool((e == 0).all()) if e.dtype.kind != 'f' else bool(np.nan_to_num(e.astype(float)).sum() == 0)
    cmp[name] = r
    del A1, A2, a1, a2
res['arrays_compare'] = cmp
res['all_8_equal'] = all(v['nan_positions_equal'] and v['values_equal'] for v in cmp.values())
res['extra_codes_no_data'] = (bool(cmp['C'].get('extra_codes_all_nan')) and bool(cmp['MK'].get('extra_codes_all_zero'))) if len(x1) else None
# e50_ohlc 前段
p1, p2 = os.path.join(a.s140, 'e50_ohlc.csv'), os.path.join(a.eng, 'e50_ohlc.csv')
if os.path.exists(p1) and os.path.exists(p2):
    l1 = open(p1, 'rb').read().splitlines(); l2 = open(p2, 'rb').read().splitlines()
    k = min(len(l1), len(l2)); same = sum(1 for i in range(k) if l1[i] == l2[i])
    res['e50'] = {'s140_lines': len(l1), 'eng_lines': len(l2), 'prefix_lines_equal': same, 'compared': k, 'all_prefix_equal': same == k}
res['peak_rss_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024
json.dump(res, open(a.out, 'w'), ensure_ascii=False, indent=1, default=str)
print('ok all_8_equal=', res['all_8_equal'], 'extra_no_data=', res['extra_codes_no_data'])
