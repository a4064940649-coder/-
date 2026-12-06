# -*- coding: utf-8 -*-
"""MON-49 第 7 項：引用舊 E3 面板（data_panel/panel 或 restore_env.sh 複製出的 scratchpad/panel）的程式盤點（只讀，不改任何程式）。
執行：python3 -I -B agents/data_monitor/mon49/mon49_refs.py > agents/data_monitor/mon49/refs_stdout.txt
輸出 refs_panel_users.csv：path, kind, evidence_line。
kind：A＝字面 data_panel/panel；B＝字面 scratchpad/panel（restore_env.sh 由 data_panel/panel 原樣複製，現存副本 sha 與原檔同）；
      C＝以 / 'panel' 組路徑（需看基底變數；基底為 ROOT/'data_panel' 或 scratchpad 者計入）。"""
import re, subprocess
from pathlib import Path

ROOT = Path('/home/user/-/research/tw_stock_selection')
OUT = ROOT / 'agents/data_monitor/mon49'
EXCL = ('o_g8p2a_protocol_addendum', 'live_tracking', 'o_forward_infra_live')
pa = re.compile(r'data_panel/panel(?![_a-zA-Z0-9])')
pb = re.compile(r"scratchpad/panel(?=[/'\"]|$)")
pc = re.compile(r"/\s*['\"]panel['\"]")
rows = []
for p in sorted(ROOT.rglob('*')):
    if p.suffix not in ('.py', '.sh', '.ipynb') or any(e in str(p) for e in EXCL) or not p.is_file():
        continue
    rel = str(p.relative_to(ROOT))
    if rel.startswith('agents/data_monitor/mon49/'):
        continue
    try:
        txt = p.read_text(encoding='utf-8', errors='replace')
    except Exception:
        continue
    lines = txt.split('\n')
    kinds = []
    ev = ''
    for ln in lines:
        if pa.search(ln) and 'A' not in kinds:
            kinds.append('A'); ev = ev or ln.strip()[:160]
        if pb.search(ln) and 'B' not in kinds:
            kinds.append('B'); ev = ev or ln.strip()[:160]
    if not kinds:
        for i, ln in enumerate(lines):
            if pc.search(ln):
                m = re.search(r"(\w+)\s*/\s*['\"]panel['\"]", ln)
                base = m.group(1) if m else ''
                # 找基底變數定義
                bdef = ''
                for ln2 in lines:
                    if re.match(rf'\s*{re.escape(base)}\s*=', ln2):
                        bdef = ln2.strip()[:160]
                        break
                bad_other = re.search(r"tpex|panel_a|panel_v2|official|v6|v7", ln + bdef, re.I)
                kinds.append('C?' if bad_other else 'C')
                ev = (ln.strip()[:120] + ' ｜基底：' + bdef)[:300]
                break
    if kinds:
        rows.append((rel, '+'.join(kinds), ev))
import csv
with open(OUT / 'refs_panel_users.csv', 'w', encoding='utf-8', newline='') as f:
    w = csv.writer(f); w.writerow(['path', 'kind', 'evidence'])
    w.writerows(rows)
from collections import Counter
cnt = Counter(r[1] for r in rows)
print('程式數（排除紅線與 mon49 自身）', len(rows), dict(cnt))
A = [r for r in rows if 'A' in r[1]]
print('A 字面 data_panel/panel：', len(A))
print('B 字面 scratchpad/panel（不含 A）：', sum(1 for r in rows if r[1] == 'B'))
print('C 以 / panel 組路徑：')
for r in rows:
    if r[1].startswith('C'):
        print('  ', r[1], r[0], '｜', r[2])
# 草稿點名的 3 支拼路徑
for f in ['agents/s59_regime_attribution/env.py', 'agents/s59_regime_attribution/s59lib.py', 'agents/s60_factor_attribution/build_factors.py']:
    print('  草稿 3 支：', f, [r[1] for r in rows if r[0] == f])
