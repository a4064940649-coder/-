"""MON 複核 D-184：變異測試沒抓到的兩條防護，直接實測程式行為（只寫暫存目錄）。
 (a) m-1 視窗補算：舊列 M＝資料不足、新列當月值（F1）不同但 M 已算出 → 必須拒絕。
 (b) B-2 登記營收檔被改過（sha 不符）→ ensure_version／resolve_revenue 必須拒絕，且不覆寫。
用法：S158_CACHE_DIR=<已驗過的快取> python3 -I -B neg_checks.py <暫存目錄>"""
import sys, os, json, shutil
from pathlib import Path
sys.path.insert(0, '/home/user/-/research/tw_stock_selection/agents/s158_monitor')
import s158_monitor as M
import build_revenue as BR
import test_s158_monitor as TT

d = Path(sys.argv[1]); d.mkdir(parents=True, exist_ok=True); out = {}
# (a)
log = d / 'neg_a.csv'
M.write_rows(log, TT.synth_rows(40))
r = M.read_log(log); bad = TT.next_row(r, None, None, status=M.INSUFF); M.append_row(log, bad)
r = M.read_log(log); nxt = TT.next_row(r, 0.01, 0.04); M.append_row(log, nxt)
r = M.read_log(log); fix = TT.next_row([x for x in r if x['rev_month'] < bad['rev_month']], 0.01, 0.04); M.append_row(log, fix)
cur = M.latest_by_month(M.read_log(log))
alt = TT.next_row(cur[:-1], 0.5, 0.04, month=nxt['rev_month'])          # 同月、F1 不同、M 已算出
alt['kind'] = nxt['kind']
b = log.read_bytes()
try:
    out['a_result'] = M.append_row(log, alt)
except M.Refuse as e:
    out['a_result'] = 'refused: ' + str(e)
out['a_alt_M1'] = alt['M1']; out['a_file_unchanged'] = log.read_bytes() == b
log.unlink()
# (b)
base = M.BASE; c2 = d / 'neg_cache'; (c2 / 'revenue').mkdir(parents=True, exist_ok=True)
for f in ('panel_cs.npz', 'innov.npz', 'tw_revenue_ext.csv', 'e50_ohlc.csv'):
    if not (c2 / f).exists():
        os.symlink(base / f, c2 / f)
src = BR.ensure_version('2026-10', base)
bad_p = c2 / 'revenue' / src.name
data = src.read_bytes(); i = len(data) - 20; bad_p.write_bytes(data[:i] + (b'1' if data[i:i + 1] != b'1' else b'2') + data[i + 1:])
out['b_corrupted_differs'] = bad_p.read_bytes() != data
h = bad_p.read_bytes()
try:
    BR.ensure_version('2026-10', c2); out['b_ensure'] = 'accepted (BAD)'
except BR.RevError as e:
    out['b_ensure'] = 'refused: ' + str(e)
out['b_not_overwritten'] = bad_p.read_bytes() == h
shutil.copy2(M.LOG, d / 'neg_b.csv'); hb = (d / 'neg_b.csv').read_bytes()
rc = M.main(['--month', '2026-09', '--log', str(d / 'neg_b.csv'), '--cache-dir', str(c2), '--asof', '2026-12-19', '--work', str(d / 'w')])
out['b_cli_rc'] = rc; out['b_cli_log_unchanged'] = (d / 'neg_b.csv').read_bytes() == hb; (d / 'neg_b.csv').unlink()
shutil.rmtree(c2)
print(json.dumps(out, ensure_ascii=False, indent=1))
