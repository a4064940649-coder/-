#!/usr/bin/env python3
"""halt_followup.py 測試。已知停牌測例：0050 於 2025-06-11～06-17（5 個交易日）因分割停止交易，上游日成交那幾天沒有 0050 列。
讀封存 clone raw/jb7k6295r7-bot_tw-stock-data（GIT_NO_LAZY_FETCH，只讀）；輸出只寫暫存資料夾。用法：python3 -I -B test_halt_followup.py"""
import csv, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import halt_followup as H
REPO = os.path.abspath(os.path.join(HERE, '..', '..', '..', 'raw', 'jb7k6295r7-bot_tw-stock-data'))
R = []
def check(n, c): R.append(bool(c)); print(('通過 ' if c else '失敗 ') + n)

d = tempfile.mkdtemp(); out = os.path.join(d, 'HALT_FOLLOWUP.csv')
for x in ('2025-06-11', '2025-06-12', '2025-06-13', '2025-06-16', '2025-06-17'):
    rc = H.main(['--repo', REPO, '--x', x, '--check-date', '2025-06-18', '--out', out])
    check('1 %s 已知停牌 → 疑似停牌（結束碼 10）' % x, rc == 10)
for x in ('2025-06-10', '2025-06-18'):
    rc = H.main(['--repo', REPO, '--x', x, '--check-date', '2025-06-19', '--out', out])
    check('2 %s 停牌前後 → 確認未停牌（結束碼 0）' % x, rc == 0)
rc = H.main(['--repo', REPO, '--x', '2025-06-21', '--check-date', '2025-06-23', '--out', out])
check('3 沒有日成交檔的日子（週六）→ 資料未到（結束碼 3）', rc == 3)
rows = list(csv.DictReader(open(out, encoding='utf-8')))
check('4 補記檔欄名照規定、共 8 列', list(rows[0].keys()) == H.FIELDS and len(rows) == 8)
check('5 停牌列：市場有資料＝是、0050 有列＝否、sha 空白', all(r['market_has_data'] == '是' and r['e50_row_present'] == '否' and r['e50_row_sha256'] == '' for r in rows[:5]))
check('6 未停牌列：0050 有列＝是、sha 是 64 碼', all(r['e50_row_present'] == '是' and len(r['e50_row_sha256']) == 64 for r in rows[5:7]))
txt = open(out, encoding='utf-8').read()
check('7 補記檔不含價格或成交量（不含 2025-06-10 那列的收盤 188.65、成交量 31483080）', '188.65' not in txt and '31483080' not in txt)
h = open(out + '.sha256', encoding='utf-8').read().split()[0]
import hashlib
check('8 .sha256 與檔案相符', h == hashlib.sha256(open(out, 'rb').read()).hexdigest())
before = open(out, 'rb').read()
H.main(['--repo', REPO, '--x', '2025-06-10', '--check-date', '2025-06-20', '--out', out])
check('9 只追加：舊內容逐位元組保留', open(out, 'rb').read().startswith(before))
check('10 check-date 不晚於 x → 輸入錯誤（結束碼 1）', H.main(['--repo', REPO, '--x', '2025-06-10', '--check-date', '2025-06-10', '--out', out]) == 1)
check('11 note 含數字 → 輸入錯誤', H.main(['--repo', REPO, '--x', '2025-06-10', '--check-date', '2025-06-11', '--note', '報告 1 次', '--out', out]) == 1)
# 到期判斷（用 2027 日曆）
d2 = tempfile.mkdtemp(); o2 = os.path.join(d2, 'HALT_FOLLOWUP.csv')
check('12 01-05 是執行日 → not due', H.due('2027-01-05', o2)[0] == 'not due')
check('13 01-06 是執行日次一交易日 → DUE 2027-01-05', H.due('2027-01-06', o2) == ('DUE', '2027-01-05'))
check('14 02-12 是 2 月執行日（02-11）次一交易日 → DUE 2027-02-11', H.due('2027-02-12', o2) == ('DUE', '2027-02-11'))
H.append(dict(written_utc='x', exec_month='2027-01', x='2027-01-05', check_date_taipei='2027-01-06', upstream_head='h', market_has_data='否',
              e50_row_present='否', e50_row_sha256='', conclusion='資料未到', note=''), o2)
check('15 x 最後一列是資料未到 → 01-07 仍 DUE 2027-01-05', H.due('2027-01-07', o2) == ('DUE', '2027-01-05'))
H.append(dict(written_utc='x', exec_month='2027-01', x='2027-01-05', check_date_taipei='2027-01-07', upstream_head='h', market_has_data='是',
              e50_row_present='是', e50_row_sha256='a' * 64, conclusion='確認未停牌', note=''), o2)
check('16 補到確認未停牌之後 → 01-08 not due', H.due('2027-01-08', o2)[0] == 'not due')
print('%d／%d 通過' % (sum(R), len(R))); sys.exit(0 if all(R) else 1)
