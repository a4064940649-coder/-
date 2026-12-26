#!/usr/bin/env python3
"""交易日清單 raw/ext_ownership/trading_days.txt 接到最新日 K（只往後加列；舊列一個位元組不變）。日期取法同 build_lists.py：raw/tsd_extra/daily 有上市或上櫃列的日子。
用法：python3 -I -B extend_days.py --end 2026-12-31 [--write]。不加 --write 只印會加哪些。結束碼 0＝過、1＝不過、2＝日 K 還沒到。"""
import argparse, sys
from pathlib import Path
import pandas as pd
RS = Path(__file__).resolve().parents[3]; f = RS / 'raw/ext_ownership/trading_days.txt'
ap = argparse.ArgumentParser(); ap.add_argument('--end', required=True); ap.add_argument('--write', action='store_true'); a = ap.parse_args()
old = f.read_bytes(); L = old.decode().split(); D = set()
for p in sorted((RS / 'raw/tsd_extra/daily').glob('*/*.parquet')):
    d = pd.read_parquet(p, columns=['date', 'market']); D |= set(d.loc[d['market'].isin(['twse', 'tpex']), 'date'].astype(str).str[:10])
D = sorted(x for x in D if '2015-01-01' <= x <= a.end)
if D[-1] != a.end: print('日 K 只到', D[-1]); sys.exit(2)
if D[:len(L)] != L: print('舊日期對不上，停'); sys.exit(1)
print(f'舊 {len(L)} 日到 {L[-1]}；要加 {len(D) - len(L)} 日：', *D[len(L):])
if a.write: f.write_bytes(old + ''.join(x + '\n' for x in D[len(L):]).encode()); print('已寫入')
