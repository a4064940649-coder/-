#!/usr/bin/env python3
"""寫 SHA256SUMS.txt：本資料夾所有檔（raw_dl 原檔、tables、程式）的 sha256。python3 -I -B make_sums.py"""
import hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent
lines = []
for p in sorted(HERE.rglob('*')):
    if p.is_file() and p.name not in ('SHA256SUMS.txt',) and '__pycache__' not in p.parts:
        lines.append(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  ./{p.relative_to(HERE)}')
(HERE / 'SHA256SUMS.txt').write_text('\n'.join(lines) + '\n')
print(len(lines), 'files')
