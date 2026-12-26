#!/usr/bin/env python3
"""交易日清單延伸檔：raw/ext_ownership/trading_days.txt 原位元組照抄，往後加列到 --end，另存新檔。**原檔不改**（確認題 fwd_bench.py 寫死它的雜湊 eb1b083c…，改了正式模式會拒跑）。日期取法同 build_lists.py：raw/tsd_extra/daily 有上市或上櫃列的日子。
用法：python3 -I -B extend_days.py --end 2026-12-31 --out <新檔> [--prev <前一份延伸檔>]。給 --prev 時，另核新檔以前一份為前段（01-04 那份接在 12-31 那份之後）。結束碼 0＝過、1＝不過、2＝日 K 還沒到。"""
import argparse, hashlib, sys
from pathlib import Path
import pandas as pd
RS = Path(__file__).resolve().parents[3]; f = RS / 'raw/ext_ownership/trading_days.txt'
ap = argparse.ArgumentParser(); ap.add_argument('--end', required=True); ap.add_argument('--out', required=True); ap.add_argument('--prev'); a = ap.parse_args()
old = f.read_bytes(); L = old.decode().split(); D = set()
for p in sorted((RS / 'raw/tsd_extra/daily').glob('*/*.parquet')):
    d = pd.read_parquet(p, columns=['date', 'market']); D |= set(d.loc[d['market'].isin(['twse', 'tpex']), 'date'].astype(str).str[:10])
D = sorted(x for x in D if '2015-01-01' <= x <= a.end)
if D[-1] != a.end: print('日 K 只到', D[-1]); sys.exit(2)
if D[:len(L)] != L: print('舊日期對不上，停'); sys.exit(1)
print(f'舊 {len(L)} 日到 {L[-1]}；要加 {len(D) - len(L)} 日：', *D[len(L):])
assert Path(a.out).resolve() != f.resolve(); b = old + ''.join(x + '\n' for x in D[len(L):]).encode();
if Path(a.out).exists(): print('輸出已存在，不覆蓋'); sys.exit(1)
if a.prev and not (b.startswith(Path(a.prev).read_bytes()) and len(b) > Path(a.prev).stat().st_size): print('前一份不是新檔的前段，停'); sys.exit(1)
Path(a.out).write_bytes(b); assert f.read_bytes() == old; print('已寫入', a.out, hashlib.sha256(b).hexdigest())
