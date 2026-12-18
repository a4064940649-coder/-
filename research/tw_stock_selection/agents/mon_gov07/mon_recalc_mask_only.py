#!/usr/bin/env python3
"""只跑 V_MASK（與 mon_recalc.py 的第二段相同，獨立亂數流，為節省等待時間平行執行）。python3 -I -B mon_recalc_mask_only.py"""
import sys, json
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import mon_recalc as m
m.SEED = 20261219
out = {'V_MASK': m.run('V_MASK', 'MK', None, blocks=(21,))}
(Path(__file__).parent / 'mon_recalc_mask_results.json').write_text(json.dumps(out, indent=1, ensure_ascii=False))
