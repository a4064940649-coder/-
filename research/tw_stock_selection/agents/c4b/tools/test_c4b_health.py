#!/usr/bin/env python3
"""c4b_health.py 的測試（合成檔、暫存目錄；不執行已核准工具、不讀任何正式輸入、不寫正式健康檔）。
python3 -I -B agents/c4b/tools/test_c4b_health.py"""
import datetime, json, os, sys, tempfile, hashlib, ast

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import c4b_health as CH          # noqa: E402

OK = []


def check(name, cond):
    OK.append(bool(cond)); print('PASS' if cond else 'FAIL', name)


tmp = tempfile.mkdtemp()
# MANIFEST 必須在 research/tw_stock_selection 之內：在 repo 外的暫存目錄造假 ROOT
CH.ROOT = tmp
os.makedirs(os.path.join(tmp, 'fake_inputs'), exist_ok=True)
man = os.path.join(tmp, 'fake_inputs', 'MANIFEST_D.json'); open(man, 'w').write('{"x": 1}\n')
out = os.path.join(tmp, 'HEALTH', 'C4-B.json')
now = datetime.datetime(2027, 1, 5, 14, 0, 0, tzinfo=CH.TZ)
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
chk = CH.load_checker()

# 1 成功：七個欄位、check_health_fields 通過、鏈頭＝MANIFEST sha、檔名與 sha 對應
calls = []
rc = CH.main(['--manifest', man, '--dry', '--out', out], now=now)
o = json.load(open(out, encoding='utf-8'))
check('乾跑成功：結束碼 0、七個欄位、自驗通過', rc == 0 and list(o) == list(chk.FIELDS) and chk.check_file(out) == [])
check('MANIFEST 鏈頭＝MANIFEST 檔 sha256；只列 MANIFEST 一個檔（相對路徑）', o['MANIFEST 鏈頭'] == sha(man) and o['sha256'] == [sha(man)] and o['檔名'] == ['fake_inputs/MANIFEST_D.json'])
check('成功時最後成功時間＝本次時間（台北含時區）', o['最後成功時間'] == '2027-01-05T14:00:00+08:00' and o['成功或失敗'] == '成功' and o['前綴檢查結果'] == '未實作')

# 2 子程序失敗（結束碼 2、3、1）→ 失敗；最後成功時間沿用舊檔
for code in (2, 3, 1):
    # 正式模式不得改 --out，所以測試直接呼叫 build＋write_checked（與 main 相同路徑）
    obj = CH.build(code, man, CH.previous_success(out), now + datetime.timedelta(days=30))
    check(f'結束碼 {code} → 失敗，最後成功時間沿用舊值', obj['成功或失敗'] == '失敗' and obj['最後成功時間'] == '2027-01-05T14:00:00+08:00'
          and CH.write_checked(obj, out, chk))

# 3 MANIFEST 讀不到 → 失敗、鏈頭 null，仍可通過欄位檢查
obj = CH.build(0, os.path.join(tmp, 'MANIFEST_missing.json'), None, now)
check('MANIFEST 讀不到 → 失敗、鏈頭 null、自驗通過', obj['成功或失敗'] == '失敗' and obj['MANIFEST 鏈頭'] is None and chk.check_obj(obj, out) == [])

# 4 多一欄 → 自驗不通過，不寫
bad = dict(CH.build(0, man, None, now)); bad['備註'] = 'x'
before = open(out, encoding='utf-8').read()
check('多一欄 → 不寫、原檔不變', CH.write_checked(bad, out, chk) is False and open(out, encoding='utf-8').read() == before)

# 5 正式模式：用注入的 runner 模擬子程序，只回傳結束碼；不得自訂 --out
seen = []
def fake_runner(cmd):
    seen.append(list(cmd)); return 0
orig = CH.HEALTH_DIR
CH.HEALTH_DIR = os.path.join(tmp, 'HEALTH_FORMAL')
rc = CH.main(['--manifest', man, '--', 'echo', 'hi'], now=now, runner=fake_runner)
check('正式模式：指令原樣交給子程序、寫 HEALTH/C4-B.json', rc == 0 and seen == [['echo', 'hi']] and os.path.exists(os.path.join(CH.HEALTH_DIR, 'C4-B.json')))
seen.clear()
rc = CH.main(['--manifest', man, '--', 'false'], now=now, runner=lambda c: 3)
check('正式模式：子程序結束碼原樣回傳（3）、健康檔寫失敗', rc == 3 and json.load(open(os.path.join(CH.HEALTH_DIR, 'C4-B.json'), encoding='utf-8'))['成功或失敗'] == '失敗')
check('正式模式不得指定 --out；缺 -- 或缺指令 → 結束碼 5',
      CH.main(['--manifest', man, '--out', out, '--', 'x'], runner=fake_runner) == 5 and CH.main(['--manifest', man]) == 5
      and CH.main(['--manifest', man, '--'], runner=fake_runner) == 5)
other = os.path.join(tmp, 'fake_inputs', 'calendar.csv'); open(other, 'w').write('d\n')
check('MANIFEST 檔名不以 MANIFEST 開頭或在 ROOT 外 → 結束碼 5、不執行子程序',
      CH.main(['--manifest', other, '--', 'x'], runner=fake_runner) == 5 and CH.main(['--manifest', '/etc/hostname', '--', 'x'], runner=fake_runner) == 5 and seen == [])
CH.HEALTH_DIR = orig

# 6 靜態檢查：不 import 已核准工具、不擷取子程序輸出
src = open(os.path.join(HERE, 'c4b_health.py'), encoding='utf-8').read()
tree = ast.parse(src)
mods = {n.names[0].name for n in ast.walk(tree) if isinstance(n, ast.Import)} | {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
check('不 import c4b_signal、c4b_t1、pandas、benchlib', not ({'c4b_signal', 'c4b_t1', 'pandas', 'benchlib'} & mods))
check('subprocess.run 不帶 capture_output／stdout／stderr 參數', 'capture_output' not in src and 'stdout=' not in src and 'stderr=subprocess' not in src)
check('預設健康檔位置在 research/tw_stock_selection/governance/forward_health/HEALTH/C4-B.json',
      orig.replace(os.sep, '/').endswith('research/tw_stock_selection/governance/forward_health/HEALTH'))

n_fail = OK.count(False)
print(f'{len(OK) - n_fail}/{len(OK)} passed')
sys.exit(1 if n_fail else 0)
