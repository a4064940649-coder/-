#!/usr/bin/env python3
"""DATA-06：從 Asoul/tsec 原始來源重建 asoul 長表（只寫 scratchpad；不覆蓋 raw/pre2015）。
步驟
  1 重現：逐行照 S55 build_pre_panel.py 的衍生規則（上市期間＝data_panel 第一筆～最後一筆、data_panel 交易日、X→change 0/xflag 1）
    從 SRC 重建，與 raw/pre2015/asoul_twse_2007_2015H1.csv.gz 比 sha256 與逐列內容。
  2 v2：去掉「轉換前的上櫃尾段」——Asoul 原檔最後一個「+」號列（櫃買格式）之後、接著中斷 > 60 個上市交易日的連續列
    （+ 號比例判準同 build_twse_panel.py，只用 2016 前的列）。2007-07 起與官方上櫃日 K（raw/ext_tpex_hist）逐列交叉驗證。
  3 輸出 scratchpad/data06/asoul_twse_2007_2015H1_v2.csv.gz（欄位同原檔）、removed_rows_v2.csv、rebuild_v2.json（本資料夾）。
SRC＝Asoul/tsec git clone 的 data/（預設 scratchpad；commit 7cf35211967f3c0632adf3be61eda8664a8ba09d，926 檔 sha256 與 manifest 相同）
python3 -I -B rebuild_asoul_v2.py
"""
import glob, gzip, hashlib, io, json, os
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
RS = HERE.parents[1]
SRC = Path(os.environ.get('SRC', '/tmp/claude-0/s/948862544759/scratchpad/src_asoul/tsec/data'))
OUT = Path(os.environ.get('SCR', '/tmp/claude-0/s/948862544759/scratchpad')) / 'data06'
OUT.mkdir(parents=True, exist_ok=True)
D0, D1 = pd.Timestamp('2007-01-02'), pd.Timestamp('2015-06-30')
sha = lambda b: hashlib.sha256(b).hexdigest()
num = lambda s: pd.to_numeric(s.astype(str).str.replace(',', '').str.strip(), errors='coerce')

cr = pd.read_parquet(RS / 'data_panel/panel/close_raw.parquet')
first = cr.apply(lambda x: x.first_valid_index()); last = cr.apply(lambda x: x.last_valid_index())
win = cr.loc[D0:D1]; IDX = win.index
codes = [c for c in win.columns if win[c].notna().any()]
man = json.load(open(RS / 'raw/pre2015/asoul_source_manifest.json', encoding='utf-8'))

rows, tails, src_ok = [], [], 0
for c in codes:
    f = SRC / f'{c}.csv'
    if not f.exists(): continue
    b = f.read_bytes(); src_ok += int(sha(b) == man['files'].get(c))
    d = pd.read_csv(io.BytesIO(b), header=None, names=['d', 'vol', 'val', 'o', 'h', 'l', 'c', 'chg', 'n'], dtype=str)
    p = d['d'].str.strip().str.split('/', expand=True)
    d['date'] = pd.to_datetime(dict(year=pd.to_numeric(p[0], errors='coerce') + 1911, month=pd.to_numeric(p[1], errors='coerce'),
                                    day=pd.to_numeric(p[2], errors='coerce')), errors='coerce')
    # ---- v2 判準：轉換前上櫃尾段（在原始全檔上判斷，不受 data_panel 窗限制）
    ch_all = d['chg'].fillna('').astype(str).str.strip()
    plus = ch_all.str.startswith('+'); up = plus | (pd.to_numeric(ch_all.str.replace('+', '', regex=False).str.replace(',', ''), errors='coerce') > 0)
    pre16 = d['date'] < pd.Timestamp('2016-01-01')
    if (plus & pre16).any() and (plus & pre16).sum() / max(int((up & pre16).sum()), 1) >= 0.3:
        Lp = d.loc[plus & pre16, 'date'].max()
        after = d.loc[d['date'] > Lp, 'date'].sort_values().drop_duplicates()
        if len(after):
            pos = IDX.get_indexer(after)
            blk = []
            for k, dt in enumerate(after):
                blk.append(dt)
                nxt = after.iloc[k + 1] if k + 1 < len(after) else None
                gap = (IDX.searchsorted(nxt) - IDX.searchsorted(dt)) if (nxt is not None and nxt <= D1) else 10 ** 6
                if gap > 60: break
            # 只有「尾段之後中斷 > 60 日」才算孤立上櫃尾段；否則（正常連續交易）不動
            if len(blk) <= 60:
                tails += [(dt, c, Lp) for dt in blk]
    # ---- 步驟 1：S55 原規則
    lo, hi_ = max(first[c], D0), min(last[c], D1)
    d = d[(d['date'] >= lo) & (d['date'] <= hi_)].drop_duplicates('date', keep='last')
    if not len(d): continue
    ch = d['chg'].fillna('').astype(str).str.strip(); x = ch.str.startswith('X')
    out = pd.DataFrame(dict(date=d['date'], code=c, open=num(d['o']), high=num(d['h']), low=num(d['l']), close=num(d['c']),
                            volume=num(d['vol']), amount=num(d['val']),
                            change=np.where(x, 0.0, pd.to_numeric(ch.str.replace('+', '', regex=False).str.replace(',', ''), errors='coerce')),
                            xflag=x.astype(int)))
    for k in ('open', 'high', 'low', 'close'):
        out.loc[~(out[k] > 0), k] = np.nan
    rows.append(out)
L = pd.concat(rows, ignore_index=True); L = L[L['date'].isin(IDX)]

def gz(df):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode='wb', mtime=0) as g:
        g.write(df.assign(date=df['date'].dt.strftime('%Y-%m-%d')).to_csv(index=False).encode())
    return buf.getvalue()

b1 = gz(L); orig = (RS / 'raw/pre2015/asoul_twse_2007_2015H1.csv.gz').read_bytes()
o = pd.read_csv(io.BytesIO(orig), dtype={'code': str}, compression='gzip'); r = pd.read_csv(io.BytesIO(gzip.decompress(b1)), dtype={'code': str})
content_equal = bool(o.equals(r))

# ---- 步驟 2：v2
T = pd.DataFrame(tails, columns=['date', 'code', 'last_plus'])
key = L['date'].astype(str) + '|' + L['code']
tk = set(T['date'].astype(str) + '|' + T['code'])
rem = L[key.isin(tk)].copy()
L2 = L[~key.isin(tk)]
tp = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'close']) for f in sorted(glob.glob(str(RS / 'raw/ext_tpex_hist/tables/daily/*/*.parquet')))])
tp['date'] = pd.to_datetime(tp['date'])
rem = rem.merge(tp.rename(columns={'close': 'tpex_official_close'}), on=['date', 'code'], how='left')
rem['on_official_tpex_day'] = rem['tpex_official_close'].notna() | rem.merge(tp[['date', 'code']].assign(_t=1), on=['date', 'code'], how='left')['_t'].notna().to_numpy()
rem.to_csv(HERE / 'removed_rows_v2.csv', index=False)
v2 = gz(L2); (OUT / 'asoul_twse_2007_2015H1_v2.csv.gz').write_bytes(v2)
v2check = pd.read_csv(HERE / 'v2_asoul_rows_on_tpex_days.csv', dtype={'code': str})
k44 = set(v2check['date'] + '|' + v2check['code']); kr = set(rem['date'].dt.strftime('%Y-%m-%d') + '|' + rem['code'])
info = dict(src_files_sha_match_manifest=f'{src_ok}/{len(man["files"])}',
            step1_rebuilt_sha256=sha(b1), manifest_derived_sha256=man['derived_sha256'], step1_bytes_identical=sha(b1) == sha(orig),
            step1_content_identical=content_equal, n_rows_step1=int(len(L)),
            v2_n_removed=int(len(rem)), v2_removed_codes=sorted(rem['code'].unique()),
            v2_removed_on_official_tpex_days=int(rem['on_official_tpex_day'].sum()),
            v2_removed_before_2007_07_02=int((rem['date'] < pd.Timestamp('2007-07-02')).sum()),
            v2_covers_all_44_mon_d03_rows=k44 <= kr, v2_extra_vs_44=sorted(kr - k44),
            v2_n_rows=int(len(L2)), v2_sha256=sha(v2), v2_path=str(OUT / 'asoul_twse_2007_2015H1_v2.csv.gz'))
(HERE / 'rebuild_v2.json').write_text(json.dumps(info, ensure_ascii=False, indent=1), encoding='utf-8')
print(json.dumps(info, ensure_ascii=False, indent=1))
