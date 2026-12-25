#!/usr/bin/env python3
"""daily_check_v2_DRAFT.judge 與 append_log 的驗收（MON_DAILY_CHECK_SPEC.txt 的 6 個情形＋紀錄表頭；MON_DAILY_CHECK_V2_REVIEW 必改 1、2 的測試）。只用假資料，不跑正式管線。
用法：python3 -I -B test_daily_check_v2.py"""
import sys, copy, csv, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import pandas as pd
import daily_check_v2_DRAFT as D


def fake():
    std = dict(cagr_since2019=0.4886246519182116, cagr_full=0.3446294016617564, n_trades_closed=381, n_trades_all=389, maxdd=-0.316)
    res = {'N': 2143, 'reduce_info': {'rows': 321}, 'exright_info': {'twt49u_last': '2026-12-11'},
           'strats': {'E0|W10_70': {'std': std, 'paths_summary': {'cagr19_median': 0.4641920784536262}}},
           'acceptance': {'target': {'n_trades_closed': 381}}, 'secs': 12, 'peak_mb': 900}
    nav = pd.DataFrame({'date': ['2026-12-01', '2026-12-02', '2026-12-03'], 'nav': [100.0, 101.5, 102.25]})
    return res, copy.deepcopy(res), nav, nav.copy()


R = []
def check(name, cond):
    R.append((name, bool(cond))); print(('通過 ' if cond else '失敗 ') + name)


res, ref, a, b = fake()
f, ok, note = D.judge(res, ref, a, b)
check('1 全部正確 → PASS，trades＝381、trades_all＝389、full＝34.46', ok and f['trades'] == 381 and f['trades_all'] == 389 and f['official_full_cagr'] == 34.46)

res, ref, a, b = fake(); res['strats']['E0|W10_70']['std']['n_trades_closed'] = 380
f, ok, note = D.judge(res, ref, a, b)
check('2 n_trades_closed＝380、acceptance.target 仍 381 → FAIL，備註寫期望 381 實際 380', (not ok) and any('期望 381，實際 380' in n for n in note) and f['trades'] == 380)

res, ref, a, b = fake(); del res['strats']['E0|W10_70']['std']['n_trades_closed']
f, ok, note = D.judge(res, ref, a, b)
check('3 缺 std.n_trades_closed → FAIL，備註寫缺鍵', (not ok) and any('缺鍵' in n and 'n_trades_closed' in n for n in note))

res, ref, a, b = fake(); res['strats']['E0|W10_70']['std']['cagr_full'] = 0.3440
f, ok, note = D.judge(res, ref, a, b)
check('4 全期年化 34.40% → FAIL，備註寫期望 34.46 實際 34.40', (not ok) and any('期望 34.46，實際 34.40' in n for n in note))

res, ref, a, b = fake(); res['N'] = 2150
f, ok, note = D.judge(res, ref, a, b)
check('5 只有 N 不同 → PASS，備註照舊', ok and any('只有 N 不同' in n for n in note))

res, ref, a, b = fake(); b.loc[1, 'nav'] += 0.01
f, ok, note = D.judge(res, ref, a, b)
check('6 淨值其中一天差 0.01 → FAIL', (not ok) and f['nav_diff_max'] > 0)

res, ref, a, b = fake(); res['strats']['E0|W10_70']['std']['n_trades_closed'] = 381.0
f, ok, note = D.judge(res, ref, a, b)
check('7 n_trades_closed 是 381.0（不是整數）→ FAIL', not ok)

res, ref, a, b = fake(); del res['strats']
f, ok, note = D.judge(res, ref, a, b)
check('8 整個 strats 不見 → FAIL、不當掉', not ok and any('缺鍵' in n for n in note))

res, ref, a, b = fake(); b.loc[1, 'nav'] = float('nan')
f, ok, note = D.judge(res, ref, a, b)
check('10 新淨值有一天是空值 → FAIL（v1 會跳過而判 PASS）', (not ok) and any('空值位置不同' in n for n in note))

res, ref, a, b = fake(); b.loc[2, 'date'] = '2026-12-04'
f, ok, note = D.judge(res, ref, a, b)
check('11 日期欄有一列不同 → FAIL', (not ok) and any('非數字欄 date' in n for n in note))

res, ref, a, b = fake(); a = a[['date']]; b = b[['date']]
f, ok, note = D.judge(res, ref, a, b)
check('12 沒有數字欄 → FAIL', (not ok) and any('沒有數字欄' in n for n in note))

with tempfile.TemporaryDirectory() as td:
    log = Path(td) / 'log.csv'
    old = ('date,official_2019_cagr,trades,nav_diff_max,paths_median,site_total_ok,exright_ok,last_day,result,note\r\n'
           '2026-12-24,48.86,381,0.0,46.42,1,,2026-12-23,PASS,"12s 舊列 CRLF"\r\n'
           '2026-12-25,48.86,381,0.0,46.42,1,,2026-12-24,PASS,"69s 舊列"\r\n').encode('utf-8')
    log.write_bytes(old)
    row = {k: '' for k in D.FIELDS}; row.update(date='2026-12-26', result='PASS', trades=381, trades_all=389, official_full_cagr=34.46)
    D.append_log(log, row)
    raw = log.read_bytes()
    old_rest = old[old.index(b'\n') + 1:]
    rows = list(csv.DictReader(open(log, encoding='utf-8', newline='')))
    check('9 舊表頭 → 只換第一行；舊列位元組不變（含 CRLF）；新列欄位對齊',
          raw.split(b'\r\n', 1)[0] == ','.join(D.FIELDS).encode() and raw[len(','.join(D.FIELDS)) + 2:].startswith(old_rest)
          and len(rows) == 3 and rows[0]['note'] == '12s 舊列 CRLF' and rows[2]['trades_all'] == '389' and rows[2]['official_full_cagr'] == '34.46')
    D.append_log(log, row)
    check('9b 表頭已是新的 → 不再改寫，只附加', log.read_bytes().startswith(raw) and len(list(csv.DictReader(open(log, encoding='utf-8', newline='')))) == 4)

n_ok = sum(ok for _, ok in R)
print('%d／%d 通過' % (n_ok, len(R)))
sys.exit(0 if n_ok == len(R) else 1)
