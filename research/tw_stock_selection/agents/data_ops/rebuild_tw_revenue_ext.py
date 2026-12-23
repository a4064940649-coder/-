#!/usr/bin/env python3
"""D-303 ③ 補充：在任意資料夾重建 S154 延伸營收檔 tw_revenue_ext.csv，邏輯逐行照 agents/s154_long_horizon/build_ext.py 的「營收合併檔」段（不建面板、不寫 scratchpad 正式快取）。
用法：python3 -I -B rebuild_tw_revenue_ext.py <輸出資料夾>
輸入：raw/ext_vendor 的現用營收檔分割檔（還原後 sha256 02657e7c…，與 /home/user/niklavsd 原檔相同）＋ raw/tsd_extra/revenue_raw/first/early/revenue/200[34]-*（48 檔，倉庫內）。
預期輸出 sha256：7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6（2026-12-23 實測與 scratchpad/s154/cache_ext 的檔相同）。"""
import sys, glob, hashlib
from pathlib import Path
import pandas as pd
RS = Path(__file__).resolve().parents[2]; OUT = Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
V = RS / 'raw/ext_vendor/niklavsd/bottleneck-signals/data/processed'
rev = OUT / 'tw_revenue.csv'
rev.write_bytes(b''.join((V / f'tw_revenue.csv.part{i:02d}').read_bytes() for i in range(4)))
assert hashlib.sha256(rev.read_bytes()).hexdigest() == '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'
r = pd.read_csv(rev, dtype=str); assert r['month'].min() == '2005-01-01'
fr = []
for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/revenue_raw/first/early/revenue/200[34]-*_*.csv.gz'))):
    d = pd.read_csv(f, dtype=str); mk = {'twse': 'sii', 'tpex': 'otc'}[Path(f).name.split('_')[1].split('.')[0]]
    assert (d['market'] == Path(f).name.split('_')[1].split('.')[0]).all()
    fr.append(pd.DataFrame(dict(month=d['period'] + '-01', market=mk, code=d['stock_id'], name=d['name'], revenue_k_twd=d['當月營收'])))
assert len(fr) == 48
ea = pd.concat(fr, ignore_index=True); assert ea['month'].min() == '2003-01-01' and ea['month'].max() == '2004-12-01'
assert not ea.duplicated(['month', 'market', 'code']).any()
m = pd.concat([ea, r], ignore_index=True)[list(r.columns)]; m.to_csv(OUT / 'tw_revenue_ext.csv', index=False)
h = hashlib.sha256((OUT / 'tw_revenue_ext.csv').read_bytes()).hexdigest()
print(h, 'OK' if h == '7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6' else 'MISMATCH')
