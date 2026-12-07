#!/usr/bin/env python3
"""DATA-06：data_panel 局部修補 → data_panel/panel_v2（不動 data_panel/panel；不重跑 build_twse_panel.py）。
修補項目（與已修改的 build_twse_panel.py 同規則）：
  P1 去掉 50 列「轉換前上櫃尾段」（removed_rows_v2.csv；44 列官方上櫃日＋6 列 2007H1 推定）：close_raw／open／high／value／adj／ret／flag／src 全設缺值。
  P2 去掉後，該股下一筆觀測（缺口後第一筆，例如 2010-01-04）的 ret 設缺值、flag＝6（新代碼：市場轉換／跨來源缺口，報酬不可用）。
     消除 12 檔 2010-01-04 跨缺口報酬（例 6226 +91.5%、8033 −55.6%）。
  P3 受影響代號的 adj 依原公式重算：adj＝(1＋ret.fillna(0)).cumprod().where(close_raw.notna())（build_twse_panel.py 第 292 行附近）。
  P4（條件式）MI_INDEX 補格：只有 raw/pre2015/twse_mi_index 完整涵蓋 2007-01-02～2009-12-31 全部上市交易日時才做；否則略過並記錄。
     （部分涵蓋會在缺口中間產生孤立格，故不做。）目前未實作補格本體——需完整資料後依 build_twse_panel.py 來源 5 規則補，見 REPORT 第八節。
輸出：data_panel/panel_v2/*.parquet（同欄位、同索引；不進 git，可隨時以本程式重建）、meta_v2.json；
      本資料夾 panel_v2_patch_cells.csv（逐格舊值→新值，進 git）、panel_v2_check.json。
python3 -I -B patch_panel_v2.py
"""
import json, hashlib
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
P, O = RS / 'data_panel/panel', RS / 'data_panel/panel_v2'
FIELDS = ['close_raw', 'open', 'high', 'value', 'adj', 'ret', 'flag', 'src']
M = {f: pd.read_parquet(P / f'{f}.parquet') for f in FIELDS}
orig = {f: m.copy() for f, m in M.items()}
idx = M['close_raw'].index
rem = pd.read_csv(HERE / 'removed_rows_v2.csv', dtype={'code': str}, parse_dates=['date'])[['date', 'code']]
C = M['close_raw']

# P1
cells = [(pd.Timestamp(d), c) for d, c in zip(rem['date'], rem['code']) if c in C.columns and pd.Timestamp(d) in idx and pd.notna(C.at[pd.Timestamp(d), c])]
for d, c in cells:
    for f in FIELDS:
        M[f].at[d, c] = np.nan
# P2
p2 = []
for c in sorted({c for _, c in cells}):
    removed_dates = sorted(d for d, cc in cells if cc == c)
    s = M['close_raw'][c]
    for d in removed_dates:
        nxt = s.loc[d:].dropna()
        if len(nxt) == 0: continue
        n0 = nxt.index[0]
        if n0 in set(removed_dates): continue
        if (n0, c) in [(x[0], x[1]) for x in p2]: continue
        p2.append((n0, c, float(orig['ret'].at[n0, c]) if pd.notna(orig['ret'].at[n0, c]) else None, orig['flag'].at[n0, c]))
        M['ret'].at[n0, c] = np.nan; M['flag'].at[n0, c] = 6.0
# P3
aff = sorted({c for _, c in cells})
for c in aff:
    M['adj'][c] = (1 + M['ret'][c].fillna(0)).cumprod().where(M['close_raw'][c].notna())
# sanity：用同公式重算一個未受影響代號，應與原 adj 完全相同
ctrl = {}
for c in ['2330', '1101', '2059' if '2059' not in aff else '2317']:
    re = (1 + orig['ret'][c].fillna(0)).cumprod().where(orig['close_raw'][c].notna())
    ctrl[c] = bool(np.allclose(re.to_numpy(float), orig['adj'][c].to_numpy(float), equal_nan=True, rtol=0, atol=1e-12))
# P4
cal = idx[(idx >= '2007-01-02') & (idx <= '2009-12-31')]
mi_dir = RS / 'raw/pre2015/twse_mi_index'
have = {pd.Timestamp(p.name[:8]) for p in mi_dir.glob('*/*.json.gz')}
mi_cover = float(np.mean([d in have for d in cal]))
p4 = dict(done=False, mi_days_present=len(have & set(cal)), cal_days=len(cal), coverage=round(mi_cover, 4),
          reason='MI_INDEX 未完整涵蓋 2007-01-02～2009-12-31（證交所 HTTP 307 擋），依規則不補部分日期' if mi_cover < 1 else 'TODO')

# 逐格差異
rows = []
for f in FIELDS:
    a, b = orig[f].to_numpy(float), M[f].to_numpy(float)
    diff = ~((a == b) | (np.isnan(a) & np.isnan(b)))
    ii, jj = np.nonzero(diff)
    for i, j in zip(ii, jj):
        rows.append(dict(field=f, date=str(idx[i].date()), code=C.columns[j], old=a[i, j], new=b[i, j]))
D = pd.DataFrame(rows)
D.to_csv(HERE / 'panel_v2_patch_cells.csv', index=False)
other_codes_changed = sorted(set(D['code']) - set(aff))
O.mkdir(exist_ok=True)
sha = {}
for f in FIELDS:
    M[f].to_parquet(O / f'{f}.parquet'); sha[f] = hashlib.sha256((O / f'{f}.parquet').read_bytes()).hexdigest()
meta = json.load(open(P / 'meta.json', encoding='utf-8'))
meta['data06_patch'] = dict(base='data_panel/panel（未改）', program='agents/data06_market_period/patch_panel_v2.py',
                            P1_removed_cells=len(cells), P2_next_obs_ret_nan_flag6=len(p2), affected_codes=aff, P4=p4,
                            flag_6='市場轉換／跨來源缺口：前一筆為轉換前上櫃列或跨越市場轉換，報酬不可用', sha256=sha)
(O / 'meta.json').write_text(json.dumps(meta, ensure_ascii=False, indent=1), encoding='utf-8')
for extra in ['delisted_unknown.json']:
    (O / extra).write_bytes((P / extra).read_bytes())
chk = dict(P1_removed_cells=len(cells), P1_expected=50, P2=[dict(date=str(d.date()), code=c, old_ret=r, old_flag=fl) for d, c, r, fl in p2],
           affected_codes=aff, n_changed_cells=int(len(D)), changed_by_field=D['field'].value_counts().to_dict(),
           codes_changed_outside_affected=other_codes_changed, adj_formula_reproduces_original_on_controls=ctrl, P4=p4,
           old_abs_ret_gt20pct_in_P2=sum(1 for _, _, r, _ in p2 if r is not None and abs(r) > 0.2))
(HERE / 'panel_v2_check.json').write_text(json.dumps(chk, ensure_ascii=False, indent=1, default=str), encoding='utf-8')
print(json.dumps(chk, ensure_ascii=False, indent=1, default=str))
