#!/usr/bin/env python3
"""MON-04：把現行 prep.py 的日曆那一行換回「只用 0050 交易日」，看雜湊是否等於 FROZEN.txt 記的原版 prep.py（6f13e0…）。
只輸出雜湊比對，不執行、不改原檔。python3 -I -B check_old_prep.py"""
import hashlib
from pathlib import Path
P = Path(__file__).resolve().parents[1] / 'prep.py'
src = P.read_text().split('\n')
i = [k for k, l in enumerate(src) if l.startswith('cal = ')][0]
print('現行第', i + 1, '行：', src[i])
src[i] = "cal = pd.DatetimeIndex(sorted(df[df.code == '0050'].date.unique()))"
h = hashlib.sha256('\n'.join(src).encode()).hexdigest()
print('換回 0050 日曆後 sha256：', h)
print('等於 FROZEN.txt 原版 prep.py 雜湊：', h == '6f13e0fb0bafa6d3e1347b80af134bc790a128ba3f8e6f4f5bf07c0f8e6a1091')

# run_s137.py：拿掉讀 FROZEN_FIX 的 5 行，看是否等於 FROZEN.txt 記的原版（1342f6…）
R = P.parent / 'run_s137.py'
s = R.read_text().split('\n')
keys = ('FROZEN_FIX', 'assert S.sha(fix)', 'over = ', "over['run_s137.py']", 'if ln.split()[1] in over')
t = [l for l in s if not any(k in l for k in keys)]
h2 = hashlib.sha256('\n'.join(t).encode()).hexdigest()
print('run_s137.py 拿掉', len(s) - len(t), '行後 sha256：', h2, '等於原版：', h2 == '1342f6617bbd55b15e9330c186e79510e2aafa06892d3aaf8c893e55457cb729')
