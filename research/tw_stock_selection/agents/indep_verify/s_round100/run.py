#!/usr/bin/env python3
"""S-ROUND100 盲算主跑：8 種湊法 × 滾大、固定規模 × 2 個起跑日 × 20 條路徑，對照組共用。只跑一次。
先過開跑前檢查才跑湊法；畫面不印成績。用法：python3 -I -B run.py --decision D-xxx → my_numbers.json
開始就寫 run_started_<決策>.json；它在而 my_numbers.json 不在＝「未完成」，重跑要總監另記決策。"""
import argparse
import hashlib
import json
import re
import resource
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
TW = HERE.parents[2]
sys.path.insert(0, str(HERE))
import judge as J

START, RESULT = 'run_started*.json', 'my_numbers.json'


def plain(x):
    """numpy 純量轉成一般數字，免得存檔失敗。"""
    if hasattr(x, 'item'):
        return x.item()
    raise TypeError(type(x))


def used(folder, decision):
    """同一決策列只能開始一次；已有結果就不能再跑。"""
    return (folder / RESULT).exists() or any(json.loads(p.read_text())['decision'] == decision for p in folder.glob(START))


def allowed(text, decision, sha):
    """決策列要存在、寫明 S-ROUND100 與「執行」、記有登記檔雜湊前 12 碼，而且沒寫「不是執行許可」。"""
    row = [x for x in text.splitlines() if re.match(rf'\| [\d-]+ \| {re.escape(decision)} \|', x)]
    return len(row) == 1 and all(k in row[0] for k in ('S-ROUND100', '執行', sha[:12])) and '不是執行許可' not in row[0]


def study(paths, ctl, rules, log=lambda *a: None):
    """paths(起跑日, 湊法規則) → 20 條；ctl[起跑日]＝對照組 20 條。回傳 (輸出, 判讀)。"""
    base = {s: J.four([r[0] for r in ctl[s]]) for s in J.STARTS}
    std = lambda ps: next(p[1] for p in ps if (p[0]['shift'], p[0]['mult']) == (0, 1.0))
    out, cells = dict(control={s: dict(four=base[s], paths=[r[0] for r in ctl[s]]) for s in J.STARTS}, cells={}), {}
    for (key, grp), rule in rules.items():
        for s in J.STARTS:
            ps = paths(s, rule)
            x = J.four([p[0] for p in ps])
            cells[key, grp, s] = r = J.compare(x, base[s])
            side = J.side_numbers([p[1] for p in ps], std(ps))
            out['cells'][f'{key}|{grp}|{s}'] = dict(four=x, **r, side=side, few=J.few(key, side['std_table']) if s == J.STARTS[0] else None, paths=[p[0] for p in ps])
            log(key, grp, s)
    out['verdict'] = J.choose(cells)
    return out


def main(argv=None, folder=None):
    folder = folder or HERE
    ap = argparse.ArgumentParser()
    ap.add_argument('--decision', required=True)
    a = ap.parse_args(argv)
    if used(folder, a.decision):
        sys.exit('拒跑：這一列決策已經開始過，或已有結果')
    import base as B
    if hashlib.sha256(B.PREREG.read_bytes()).hexdigest() != B.PREREG_SHA:
        sys.exit('拒跑：登記檔雜湊不符')
    if not allowed((TW / 'governance/DECISIONS.md').read_text(), a.decision, B.PREREG_SHA):
        sys.exit('拒跑：查不到總監的執行決策列')
    s0 = json.loads((HERE / 'step0.json').read_text())
    if not s0['ok'] or s0['code_sha256'] != B.code_sha():
        sys.exit('拒跑：開跑前檢查沒過，或之後改過程式')
    t0 = time.time()
    D = B.Data()
    pre, ctl = B.precheck(D)
    if not pre['ok']:
        sys.exit('停：開跑前檢查不符，沒有跑任何湊法')
    (folder / f'run_started_{a.decision}.json').write_text(json.dumps(dict(decision=a.decision, prereg_sha256=B.PREREG_SHA, code_sha256=B.code_sha(), at=time.strftime('%F %T %z')), ensure_ascii=False, indent=1) + '\n')
    out = study(D.paths, ctl, B.E.RULES, lambda *x: print(*x, f'{time.time() - t0:.0f}s', flush=True))
    out = dict(prereg_sha256=B.PREREG_SHA, decision=a.decision, code_sha256=B.code_sha(), precheck=pre, **out,
               meta=dict(runtime_s=round(time.time() - t0, 1), maxrss_mb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024)))
    (folder / RESULT).write_text(json.dumps(out, ensure_ascii=False, indent=1, default=plain) + '\n')
    print('寫好 my_numbers.json')


if __name__ == '__main__':
    main()
