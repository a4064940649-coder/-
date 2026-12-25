#!/usr/bin/env python3
"""c4b_health.py r2 的測試（合成檔、暫存目錄；不執行已核准工具、不讀任何正式輸入、不寫正式健康檔）。
python3 -I -B agents/c4b/tools/test_c4b_health.py"""
import ast, datetime, hashlib, json, os, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4b_health as CH          # noqa: E402

OK = []


def check(name, cond):
    OK.append(bool(cond)); print('PASS' if cond else 'FAIL', name)


tmp = tempfile.mkdtemp()
REAL_ROOT, REAL_HEALTH = CH.ROOT, CH.HEALTH_DIR
CH.HEALTH_DIR = os.path.join(tmp, 'HEALTH_FORMAL')                       # 正式模式測試也不寫正式健康檔
os.makedirs(os.path.join(REAL_ROOT, '.'), exist_ok=True)
now = datetime.datetime(2027, 1, 5, 14, 0, 0, tzinfo=CH.TZ)
chk = CH.load_checker()
formal = lambda: os.path.join(CH.HEALTH_DIR, 'C4-B.json')
GOOD = ['--through', '2027-01', '--calendar', 'cal.txt', '--t3', 'fixed', '--as-of', '2027-01-05']
calls = []


def runner(code):
    def r(cmd):
        calls.append(list(cmd)); return code
    return r


# 1 正式：組出的指令固定是 c4b_signal.py ＋ 原樣參數；不給 --manifest、結束碼 0 → 成功
rc = CH.main(['--'] + GOOD, now=now, runner=runner(0))
o = json.load(open(formal(), encoding='utf-8'))
check('不給 --manifest、結束碼 0 → 成功；鏈頭 null、檔名與 sha256 空陣列；自驗通過',
      rc == 0 and o['成功或失敗'] == '成功' and o['MANIFEST 鏈頭'] is None and o['檔名'] == [] and o['sha256'] == [] and chk.check_file(formal()) == [])
check('指令由程式自己組：python -I -B c4b_signal.py ＋ 原樣參數',
      calls[-1][1:4] == ['-I', '-B', CH.SIGNAL] and calls[-1][4:] == GOOD and os.path.basename(calls[-1][3]) == 'c4b_signal.py')

# 2 子程序非 0 → 失敗、沿用最後成功時間、結束碼原樣
rc = CH.main(['--'] + GOOD, now=now + datetime.timedelta(days=20), runner=runner(3))
o = json.load(open(formal(), encoding='utf-8'))
check('結束碼 3 → 失敗、最後成功時間沿用、回傳 3', rc == 3 and o['成功或失敗'] == '失敗' and o['最後成功時間'] == '2027-01-05T14:00:00+08:00')

# 3 拒跑：不相干指令、--dry、--dr、c4b_t1.py、旗標=值、缺必給、重複、值以 - 開頭
n0 = len(calls)
bad_cases = {
    '不相干的指令': ['--', 'echo', 'hi'],
    '--dry': ['--'] + GOOD + ['--dry', 'x'],
    '--dr（縮寫）': ['--'] + GOOD + ['--dr', 'x'],
    'c4b_t1.py': ['--', 'agents/c4b/tools/c4b_t1.py'] + GOOD,
    '旗標=值': ['--', '--through=2027-01', '--calendar', 'c', '--t3', 'fixed'],
    '缺 --t3': ['--', '--through', '2027-01', '--calendar', 'c'],
    '--through 兩次': ['--'] + GOOD + ['--through', '2027-02'],
    '值以 - 開頭': ['--', '--through', '2027-01', '--calendar', '--dry', '--t3', 'fixed'],
    '--ledger（不在清單）': ['--'] + GOOD + ['--ledger', 'x.csv'],
    '缺 --': GOOD,
}
bad_cases['--through 早於台北當月（2026-12 於 2027-01-05）'] = ['--', '--through', '2026-12', '--calendar', 'c', '--t3', 'fixed']
bad_cases['--through 格式不符'] = ['--', '--through', '2027-1', '--calendar', 'c', '--t3', 'fixed']
res = {k: CH.main(v, now=now, runner=runner(0)) for k, v in bad_cases.items()}
check('拒跑（結束碼 5、不執行子程序）：' + '、'.join(bad_cases), all(v == 5 for v in res.values()) and len(calls) == n0)

rc_feb = CH.main(['--', '--through', '2027-02', '--calendar', 'c', '--t3', 'fixed'], now=datetime.datetime(2027, 2, 3, 9, 0, tzinfo=CH.TZ), runner=runner(0))
rc_jan_in_feb = CH.main(['--', '--through', '2027-01', '--calendar', 'c', '--t3', 'fixed'], now=datetime.datetime(2027, 2, 3, 9, 0, tzinfo=CH.TZ), runner=runner(0))
check('--through＝當月可跑；2 月仍給 2027-01 → 拒跑', rc_feb == 0 and rc_jan_in_feb == 5)
n0 = len(calls)

# 4 程式雜湊不符 → 拒跑
fake = os.path.join(tmp, 'c4b_signal.py'); open(fake, 'w').write('# 不是核准版\n')
orig_sig = CH.SIGNAL; CH.SIGNAL = fake
check('c4b_signal.py 雜湊與 CODE_C4B.sha256 不符 → 拒跑、不執行', CH.main(['--'] + GOOD, runner=runner(0)) == 5 and len(calls) == n0)
CH.SIGNAL = orig_sig
check('現行 c4b_signal.py 與 CODE_C4B.sha256 相符', CH.sha256_file(CH.SIGNAL) == CH.approved_signal_sha())

# 5 --manifest：有給讀得到 → 列一檔；有給讀不到 → 失敗且回傳 6；不在 ROOT 內或檔名不對 → 拒跑
CH.ROOT = tmp
os.makedirs(os.path.join(tmp, 'x'), exist_ok=True)
man = os.path.join(tmp, 'x', 'MANIFEST_D.json'); open(man, 'w').write('{}\n')
rc = CH.main(['--manifest', man, '--'] + GOOD, now=now, runner=runner(0))
o = json.load(open(formal(), encoding='utf-8'))
check('有給 MANIFEST → 鏈頭＝其 sha256、只列它一檔、成功', rc == 0 and o['MANIFEST 鏈頭'] == hashlib.sha256(b'{}\n').hexdigest() and o['檔名'] == ['x/MANIFEST_D.json'])
rc = CH.main(['--manifest', os.path.join(tmp, 'x', 'MANIFEST_gone.json'), '--'] + GOOD, now=now, runner=runner(0))
o = json.load(open(formal(), encoding='utf-8'))
check('有給 MANIFEST 但讀不到 → 失敗、回傳 6（非 0）', rc == 6 and o['成功或失敗'] == '失敗' and o['MANIFEST 鏈頭'] is None)
other = os.path.join(tmp, 'x', 'calendar.csv'); open(other, 'w').write('d\n')
n1 = len(calls)
check('MANIFEST 檔名不以 MANIFEST 開頭或在 ROOT 外 → 拒跑、不執行',
      CH.main(['--manifest', other, '--'] + GOOD, runner=runner(0)) == 5 and CH.main(['--manifest', '/etc/hostname', '--'] + GOOD, runner=runner(0)) == 5 and len(calls) == n1)
CH.ROOT = REAL_ROOT

# 6 乾跑：只准寫到系統暫存目錄、不在 repo 內；正式不得給 --out
dout = os.path.join(tmp, 'DRY', 'C4-B.json')
check('乾跑寫到系統暫存目錄 → 成功、自驗通過、不執行子程序',
      CH.main(['--dry', '--out', dout], now=now, runner=runner(0)) == 0 and chk.check_file(dout) == [] and len(calls) == n1)
check('乾跑 --out 指向 repo 內（含正式健康檔位置）→ 拒跑',
      CH.main(['--dry', '--out', os.path.join(REAL_HEALTH, 'C4-B.json')]) == 5 and CH.main(['--dry', '--out', os.path.join(REAL_ROOT, 'C4-B.json')]) == 5
      and not os.path.exists(os.path.join(REAL_HEALTH, 'C4-B.json')))
check('乾跑缺 --out → 拒跑；正式給 --out → 拒跑',
      CH.main(['--dry']) == 5 and CH.main(['--out', dout, '--'] + GOOD, runner=runner(0)) == 5)

# 7 自驗不通過不寫、不留 .tmp
bad, _ = CH.build(0, None, None, now); bad = dict(bad); bad['備註'] = 'x'
before = open(formal(), encoding='utf-8').read()
check('多一欄 → 不寫、原檔不變、HEALTH 內沒有 .tmp',
      CH.write_checked(bad, formal(), chk) is False and open(formal(), encoding='utf-8').read() == before
      and not [f for f in os.listdir(CH.HEALTH_DIR) if f.endswith('.tmp')])

# 8 靜態檢查
src = open(os.path.join(HERE, 'c4b_health.py'), encoding='utf-8').read()
tree = ast.parse(src)
mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
check('不 import c4b_signal、c4b_t1、pandas、benchlib、argparse', not ({'c4b_signal', 'c4b_t1', 'pandas', 'benchlib', 'argparse'} & mods))
body = src.split('"""', 2)[2]                                       # 去掉檔頭說明
check('程式本體不提 c4b_t1；subprocess 不帶擷取參數', 'c4b_t1' not in body and 'capture_output' not in body and 'stdout=' not in body)
check('預設健康檔位置在 research/tw_stock_selection/governance/forward_health/HEALTH',
      REAL_HEALTH.replace(os.sep, '/').endswith('research/tw_stock_selection/governance/forward_health/HEALTH'))
CH.HEALTH_DIR = REAL_HEALTH

n_fail = OK.count(False)
print(f'{len(OK) - n_fail}/{len(OK)} passed')
sys.exit(1 if n_fail else 0)
