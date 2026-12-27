#!/usr/bin/env python3
"""資料組 D-481 ②：用現在的官方日 K 封存、截到 2026-12-03 重建 N07b 用的面板，比對登記雜湊。只比股價檔，不算報酬。
建法＝stlib.build_panel() 原函式（s140lib.load() 的底層）；只把輸出位置與檔名 ≤ 截止日的篩選包在外面，不改任何引擎檔、不寫正式快取。
逐陣列比對對象：
  甲、舊封存時期留下的備份 raw/ext_vendor/scratchpad_eng_cache（e88c2642…，截到 2026-10-30）；
  乙、另存的官方日 K 檔 raw/tsd_extra/daily 與 raw/tsd_extra_inc（備份沒有蓋到的 2026-10-31～截止日）。
用法（研究中心根目錄）：python3 -I -B agents/data_ops/verify_n07b_panel_hash.py <全新的輸出資料夾> <結果 json>
結束碼：0 登記雜湊相符；4 不符；1 執行錯誤。"""
import gc, glob, gzip, hashlib, io, json, os, resource, subprocess, sys, time
from pathlib import Path
RS = Path(__file__).resolve().parents[2]; os.environ['GIT_NO_LAZY_FETCH'] = '1'; CUT = '2026-12-03'; t0 = time.time()
REG = {'panel_cs.npz': 'fe45bc80efdbc054d9f1f51367679d6d7a5907805aeb16411b089a05e21b6050', 'e50_ohlc.csv': 'dc32812bb2b2ad9a44e0a692f4da1348be156795f13f261e34aff64122485b20'}
ENG = 'e88c2642758d21dbd4c8d32cedaad73dd3d3947249627fd1d5315a50c06fe1f5'
OUT = Path(sys.argv[1]); OUT.mkdir(parents=True)
sys.path.insert(0, str(RS / 'agents/o_ext_canslim_xs')); sys.path.insert(0, str(RS / 'agents/s1_shortterm_leaderboard'))
import numpy as np, pandas as pd, cslib, stlib
stlib.S1 = OUT; orig = cslib._git_blobs; n = dict(kept=0, skipped=0)
def filt(sub):
    for path, fh in orig(sub):
        if os.path.basename(path) <= CUT + '.csv': n['kept'] += 1; yield path, fh
        else: n['skipped'] += 1
cslib._git_blobs = filt; stlib.build_panel(); sha = lambda b: hashlib.sha256(b).hexdigest()
g = lambda *a: subprocess.run(['git', '--no-optional-locks', '-C', str(cslib.RAW), *a], capture_output=True, text=True, check=True).stdout.strip()
tree = [x for x in g('ls-tree', '--name-only', 'HEAD', 'data/universe/daily/').split('\n') if x.endswith('.csv') and os.path.basename(x) <= CUT + '.csv']
z = np.load(OUT / 'panel_cs.npz', allow_pickle=False); IDX = pd.DatetimeIndex(z['IDX']); COLS = z['COLS'].astype(str); A = [k for k in z.files if k not in ('IDX', 'COLS')]
res = dict(cut=CUT, raw_head=g('rev-parse', 'HEAD'), day_files_in_tree=len(tree), day_files_read=n['kept'], day_files_after_cut=n['skipped'], IDX=[str(IDX[0])[:10], str(IDX[-1])[:10], len(IDX)], COLS=len(COLS), P0_cut_20261022=[int((IDX <= '2026-10-22').sum()), len(COLS)], array_order=z.files, numpy=np.__version__, pandas=pd.__version__,
           files={f: dict(rebuilt=sha((OUT / f).read_bytes()), registered=h, same=sha((OUT / f).read_bytes()) == h) for f, h in REG.items()})
# 甲
b = b''.join(Path(f).read_bytes() for f in sorted(glob.glob(str(RS / 'raw/ext_vendor/scratchpad_eng_cache/panel_cs.npz.part.*')))); b = gzip.decompress(b) if b[:2] == b'\x1f\x8b' else b; assert sha(b) == ENG, sha(b)
e = np.load(io.BytesIO(b), allow_pickle=False); EI = pd.DatetimeIndex(e['IDX']); EC = e['COLS'].astype(str); m = len(EI); ci = {c: i for i, c in enumerate(COLS)}; new = sorted(set(COLS) - set(EC)); assert not set(EC) - set(COLS)
J = np.array([ci[c] for c in EC]); r = {}
for k in A:
    x, y = z[k], e[k]; w = x[:m][:, J]; same = (w == y) | ((w != w) & (y != y)); r[k] = dict(dtype=[str(x.dtype), str(y.dtype)], cells=int(same.size), different=int((~same).sum())); xn = x[:m][:, [ci[c] for c in new]]; r[k]['new_codes_nonempty_cells'] = int((xn != 0).sum() if k == 'MK' else np.isfinite(xn).sum()); del x, y, w, same; gc.collect()
res['vs_eng_backup'] = dict(sha256=ENG, IDX=[str(EI[0])[:10], str(EI[-1])[:10], m], idx_same=bool((IDX[:m] == EI).all()), new_codes=new, arrays=r)
# 乙
tail = IDX[m:]; D = []
for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/2026/*.parquet')) + glob.glob(str(RS / 'raw/tsd_extra_inc/7e6e6ed4/daily/2026/*.parquet'))): D.append(pd.read_parquet(f, columns=['date', 'code', 'market', 'open', 'high', 'low', 'close', 'volume', 'amount', 'change']))
d = pd.concat(D); d['date'] = pd.to_datetime(d.date); d = d[d.date.isin(tail) & d.code.astype(str).str.fullmatch(r'[1-9]\d{3}') & d.market.isin(['twse', 'tpex'])].drop_duplicates(['date', 'code'], keep='last'); q = {}
for k, c in dict(O='open', H='high', L='low', C='close', VOL='volume', AMT='amount', CHG='change', MK=None).items():
    v = d.assign(v=np.where(d.market == 'twse', 1, 2) if c is None else pd.to_numeric(d[c], errors='coerce')).pivot(index='date', columns='code', values='v').reindex(index=tail, columns=COLS).to_numpy(float); w = z[k][m:].astype(float); v = np.nan_to_num(v) if k == 'MK' else v
    same = np.isclose(v, w, rtol=0, atol=1e-9) | ((v != v) & (w != w)); q[k] = dict(cells=int(same.size), different=int((~same).sum()))
res['vs_other_official_copy_tail'] = dict(days=[str(tail[0])[:10], str(tail[-1])[:10], len(tail)], days_available=int(d.date.nunique()), codes_not_in_panel=sorted(set(d.code) - set(COLS)), arrays=q)
res['seconds'] = round(time.time() - t0, 1); res['peak_mb'] = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024; res['program_sha256'] = sha(Path(__file__).read_bytes())
Path(sys.argv[2]).write_text(json.dumps(res, ensure_ascii=False, indent=1)); print(json.dumps(res, ensure_ascii=False)); sys.exit(0 if res['files']['panel_cs.npz']['same'] else 4)
