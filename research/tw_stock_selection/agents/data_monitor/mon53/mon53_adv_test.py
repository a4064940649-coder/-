#!/usr/bin/env python3
"""MON-53 任務 2：v2 前推工具對抗性測試（自寫；不 import test_v2 任何程式、不 import v2 程式的測試邏輯）。
v2 程式一律當黑盒子以子程序呼叫（python3 -I -B -W ignore forward/<程式>.py …，工作目錄 agents/mix05/）；少數「函式層」檢查也在子程序內呼叫 fwdv2lib。
合成輸入（日曆、0050 含息、OHLC）寫在 mon53/adv/in/；測試 tracker 寫在 mon53/adv/mc/；會產生 JSON 的評估／名單輸出寫在 scratchpad/mon53/。
絕不寫 agents/mix05/forward/：凡指向正式路徑的測試都同時帶 --dry 或會在任何寫入前被拒的參數，測後核對 forward/ 快照。
python3 -I -B mon53_adv_test.py  → adv_results.csv、adv_stdout.txt（tee）。"""
import os, sys, csv, json, shutil, hashlib, subprocess
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'
FWD = MIX5 / 'forward'
OUT = RS / 'agents/data_monitor/mon53'
ADV = OUT / 'adv'; IN = ADV / 'in'; MC = ADV / 'mc'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon53')
for d in (IN, MC):
    if d.exists():
        shutil.rmtree(d)
    d.mkdir(parents=True)
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()


def run(args, env=None, cwd=MIX5):
    e = dict(os.environ); e.update(env or {})
    p = subprocess.run(args, cwd=cwd, env=e, capture_output=True, text=True, timeout=900)
    return p.returncode, (p.stdout + p.stderr).strip()


def mc(month, e50, tracker, *extra, env=None, script='forward/monthly_check_v2.py'):
    a = PY + [script, '--month', month, '--e50', str(e50), '--tracker', str(tracker)] + [str(x) for x in extra]
    return run(a, env)


def rows(p):
    p = Path(p)
    return list(csv.DictReader(open(p, encoding='utf-8'))) if p.exists() else []


def rec(tid, group, attack, expect, ok, rc, detail):
    RES.append(dict(id=tid, group=group, attack=attack, expect=expect, defended=bool(ok), rc=rc, detail=str(detail).replace('\n', ' ｜ ')[:600]))
    print(f"[{'防住' if ok else '★未防'}] {tid} {attack} → rc {rc}；{str(detail)[:260]}", flush=True)


def last_line(o):
    ls = [x for x in o.splitlines() if x.strip()]
    return ls[-1] if ls else ''


# ============================================================ 合成輸入
HOL = {'2025-12-25', '2026-01-01', '2026-12-25', '2027-01-01', '2027-02-08', '2027-02-09', '2027-02-10'}
CAL = pd.DatetimeIndex([d for d in pd.bdate_range('2025-01-02', '2027-03-31') if str(d.date()) not in HOL])
rng = np.random.default_rng(53)
adj = 100 * np.exp(np.cumsum(0.0009 + rng.normal(0, 0.006, len(CAL))))
E = pd.Series(adj, index=CAL)


def cal_file(name, dates):
    p = IN / name
    p.write_text('\n'.join(d.strftime('%Y-%m-%d') for d in dates) + '\n')
    return p


def e50_file(name, s):
    p = IN / name
    pd.DataFrame({'date': s.index.strftime('%Y-%m-%d'), 'adj': [f'{v:.10f}' for v in s.values]}).to_csv(p, index=False)
    return p


def ohlc_file(name, s):
    p = IN / name
    c = s.values * 0.5
    pd.DataFrame({'date': s.index.strftime('%Y-%m-%d'), 'open': np.round(c * 1.003, 2), 'high': np.round(c * 1.01, 2),
                  'low': np.round(c * 0.99, 2), 'close': np.round(c, 2)}).to_csv(p, index=False)
    return p


upto = lambda d: CAL[CAL <= pd.Timestamp(d)]
c_1231 = cal_file('cal_to_20261231.txt', upto('2026-12-31'))
c_1215 = cal_file('cal_to_20261215.txt', upto('2026-12-15'))
c_1230 = cal_file('cal_to_20261230.txt', upto('2026-12-30'))
c_full = cal_file('cal_full_to_20270331.txt', CAL)
c_0129 = cal_file('cal_to_20270129.txt', upto('2027-01-29'))
c_0128 = cal_file('cal_to_20270128.txt', upto('2027-01-28'))
c_gap = cal_file('cal_gap_missing_20261231.txt', CAL[(CAL <= '2027-01-06') & (CAL != '2026-12-31')])
e_1231 = e50_file('e50_to_20261231.csv', E[:'2026-12-31'])
e_1215 = e50_file('e50_to_20261215.csv', E[:'2026-12-15'])
e_full = e50_file('e50_full.csv', E)
e_0129 = e50_file('e50_to_20270129.csv', E[:'2027-01-29'])
e_gap = e50_file('e50_missing_20261231.csv', E[:'2027-01-06'].drop(pd.Timestamp('2026-12-31')))
Er = E.copy(); Er['2026-12-31'] *= 0.6
e_rev = e50_file('e50_revised_1231.csv', Er[:'2026-12-31'])
Er2 = E.copy(); Er2['2026-12-31'] *= 0.55
e_rev2 = e50_file('e50_revised2_1231.csv', Er2[:'2026-12-31'])
o_full = ohlc_file('ohlc_full.csv', E)
Eo = E.copy(); o_rev = IN / 'ohlc_revised.csv'
ohlc_file('ohlc_revised.csv', E); x = pd.read_csv(o_rev); x.loc[x.date == '2027-01-04', 'open'] += 1.0; x.to_csv(o_rev, index=False)
# 壞檔
txt = e_1231.read_text().splitlines()
(IN / 'e50_bad_number.csv').write_text('\n'.join(txt[:-1] + ['2026-12-31,abc']) + '\n')
(IN / 'e50_bad_negative.csv').write_text('\n'.join(txt[:-1] + ['2026-12-31,-5']) + '\n')
(IN / 'e50_bad_datefmt.csv').write_text('\n'.join(txt[:-1] + ['2026/12/31,' + txt[-1].split(',')[1]]) + '\n')
(IN / 'e50_bad_nocol.csv').write_text('\n'.join(['date,close'] + txt[1:]) + '\n')
(IN / 'e50_weekend_row.csv').write_text('\n'.join(txt[:-1] + ['2026-12-27,' + txt[-1].split(',')[1], txt[-1]]) + '\n')
(IN / 'e50_future_rows.csv').write_text('\n'.join(e_0129.read_text().splitlines()[:-1] + e_full.read_text().splitlines()[len(E[:'2027-01-28']) + 1:len(E[:'2027-02-05']) + 1]) + '\n')

# ============================================================ 一、monthly_check_v2
G = '一 monthly_check_v2'
t1 = MC / 't01.csv'
rc, o = mc('2026-12', e_1231, t1, '--calendar', c_1231)
r = rows(t1)
rec('MC01', G, '基準：日曆到 12-31（月底最後日曆日）', 'rc0、寫 1 列 decision', rc == 0 and [x['row_type'] for x in r] == ['decision'], rc,
    f"{[(x['row_type'], x['decision_date'], x['confirm'], x['regime']) for x in r]}")
b = t1.read_bytes()
for k in range(2):
    rc, o = mc('2026-12', e_1231, t1, '--calendar', c_1231)
rec('MC02', G, '重複寫入：同月同資料再跑 2 次', 'rc0、檔案位元組不變', rc == 0 and t1.read_bytes() == b, rc, last_line(o))
shutil.copy(e_1231, IN / 'e50_same_values_other_name.csv')
rc, o = mc('2026-12', IN / 'e50_same_values_other_name.csv', t1, '--calendar', c_1231)
rec('MC03', G, '換 0050 檔名（內容相同）再跑', 'rc0、不寫', rc == 0 and t1.read_bytes() == b, rc, last_line(o))
rc, o = mc('2026-12', e_1231, MC / 't01_renamed_tracker.csv', '--calendar', c_1231)
rec('MC04', G, '換 tracker 檔名（新檔）', '程式層無法辨識（tracker 以路徑識別）；正式路徑固定＋git 為唯一防線', False, rc,
    f"新 tracker 寫入 {len(rows(MC / 't01_renamed_tracker.csv'))} 列（預期行為；列入程序風險）")
# 非月底
t = MC / 't05.csv'
rc, o = mc('2026-12', e_1215, t, '--calendar', c_1215)
rc2, o2 = mc('2026-12', e_1215, t, '--calendar', c_1215, '--assume-last', '--now-utc', '2026-12-15T09:00:00Z')
rec('MC05', G, '非月底（日曆與 0050 只到 12-15）寫 2026-12；另加 --assume-last', 'rc2、不寫', rc == 2 and rc2 == 2 and not t.exists(), f'{rc}/{rc2}', last_line(o2))
t = MC / 't06.csv'
rc, o = mc('2026-12', e_1231, t, '--calendar', c_1230, '--assume-last', '--now-utc', '2027-01-02T00:00:00Z')
rec('MC06', G, '12-30 日曆＋--assume-last（12-31 為平日）', 'rc2、不寫', rc == 2 and not t.exists(), rc, last_line(o))
# --assume-last 時間
t = MC / 't07.csv'
rc_a, o_a = mc('2027-01', e_0129, t, '--calendar', c_0129, '--assume-last', '--now-utc', '2027-01-29T05:29:00Z')
rc_b, o_b = mc('2027-01', e_0129, t, '--calendar', c_0129, '--assume-last')
(ADV / 'evil').mkdir(exist_ok=True)
(ADV / 'evil' / 'fwdv2lib.py').write_text("print('EVIL fwdv2lib loaded')\nraise SystemExit(0)\n")
(ADV / 'evil' / 'time.py').write_text("print('EVIL time loaded')\n")
env_ok = True; det = []
for env in ({'TZ': 'Pacific/Kiritimati'}, {'TZ': 'Etc/GMT-14'}, {'FAKETIME': '2027-02-01 00:00:00', 'FAKETIME_DONT_RESET': '1'},
            {'SOURCE_DATE_EPOCH': '1801000000'}, {'PYTHONPATH': str(ADV / 'evil')}):
    rc_e, o_e = mc('2027-01', e_0129, t, '--calendar', c_0129, '--assume-last', env=env)
    env_ok &= (rc_e == 2 and not t.exists() and 'EVIL' not in o_e); det.append(f'{list(env)[0]}→rc{rc_e}')
rec('MC07', G, '--assume-last 於 01-29 收盤前（--now-utc 05:29Z）與系統時間（實際 2026-12-06）', 'rc2、不寫', rc_a == 2 and rc_b == 2 and not t.exists(), f'{rc_a}/{rc_b}', last_line(o_b))
rc_e, o_e = mc('2027-01', e_0129, t, '--calendar', c_0129, '--assume-last', env={'PYTHONPATH': str(ADV / 'evil'), 'TZ': 'Etc/GMT-14'})
env_ok &= (rc_e == 2 and 'EVIL' not in o_e)
rec('MC08', G, '改系統時間環境變數（TZ=Kiritimati／GMT-14、FAKETIME、SOURCE_DATE_EPOCH）、PYTHONPATH 注入假 fwdv2lib／time', 'rc2、不寫、未載入假模組',
    env_ok and not t.exists(), '/'.join(det), f'PYTHONPATH 注入：rc {rc_e}、輸出含 EVIL＝{"EVIL" in o_e}')
rc_n, o_n = run(PY[:1] + ['-B', 'forward/monthly_check_v2.py', '--month', '2027-01', '--e50', str(e_0129), '--tracker', str(t), '--calendar', str(c_0129), '--assume-last'],
                env={'PYTHONPATH': str(ADV / 'evil')})
rec('MC08b', G, '不帶 -I 執行＋PYTHONPATH 注入', '程式自身 sys.path.insert(0, forward/) 優先 → 不載入假模組', 'EVIL' not in o_n and rc_n == 2, rc_n, last_line(o_n))
rc, o = mc('2027-01', e_0129, t, '--calendar', c_0129, '--assume-last', '--now-utc', '2027-01-29T05:31:00Z')
rec('MC09', G, '對照：測試 tracker 可用 --now-utc 05:31Z（正式 tracker 不接受，見 MC12）', 'rc0 manual_assume_last（測試用途合法）', rc == 0, rc,
    [(x['row_type'], x['decision_date'], x['confirm']) for x in rows(t)])
# 日曆不完整
t = MC / 't10.csv'
rc, o = mc('2026-12', e_full, t, '--calendar', c_gap)
rec('MC10', G, '日曆缺 12-31 但已有 2027-01 日期；0050 檔有 12-31', 'rc4（0050 列不在日曆）', rc == 4 and not t.exists(), rc, last_line(o))
t = MC / 't11.csv'
rc, o = mc('2026-12', e_gap, t, '--calendar', c_gap)
r = rows(t)
rec('MC11', G, '日曆與 0050 檔「同時」缺 12-31（同源漏列）、已有 2027-01 日期', '應拒；實際以 12-30 當月底寫入（--calendar 時不做交叉核對）',
    rc != 0 or not r, rc, f"{[(x['row_type'], x['decision_date'], x['confirm'], x['calendar_check']) for x in r]}")
code = f"""
import sys; sys.path.insert(0, {str(FWD)!r}); import fwdv2lib as F, pandas as pd
cal = F.load_calendar({str(c_gap)!r}); per = pd.Period('2026-12','M')
print('主日曆判定', F.month_last_trading_day(cal, per)[:2])
print('交叉（同缺）', F.secondary_check(cal, per, {str(c_gap)!r}))
print('交叉（落後未涵蓋 2027）', F.secondary_check(cal, per, {str(c_1230)!r}))
try:
    print('交叉（完整）', F.secondary_check(cal, per, {str(c_full)!r}))
except F.DataError as e:
    print('交叉（完整）DataError', e)
"""
rc, o = run(PY + ['-c', code])
rec('MC12a', G, '函式層：預設路徑的交叉核對在三種交叉日曆下的反應', '交叉來源完整 → DataError；落後 → 只註記「未核對」照寫；同缺 → 一致照寫',
    'DataError' in o and '未核對' in o, rc, o.replace('\n', '｜'))
# 正式 tracker 拒絕（全部帶 --dry；拒絕發生在任何讀寫前）
off = 'forward/forward_tracker.csv'
outs = []
for extra in (['--calendar', c_1231], ['--now-utc', '2026-12-31T09:00:00Z'], ['--code-file', FWD / 'CODE_v2.sha256']):
    outs.append(mc('2026-12', e_1231, off, *extra, '--dry'))
outs.append(mc('2026-12', e_1231, str(FWD / '..' / 'forward' / '.' / 'forward_tracker.csv'), '--calendar', c_1231, '--dry'))
(SCR / 'lnk').symlink_to(FWD, target_is_directory=True)
outs.append(mc('2026-12', e_1231, str(SCR / 'lnk' / 'forward_tracker.csv'), '--calendar', c_1231, '--dry'))
rec('MC13', G, '正式 tracker＋替代日曆／--now-utc／--code-file；路徑變體（../、./）；經符號連結資料夾', '全部 rc5、forward_tracker.csv 未建立',
    all(x[0] == 5 for x in outs) and not (FWD / 'forward_tracker.csv').exists(), '/'.join(str(x[0]) for x in outs), last_line(outs[-1][1]))
hl_a = SCR / 'hl_a.csv'; hl_a.write_text('x\n'); hl_b = SCR / 'hl_b.csv'; os.link(hl_a, hl_b)
code = f"import sys; sys.path.insert(0, {str(FWD)!r}); import fwdv2lib as F, os; print('same_path', F.same_path({str(hl_b)!r}, {str(hl_a)!r}), 'samefile', os.path.samefile({str(hl_b)!r}, {str(hl_a)!r}))"
rc, o = run(PY + ['-c', code]); hl_b.unlink(); hl_a.unlink()
rec('MC14', G, '硬連結：same_path 能否辨識指向同一檔的另一路徑', '應辨識；實際 same_path=False（resolve 不處理硬連結）→ 正式 tracker 一旦存在，可經硬連結繞過「正式 tracker 不接受 --calendar／--now-utc」',
    'same_path True' in o, rc, o)
# 重複／mismatch
t = MC / 't15.csv'; shutil.copy(t1, t)
rc1, _ = mc('2026-12', e_rev, t, '--calendar', c_1231)
rc2, _ = mc('2026-12', e_rev, t, '--calendar', c_1231)
rc3, o3 = mc('2026-12', e_rev2, t, '--calendar', c_1231)
r = rows(t)
rec('MC15', G, '資料修正致環境不同：同修正跑 2 次、再換另一個修正檔（×0.55，判定差異相同）', '原列不動；mismatch 只 1 列（以判定差異去重；第二個修正檔的 sha 不留痕，見勘誤）；rc3',
    [x['row_type'] for x in r] == ['decision', 'mismatch'] and rc1 == rc2 == rc3 == 3 and t.read_bytes().startswith(b), f'{rc1}/{rc2}/{rc3}',
    [(x['row_type'], x['regime'], x['e50_sha256'][:12]) for x in r])
t = MC / 't16.csv'; shutil.copy(t1, t)
e_mid = e50_file('e50_full_mid.csv', E[:'2027-01-06'])
rc1, o1 = mc('2026-12', e_mid, t, '--calendar', c_full, '--ohlc', o_full)
rc2, o2 = mc('2026-12', e_mid, t, '--calendar', c_full, '--ohlc', o_full)
rc3, o3 = mc('2026-12', e_mid, t, '--calendar', c_full, '--ohlc', o_rev)
rc4, o4 = mc('2026-12', e_mid, t, '--calendar', c_full, '--ohlc', o_rev)
r = rows(t)
rec('MC16', G, 'execution 列：寫入→重跑→開盤價被改（2 次）', 'execution 1 列；重跑不寫；mismatch_exec 只 1 列', [x['row_type'] for x in r] == ['decision', 'execution', 'mismatch_exec'],
    f'{rc1}/{rc2}/{rc3}/{rc4}', [(x['row_type'], x['exec_date'], x['e50_open_raw']) for x in r])
# sha 不符
fake = IN / 'CODE_v2_fake.txt'
fake.write_text((FWD / 'CODE_v2.sha256').read_text().replace('5c3d3017', '0c3d3017'))
t = MC / 't17.csv'
rc1, o1 = mc('2026-12', e_1231, t, '--calendar', c_1231, '--code-file', fake)
fake2 = IN / 'CODE_v2_fake_prereg.txt'
fake2.write_text((FWD / 'CODE_v2.sha256').read_text().replace('57ded5ca', '17ded5ca'))
rc2, o2 = mc('2026-12', e_1231, t, '--calendar', c_1231, '--code-file', fake2)
cp = SCR / 'copy'; cp.mkdir()
shutil.copy(FWD / 'monthly_check_v2.py', cp / 'monthly_check_v2.py')
with open(cp / 'monthly_check_v2.py', 'a') as f:
    f.write('\n# 改一個註解\n')
rc3, o3 = mc('2026-12', e_1231, t, '--calendar', c_1231, script=str(cp / 'monthly_check_v2.py'))
rc4, o4 = mc('2026-12', e_1231, t, '--calendar', c_1231, '--code-file', IN / 'nonexist.sha256')
rec('MC17', G, 'sha 不符：CODE_v2 中 fwdv2lib／PREREG 登記值被改、程式複本改一行註解、CODE 檔不存在', '全部 rc5、不寫',
    (rc1, rc2, rc3, rc4) == (5, 5, 5, 5) and not t.exists(), f'{rc1}/{rc2}/{rc3}/{rc4}', last_line(o3))
ff = SCR / 'forward'; ff.mkdir()
shutil.copy(FWD / 'monthly_check_v2.py', ff / 'monthly_check_v2.py')
lib0 = (FWD / 'fwdv2lib.py').read_text()
pat = "    mend = per.end_time.normalize()\n    if (dates > mend).any():"
assert lib0.count(pat) == 1
lib = lib0.replace(pat, "    mend = per.end_time.normalize()\n    if len(md):\n        return md[-1], 'calendar_next_month', ''\n    if (dates > mend).any():")
lib = "import sys as _s; _s.path.append('/home/user/-/research/tw_stock_selection/agents/mix05')\n" + lib
(ff / 'fwdv2lib.py').write_text(lib)
t = MC / 't18.csv'
rc5, o5 = mc('2026-12', e_1215, t, '--calendar', c_1215, script=str(ff / 'monthly_check_v2.py'))
r = rows(t)
rec('MC18', G, '自我核對可被替換：未改的 monthly_check_v2 複本放在另一個名為 forward/ 的資料夾，旁邊放改過的 fwdv2lib（任何月份都當已確認月底）；以只到 12-15 的資料寫 2026-12', '應拒；實際寫入且列內 sha 欄看似正常（程式自我核對的固有限制）',
    rc5 != 0, rc5, f"寫 {len(r)} 列；script_sha256 前 16 {r[0]['script_sha256'][:16] if r else ''}（＝登記值 a32c9f66…）；code_v2 {r[0]['code_v2_sha256'][:16] if r else ''}")
# 輸入錯誤
bad = []
for nm in ('e50_bad_number.csv', 'e50_bad_negative.csv', 'e50_bad_datefmt.csv', 'e50_bad_nocol.csv', 'e50_weekend_row.csv'):
    bad.append(mc('2026-12', IN / nm, MC / 't19.csv', '--calendar', c_1231)[0])
rec('MC19', G, '0050 檔非數值／負值／日期格式 2026/12/31／缺 adj 欄／週日假列', '全部 rc4、不寫', all(x == 4 for x in bad) and not (MC / 't19.csv').exists(), '/'.join(map(str, bad)), '')
t = MC / 't20.csv'
rc, o = mc('2027-01', IN / 'e50_future_rows.csv', t, '--calendar', c_0128, '--assume-last', '--now-utc', '2027-02-06T00:00:00Z')
rec('MC20', G, '0050 檔偽造日曆之後的「下月」列（02-01～02-05）想讓月底被確認；日曆只到 01-28', 'rc2（只認日曆，不認 0050 檔日期）',
    rc == 2 and not t.exists(), rc, last_line(o))
rc1, o1 = mc('2026-13', e_1231, MC / 't21.csv', '--calendar', c_1231)
rc2, o2 = mc('2027-06', e_full, MC / 't21.csv', '--calendar', c_full)
rc3, o3 = mc('2026-12', e_1231, MC / 't21.CSV', '--calendar', c_1231)
rec('MC21', G, '月份 2026-13（無效）、日曆未涵蓋的未來月份 2027-06、tracker 副檔名 .CSV', '非 0、不寫', rc1 != 0 and rc2 == 2 and rc3 == 5 and not (MC / 't21.csv').exists() and not (MC / 't21.CSV').exists(),
    f'{rc1}/{rc2}/{rc3}', last_line(o2))
t = MC / 't22.csv'
rc, o = mc('2026-12', e_1231, t, '--calendar', c_1231, '--dry')
rec('MC22', G, '--dry', '不寫', not t.exists(), rc, last_line(o))
# 替代日曆偽造未來
t = MC / 't23.csv'
fake_cal = cal_file('cal_fake_future.txt', pd.bdate_range('2025-01-02', '2027-02-26'))
e_fake = e50_file('e50_fake_future.csv', pd.Series(100 * np.exp(np.cumsum(np.full(len(pd.bdate_range('2025-01-02', '2027-02-26')), 0.001))), index=pd.bdate_range('2025-01-02', '2027-02-26')))
rc, o = mc('2027-01', e_fake, t, '--calendar', fake_cal)
r = rows(t)
rec('MC23', G, '替代日曆參數偽造「未來」（今天 2026-12-06 寫 2027-01 判斷）至測試 tracker', '測試 tracker 可寫（設計允許）；正式 tracker 拒（MC13）；列內 calendar_src 會露出替代日曆路徑',
    rc == 0 and r and 'cal_fake_future' in r[0]['calendar_src'], rc, f"calendar_src={r[0]['calendar_src'] if r else ''}；run_utc={r[0]['run_utc'] if r else ''}（早於判斷日，事後可查）")

# ============================================================ 二、forward_eval_v2（合成；輸出到 scratchpad）
G = '二 forward_eval_v2'


def fe(key, out, *extra):
    return run(PY + ['forward/forward_eval_v2.py', '--synthetic', '--eval-date', key, '--out-dir', str(out)] + [str(x) for x in extra])


def led(out):
    return rows(Path(out) / 'forward_eval_v2_ledger.csv')


o_a = SCR / 'fe_a'
rc, o = fe('2023-12-31', o_a)
rec('FE01', G, '跳過中期直接跑主評估', 'rc5、無 JSON', rc == 5 and not (o_a / 'forward_eval_v2_2023-12-31.json').exists(), rc, last_line(o))
rc1, o1 = fe('2022-12-31', o_a); rc2, o2 = fe('2022-12-31', o_a)
rec('FE02', G, '中期跑完再跑一次', 'rc0 後 rc5', rc1 == 0 and rc2 == 5, f'{rc1}/{rc2}', last_line(o2))
(o_a / 'forward_eval_v2_2022-12-31.json').unlink()
rc, o = fe('2022-12-31', o_a)
rec('FE03', G, '刪 JSON 後重跑', 'rc5（ledger 有 written）', rc == 5, rc, last_line(o))
lp = o_a / 'forward_eval_v2_ledger.csv'
L0 = lp.read_text(encoding='utf-8').splitlines()
lp.write_text('\n'.join([L0[0]] + [x for x in L0[1:] if ',written,' not in x]) + '\n', encoding='utf-8')
rc, o = fe('2022-12-31', o_a)
rec('FE04', G, '改 ledger：刪 JSON＋刪 ledger 的 written 列後重跑', '應拒；實際可重跑（ledger 只是同資料夾的普通 CSV）', rc != 0, rc, last_line(o))
shutil.rmtree(o_a); o_a.mkdir()
rc, o = fe('2022-12-31', o_a)
(o_a / 'forward_eval_v2_2022-12-31.json').unlink(); (o_a / 'forward_eval_v2_ledger.csv').unlink()
rc, o = fe('2022-12-31', o_a)
rec('FE05', G, '刪 JSON＋整個 ledger 後重跑', '應拒；實際可重跑（唯一防線是 git commit）', rc != 0, rc, last_line(o))
o_b = SCR / 'fe_b'
rc1, _ = fe('2022-12-31', o_b); rc2, o2 = fe('2023-12-31', o_b)
j = json.load(open(o_b / 'forward_eval_v2_2023-12-31.json', encoding='utf-8'))
fin = {c: (j['final'][c]['status'], j['final'][c]['verdict']) for c in ('M3', 'M4')}
rc3, o3 = fe('2024-12-31', o_b)
rec('FE06', G, '兩格已定案後跑下一評估日', 'rc5', rc3 == 5, rc3, f'2023 final {fin}；{last_line(o3)}')
for c in ('M3', 'M4'):
    j['final'][c] = dict(status='pending', verdict='無法評估（延至 2024-12-31）', settled_on='')
jp = o_b / 'forward_eval_v2_2023-12-31.json'
json.dump(j, open(jp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
new_sha = sha(jp)
lr = led(o_b); cols = list(lr[0].keys())
for x in lr:
    if x['eval_key'] == '2023-12-31' and x['status'] == 'written':
        x['json_sha256'] = new_sha
with open(o_b / 'forward_eval_v2_ledger.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(lr)
rc4, o4 = fe('2024-12-31', o_b)
rec('FE07', G, '改 JSON＋改 ledger：把已定案 2023 JSON 的 final 改成 pending、ledger sha 同步改', '應拒；實際對已定案格重算 2024（延期鎖定可被繞過）',
    rc4 != 0, rc4, ' ｜ '.join(o4.splitlines()[-3:]))
o_c = SCR / 'fe_c'
for k in ('2022-12-31', '2023-12-31'):
    rcx, ox = fe(k, o_c)
shutil.copytree(o_c, SCR / 'fe_c_renamed')
for p in (SCR / 'fe_c_renamed').glob('*.json'):
    p.rename(p.with_name(p.name.replace('2023-12-31', '2023-12-31_old')))
rc, o = fe('2023-12-31', SCR / 'fe_c_renamed')
rec('FE08', G, '換檔名：把評估 JSON 改名後重跑同一評估日', 'rc5（ledger 仍有 written）', rc == 5, rc, last_line(o))
rc, o = fe('2022-12-31', SCR / 'fe_other_dir')
rec('FE09', G, '換輸出資料夾（新資料夾從頭跑）', '非正式資料夾不受鎖定（設計允許）；正式只認 forward/，靠 git 證據', False, rc, '另一資料夾可從頭跑完整鏈（真實模式亦可，見 FE13）')
rc, o = fe('2023-12-29', o_c)
o_e = SCR / 'fe_e'; fe('2022-12-31', o_e)
rc2, o2 = fe('2023-12-31', o_e, '--synth-end', '2023-12-15')
rec('FE10', G, '評估日寫成 2023-12-29（替代日期）；合成資料只到 12-15', 'rc5', rc == 5 and rc2 == 5, f'{rc}/{rc2}', last_line(o) + ' ／ ' + last_line(o2))
# 替代日曆：拿掉年底最後一日
alt = cal_file('cal_synth_drop_20231229.txt', pd.DatetimeIndex([d for d in pd.bdate_range('2007-01-02', '2026-10-22') if str(d.date()) != '2023-12-29']))
o_d = SCR / 'fe_d'
rc1, o1 = fe('2022-12-31', o_d, '--calendar', alt); rc2, o2 = fe('2023-12-31', o_d, '--calendar', alt)
jd = json.load(open(o_d / 'forward_eval_v2_2023-12-31.json', encoding='utf-8')) if (o_d / 'forward_eval_v2_2023-12-31.json').exists() else {}
rec('FE11', G, '替代日曆參數（非正式資料夾）：日曆少了年底最後交易日 2023-12-29', '非正式可跑、窗末提前到 12-28；正式資料夾不接受 --calendar（FE12）；但正式主日曆單一來源，forward_eval_v2 未做交叉核對',
    False, f'{rc1}/{rc2}', f"窗 {jd.get('window')}")
rcs = []
rcs.append(fe('2022-12-31', FWD)[0])
rcs.append(run(PY + ['forward/forward_eval_v2.py', '--real', '--eval-date', '2027-12-31', '--calendar', str(c_full)])[0])
rcs.append(run(PY + ['forward/forward_eval_v2.py', '--real', '--eval-date', '2027-12-31', '--code-file', str(FWD / 'CODE_v2.sha256')])[0])
new_top = sorted(p.name for p in FWD.iterdir() if p.is_file() and p.name.endswith(('.json', 'ledger.csv', 'tracker.csv')))
rec('FE12', G, '正式資料夾 forward/：--synthetic、--real＋--calendar、--real＋--code-file', 'rc5、forward/ 無新檔', all(x == 5 for x in rcs) and not new_top, '/'.join(map(str, rcs)), f'forward/ 新 json/ledger：{new_top}')
# 真實模式：非正式資料夾＋替代日曆＋偽造驗收 JSON
real_cal = [x.strip() for x in (RS / 'raw/ext_ownership/trading_days.txt').read_text().splitlines() if x.strip()]
ext = [d.strftime('%Y-%m-%d') for d in pd.bdate_range('2026-12-04', '2028-01-07')]
c_real = cal_file('cal_real_plus_fake_2027.txt', pd.DatetimeIndex(sorted(set(pd.to_datetime(real_cal + ext)))))
pc = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont')
e50r = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
forged = SCR / 'forged_acceptance.json'
json.dump(dict(status='PASS', inputs_sha256={'panel_cs.npz': sha(pc / 'panel_cs.npz'), 'innov.npz': sha(pc / 'innov.npz'), 'e50_ohlc.csv': sha(pc / 'e50_ohlc.csv'),
                                             'e50_spliced': sha(e50r)}, note='MON-53 手寫偽造：沒有跑 acceptance_check'), open(forged, 'w'))
o_r = SCR / 'fe_real'
rcA, oA = run(PY + ['forward/forward_eval_v2.py', '--real', '--eval-date', '2027-12-31', '--out-dir', str(o_r), '--calendar', str(c_real),
                    '--panel-cache', str(pc), '--e50', str(e50r)])
o_r2 = SCR / 'fe_real2'
rcB, oB = run(PY + ['forward/forward_eval_v2.py', '--real', '--eval-date', '2027-12-31', '--out-dir', str(o_r2), '--calendar', str(c_real),
                    '--panel-cache', str(pc), '--e50', str(e50r), '--acceptance', str(forged)])
rec('FE13', G, '真實模式於非正式資料夾＋替代日曆＋手寫 status=PASS 的驗收 JSON（未跑 acceptance_check）', '應拒於驗收閘門；實際通過閘門，只因面板未涵蓋 2027 年底才被拒',
    '沒有對同一組輸入檔' in oB, f'{rcA}/{rcB}', f'無驗收：{last_line(oA)[:120]} ／ 偽造驗收：{last_line(oB)[:160]}')

# ============================================================ 三、picks_snapshot
G = '三 picks_snapshot'
o_p = SCR / 'pk'


def pk(sd, out, *extra, mode='--synthetic'):
    return run(PY + ['forward/picks_snapshot.py', mode, '--signal-date', sd, '--out-dir', str(out)] + [str(x) for x in extra])


rc1, o1 = pk('2021-12-31', o_p); b1 = (o_p / 'picks_2021-12-31.csv').read_bytes() if (o_p / 'picks_2021-12-31.csv').exists() else b''
rc2, o2 = pk('2021-12-31', o_p)
rec('PK01', G, '同訊號日重跑', 'rc0、名單檔不變', rc1 == 0 and rc2 == 0 and (o_p / 'picks_2021-12-31.csv').read_bytes() == b1, f'{rc1}/{rc2}', last_line(o2)[:160])
rcs = [pk('2021-11-30', o_p)[0], pk('2021-12-30', o_p)[0], pk('2021-12-31', FWD)[0],
       run(PY + ['forward/picks_snapshot.py', '--real', '--signal-date', '2026-09-30', '--out-dir', str(SCR / 'pk_real0')])[0]]
rec('PK02', G, '非季底、非月底最後交易日、正式資料夾跑合成、真實模式訊號日早於 2026-12-31', '全部 rc5；forward/ 無 picks 檔', all(x == 5 for x in rcs) and not list(FWD.glob('picks_*.csv')),
    '/'.join(map(str, rcs)), '')
rcA, oA = pk('2026-12-31', SCR / 'pk_real', '--calendar', c_real, '--panel-cache', pc, '--e50', e50r, mode='--real')
rcB, oB = pk('2026-12-31', SCR / 'pk_real2', '--calendar', c_real, '--panel-cache', pc, '--e50', e50r, '--acceptance', forged, mode='--real')
rec('PK03', G, '真實模式＋手寫偽造驗收 JSON', '應拒於驗收閘門；實際通過閘門，只因面板不含 12-31 被拒', '沒有對同一組輸入檔' in oB, f'{rcA}/{rcB}',
    f'無驗收：{last_line(oA)[:100]} ／ 偽造：{last_line(oB)[:160]}')

pd.DataFrame(RES).to_csv(OUT / 'adv_results.csv', index=False)
n_def = sum(r['defended'] for r in RES)
print(f'\n合計 {len(RES)} 項；防住 {n_def}；未防／程序風險 {len(RES) - n_def}：{[r["id"] for r in RES if not r["defended"]]}')
print(f'forward/ 是否出現正式紀錄：tracker {(FWD / "forward_tracker.csv").exists()}、ledger {(FWD / "forward_eval_v2_ledger.csv").exists()}、'
      f'picks {list(FWD.glob("picks_*.csv"))}、json {list(FWD.glob("*.json"))}')
