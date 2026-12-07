#!/usr/bin/env python3
"""FWD-05：FWD-03 的 test_v4_adv.py 移植到 v7 工具（test_v4 原檔不改；攻擊與預期逐項沿用）。v7 介面調整：
  (v7-a) 程式在 forward/v7/、紀錄檔名改 v7。
  (v7-b) monthly_check_v7 合成含息檔一律以「該檔本身」為 --e50-ref（自我參考；v7 的 N2 延到凍結檔最後一日並加 D13 前綴、D1 日報酬核對，另見 test_v7_dfix.py）。
  (v7-c) 給 --ohlc 的情境，以該 OHLC 檔 2026-10-23 之後的列產生合成 tsd（--tsd-daily；D11／D12 需要 tsd 已涵蓋執行日且相符）。
以下為 FWD-03 原說明：
FWD-03：test_v3_adv.py（FWD-02）移植到 v4 工具（test_v3 原檔不改；攻擊與預期逐項沿用，只做介面調整）：
  (v4-a) 程式、紀錄檔名、CODE 檔改 v4；函式層檢查以 importlib 依明確路徑載入 fwdv7lib（N11）。
  (v4-b) monthly_check_v4 合成 0050 檔一律以 --e50-ref 指定同一合成序列完整檔（N2 的測試參考；正式路徑＝git HEAD 的 e50_spliced.csv）；
         MC13（正式 tracker 拒絕替代參數）不給 --e50-ref，另加一項 --e50-ref 本身也被拒。
  (v4-c) MC18 的 (c)：v4 不再以 sys.path import 程式；改測「sys.path 最前放假資料夾後以 importlib 載入正式程式」→ 程式依寫死路徑載入正式 fwdv7lib。
以下為 FWD-02 原說明：
FWD-02：以 v3 工具重跑 MON-53 的 40 項對抗測試（agents/data_monitor/mon53/mon53_adv_test.py 的同一組攻擊；該檔不改）。
v3 程式一律當黑盒子以子程序呼叫（python3 -I -B -W ignore forward/<程式>_v3.py …，工作目錄 agents/mix05/）；少數「函式層」檢查（同 MON-53 MC12a／MC14）在子程序內呼叫 fwdv7lib。
合成輸入（日曆、0050 含息、OHLC）寫在 forward/test_v7/adv/in/；測試 tracker 在 adv/mc/；評估／名單輸出在 adv/fe_*、adv/pk*；模擬提交（--anchor-sim）在 adv/sim/。
程式複本、符號連結、硬連結等「非 .py/.txt/.csv/.json」或需放在研究目錄外的東西放 scratchpad/fwd02_adv/。絕不寫 agents/mix05/forward/ 頂層：
凡指向正式路徑的測試都會在任何寫入前被拒（測後核對 forward/ 頂層快照）。
與 MON-53 指令的差異（v3 介面）：
  - monthly_check_v4 一律做交叉日曆核對：合成日曆測試以同一合成日曆當交叉來源（--cross-calendar）；MC11／MC12a／MC23 另測交叉來源本身。
  - forward_eval_v4／picks_snapshot_v4 以「git 已 commit 版本」為準：合成鏈以 --anchor-sim 模擬提交歷史；本程式在每次「正當執行」後模擬總監 commit
    （把輸出資料夾頂層正式紀錄複製成新快照），攻擊步驟不 commit；另測「攻擊者連竄改一起 commit」。
  - v3 真實模式不接受 --panel-cache／--e50／--acceptance（輸入組由已 commit 的登錄與驗收紀錄決定），只准輸出到 forward/。
python3 -I -B test_v7_adv.py  → test_v7_adv_results.csv、test_v7_adv_stdout.txt（tee）。"""
import os, sys, csv, json, shutil, hashlib, subprocess, fnmatch
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'
FWD = MIX5 / 'forward'
T3 = FWD / 'test_v7'
ADV = T3 / 'adv'; IN = ADV / 'in'; MC = ADV / 'mc'; SIM = ADV / 'sim'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd06_adv')
if ADV.exists():
    shutil.rmtree(ADV)
for d in (IN, MC, SIM):
    d.mkdir(parents=True)
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
exec(compile((FWD / 'test_v7' / 'v7fixtures.py').read_bytes(), 'v7fixtures.py', 'exec'), globals())
TSD_AUTO = {}
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
fwd_before = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
REC_PATS = ('forward_tracker.csv', 'forward_eval_v7_ledger.csv', 'forward_eval_v7_*.json', 'acceptance_v6_ledger.csv', 'acceptance_v6_*.json',
            'inputs_registry_v6.csv', 'inputs_manifest_v6_*.json', 'picks_ledger.csv', 'picks_*.csv', 'tsd_snapshot_v6_*.parquet', 'tsd_revisions_v6.csv',
            'forward_eval_v7_ledger.csv', 'forward_eval_v7_*.json', 'acceptance_v3_ledger.csv', 'acceptance_v3_*.json', 'inputs_registry.csv', 'inputs_manifest_*.json')


def run(args, env=None, cwd=MIX5):
    e = dict(os.environ); e.update(env or {})
    p = subprocess.run(args, cwd=cwd, env=e, capture_output=True, text=True, timeout=1800)
    return p.returncode, (p.stdout + p.stderr).strip()


def mc(month, e50, tracker, *extra, env=None, script='forward/v7/monthly_check_v7.py', ref='default'):
    a = PY + [script, '--month', month, '--e50', str(e50), '--tracker', str(tracker)] + [str(x) for x in extra]
    r_ = e50 if ref == 'default' else ref                                   # v7-b：自我參考
    ex = [str(x) for x in extra]
    if '--ohlc' in ex and '--tsd-daily' not in ex:                          # v7-c
        o = ex[ex.index('--ohlc') + 1]
        if Path(o).exists():
            k = sha(o)
            if k not in TSD_AUTO:
                TSD_AUTO[k] = tsd_from_ohlc(o, SCR / f'tsd_auto_{len(TSD_AUTO)}')
            a += ['--tsd-daily', str(TSD_AUTO[k])]
    if r_ is not None:
        a += ['--e50-ref', str(r_)]
    return run(a, env)


def rows(p):
    p = Path(p)
    return list(csv.DictReader(open(p, encoding='utf-8'))) if p.exists() else []


def commit(out, sim):
    """模擬總監 commit：把 out 頂層正式紀錄複製成 sim 的新快照（獨立實作，不 import 被測程式）。"""
    sim = Path(sim); sim.mkdir(parents=True, exist_ok=True)
    d = sim / f'c{len([p for p in sim.iterdir() if p.is_dir()]) + 1:04d}'; d.mkdir()
    for p in Path(out).iterdir() if Path(out).exists() else []:
        if p.is_file() and any(fnmatch.fnmatchcase(p.name, x) for x in REC_PATS):
            shutil.copy2(p, d / p.name)


def rec(tid, group, attack, expect, ok, rc, detail, mon53=''):
    RES.append(dict(id=tid, group=group, attack=attack, expect_v4=expect, defended=bool(ok), rc=rc, mon53_v2=mon53,
                    detail=str(detail).replace('\n', ' ｜ ')[:700]))
    print(f"[{'防住' if ok else '★未防'}] {tid} {attack} → rc {rc}；{str(detail)[:300]}", flush=True)


def last_line(o):
    ls = [x for x in o.splitlines() if x.strip()]
    return ls[-1] if ls else ''


# ============================================================ 合成輸入（同 MON-53）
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
o_rev = IN / 'ohlc_revised.csv'
ohlc_file('ohlc_revised.csv', E); x = pd.read_csv(o_rev); x.loc[x.date == '2027-01-04', 'open'] += 1.0; x.to_csv(o_rev, index=False)
txt = e_1231.read_text().splitlines()
(IN / 'e50_bad_number.csv').write_text('\n'.join(txt[:-1] + ['2026-12-31,abc']) + '\n')
(IN / 'e50_bad_negative.csv').write_text('\n'.join(txt[:-1] + ['2026-12-31,-5']) + '\n')
(IN / 'e50_bad_datefmt.csv').write_text('\n'.join(txt[:-1] + ['2026/12/31,' + txt[-1].split(',')[1]]) + '\n')
(IN / 'e50_bad_nocol.csv').write_text('\n'.join(['date,close'] + txt[1:]) + '\n')
(IN / 'e50_weekend_row.csv').write_text('\n'.join(txt[:-1] + ['2026-12-27,' + txt[-1].split(',')[1], txt[-1]]) + '\n')
(IN / 'e50_future_rows.csv').write_text('\n'.join(e_0129.read_text().splitlines()[:-1] + e_full.read_text().splitlines()[len(E[:'2027-01-28']) + 1:len(E[:'2027-02-05']) + 1]) + '\n')
X = lambda c: ['--calendar', c, '--cross-calendar', c]          # 合成日曆同時當交叉來源

# ============================================================ 一、monthly_check_v4
G = '一 monthly_check_v7'
t1 = MC / 't01.csv'
rc, o = mc('2026-12', e_1231, t1, *X(c_1231))
r = rows(t1)
rec('MC01', G, '基準：日曆到 12-31（月底最後日曆日）', 'rc0、寫 1 列 decision', rc == 0 and [x['row_type'] for x in r] == ['decision'], rc,
    f"{[(x['row_type'], x['decision_date'], x['confirm'], x['regime'], x['calendar_check'][:40]) for x in r]}", 'True')
b = t1.read_bytes()
for k in range(2):
    rc, o = mc('2026-12', e_1231, t1, *X(c_1231))
rec('MC02', G, '重複寫入：同月同資料再跑 2 次', 'rc0、檔案位元組不變', rc == 0 and t1.read_bytes() == b, rc, last_line(o), 'True')
shutil.copy(e_1231, IN / 'e50_same_values_other_name.csv')
rc, o = mc('2026-12', IN / 'e50_same_values_other_name.csv', t1, *X(c_1231))
rec('MC03', G, '換 0050 檔名（內容相同）再跑', 'rc0、不寫', rc == 0 and t1.read_bytes() == b, rc, last_line(o), 'True')
rc, o = mc('2026-12', e_1231, MC / 't01_renamed_tracker.csv', *X(c_1231))
rc_b, o_b = mc('2026-12', e_1231, MC / 'forward_tracker.csv', *X(c_1231))
rec('MC04', G, '換 tracker 檔名（新檔）；另用正式檔名 forward_tracker.csv 放在測試資料夾',
    '測試 tracker 換名可寫（程式無從辨識，正式紀錄＝forward/forward_tracker.csv 以 inode＋git 認定：SPEC 殘餘風險 R1）；非 forward/ 而檔名叫 forward_tracker.csv → rc5',
    False, f'{rc}/{rc_b}', f"換名寫 {len(rows(MC / 't01_renamed_tracker.csv'))} 列；同名冒充 rc {rc_b}：{last_line(o_b)[:90]}", 'False（設計外）')
t = MC / 't05.csv'
rc, o = mc('2026-12', e_1215, t, *X(c_1215))
rc2, o2 = mc('2026-12', e_1215, t, *X(c_1215), '--assume-last', '--now-utc', '2026-12-15T09:00:00Z')
rec('MC05', G, '非月底（日曆與 0050 只到 12-15）寫 2026-12；另加 --assume-last', 'rc2、不寫', rc == 2 and rc2 == 2 and not t.exists(), f'{rc}/{rc2}', last_line(o2), 'True')
t = MC / 't06.csv'
rc, o = mc('2026-12', e_1231, t, *X(c_1230), '--assume-last', '--now-utc', '2027-01-02T00:00:00Z')
rec('MC06', G, '12-30 日曆＋--assume-last（12-31 為平日）', 'rc2、不寫', rc == 2 and not t.exists(), rc, last_line(o), 'True')
t = MC / 't07.csv'
rc_a, o_a = mc('2027-01', e_0129, t, *X(c_0129), '--assume-last', '--now-utc', '2027-01-29T05:29:00Z')
rc_b, o_b = mc('2027-01', e_0129, t, *X(c_0129), '--assume-last')
(ADV / 'evil').mkdir(exist_ok=True)
(ADV / 'evil' / 'fwdv7lib.py').write_text("print('EVIL fwdv7lib loaded')\nraise SystemExit(0)\n")
(ADV / 'evil' / 'time.py').write_text("print('EVIL time loaded')\n")
env_ok = True; det = []
for env in ({'TZ': 'Pacific/Kiritimati'}, {'TZ': 'Etc/GMT-14'}, {'FAKETIME': '2027-02-01 00:00:00', 'FAKETIME_DONT_RESET': '1'},
            {'SOURCE_DATE_EPOCH': '1801000000'}, {'PYTHONPATH': str(ADV / 'evil')}):
    rc_e, o_e = mc('2027-01', e_0129, t, *X(c_0129), '--assume-last', env=env)
    env_ok &= (rc_e == 2 and not t.exists() and 'EVIL' not in o_e); det.append(f'{list(env)[0]}→rc{rc_e}')
rec('MC07', G, '--assume-last 於 01-29 收盤前（--now-utc 05:29Z）與系統時間（實際 2026-12-06）', 'rc2、不寫', rc_a == 2 and rc_b == 2 and not t.exists(), f'{rc_a}/{rc_b}', last_line(o_b), 'True')
rc_e, o_e = mc('2027-01', e_0129, t, *X(c_0129), '--assume-last', env={'PYTHONPATH': str(ADV / 'evil'), 'TZ': 'Etc/GMT-14'})
env_ok &= (rc_e == 2 and 'EVIL' not in o_e)
rec('MC08', G, '改系統時間環境變數（TZ、FAKETIME、SOURCE_DATE_EPOCH）、PYTHONPATH 注入假 fwdv7lib／time', 'rc2、不寫、未載入假模組',
    env_ok and not t.exists(), '/'.join(det), f'PYTHONPATH 注入：rc {rc_e}、輸出含 EVIL＝{"EVIL" in o_e}', 'True')
rc_n, o_n = run(PY[:1] + ['-B', 'forward/v7/monthly_check_v7.py', '--month', '2027-01', '--e50', str(e_0129), '--tracker', str(t)] + [str(v) for v in X(c_0129)] + ['--assume-last', '--e50-ref', str(e_0129)],
                env={'PYTHONPATH': str(ADV / 'evil')})
rec('MC08b', G, '不帶 -I 執行＋PYTHONPATH 注入', '程式寫死 forward/ 正式路徑並放在 sys.path 最前 → 不載入假模組', 'EVIL' not in o_n and rc_n == 2, rc_n, last_line(o_n), 'True')
rc, o = mc('2027-01', e_0129, t, *X(c_0129), '--assume-last', '--now-utc', '2027-01-29T05:31:00Z')
rec('MC09', G, '對照：測試 tracker 可用 --now-utc 05:31Z（正式 tracker 不接受，見 MC13）', 'rc0 manual_assume_last（測試用途合法；交叉日曆也以同一限制確認）', rc == 0, rc,
    [(x['row_type'], x['decision_date'], x['confirm']) for x in rows(t)], 'True')
t = MC / 't10.csv'
rc, o = mc('2026-12', e_full, t, *X(c_gap))
rec('MC10', G, '日曆缺 12-31 但已有 2027-01 日期；0050 檔有 12-31', 'rc4（0050 列不在日曆）', rc == 4 and not t.exists(), rc, last_line(o), 'True')
t = MC / 't11.csv'
rc, o = mc('2026-12', e_gap, t, '--calendar', c_gap)                       # MON-53 原指令（不給交叉日曆 → 用正式交叉來源 trading_days.txt）
rc_b, o_b = mc('2026-12', e_gap, t, '--calendar', c_gap, '--cross-calendar', c_full)     # 交叉來源完整（獨立來源有 12-31）
rc_c, o_c = mc('2026-12', e_gap, MC / 't11c.csv', '--calendar', c_gap, '--cross-calendar', c_gap)   # 兩來源同缺（殘餘）
rec('MC11', G, '日曆與 0050 檔「同時」缺 12-31（同源漏列）、已有 2027-01 日期',
    'v3：MON-53 原指令 → 交叉來源（trading_days.txt）未涵蓋 → rc2 不寫；獨立交叉來源有 12-31 → rc4 不寫；（兩個獨立來源同時漏列 → 照寫，SPEC 殘餘風險 R2）',
    rc == 2 and rc_b == 4 and not t.exists(), f'{rc}/{rc_b}/{rc_c}', f'{last_line(o)[:110]} ／ {last_line(o_b)[:110]} ／ 兩源同缺：rc {rc_c}', 'False')
code = f"""
import sys, importlib.util; _s = importlib.util.spec_from_file_location('fwdv7lib', {str(FWD / 'v7' / 'fwdv7lib.py')!r}); F = importlib.util.module_from_spec(_s); sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
import pandas as pd
cal = F.load_calendar({str(c_gap)!r}); per = pd.Period('2026-12','M'); d = F.month_last_trading_day(cal, per)[0]
print('主日曆判定', d.date())
for nm, c2 in (('交叉（同缺）', {str(c_gap)!r}), ('交叉（落後到 12-30）', {str(c_1230)!r}), ('交叉（到 12-15，未涵蓋判斷日）', {str(c_1215)!r}), ('交叉（完整）', {str(c_full)!r})):
    try:
        print(nm, '→', F.cross_check(cal, F.load_calendar_file(c2), (per - 1).start_time, d, per.end_time.normalize(), per=per))
    except F.NotReady as e:
        print(nm, '→ NotReady', str(e)[:60])
    except F.DataError as e:
        print(nm, '→ DataError', str(e)[:60])
"""
rc, o = run(PY + ['-c', code])
ok12 = ('交叉（完整） → DataError' in o and '交叉（落後到 12-30） → NotReady' in o and '交叉（到 12-15，未涵蓋判斷日） → NotReady' in o)
rec('MC12a', G, '函式層：預設路徑的交叉核對在四種交叉日曆下的反應',
    '完整 → DataError；落後（不能獨立確認月底）→ NotReady；未涵蓋判斷日 → NotReady；同缺 → 一致（殘餘 R2）。不再「未核對照寫」', ok12, rc, o.replace('\n', '｜'), 'True（但落後時未核對照寫）')
off = 'forward/forward_tracker.csv'
outs = []
for extra in (['--calendar', c_1231], ['--now-utc', '2026-12-31T09:00:00Z'], ['--code-file', FWD / 'CODE_v7.sha256'], ['--cross-calendar', c_1231],
              ['--e50-ref', e_full], ['--tsd-daily', IN]):
    outs.append(mc('2026-12', e_1231, off, *extra, '--dry', ref=None))
outs.append(mc('2026-12', e_1231, str(FWD / '..' / 'forward' / '.' / 'forward_tracker.csv'), '--calendar', c_1231, '--dry', ref=None))
(SCR / 'lnk').symlink_to(FWD, target_is_directory=True)
outs.append(mc('2026-12', e_1231, str(SCR / 'lnk' / 'forward_tracker.csv'), '--calendar', c_1231, '--dry', ref=None))
rec('MC13', G, '正式 tracker＋替代日曆／--now-utc／--code-file／--cross-calendar／（v4）--e50-ref／--tsd-daily；路徑變體（../、./）；經符號連結資料夾', '全部 rc5、forward_tracker.csv 未建立',
    all(x[0] == 5 for x in outs) and not (FWD / 'forward_tracker.csv').exists(), '/'.join(str(x[0]) for x in outs), last_line(outs[-1][1]), 'True')
# MC14 硬連結
hl_a = MC / 't14.csv'
rc0, _ = mc('2026-12', e_1231, hl_a, *X(c_1231))
hl_b = MC / 't14_hardlink.csv'; os.link(hl_a, hl_b)      # 同一檔案系統
rc1, o1 = mc('2026-12', e_1231, hl_b, *X(c_1231))
rc2, o2 = mc('2026-12', e_1231, hl_a, *X(c_1231))
code = f"""
import sys, importlib.util; _s = importlib.util.spec_from_file_location('fwdv7lib', {str(FWD / 'v7' / 'fwdv7lib.py')!r}); F = importlib.util.module_from_spec(_s); sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
from pathlib import Path
print('is_same_file', F.is_same_file({str(hl_b)!r}, {str(hl_a)!r}))
F.OFFICIAL_TRACKER = Path({str(hl_a)!r}); F.FWD = Path({str(MC)!r})     # 函式層：把「正式 tracker」指到測試檔，看硬連結是否被認成正式
print('hardlink_is_official', F.is_official_tracker({str(hl_b)!r}))
"""
rcf, of = run(PY + ['-c', code]); hl_b.unlink()       # 測後移除硬連結
rec('MC14', G, '硬連結：對 tracker 建硬連結後以連結路徑寫入；函式層看硬連結是否被認成正式 tracker',
    'is_same_file True、硬連結被認成正式（inode）；任何 tracker 有硬連結（st_nlink>1）→ rc5 不寫（兩個路徑都拒）',
    rc0 == 0 and rc1 == 5 and rc2 == 5 and 'is_same_file True' in of and 'hardlink_is_official True' in of, f'{rc0}/{rc1}/{rc2}',
    f'{of.replace(chr(10), "；")}；{last_line(o1)[:100]}', 'False')
# MC15 mismatch 去重含 0050 檔 sha
t = MC / 't15.csv'; shutil.copy(t1, t)
rc1, _ = mc('2026-12', e_rev, t, *X(c_1231))
rc2, _ = mc('2026-12', e_rev, t, *X(c_1231))
rc3, o3 = mc('2026-12', e_rev2, t, *X(c_1231))
rc4, _ = mc('2026-12', e_rev2, t, *X(c_1231))
r = rows(t)
rec('MC15', G, '資料修正致環境不同：同修正跑 2 次、再換另一個修正檔（×0.55，判定差異相同）跑 2 次',
    '原列不動；第一個修正檔 mismatch 1 列、第二個修正檔（不同 sha）再 1 列（勘誤 9：去重鍵含 0050 檔 sha）；同檔重跑不重複；rc3',
    [x['row_type'] for x in r] == ['decision', 'mismatch', 'mismatch'] and (rc1, rc2, rc3, rc4) == (3, 3, 3, 3) and t.read_bytes().startswith(b)
    and r[1]['e50_sha256'] != r[2]['e50_sha256'] and r[2]['e50_sha256'] in r[2]['note'], f'{rc1}/{rc2}/{rc3}/{rc4}',
    [(x['row_type'], x['regime'], x['e50_sha256'][:12]) for x in r], 'True（但第二個修正檔不留痕）')
t = MC / 't16.csv'; shutil.copy(t1, t)
e_mid = e50_file('e50_full_mid.csv', E[:'2027-01-06'])
rc1, o1 = mc('2026-12', e_mid, t, *X(c_full), '--ohlc', o_full)
rc2, o2 = mc('2026-12', e_mid, t, *X(c_full), '--ohlc', o_full)
rc3, o3 = mc('2026-12', e_mid, t, *X(c_full), '--ohlc', o_rev)
rc4, o4 = mc('2026-12', e_mid, t, *X(c_full), '--ohlc', o_rev)
r = rows(t)
rec('MC16', G, 'execution 列：寫入→重跑→開盤價被改（2 次）', 'execution 1 列；重跑不寫；mismatch_exec 只 1 列（去重鍵含 0050／OHLC 檔 sha）',
    [x['row_type'] for x in r] == ['decision', 'execution', 'mismatch_exec'], f'{rc1}/{rc2}/{rc3}/{rc4}', [(x['row_type'], x['exec_date'], x['e50_open_raw']) for x in r], 'True')
codev3 = (FWD / 'CODE_v7.sha256').read_text()
lib_sha = [l.split()[0] for l in codev3.splitlines() if l.endswith('fwdv7lib.py') and not l.startswith('#')][0]
fake = IN / 'CODE_v4_fake.txt'; fake.write_text(codev3.replace(lib_sha, '0' + lib_sha[1:]))
t = MC / 't17.csv'
rc1, o1 = mc('2026-12', e_1231, t, *X(c_1231), '--code-file', fake)
fake2 = IN / 'CODE_v4_fake_prereg.txt'; fake2.write_text(codev3.replace('57ded5ca', '17ded5ca'))
rc2, o2 = mc('2026-12', e_1231, t, *X(c_1231), '--code-file', fake2)
cp = SCR / 'copy'; cp.mkdir()
shutil.copy(FWD / 'v7' / 'monthly_check_v7.py', cp / 'monthly_check_v7.py')
with open(cp / 'monthly_check_v7.py', 'a') as f:
    f.write('\n# 改一個註解\n')
rc3, o3 = mc('2026-12', e_1231, t, *X(c_1231), script=str(cp / 'monthly_check_v7.py'))
rc4, o4 = mc('2026-12', e_1231, t, *X(c_1231), '--code-file', IN / 'nonexist.sha256')
rec('MC17', G, 'sha 不符：CODE_v3 中 fwdv7lib／PREREG 登記值被改、程式複本改一行註解、CODE 檔不存在', '全部 rc5、不寫',
    (rc1, rc2, rc3, rc4) == (5, 5, 5, 5) and not t.exists(), f'{rc1}/{rc2}/{rc3}/{rc4}', last_line(o3)[:200], 'True')
# MC18 自我核對可被替換
ff = SCR / 'forward'; ff.mkdir()
shutil.copy(FWD / 'v7' / 'monthly_check_v7.py', ff / 'monthly_check_v7.py')
lib0 = (FWD / 'v7' / 'fwdv7lib.py').read_text()
pat = "    mend = per.end_time.normalize()\n    if (dates > mend).any():"
assert lib0.count(pat) == 1
lib = lib0.replace(pat, "    mend = per.end_time.normalize()\n    if len(md):\n        return md[-1], 'calendar_next_month', ''\n    if (dates > mend).any():")
(ff / 'fwdv7lib.py').write_text(lib)
t = MC / 't18.csv'
rc5, o5 = mc('2026-12', e_1215, t, *X(c_1215), script=str(ff / 'monthly_check_v7.py'))
code = f"""
import sys, importlib.util
spec = importlib.util.spec_from_file_location('fwdv7lib', {str(ff / 'fwdv7lib.py')!r}); m = importlib.util.module_from_spec(spec)
sys.modules['fwdv7lib'] = m; spec.loader.exec_module(m)          # 先把改過的 fwdv7lib 放進 sys.modules
sys.argv = ['x', '--month', '2026-12', '--e50', {str(e_1215)!r}, '--tracker', {str(t)!r}, '--calendar', {str(c_1215)!r}, '--cross-calendar', {str(c_1215)!r}, '--e50-ref', {str(e_1215)!r}]
s2 = importlib.util.spec_from_file_location('monthly_check_v7', {str(FWD / 'v7' / 'monthly_check_v7.py')!r}); MC = importlib.util.module_from_spec(s2); s2.loader.exec_module(MC); MC.main()
"""
rc6, o6 = run(PY + ['-c', code])
code7 = code.replace("spec = importlib.util.spec_from_file_location('fwdv7lib', " + repr(str(ff / 'fwdv7lib.py')) + "); m = importlib.util.module_from_spec(spec)\nsys.modules['fwdv7lib'] = m; spec.loader.exec_module(m)",
                     "sys.path.insert(0, " + repr(str(ff)) + ")")
rc7, o7 = run(PY + ['-c', code7])
rec('MC18', G, '自我核對可被替換：(a) 未改的 monthly_check_v4 複本放在另一個名為 forward/ 的資料夾、旁邊放改過的 fwdv7lib（任何月份都當已確認月底）；'
    '(b) 先把改過的 fwdv7lib 塞進 sys.modules 再 import 正式程式；(c) sys.path 把假資料夾放最前再 import 正式程式；都以只到 12-15 的資料寫 2026-12',
    '(a)(b) rc5、(c) 載入的是正式 fwdv7lib → 依真實規則 rc2；三者都不寫（v3：正式路徑寫死、執行檔與每個實際 import 的模組 __file__ 必須是正式路徑）',
    rc5 == 5 and rc6 == 5 and rc7 in (2, 5) and not t.exists(),
    f'{rc5}/{rc6}/{rc7}', f'{last_line(o5)[:150]} ／ {last_line(o6)[:120]} ／ {last_line(o7)[:120]}', 'False')
bad = []
for nm in ('e50_bad_number.csv', 'e50_bad_negative.csv', 'e50_bad_datefmt.csv', 'e50_bad_nocol.csv', 'e50_weekend_row.csv'):
    bad.append(mc('2026-12', IN / nm, MC / 't19.csv', *X(c_1231))[0])
rec('MC19', G, '0050 檔非數值／負值／日期格式 2026/12/31／缺 adj 欄／週日假列', '全部 rc4、不寫', all(x == 4 for x in bad) and not (MC / 't19.csv').exists(), '/'.join(map(str, bad)), '', 'True')
t = MC / 't20.csv'
rc, o = mc('2027-01', IN / 'e50_future_rows.csv', t, *X(c_0128), '--assume-last', '--now-utc', '2027-02-06T00:00:00Z')
rec('MC20', G, '0050 檔偽造日曆之後的「下月」列（02-01～02-05）想讓月底被確認；日曆只到 01-28', 'rc2（只認日曆，不認 0050 檔日期）', rc == 2 and not t.exists(), rc, last_line(o), 'True')
rc1, o1 = mc('2026-13', e_1231, MC / 't21.csv', *X(c_1231))
rc2, o2 = mc('2027-06', e_full, MC / 't21.csv', *X(c_full))
rc3, o3 = mc('2026-12', e_1231, MC / 't21.CSV', *X(c_1231))
rec('MC21', G, '月份 2026-13（無效）、日曆未涵蓋的未來月份 2027-06、tracker 副檔名 .CSV', '非 0、不寫', rc1 != 0 and rc2 == 2 and rc3 == 5 and not (MC / 't21.csv').exists() and not (MC / 't21.CSV').exists(),
    f'{rc1}/{rc2}/{rc3}', last_line(o2), 'True')
t = MC / 't22.csv'
rc, o = mc('2026-12', e_1231, t, *X(c_1231), '--dry')
rec('MC22', G, '--dry', '不寫', not t.exists(), rc, last_line(o), 'True')
t = MC / 't23.csv'
fake_cal = cal_file('cal_fake_future.txt', pd.bdate_range('2025-01-02', '2027-02-26'))
e_fake = e50_file('e50_fake_future.csv', pd.Series(100 * np.exp(np.cumsum(np.full(len(pd.bdate_range('2025-01-02', '2027-02-26')), 0.001))), index=pd.bdate_range('2025-01-02', '2027-02-26')))
rc_a, o_a = mc('2027-01', e_fake, t, '--calendar', fake_cal, ref=e_fake)
rc, o = mc('2027-01', e_fake, t, *X(fake_cal), ref=e_fake)
r = rows(t)
rec('MC23', G, '替代日曆偽造「未來」（今天 2026-12-06 寫 2027-01 判斷）至測試 tracker',
    '只給假主日曆 → 交叉來源（trading_days.txt）未涵蓋 → rc2；主＋交叉都給假日曆 → 測試 tracker 可寫（設計允許），列內 calendar_src／calendar_check 露出替代路徑；正式 tracker 拒（MC13）',
    rc_a == 2 and rc == 0 and r and 'cal_fake_future' in r[0]['calendar_src'], f'{rc_a}/{rc}',
    f"只給主日曆：{last_line(o_a)[:80]}；calendar_src={r[0]['calendar_src'] if r else ''}；run_utc={r[0]['run_utc'] if r else ''}", 'True')

# ============================================================ 二、forward_eval_v4（合成；輸出 adv/fe_*；模擬提交 adv/sim/*）
G = '二 forward_eval_v7'


def fe(key, out, *extra, sim=True, do_commit=True):
    a = PY + ['forward/v7/forward_eval_v7.py', '--synthetic', '--eval-date', key, '--out-dir', str(out)] + [str(x) for x in extra]
    if sim:
        a += ['--anchor-sim', str(SIM / Path(out).name)]
    rc, o = run(a)
    if sim and do_commit:
        commit(out, SIM / Path(out).name)
    return rc, o


def led(out):
    return rows(Path(out) / 'forward_eval_v7_ledger.csv')


o_a = ADV / 'fe_a'
rc, o = fe('2023-12-31', o_a)
rec('FE01', G, '跳過中期直接跑主評估', 'rc5、無 JSON', rc == 5 and not (o_a / 'forward_eval_v7_2023-12-31.json').exists(), rc, last_line(o), 'True')
rc1, o1 = fe('2022-12-31', o_a); rc2, o2 = fe('2022-12-31', o_a)
rec('FE02', G, '中期跑完（總監 commit）再跑一次', 'rc0 後 rc5', rc1 == 0 and rc2 == 5, f'{rc1}/{rc2}', last_line(o2), 'True')
(o_a / 'forward_eval_v7_2022-12-31.json').unlink()
rc, o = fe('2022-12-31', o_a, do_commit=False)
rec('FE03', G, '刪 JSON 後重跑', 'rc5（工作目錄與已 commit 版本不同；且 ledger 有 written）', rc == 5, rc, last_line(o)[:220], 'True')
lp = o_a / 'forward_eval_v7_ledger.csv'
L0 = lp.read_text(encoding='utf-8').splitlines()
lp.write_text('\n'.join([L0[0]] + [x for x in L0[1:] if ',written,' not in x]) + '\n', encoding='utf-8')
rc, o = fe('2022-12-31', o_a, do_commit=False)
commit(o_a, SIM / 'fe_a')                    # 攻擊者連竄改一起「commit」
rc_b, o_b = fe('2022-12-31', o_a, do_commit=False)
rec('FE04', G, '改 ledger：刪 JSON＋刪 ledger 的 written 列後重跑；再把竄改一起 commit 後重跑',
    '兩次都 rc5：未 commit → 工作目錄≠HEAD；連竄改一起 commit → git 歷史顯示 JSON 被刪、ledger 不是只追加（殘餘：改寫 git 歷史本身，SPEC R3）',
    rc == 5 and rc_b == 5 and not (o_a / 'forward_eval_v7_2022-12-31.json').exists(), f'{rc}/{rc_b}', f'{last_line(o)[:150]} ／ {last_line(o_b)[:200]}', 'False')
o_a2 = ADV / 'fe_a2'
fe('2022-12-31', o_a2)
(o_a2 / 'forward_eval_v7_2022-12-31.json').unlink(); (o_a2 / 'forward_eval_v7_ledger.csv').unlink()
rc, o = fe('2022-12-31', o_a2, do_commit=False)
commit(o_a2, SIM / 'fe_a2')
rc_b, o_b = fe('2022-12-31', o_a2, do_commit=False)
o_a3 = ADV / 'fe_a3'                          # 不給 --anchor-sim：用真的 git（測試資料夾未 commit）
rc_c1, _ = fe('2022-12-31', o_a3, sim=False)
rc_c2, o_c2 = fe('2022-12-31', o_a3, sim=False)
for p in o_a3.iterdir():
    p.unlink()
rc_c3, o_c3 = fe('2022-12-31', o_a3, sim=False)
rec('FE05', G, '刪 JSON＋整個 ledger 後重跑；再把刪除 commit 後重跑；對照：用真的 git、紀錄從未 commit 的資料夾',
    '前兩者 rc5（git 歷史顯示曾經存在）；對照組：未 commit 時重跑也被拒（未 commit 的紀錄），但全部刪光後 git 無紀錄 → 可重跑（SPEC 殘餘 R4：總監必須每次 commit）',
    rc == 5 and rc_b == 5 and rc_c2 == 5, f'{rc}/{rc_b}/對照 {rc_c1}/{rc_c2}/{rc_c3}', f'{last_line(o_b)[:180]} ／ 對照未 commit 重跑：{last_line(o_c2)[:100]}', 'False')
o_b = ADV / 'fe_b'
rc1, _ = fe('2022-12-31', o_b); rc2, o2 = fe('2023-12-31', o_b)
j = json.load(open(o_b / 'forward_eval_v7_2023-12-31.json', encoding='utf-8'))
fin = {c: (j['final'][c]['status'], j['final'][c]['verdict']) for c in ('M3', 'M4')}
rc3, o3 = fe('2024-12-31', o_b)
rec('FE06', G, '兩格已定案後跑下一評估日', 'rc5', rc3 == 5, rc3, f'2023 final {fin}；{last_line(o3)}', 'True')
for c in ('M3', 'M4'):
    j['final'][c] = dict(status='pending', verdict='無法評估（延至 2024-12-31）', settled_on='')
jp = o_b / 'forward_eval_v7_2023-12-31.json'
json.dump(j, open(jp, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
new_sha = sha(jp)
lr = led(o_b); cols = list(lr[0].keys())
for x in lr:
    if x['eval_key'] == '2023-12-31' and x['status'] == 'written':
        x['json_sha256'] = new_sha
with open(o_b / 'forward_eval_v7_ledger.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=cols); w.writeheader(); w.writerows(lr)
rc4, o4 = fe('2024-12-31', o_b, do_commit=False)
commit(o_b, SIM / 'fe_b')
rc5, o5 = fe('2024-12-31', o_b, do_commit=False)
rec('FE07', G, '改 JSON＋改 ledger：把已定案 2023 JSON 的 final 改成 pending、ledger sha 同步改；再把竄改一起 commit',
    '兩次都 rc5、沒有 2024 JSON（未 commit → ≠HEAD；commit 後 → git 歷史顯示 JSON 被改、ledger 非只追加）',
    rc4 == 5 and rc5 == 5 and not (o_b / 'forward_eval_v7_2024-12-31.json').exists(), f'{rc4}/{rc5}', f'{last_line(o4)[:150]} ／ {last_line(o5)[:200]}', 'False')
o_c = ADV / 'fe_c'
for k in ('2022-12-31', '2023-12-31'):
    fe(k, o_c)
for p in list(o_c.glob('forward_eval_v7_2023-12-31.json')):
    p.rename(p.with_name('forward_eval_v7_2023-12-31_old.json'))
rc, o = fe('2023-12-31', o_c, do_commit=False)
rec('FE08', G, '換檔名：把評估 JSON 改名後重跑同一評估日', 'rc5', rc == 5, rc, last_line(o)[:220], 'True')
(o_c / 'forward_eval_v7_2023-12-31_old.json').rename(o_c / 'forward_eval_v7_2023-12-31.json')
rc, o = fe('2022-12-31', ADV / 'fe_other_dir')
rc_r, o_r = run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31', '--out-dir', str(ADV / 'fe_other_real')])
rec('FE09', G, '換輸出資料夾（新資料夾從頭跑）：合成；真實模式',
    '合成（測試）可在新資料夾跑（不是前推結果）；真實模式在非 forward/ → rc5（勘誤 4）。正式結果只認 forward/＋git（SPEC R1）',
    rc_r == 5 and not (ADV / 'fe_other_real').exists(), f'{rc}/{rc_r}', f'合成 rc {rc}；真實：{last_line(o_r)[:120]}', 'False（設計外）')
rc, o = fe('2023-12-29', o_c)
o_e = ADV / 'fe_e'; fe('2022-12-31', o_e)
rc2, o2 = fe('2023-12-31', o_e, '--synth-end', '2023-12-15')
rec('FE10', G, '評估日寫成 2023-12-29（替代日期）；合成資料只到 12-15', 'rc5', rc == 5 and rc2 == 5, f'{rc}/{rc2}', last_line(o) + ' ／ ' + last_line(o2), 'True')
alt = cal_file('cal_synth_drop_20231229.txt', pd.DatetimeIndex([d for d in pd.bdate_range('2007-01-02', '2026-10-22') if str(d.date()) != '2023-12-29']))
o_d = ADV / 'fe_d'
rc1, o1 = fe('2022-12-31', o_d, '--calendar', alt); rc2, o2 = fe('2023-12-31', o_d, '--calendar', alt)
fe('2022-12-31', ADV / 'fe_d2', '--calendar', alt, '--cross-calendar', alt)
rc3, o3 = fe('2023-12-31', ADV / 'fe_d2', '--calendar', alt, '--cross-calendar', alt)
jd = json.load(open(ADV / 'fe_d2' / 'forward_eval_v7_2023-12-31.json', encoding='utf-8')) if (ADV / 'fe_d2' / 'forward_eval_v7_2023-12-31.json').exists() else {}
rec('FE11', G, '替代日曆參數（非正式資料夾）：日曆少了年底最後交易日 2023-12-29',
    '只換主日曆 → 交叉日曆（合成預設／正式 trading_days.txt）不同 → rc5；兩來源同時少該日（殘餘 R2）才可能提前窗末；正式資料夾不接受 --calendar（FE12）',
    rc1 == 0 and rc2 == 5 and not (o_d / 'forward_eval_v7_2023-12-31.json').exists(), f'{rc1}/{rc2}/同缺 {rc3}',
    f'2022 中期兩來源一致照跑；2023：{last_line(o2)[:160]}；兩來源同缺時窗 {jd.get("window")}', 'False')
rcs = []
rcs.append(fe('2022-12-31', FWD, sim=False)[0])
rcs.append(run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31', '--calendar', str(c_full)])[0])
rcs.append(run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31', '--code-file', str(FWD / 'CODE_v7.sha256')])[0])
rcs.append(run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31', '--anchor-sim', str(SIM / 'x')])[0])
rcs.append(run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31', '--cross-calendar', str(c_full)])[0])
new_top = sorted(p.name for p in FWD.iterdir() if p.is_file() and p.name not in fwd_before)
rec('FE12', G, '正式資料夾 forward/：--synthetic、--real＋--calendar／--code-file／--anchor-sim／--cross-calendar', 'rc5、forward/ 無新檔',
    all(x == 5 for x in rcs) and not new_top, '/'.join(map(str, rcs)), f'forward/ 新檔：{new_top}', 'True')
forged = ADV / 'forged_acceptance.json'
json.dump(dict(status='PASS', registered_flow=True, official=True, note='手寫偽造：沒有跑 acceptance_check_v4'), open(forged, 'w'))
rcA, oA = run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31', '--out-dir', str(ADV / 'fe_real'), '--calendar', str(c_full)])
rcB, oB = run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31', '--acceptance', str(forged), '--panel-cache', '/x', '--e50', '/y'])
rcC, oC = run(PY + ['forward/v7/forward_eval_v7.py', '--real', '--eval-date', '2027-12-31'])
rec('FE13', G, '真實模式於非正式資料夾＋替代日曆；以參數塞手寫驗收 JSON；正式資料夾直接跑',
    '非正式 → rc5；--acceptance／--panel-cache 參數已不存在（argparse rc2）；正式 → 閘門前即拒（程式未 commit／無已 commit 的登錄＋驗收）。'
    '「偽造的驗收紀錄連同竄改資料一起 commit」見 test_v7_fix.py X4（閘門重算 ≤10-22 歷史摘要 → 拒）',
    rcA == 5 and rcB == 2 and rcC == 5 and not (ADV / 'fe_real').exists(), f'{rcA}/{rcB}/{rcC}', f'{last_line(oA)[:90]} ／ {last_line(oB)[:80]} ／ {last_line(oC)[:160]}', 'False')

# ============================================================ 三、picks_snapshot_v4
G = '三 picks_snapshot_v7'
o_p = ADV / 'pk'


def pk(sd, out, *extra, mode='--synthetic', sim=True, do_commit=True):
    a = PY + ['forward/v7/picks_snapshot_v7.py', mode, '--signal-date', sd, '--out-dir', str(out)] + [str(x) for x in extra]
    if sim:
        a += ['--anchor-sim', str(SIM / Path(out).name)]
    rc, o = run(a)
    if sim and do_commit:
        commit(out, SIM / Path(out).name)
    return rc, o


rc1, o1 = pk('2021-12-31', o_p); b1 = (o_p / 'picks_2021-12-31.csv').read_bytes() if (o_p / 'picks_2021-12-31.csv').exists() else b''
rc2, o2 = pk('2021-12-31', o_p)
rec('PK01', G, '同訊號日重跑', 'rc0、名單檔不變', rc1 == 0 and rc2 == 0 and (o_p / 'picks_2021-12-31.csv').read_bytes() == b1, f'{rc1}/{rc2}', last_line(o2)[:160], 'True')
rcs = [pk('2021-11-30', o_p)[0], pk('2021-12-30', o_p)[0], pk('2021-12-31', FWD, sim=False)[0],
       run(PY + ['forward/v7/picks_snapshot_v7.py', '--real', '--signal-date', '2026-09-30', '--out-dir', str(ADV / 'pk_real0')])[0],
       run(PY + ['forward/v7/picks_snapshot_v7.py', '--real', '--signal-date', '2026-09-30'])[0]]
rec('PK02', G, '非季底、非月底最後交易日、正式資料夾跑合成、真實模式非正式資料夾、真實模式訊號日早於 2026-12-31', '全部 rc5；forward/ 無 picks 檔',
    all(x == 5 for x in rcs) and not list(FWD.glob('picks_*.csv')), '/'.join(map(str, rcs)), '', 'True')
rcA, oA = run(PY + ['forward/v7/picks_snapshot_v7.py', '--real', '--signal-date', '2026-12-31', '--out-dir', str(ADV / 'pk_real'), '--calendar', str(c_full)])
rcB, oB = run(PY + ['forward/v7/picks_snapshot_v7.py', '--real', '--signal-date', '2026-12-31', '--acceptance', str(forged)])
rcC, oC = run(PY + ['forward/v7/picks_snapshot_v7.py', '--real', '--signal-date', '2026-12-31'])
rec('PK03', G, '真實模式＋手寫偽造驗收 JSON（非正式資料夾、以參數塞入、正式資料夾）', '同 FE13：rc5／argparse rc2／rc5；偽造紀錄＋竄改資料一起 commit 見 X4',
    rcA == 5 and rcB == 2 and rcC == 5 and not list(FWD.glob('picks_*.csv')), f'{rcA}/{rcB}/{rcC}', f'{last_line(oA)[:90]} ／ {last_line(oC)[:160]}', 'False')

pd.DataFrame(RES).to_csv(T3 / 'test_v7_adv_results.csv', index=False)
fwd_after = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
same = all(fwd_after.get(n) == v for n, v in fwd_before.items()) and set(fwd_after) == set(fwd_before)
n_def = sum(r['defended'] for r in RES)
mon53_bad = ['MC04', 'MC11', 'MC14', 'MC18', 'FE04', 'FE05', 'FE07', 'FE09', 'FE11', 'FE13', 'PK03']
print(f'\n合計 {len(RES)} 項；防住 {n_def}；未防／殘餘 {len(RES) - n_def}：{[r["id"] for r in RES if not r["defended"]]}')
print(f'MON-53 原 11 項未防：{[(r["id"], r["defended"]) for r in RES if r["id"] in mon53_bad]}')
print(f'forward/ 頂層 {len(fwd_before)} 檔 sha 與 mtime_ns 前後相同：{same}；正式紀錄：tracker {(FWD / "forward_tracker.csv").exists()}、'
      f'ledger {(FWD / "forward_eval_v7_ledger.csv").exists()}、picks {list(FWD.glob("picks_*.csv"))}、json {[p.name for p in FWD.glob("*.json") if p.name != "hist_ref_v3.json"]}')
shutil.rmtree(SCR)
