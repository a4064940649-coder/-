#!/usr/bin/env python3
"""開跑前檢查（登記第八節 2）。只跑正式基準與對照組，不跑任何湊法。用法：python3 -I -B step0.py → step0.json"""
import json
import resource
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import base

t0 = time.time()
out, _ = base.precheck(base.Data())
out['code_sha256'] = base.code_sha()
out['meta'] = dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024))
(HERE / 'step0.json').write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n')
print(json.dumps({k: out[k] for k in ('a', 'b', 'c', 'ok', 'meta')}, ensure_ascii=False))
sys.exit(0 if out['ok'] else 1)
