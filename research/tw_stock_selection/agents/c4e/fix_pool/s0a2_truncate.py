#!/usr/bin/env python3
"""D-123 重現用：原 o10 的 daily_long 取自當時 raw 版本（commit 107f9073，本機已無），面板止於 2026-10-30（s0b 說明與 panel_info.json）。
本機 raw HEAD（3223a61）資料到 2026-12-03，故截到 2026-10-30，使面板範圍與原版相同。不改任何規則。"""
from pathlib import Path
import pandas as pd
D = Path(__file__).resolve().parent / 'data' / 'daily_long.parquet'
d = pd.read_parquet(D); n0 = len(d)
d = d[d['date'] <= pd.Timestamp('2026-10-30')]
d.to_parquet(D, index=False, compression='zstd'); print('rows', n0, '->', len(d), d['date'].max())
