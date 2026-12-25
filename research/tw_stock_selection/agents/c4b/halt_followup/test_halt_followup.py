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
H.append(dict(written_utc='x', exec_month='2027-01', x='2027-01-05', check_date_taipei='2027-01-06', upstream_head='h', market_has_data='否',
              e50_row_present='否', e50_row_sha256='', conclusion='資料未到', note=''), o2)
check('15 x 最後一列是資料未到 → 01-07 仍 DUE 2027-01-05', H.due('2027-01-07', o2) == ('DUE', '2027-01-05'))
H.append(dict(written_utc='x', exec_month='2027-01', x='2027-01-05', check_date_taipei='2027-01-07', upstream_head='h', market_has_data='是',
              e50_row_present='是', e50_row_sha256='a' * 64, conclusion='確認未停牌', note=''), o2)
check('16 補到確認未停牌之後 → 01-08 not due', H.due('2027-01-08', o2)[0] == 'not due')
# ---- r2：稽核部必改 3 處、建議 2 項、D-424 ③ 示警 ----
import subprocess, shutil
def mkrepo(files):
    """在暫存區造一個只有 data/universe/daily/<日>.csv 的 git 倉庫。"""
    r = tempfile.mkdtemp(); os.makedirs(os.path.join(r, 'data/universe/daily'))
    for name, text in files.items():
        open(os.path.join(r, 'data/universe/daily', name), 'w', encoding='utf-8').write(text)
    env = dict(os.environ, GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@t', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@t')
    for c in (['init', '-q'], ['add', '-A'], ['commit', '-q', '-m', 't']):
        subprocess.run(['git', '-C', r] + c, check=True, env=env, capture_output=True)
    return r
HDR = 'key,date,stock_id,name,market,open,high,low,close,volume,amount\n'
def day(d, n_twse=600, n_tpex=300, e50_vol='1000'):
    rows = [HDR]
    for i in range(n_twse): rows.append('%s_%04d,%s,%04d,x,twse,1,1,1,1,10,10\n' % (d, 1100 + i, d, 1100 + i))
    for i in range(n_tpex): rows.append('%s_%04d,%s,%04d,x,tpex,1,1,1,1,10,10\n' % (d, 5000 + i, d, 5000 + i))
    if e50_vol is not None: rows.append('%s_0050,%s,0050,x,twse,1,1,1,1,%s,10\n' % (d, d, e50_vol))
    return ''.join(rows)
fr = mkrepo({'2027-01-05.csv': day('2027-01-05', n_twse=0, e50_vol=None),          # 只有上櫃先到
             '2027-02-11.csv': day('2027-02-11', e50_vol='0'),                     # 0050 成交量 0
             '2027-03-03.csv': day('2027-03-03', e50_vol=''),                      # 0050 成交量空白
             '2027-04-02.csv': day('2027-04-02'),                                   # 正常
             '2027-05-04.csv': day('2027-05-04', n_twse=499, e50_vol='1000')})     # 上市 499＋0050＝500 列（邊界）
d3 = tempfile.mkdtemp(); o3 = os.path.join(d3, 'HALT_FOLLOWUP.csv')
check('17 只有上櫃資料先到（上市 0 列）→ 資料未到，不誤報疑似停牌', H.main(['--repo', fr, '--x', '2027-01-05', '--check-date', '2027-01-06', '--out', o3]) == 3)
check('18 0050 有列但成交量 0 → 疑似停牌', H.main(['--repo', fr, '--x', '2027-02-11', '--check-date', '2027-02-12', '--out', o3]) == 10)
check('19 0050 有列但成交量空白 → 疑似停牌', H.main(['--repo', fr, '--x', '2027-03-03', '--check-date', '2027-03-04', '--out', o3]) == 10)
check('20 正常（上市 600 列、0050 有量）→ 確認未停牌', H.main(['--repo', fr, '--x', '2027-04-02', '--check-date', '2027-04-06', '--out', o3]) == 0)
check('21 上市剛好 500 列（含 0050）→ 算有資料、確認未停牌', H.main(['--repo', fr, '--x', '2027-05-04', '--check-date', '2027-05-05', '--out', o3]) == 0)
rows3 = list(csv.DictReader(open(o3, encoding='utf-8')))
check('22 成交量 0／空白那兩列：0050 有列＝是、結論疑似停牌、檔內不寫成交量', [r['conclusion'] for r in rows3[1:3]] == ['疑似停牌', '疑似停牌'] and all(r['e50_row_present'] == '是' for r in rows3[1:3]))
# 漏跑一天後仍到期
d4 = tempfile.mkdtemp(); o4 = os.path.join(d4, 'HALT_FOLLOWUP.csv')
check('23 01-06 沒跑，01-07 仍 DUE 2027-01-05', H.due('2027-01-07', o4) == ('DUE', '2027-01-05'))
check('24 什麼都沒補，02-12 仍從最早的 01-05 開始', H.due('2027-02-12', o4) == ('DUE', '2027-01-05'))
H.append(dict(written_utc='x', exec_month='2027-01', x='2027-01-05', check_date_taipei='2027-01-07', upstream_head='h', market_has_data='是',
              e50_row_present='否', e50_row_sha256='', conclusion='疑似停牌', note=''), o4)
check('25 01-05 有最終結論（疑似停牌）後，02-12 → DUE 2027-02-11', H.due('2027-02-12', o4) == ('DUE', '2027-02-11'))
check('26 02-11 當天 → not due（要晚於 x）', H.due('2027-02-11', o4)[0] == 'not due')
# 連續 3 次資料未到示警
d5 = tempfile.mkdtemp(); o5 = os.path.join(d5, 'HALT_FOLLOWUP.csv')
rcs = [H.main(['--repo', fr, '--x', '2027-01-05', '--check-date', c, '--out', o5]) for c in ('2027-01-06', '2027-01-07', '2027-01-08')]
check('27 同一 x 第 1、2 次資料未到 → 3；第 3 次 → 4（示警）', rcs == [3, 3, 4])
# 建議：x 須是第 2 個交易日；追加前核 .sha256
check('28 x 不是該月第 2 個交易日（01-04）→ 拒寫', H.main(['--repo', fr, '--x', '2027-01-04', '--check-date', '2027-01-05', '--out', o5]) == 1)
open(o5, 'a', encoding='utf-8').write('tampered\n')
check('29 補記檔被改過、與 .sha256 不符 → 拒寫', H.main(['--repo', fr, '--x', '2027-04-02', '--check-date', '2027-04-06', '--out', o5]) == 1)
print('%d／%d 通過' % (sum(R), len(R))); sys.exit(0 if all(R) else 1)
