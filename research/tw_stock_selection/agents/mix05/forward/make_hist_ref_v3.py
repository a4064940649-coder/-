#!/usr/bin/env python3
"""FWD-02：建立 ≤2026-10-22 歷史參考摘要 forward/hist_ref_v3.json（只執行一次；只新建、不覆寫）。
以「產生 nav_hist.csv.gz 時的同一組輸入」（凍結 swinglib 預設：面板快取 SL.CACHE、0050 含息檔 SL.E50_SPLICED；其他輸入在原固定路徑）
經 loader_v3 在 END＝2026-10-22 載入，記錄：
  - ref_cols：參考代號（面板 COLS 順序）；
  - d_digest：凍結 load_real() 載入後每個陣列（依 ref_cols 對齊）的逐位元組 sha（fwdv3lib.d_digest）；
  - panel_digest：原始面板 O、C、AMT、CHG、MK 與 innov A ≤2026-10-22 的逐位元組 sha（fwdv3lib.panel_digest）；
  - 產生時實際讀到的輸入檔 manifest（路徑＋sha）。
之後 acceptance_check_v3 與真實模式閘門都以本檔為準（本檔 sha 入 CODE_v3）。同時以同一 D 重算 nav_hist 15 欄，確認與 nav_hist.csv.gz 逐位元組相同（否則不寫）。
python3 -I -B -W ignore forward/make_hist_ref_v3.py"""
import sys, io, gzip
from pathlib import Path
sys.pycache_prefix = '/nonexistent/fwd_v3_no_pyc'
FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
sys.path.insert(0, str(FWD.parent)); sys.path.insert(0, str(FWD))
import fwdv3lib as F  # noqa: E402
import loader_v3 as LD  # noqa: E402
import acceptance_check_v3 as AC  # noqa: E402

out = F.HIST_REF
if out.exists():
    print(f'拒絕：{out} 已存在（只新建）'); sys.exit(5)
pc, e50 = Path(LD.SL.CACHE), Path(LD.SL.E50_SPLICED)
D, meta = LD.load(pc, e50, F.HIST_END)
ref_cols = [str(c) for c in D['COLS']]
dd, notes = F.d_digest(D, ref_cols)
nd = AC.nav_frame(D)
del D
ref_text = gzip.open(F.NAV_HIST, 'rt', encoding='utf-8', newline='').read()
cmp = AC.compare(nd, ref_text)
if not cmp['bytes_identical']:
    print('拒絕：同一組輸入重算 nav_hist 與 nav_hist.csv.gz 不同', cmp); sys.exit(1)
pdg = F.panel_digest(pc, ref_cols)
R = dict(created_utc=F.utc_now(), tool='make_hist_ref_v3（FWD-02）', hist_end=str(F.HIST_END.date()), rev_last='2026-09',
         source=dict(panel_cache=str(pc), e50=str(e50), note='產生 nav_hist.csv.gz 的同一組輸入（凍結 swinglib 預設路徑）；重算 nav_hist 15 欄逐位元組相同'),
         nav_hist_sha256=F.sha(F.NAV_HIST), nav_recheck_bytes_identical=True, ref_cols=ref_cols, d_digest=dd, d_notes=notes, panel_digest=pdg,
         load_meta={k: v for k, v in meta.items() if k != 'manifest'}, manifest=meta['manifest'])
s = F.write_json_new(out, R)
print(f'寫出 {out}（sha256 {s}）：ref_cols {len(ref_cols)}、d_digest {len(dd)} 鍵、panel_digest {len(pdg)} 鍵、manifest {meta["manifest"]["n_files"]} 檔 {meta["manifest"]["manifest_sha256"][:16]}…')
