#!/usr/bin/env python3
"""check_health_fields.py 的測試（假資料，只寫暫存資料夾）。用法：python3 -I -B test_check_health_fields.py"""
import json, os, sys, tempfile, subprocess, copy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import check_health_fields as C

H = 'a' * 64
GOOD = {'線代號': 'C4-D', '最後成功時間': '2026-12-28T07:05:00+08:00', 'MANIFEST 鏈頭': H, '前綴檢查結果': '未實作',
        '檔名': ['forward/inputs/2026-12-26/MANIFEST.json'], 'sha256': [H], '成功或失敗': '成功'}
R = []
def check(n, c): R.append(bool(c)); print(('通過 ' if c else '失敗 ') + n)

def run(obj, name='C4-D.json', raw=None):
    d = tempfile.mkdtemp(); p = os.path.join(d, name)
    open(p, 'w', encoding='utf-8').write(raw if raw is not None else json.dumps(obj, ensure_ascii=False))
    return C.check_file(p)

check('1 七欄齊全、格式正確 → 通過', run(GOOD) == [])
o = copy.deepcopy(GOOD); o['備註'] = 'x'
e = run(o); check('2 多一欄（備註）→ 整份退回，不印欄名', e and '多出 1 個欄位' in e[0] and '備註' not in ''.join(e))
o = copy.deepcopy(GOOD); o['淨值'] = 1.23
e = run(o); check('3 多一欄（淨值）→ 退回，不印欄名也不印值', e and '多出 1 個欄位' in e[0] and '1.23' not in ''.join(e) and '淨值' not in ''.join(e))
o = copy.deepcopy(GOOD); del o['sha256']
check('4 少一欄 → 退回', any('缺欄位' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['成功或失敗'] = '部分成功'
check('5 結束狀態不是成功／失敗 → 退回', any('成功或失敗' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['成功或失敗'] = 0
check('6 結束狀態寫數字 0 → 退回', any('成功或失敗' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['前綴檢查結果'] = 'ok'
check('7 前綴檢查結果不在三選一 → 退回', any('前綴檢查結果' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['檔名'] = ['forward/nav_daily.csv']
check('8 檔名含 nav（淨值檔）→ 退回', any('淨值、判定或帳戶' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['檔名'] = ['fwd_judge_out.json']
check('9 檔名含 judge（判定檔）→ 退回', any('淨值、判定或帳戶' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['sha256'] = [H, H]
check('10 檔名與 sha256 個數不同 → 退回', any('個數不同' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['sha256'] = ['ABC']
check('11 sha256 格式錯 → 退回', any('sha256' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['MANIFEST 鏈頭'] = 'a' * 12
check('12 MANIFEST 鏈頭只寫 12 碼 → 退回', any('MANIFEST 鏈頭' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['最後成功時間'] = '2026-12-28 07:05'
check('13 時間沒有時區 → 退回', any('最後成功時間' in x for x in run(o)))
check('14 檔名和線代號不符 → 退回', any('檔名和線代號不符' in x for x in run(GOOD, name='S158.json')))
o = copy.deepcopy(GOOD); o['線代號'] = 'X-99'
check('15 線代號不在規格第五節 → 退回', any('線代號' in x for x in run(o, name='X-99.json')))
check('16 不是 JSON → 退回、不當掉', any('不是 JSON' in x for x in run(None, raw='{bad')))
check('17 同一鍵出現兩次 → 退回，不印鍵名', any(x == '有重複的鍵（鍵名不印出）' for x in run(None, raw=json.dumps(GOOD, ensure_ascii=False)[:-1] + ', "成功或失敗": "成功"}')))
o = copy.deepcopy(GOOD); o['最後成功時間'] = None
check('18 寫成功卻沒有最後成功時間 → 退回', any('null' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['成功或失敗'] = '失敗'; o['最後成功時間'] = None; o['MANIFEST 鏈頭'] = None; o['檔名'] = []; o['sha256'] = []
check('19 失敗、從未成功、沒有產出 → 通過（格式合法）', run(o) == [])
d = tempfile.mkdtemp(); json.dump(GOOD, open(os.path.join(d, 'C4-D.json'), 'w', encoding='utf-8'), ensure_ascii=False)
r = subprocess.run([sys.executable, '-I', '-B', os.path.join(HERE, 'check_health_fields.py'), d], capture_output=True, text=True)
check('20 命令列：資料夾全通過 → 結束碼 0', r.returncode == 0)
o = copy.deepcopy(GOOD); o['報酬'] = 0.5; json.dump(o, open(os.path.join(d, 'C4-D.json'), 'w', encoding='utf-8'), ensure_ascii=False)
r = subprocess.run([sys.executable, '-I', '-B', os.path.join(HERE, 'check_health_fields.py'), d], capture_output=True, text=True)
check('21 命令列：任一份退回 → 結束碼 1、輸出不含值 0.5', r.returncode == 1 and '0.5' not in r.stdout)
# ---- r2（稽核部 MON_FWD_HEALTH_PREP_REVIEW 第一節）新增 ----
for i, bad in enumerate(['equity_1.0523.csv', '本月賺 5.2%', '績效.csv', 'trades.csv', '../../x', '/abs/inputs/a.csv',
                         'forward/inputs/../nav.csv', 'notes_5.2pct.txt', 'forward/x.csv', 'inputs.csv', 'MANIFEST 5.2%.json']):
    o = copy.deepcopy(GOOD); o['檔名'] = [bad]
    check('22.%d 不該過的檔名「%s」→ 退回' % (i + 1, bad), any('允許清單' in x or '淨值、判定或帳戶' in x for x in run(o)))
for i, ok_ in enumerate(['forward/inputs/2026-12-26/MANIFEST.json', 'MANIFEST_D.csv', 'forward/inputs/2026-12-26/disp_twse.csv', 'SHA256SUMS']):
    o = copy.deepcopy(GOOD); o['檔名'] = [ok_]
    check('23.%d 該過的檔名「%s」→ 通過' % (i + 1, ok_), run(o) == [])
o = copy.deepcopy(GOOD); o['sha256'] = [H + '\n']
check('24 雜湊末尾多一個換行 → 退回', any('sha256' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['MANIFEST 鏈頭'] = H + '\n'
check('25 鏈頭末尾多一個換行 → 退回', any('MANIFEST 鏈頭' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['最後成功時間'] = '2026-99-99T99:99+08:00'
check('26 不存在的日期時間 2026-99-99T99:99 → 退回', any('最後成功時間' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['最後成功時間'] = '2026-12-28T07:05:00+08:00\n'
check('27 時間末尾多一個換行 → 退回', any('最後成功時間' in x for x in run(o)))
o = copy.deepcopy(GOOD); o['報酬5.2%'] = 1
e = run(o); check('28 多出欄名「報酬5.2%」→ 退回且不印欄名', e and '5.2' not in ''.join(e) and '報酬' not in ''.join(e))
d = tempfile.mkdtemp(); json.dump(GOOD, open(os.path.join(d, 'C4-D.json'), 'w', encoding='utf-8'), ensure_ascii=False)
open(os.path.join(d, 'note.txt'), 'w').write('x')
r = subprocess.run([sys.executable, '-I', '-B', os.path.join(HERE, 'check_health_fields.py'), d], capture_output=True, text=True)
check('29 資料夾裡有 .json 以外的檔 → 列為退回、結束碼 1', r.returncode == 1 and '不是 .json' in r.stdout)
print('%d／%d 通過' % (sum(R), len(R))); sys.exit(0 if all(R) else 1)
