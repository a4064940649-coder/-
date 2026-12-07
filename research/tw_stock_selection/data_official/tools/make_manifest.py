#!/usr/bin/env python3
"""DATA-09: write SHA256SUMS for one raw/official/<source>/<date>/ folder (does not touch other files) and print its sha256.
Usage: python3 -I -B make_manifest.py <folder>"""
import sys, os, hashlib
d = sys.argv[1]
out = os.path.join(d, 'SHA256SUMS')
if os.path.exists(out):
    sys.exit('SHA256SUMS exists; not overwritten: ' + out)
lines = []
for fn in sorted(os.listdir(d)):
    p = os.path.join(d, fn)
    if os.path.isfile(p) and fn != 'SHA256SUMS':
        lines.append(f'{hashlib.sha256(open(p, "rb").read()).hexdigest()}  {fn}  {os.path.getsize(p)}')
open(out, 'w').write('\n'.join(lines) + '\n')
print(hashlib.sha256(open(out, 'rb').read()).hexdigest(), len(lines))
