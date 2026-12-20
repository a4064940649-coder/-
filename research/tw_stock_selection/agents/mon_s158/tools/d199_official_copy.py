"""MON 複核 D-199：在紀錄檔複本上走「正式紀錄檔」路徑（official=True、登記日讀 GOLIVE_DATE），看現在跑 --month 2026-09／2026-10 會寫入什麼。
不動正式檔。重程式（建前推面板，約 1.7GB）。
注意：資料清單會列入已載入、位於 agents/ 之下的程式；本腳本若放在 agents/ 下執行，data_sha 會多一行而與正式執行不同，
所以執行時要先複製到 agents/ 以外（暫存區）再跑：python3 -I -B <暫存區>/d199_official_copy.py <暫存目錄>"""
import sys, json, shutil, hashlib
from pathlib import Path
SRC = Path('/home/user/-/research/tw_stock_selection/agents/s158_monitor')
assert not Path(__file__).resolve().is_relative_to(SRC.parent), '請複製到 agents/ 以外再跑'
sys.path.insert(0, str(SRC))
import pandas as pd
import s158_monitor as M
import build_revenue as BR

D = Path(sys.argv[1]); out = {}; KEYS = ('rev_month', 'sig_date', 'hold_end', 'status', 'kind', 'n', 'F1', 'F2', 'M1', 'M2', 'M3', 'M1_flag', 'M2_flag', 'M3_flag', 'report_line', 'note', 'data_sha', 'code_sha')
ASOF = pd.Timestamp(sys.argv[2] if len(sys.argv) > 2 else '2026-12-20')


def run(log, m, rev=None, reason=None):
    b = log.read_bytes()
    try:
        res, row = M.run_month(m, log, ASOF, rev, D / 'w', official=True, rev_reason=reason)
        r = dict(result=res, **{k: row[k] for k in KEYS})
    except (M.Refuse, M.NotYet) as e:
        r = dict(result=f'{type(e).__name__}({e.code})', reason=str(e))
    a = log.read_bytes(); r['prefix_unchanged'] = a.startswith(b); r['bytes_added'] = len(a) - len(b)
    return r


# A：預設路徑——資料組接下來要對正式檔做的兩步
A = D / 'A'; A.mkdir(parents=True); la = A / 'monitor_log.csv'; shutil.copy2(M.LOG, la)
out['A 2026-09'] = run(la, '2026-09'); out['A 2026-10'] = run(la, '2026-10')
out['A 2026-09 重跑'] = run(la, '2026-09')['result']; out['A 2026-10 重跑'] = run(la, '2026-10')['result']
out['A 2026-11'] = run(la, '2026-11'); out['A 2026-12（跳月）'] = run(la, '2026-12')
out['A 檔案'] = dict(rows=len(M.read_log(la)), first_76874_sha=hashlib.sha256(la.read_bytes()[:76874]).hexdigest()[:8], sha=hashlib.sha256(la.read_bytes()).hexdigest(),
                     tail=la.read_bytes()[76874:].decode('utf-8'), folder=sorted(x.name for x in A.iterdir()), inputs=sorted(x.name[:8] for x in (A / 'inputs').iterdir()))
out['A status'] = {k: v for k, v in M.status_table(la, ASOF).items() if k != 'months'}
out['A check_history all_pass'] = M.check_history(la)['all_pass']
# B：正式路徑帶 --rev
B = D / 'B'; B.mkdir(); lb = B / 'monitor_log.csv'; shutil.copy2(M.LOG, lb); run(lb, '2026-09')
v11 = str(BR.ensure_version('2026-11', M.BASE))
out['B 2026-10 --rev 版本2026-11 沒原因'] = run(lb, '2026-10', v11)
out['B 2026-10 --rev 版本2026-11 有原因'] = run(lb, '2026-10', v11, 'MON 實測')
out['B 2026-10 預設重跑'] = run(lb, '2026-10')
out['B 旁路紀錄檔'] = (B / M.IDEM_LOG).read_text(encoding='utf-8').splitlines() if (B / M.IDEM_LOG).exists() else None
out['official_sha'] = hashlib.sha256(M.LOG.read_bytes()).hexdigest()[:8]
print('=====JSON====='); print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
