#!/usr/bin/env python3
"""FWD-04：FWD-03 的 test_v4_regression.py 移植到 v5 工具（test_v4 原檔不改；逐項沿用原情境與預期）。v5 必要的介面調整：
  (v5-a) 程式在 forward/v5/、紀錄檔名改 v5；fwdv5lib 依明確路徑載入。
  (v5-b) monthly_check_v5 的 N2 終點延到凍結檔最後一日、另加 D13 位元組前綴與 D1 日報酬核對：合成含息檔一律以「該檔本身」為 --e50-ref（自我參考：N2／D13 成立、D1 無凍結檔之後的列），
         原情境（判斷、去重、mismatch）不受影響；N2／D13／D1 的拒絕情境另在 test_v5_dfix.py 驗證。
  (v5-c) D11（OHLC 對 tsd）與 D12（執行日須經日曆與 tsd 核對）：給 --ohlc 的情境，以該 OHLC 檔 2026-10-23 之後的列產生合成 tsd（每市場日 300 檔＋0050＝OHLC 值）傳 --tsd-daily，
         模擬「tsd 已更新到執行日、OHLC 與 tsd 相符」；M8b／M15 沿用合成停牌 tsd。
以下為 FWD-03 原說明：
FWD-02 的 test_v4_regression.py（44 項）移植到 v4 工具（test_v3 原檔不改；逐項沿用原情境與預期，只做下列必要的介面調整）：
  (v4-a) 程式換成 v4、以 importlib 依明確路徑載入（N11；不再 sys.path.insert）；紀錄檔名改 v4。
  (v4-b) monthly_check_v4 的 N2 歷史核對：合成 0050 含息檔以 --e50-ref 指定「同一合成序列的完整檔」為凍結參考（正式路徑＝git HEAD 的 e50_spliced.csv）；
         M16「不足 261 列」與 M17（另一合成序列）以該檔本身為參考，使原情境（rc 2／切換）不被 N2 先擋下。N1 的 tsd 用真實 tsd（合成日期在 tsd 之外 → 無 0050 列）。
  (v4-c) M8b／M15 的合成停牌日（2026-12）在真實 tsd 之外：v4 規定缺列日須是 tsd 確認的市場日才算停牌（否則 rc 2 等 tsd），
         故以 --tsd-daily 指向合成 tsd（該月每個合成市場日 300 檔、無 0050 列）以保留原情境。
以下為 FWD-02 原說明（v3 → v4 同理）：
  (a) 程式換成 v3（monthly_check_v4、forward_eval_v4、picks_snapshot_v4、acceptance_check_v4；fwdv3lib）。
  (b) monthly_check：測試日曆同時當交叉日曆傳入（--cross-calendar；v3 一律做交叉核對，正式路徑用 trading_days.txt）。
  (c) forward_eval／picks 合成鏈：v3 以「git 已 commit 版本」為準；測試資料夾以 --anchor-sim 模擬提交歷史，每次執行後由測試程式模擬「總監 commit」
      （fwdv3lib.sim_commit）；只有故意竄改（F4 刪 JSON、F7 改 JSON）那一步不 commit。
  (d) 真實模式閘門（F13、P5）：v3 真實模式只准輸出到 forward/、不再接受 --acceptance／--panel-cache；原「無驗收／驗收 FAIL／面板未涵蓋」三情境
      在非正式資料夾一律於第一步被拒（rc 5、無 JSON）；拒絕原因改由輸出擷取。
  (e) acceptance_check_v4 以測試模式（--out）執行；Z1 改為核對 forward/ 既有全部檔案（含 v2 檔與 v3 交付檔）sha 與 mtime 不變、頂層沒有新增正式紀錄。
python3 -I -B -W ignore test_v5_regression.py [輸出資料夾（預設本資料夾 test_v5/reg）] [替代 CODE 檔（開發用；正式測試不給）] > test_v5_regression_stdout.txt
重做 MON-51 發現的 monthly_check 5 個問題（T5b、T6、T7、T8、T9）與 forward_eval 3 個漏洞（延期未鎖定、--data-end 同月即可、刪檔可重跑），
並測 sha 核對、--assume-last 限制、execution 列、picks_snapshot、acceptance_check、正式資料夾保護。
不寫 agents/mix05/forward/ 下任何正式檔（開始與結束核對既有三檔 sha 與 mtime，並確認沒有產生 forward_tracker.csv 等正式輸出）。
擾動用的真實資料複本（0050 含息檔、面板）只放 scratchpad（暫存），不放本資料夾。"""
import sys, os, io, csv, json, shutil, hashlib, subprocess, time, contextlib
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
MIX5 = FWD.parent
OUT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent / 'reg'
CODE = sys.argv[2] if len(sys.argv) > 2 else None
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/fwd04_reg_scratch')
sys.pycache_prefix = '/nonexistent/fwd_v5_test_no_pyc'
import importlib.util  # noqa: E402
_s = importlib.util.spec_from_file_location('fwdv5lib', str(FWD / 'v5' / 'fwdv5lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv5lib'] = F; _s.loader.exec_module(F)
FV = F.load_module('forward_eval_v5')
PS = F.load_module('picks_snapshot_v5')
FE0 = sys.modules['forward_eval']
L = FE0.L; MX = FE0.MX; SL = MX.SL
PY = ['python3', '-I', '-B', '-W', 'ignore']
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
OFFICIAL_NEW = ['forward_tracker.csv', 'forward_eval_v2_ledger.csv', 'picks_ledger.csv']

for sub in ('mc', 'fe', 'fe_b', 'fe_c', 'fe_del', 'fe_real', 'pk', 'ac', 'sim'):
    if (OUT / sub).exists():
        shutil.rmtree(OUT / sub)
    (OUT / sub).mkdir(parents=True)
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
fwd_before = {p.name: (sha(p), p.stat().st_mtime) for p in FWD.iterdir() if p.is_file()}
SIMS = {}


def sim_of(out):
    return SIMS.setdefault(str(Path(out)), str(OUT / 'sim' / Path(out).name))


def commit(out):
    F.sim_commit(out, sim_of(out))


def cap(fn, *a, **k):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = fn(*a, **k)
    print(buf.getvalue(), end='')
    return rc, buf.getvalue().strip()
print(f'開始 {F.utc_now()}；輸出 {OUT}；CODE 檔 {CODE or F.CODE_V5}')
RES = []


def rec(group, tid, ref, expect, ok, detail):
    RES.append(dict(group=group, test=tid, mon51_ref=ref, expect=expect, ok=bool(ok), detail=str(detail).replace('\n', ' / ')[:700]))
    print(f"[{'通過' if ok else '失敗'}] {group} {tid}（{ref}）預期：{expect}｜{detail}", flush=True)


def rows(p):
    return F.read_rows(p)


# ====================================================================== 一、monthly_check_v2（合成 0050 含息檔＋合成交易日曆）
MC = FWD / 'v5' / 'monthly_check_v5.py'
D_MC = OUT / 'mc'
HOL = pd.to_datetime(['2026-01-01', '2026-02-16', '2026-02-17', '2026-02-18', '2026-02-19', '2026-02-20', '2026-04-03', '2026-10-09', '2027-01-01'])
CAL_DAYS = pd.bdate_range('2025-06-02', '2027-03-31').difference(HOL)


def wcal(name, days):
    p = D_MC / name
    p.write_text('\n'.join(d.strftime('%Y-%m-%d') for d in pd.DatetimeIndex(days)) + '\n', encoding='utf-8')
    return p


CAL = wcal('cal_full.txt', CAL_DAYS)
rng = np.random.default_rng(52)
S0 = pd.Series(100 * np.exp(np.cumsum(rng.normal(0.0008, 0.010, len(CAL_DAYS)))), index=CAL_DAYS)
E_REF = None   # v5：預設＝自我參考（見 v5-b）
exec(compile((FWD / 'test_v5' / 'v5fixtures.py').read_bytes(), 'v5fixtures.py', 'exec'), globals())
TSD_AUTO = {}


def mk(name, s, raw=None):
    p = D_MC / name
    if raw is not None:
        raw.to_csv(p, index=False)
    else:
        pd.DataFrame({'date': s.index.strftime('%Y-%m-%d'), 'adj': [repr(float(v)) for v in s.values]}).to_csv(p, index=False)
    return p


def ohlc_of(s, name, bump=None):
    r = np.random.default_rng(9)
    raw = s / 2.0
    o = raw.shift(1).fillna(raw.iloc[0]) * (1 + r.normal(0, 0.003, len(s)))
    if bump:
        o.loc[bump] *= 1.01
    df = pd.DataFrame({'date': s.index.strftime('%Y-%m-%d'), 'open': o.values, 'high': np.maximum(o, raw).values * 1.002,
                       'low': np.minimum(o, raw).values * 0.998, 'close': raw.values})
    p = D_MC / name
    df.to_csv(p, index=False)
    return p


def mc(month, e50, tracker, *extra, cal=CAL, ohlc=None, now=None, script=MC, code='default', ref='default'):
    cmd = PY + [str(script), '--month', month, '--e50', str(e50), '--tracker', str(tracker)]
    r_ = e50 if ref == 'default' else ref                                   # v5-b：自我參考
    if ohlc and '--tsd-daily' not in extra:                                  # v5-c：OHLC 情境的合成 tsd
        k = sha(ohlc)
        if k not in TSD_AUTO:
            TSD_AUTO[k] = tsd_from_ohlc(ohlc, SCR / f'tsd_auto_{len(TSD_AUTO)}')
        cmd += ['--tsd-daily', str(TSD_AUTO[k])]
    if r_ is not None and cal is not None:
        cmd += ['--e50-ref', str(r_)]
    if cal is not None:
        cmd += ['--calendar', str(cal), '--cross-calendar', str(cal)]
    if ohlc:
        cmd += ['--ohlc', str(ohlc)]
    if now:
        cmd += ['--now-utc', now]
    c = CODE if code == 'default' else code
    if c:
        cmd += ['--code-file', str(c)]
    p = subprocess.run(cmd + list(extra), capture_output=True, text=True, cwd=str(MIX5))
    return p.returncode, (p.stdout + p.stderr).strip()


def regime_mine(s, d):
    x = s[s.index <= pd.Timestamp(d)].to_numpy()
    ma = x[-200:].mean(); r = x[-1] / x[-61] - 1
    return 'bull' if (x[-1] > ma and r > 0) else ('bear' if (x[-1] < ma and r < 0) else 'range')


G = '一 monthly_check_v5'
E_REF = mk('e_ref_full_S0.csv', S0)     # v4 的完整參考檔（v5 不再預設使用，見 v5-b）
upto = lambda d: S0[S0.index <= pd.Timestamp(d)]
# --- M1 12-31 收盤當晚：日曆最後一日＝12-31（該月最後日曆日）→ 不需 --assume-last 即可確認（MON-51 T1 情境的改進）
cal_1231 = wcal('cal_to_1231.txt', CAL_DAYS[CAL_DAYS <= '2026-12-31'])
e_1231 = mk('e_to_1231.csv', upto('2026-12-31'))
tr = D_MC / 'tr_main.csv'
rc, out = mc('2026-12', e_1231, tr, cal=cal_1231)
R = rows(tr)
rec(G, 'M1', 'T1/T2', '12-31 日曆已更新到 12-31 → 寫 1 列 decision（calendar_last_calendar_day）、環境＝自寫公式、counted True、季底 True',
    rc == 0 and len(R) == 1 and R[0]['confirm'] == 'calendar_last_calendar_day' and R[0]['regime'] == regime_mine(S0, '2026-12-31')
    and R[0]['counted'] == 'True' and R[0]['quarter_end'] == 'True' and R[0]['decision_month'] == '2026-12',
    f"rc={rc}；列 {len(R)}；confirm {R[0]['confirm'] if R else None}；regime {R[0]['regime'] if R else None}／自寫 {regime_mine(S0, '2026-12-31')}")
b1 = tr.read_bytes()
# --- M2 1 月資料到（無 OHLC）→ decision 不重寫、execution 不寫佔位列
e_jan = mk('e_to_0108.csv', upto('2027-01-08'))
rc, out = mc('2026-12', e_jan, tr)
rec(G, 'M2', 'T3', '下月資料到但無 OHLC：不重寫 decision、不寫無價格的 execution 佔位列', rc == 0 and tr.read_bytes() == b1, f'rc={rc}；{out.splitlines()[-1]}')
# --- M3 有 OHLC → 補 execution（含息開盤＝開÷收×含息收），只追加
o1 = ohlc_of(upto('2027-01-08'), 'ohlc_to_0108.csv')
rc, out = mc('2026-12', e_jan, tr, ohlc=o1)
R = rows(tr); ex = [r for r in R if r['row_type'] == 'execution']
oo = pd.read_csv(o1).set_index('date')
okpx = bool(ex) and ex[0]['exec_date'] == '2027-01-04' and abs(float(ex[0]['e50_tr_open']) - oo.loc['2027-01-04', 'open'] / oo.loc['2027-01-04', 'close'] * S0.loc['2027-01-04']) < 1e-9
rec(G, 'M3', 'T3', '補 execution 一列、執行日＝2027-01-04（01-01 休市）、含息開盤正確、舊內容為前綴', rc == 0 and len(R) == 2 and okpx and tr.read_bytes().startswith(b1),
    f"rc={rc}；列 {[r['row_type'] for r in R]}；執行日 {ex[0]['exec_date'] if ex else None}（市場次一交易日 {ex[0]['exec_date_market'] if ex else None}）")
b3 = tr.read_bytes()
rc, out = mc('2026-12', e_jan, tr, ohlc=o1)
rec(G, 'M4', 'T4', '第三次跑：不寫任何列', rc == 0 and tr.read_bytes() == b3, f'rc={rc}')
# --- M5 OHLC 開盤價被修正 → mismatch_exec 只記一次
o2 = ohlc_of(upto('2027-01-08'), 'ohlc_bumped.csv', bump='2027-01-04')
rc1, _ = mc('2026-12', e_jan, tr, ohlc=o2)
rc2, _ = mc('2026-12', e_jan, tr, ohlc=o2)
R = rows(tr)
rec(G, 'M5', '新增', '執行價被修正：寫 mismatch_exec 一次、再跑不重複、rc 3', rc1 == 3 and rc2 == 3 and sum(r['row_type'] == 'mismatch_exec' for r in R) == 1 and tr.read_bytes().startswith(b3),
    f"rc {rc1}/{rc2}；列 {[r['row_type'] for r in R]}")
b5 = tr.read_bytes()
# --- M6（MON-51 T5／T5b）資料修正致環境不同 → mismatch 一次；同內容再跑不重複追加
s6 = S0.copy(); seg = s6.loc['2026-11-01':'2026-12-31']; s6.loc[seg.index] = seg * np.linspace(1, 0.6, len(seg))
e6 = mk('e_T5_revised.csv', s6[s6.index <= '2027-01-08'])
rc1, out1 = mc('2026-12', e6, tr)
rc2, out2 = mc('2026-12', e6, tr)
rc3, out3 = mc('2026-12', e6, tr)
R = rows(tr)
nmis = sum(r['row_type'] == 'mismatch' for r in R)
rec(G, 'M6', 'T5/T5b', '資料修正致環境不同：mismatch 只寫 1 列（重跑 3 次）、每次 rc 3、原 decision 不動',
    regime_mine(s6, '2026-12-31') != regime_mine(S0, '2026-12-31') and (rc1, rc2, rc3) == (3, 3, 3) and nmis == 1 and tr.read_bytes().startswith(b5),
    f"新環境 {regime_mine(s6, '2026-12-31')}（原 {regime_mine(S0, '2026-12-31')}）；rc {rc1}/{rc2}/{rc3}；mismatch 列數 {nmis}（v1 為每跑一次多一列）")
# --- M7（MON-51 T6）過早 --assume-last：12-30 當月底 → v2 拒絕（12-31 為平日，日曆尚未更新）
tr7 = D_MC / 'tr_T6.csv'
cal_1230 = wcal('cal_to_1230.txt', CAL_DAYS[CAL_DAYS <= '2026-12-30'])
e_1230 = mk('e_to_1230.csv', upto('2026-12-30'))
rc, out = mc('2026-12', e_1230, tr7, '--assume-last', cal=cal_1230, now='2026-12-30T10:00:00Z')
rec(G, 'M7a', 'T6', '12-30 誤用 --assume-last（月底還有平日 12-31）→ 拒絕、不寫', rc == 2 and not tr7.exists(), f'rc={rc}；{out.splitlines()[-1]}')
# 即使日曆本身漏了 12-31（錯誤日曆讓 12-30 成為「確認」的月底）寫了 12-30，之後正確資料到 → 同月 mismatch，不會出現第二列 decision
cal_bad = wcal('cal_missing_1231.txt', CAL_DAYS[CAL_DAYS != '2026-12-31'])
e_no1231 = mk('e_no_1231.csv', S0[(S0.index <= '2027-01-08') & (S0.index != '2026-12-31')])
rc1, out1 = mc('2026-12', e_no1231, tr7, cal=cal_bad)
rc2, out2 = mc('2026-12', e_jan, tr7)
R = rows(tr7); dec = [r for r in R if r['row_type'] == 'decision']; mis = [r for r in R if r['row_type'] == 'mismatch']
rec(G, 'M7b', 'T6', '同月先寫 12-30、後正確資料判 12-31：以月份去重 → 只有 1 列 decision＋1 列 mismatch（含 decision_date 差異）、rc 3',
    rc1 == 0 and rc2 == 3 and len(dec) == 1 and len(mis) == 1 and 'decision_date' in mis[0]['note'],
    f"rc {rc1}/{rc2}；decision {[(r['decision_date'], r['confirm']) for r in dec]}；mismatch {len(mis)}（v1：兩列 decision、無 mismatch）")
# --- M8（MON-51 T7）0050 檔缺月底當日（日曆有）→ 拒寫
tr8 = D_MC / 'tr_T7.csv'
e_to1230 = mk('e_to_1230.csv', S0[S0.index <= '2026-12-30'])
rc, out = mc('2026-12', e_to1230, tr8)
rec(G, 'M8', 'T7', '0050 檔只到 12-30、日曆有 12-31（資料未更新或停牌，尚無其後的列）→ rc 2、不寫（v1 默默用 12-30）', rc == 2 and not tr8.exists(), f'rc={rc}；{out.splitlines()[-1]}')
# --- M8b（FWD-02；FORWARD_SPEC_v3 三-4 機械規則，取代 v2 的「rc 2、總監決定」）0050 檔缺 12-31 但有其後的列（停牌）→ 向前帶計算、note halted_ffill
TSD_SYN = SCR / 'tsd_syn'
(TSD_SYN / '2026').mkdir(parents=True, exist_ok=True)
_dd = [d for d in CAL_DAYS if d.year == 2026 and d.month == 12]
pd.DataFrame([dict(date=d.strftime('%Y-%m-%d'), code=f'S{k:04d}', market='twse', open=10.0, high=10.0, low=10.0, close=10.0, change=0.0, volume=1000.0, amount=1e4)
              for d in _dd for k in range(300)]   # v5：tsd 欄位齊全（D7 用 volume）
             ).to_parquet(TSD_SYN / '2026' / '2026-12.parquet', index=False)
tr8b = D_MC / 'tr_T7b.csv'
rc, out = mc('2026-12', e_no1231, tr8b, '--tsd-daily', TSD_SYN)
R = [r for r in rows(tr8b) if r['row_type'] == 'decision']
rec(G, 'M8b', 'T7／三-4', '0050 檔缺 12-31、有 2027-01 的列（＝12-31 停牌）→ rc 0、decision 12-31、以 12-30 含息收盤向前帶（＝引擎口徑）、note halted_ffill',
    rc == 0 and len(R) == 1 and R[0]['decision_date'] == '2026-12-31' and 'halted_ffill' in R[0]['note'] and R[0]['regime'] == R[0]['regime_engine_basis']
    and abs(float(R[0]['e50_tr_close']) - float(S0['2026-12-30'])) < 1e-6,
    f"rc={rc}；{[(r['decision_date'], r['regime'], r['regime_engine_basis'], r['e50_tr_close'], r['note'][:80]) for r in R]}")
# --- M9（MON-51 T8）空白值 → 報錯
tr9 = D_MC / 'tr_T8.csv'
raw = pd.DataFrame({'date': upto('2027-01-08').index.strftime('%Y-%m-%d'), 'adj': [repr(float(v)) for v in upto('2027-01-08').values]})
r9 = raw.copy(); r9.loc[r9.date == '2026-12-31', 'adj'] = ''
e9 = mk('e_T8_blank_1231.csv', None, r9)
rc1, out1 = mc('2026-12', e9, tr9)
r9b = raw.copy(); r9b.loc[r9b.date == '2026-03-05', 'adj'] = '  '
e9b = mk('e_T8_blank_0305.csv', None, r9b)
rc2, out2 = mc('2026-12', e9b, tr9)
rec(G, 'M9', 'T8', '月底當日 adj 空白、或任一列空白 → rc 4 報錯、不寫（v1 dropna 默默改用前一日）', rc1 == 4 and rc2 == 4 and not tr9.exists(),
    f'rc {rc1}/{rc2}；{out1.splitlines()[-1]}')
# --- M10（MON-51 T9）同日重複列 → 報錯（不同值、相同值都報錯）
tr10 = D_MC / 'tr_T9.csv'
r10 = pd.concat([raw, pd.DataFrame({'date': ['2026-12-31'], 'adj': [repr(float(S0.loc['2026-12-31'] * 0.5))]})], ignore_index=True)
rc1, out1 = mc('2026-12', mk('e_T9_dup_diff.csv', None, r10), tr10)
r10b = pd.concat([raw, raw[raw.date == '2026-06-10']], ignore_index=True)
rc2, out2 = mc('2026-12', mk('e_T9_dup_same.csv', None, r10b), tr10)
rec(G, 'M10', 'T9', '同日兩列（不同值／相同值）→ rc 4 報錯、不寫（v1 默默取後一列）', rc1 == 4 and rc2 == 4 and not tr10.exists(), f'rc {rc1}/{rc2}；{out1.splitlines()[-1]}')
# --- M11 非交易日列（週六假列）→ 報錯
r11 = pd.concat([raw, pd.DataFrame({'date': ['2026-12-05'], 'adj': ['123.4']})], ignore_index=True).sort_values('date')
rc, out = mc('2026-12', mk('e_weekend_row.csv', None, r11), D_MC / 'tr_weekend.csv')
rec(G, 'M11', '新增（GOV-01 G02/G03 類）', '0050 檔有週六假列 → rc 4、不寫', rc == 4 and not (D_MC / 'tr_weekend.csv').exists(), f'rc={rc}；{out.splitlines()[-1]}')
# --- M12 sha 核對：被修改的程式複本 → 拒寫；依賴檔 sha 登記不符 → 拒寫
tdir = D_MC / 'tamper'; tdir.mkdir()
tcopy = tdir / 'monthly_check_v5.py'
tcopy.write_text(MC.read_text(encoding='utf-8') + '\n# tampered\n', encoding='utf-8')
rc1, out1 = mc('2026-12', e_jan, D_MC / 'tr_sha.csv', script=tcopy)
code_src = Path(CODE) if CODE else F.CODE_V5
fake = D_MC / 'CODE_v2_fake_mix05lib.txt'
fake.write_text('\n'.join(('0' * 64 + '  mix05lib.py') if l.endswith('  mix05lib.py') else l for l in code_src.read_text(encoding='utf-8').splitlines()) + '\n', encoding='utf-8')
rc2, out2 = mc('2026-12', e_jan, D_MC / 'tr_sha.csv', code=fake)
rec(G, 'M12', 'sha 只記不比', '程式被改（複本）或依賴檔 sha 與 CODE_v2 不符 → rc 5、不寫', rc1 == 5 and rc2 == 5 and not (D_MC / 'tr_sha.csv').exists(),
    f'rc {rc1}/{rc2}；{out1.splitlines()[-1][:160]}')
# --- M13 --assume-last 限制與日後複核
trA = D_MC / 'tr_assume.csv'
cal_0129 = wcal('cal_to_0129.txt', CAL_DAYS[CAL_DAYS <= '2027-01-29'])
cal_0128 = wcal('cal_to_0128.txt', CAL_DAYS[CAL_DAYS <= '2027-01-28'])
e_0129 = mk('e_to_0129.csv', upto('2027-01-29'))
e_0128 = mk('e_to_0128.csv', upto('2027-01-28'))
rcA, outA = mc('2027-01', e_0129, trA, cal=cal_0129)
rcB, outB = mc('2027-01', e_0128, trA, '--assume-last', cal=cal_0128, now='2027-01-28T12:00:00Z')
rcC, outC = mc('2027-01', e_0129, trA, '--assume-last', cal=cal_0129, now='2027-01-29T04:00:00Z')
nA = trA.exists()
rcD, outD = mc('2027-01', e_0129, trA, '--assume-last', cal=cal_0129, now='2027-01-29T08:00:00Z')
R1 = rows(trA)
e_feb = mk('e_to_0205.csv', upto('2027-02-05'))
rcE, outE = mc('2027-01', e_feb, trA)
rcF, outF = mc('2027-01', e_feb, trA)
R2 = rows(trA)
rec(G, 'M13', '--assume-last 限制', '01-29（週五，月底 01-31 週日）：無 --assume-last → 2；01-28 用 → 拒（還有平日）；01-29 收盤前用 → 拒；收盤後用 → 寫 manual_assume_last；'
    '2 月日曆到 → 追加 1 列 confirm（再跑不重複）',
    (rcA, rcB, rcC) == (2, 2, 2) and not nA and rcD == 0 and R1[0]['confirm'] == 'manual_assume_last' and rcE == 0 and rcF == 0
    and [r['row_type'] for r in R2].count('confirm') == 1,
    f"rc {rcA}/{rcB}/{rcC}/{rcD}/{rcE}/{rcF}；列 {[r['row_type'] for r in R2]}；拒絕訊息 {outC.splitlines()[-1][:90]}")
# 週六補班日：人工假設 02-26（週五）為月底，實際 02-27（週六補班）才是 → 日後複核寫 mismatch
trS = D_MC / 'tr_saturday.csv'
cal_sat = wcal('cal_sat_makeup.txt', CAL_DAYS.union(pd.DatetimeIndex(['2027-02-27'])))
S_sat = pd.concat([S0, pd.Series([S0.loc['2027-02-26'] * 0.97], index=pd.DatetimeIndex(['2027-02-27']))]).sort_index()
cal_0226 = wcal('cal_to_0226.txt', CAL_DAYS[CAL_DAYS <= '2027-02-26'])
rc1, _ = mc('2027-02', mk('e_to_0226.csv', upto('2027-02-26')), trS, '--assume-last', cal=cal_0226, now='2027-02-26T09:00:00Z')
rc2, out2 = mc('2027-02', mk('e_sat.csv', S_sat[S_sat.index <= '2027-03-05']), trS, cal=cal_sat)
R = rows(trS)
rec(G, 'M14', '--assume-last 限制', '人工假設錯誤（實際有週六補班）→ 日曆複核寫 mismatch（decision_date 02-26→02-27）、rc 3', rc1 == 0 and rc2 == 3 and [r['row_type'] for r in R] == ['decision', 'mismatch'],
    f"rc {rc1}/{rc2}；列 {[(r['row_type'], r['decision_date']) for r in R]}")
# --- M15 0050 停牌（非月底日）：允許，記引擎口徑環境
s15 = S0[(S0.index <= '2027-01-08') & ~S0.index.isin(pd.to_datetime(['2026-12-14', '2026-12-15', '2026-12-16']))]
tr15 = D_MC / 'tr_suspend.csv'
rc, out = mc('2026-12', mk('e_suspend.csv', s15), tr15, '--tsd-daily', TSD_SYN)
R = rows(tr15)
rec(G, 'M15', 'D8', '0050 月中停牌 3 日（市場照常）：仍以 0050 檔列判斷、另記引擎口徑（向前帶到市場日曆）環境', rc == 0 and R and R[0]['regime_engine_basis'] in ('bull', 'range', 'bear'),
    f"rc={rc}；regime {R[0]['regime'] if R else None}；引擎口徑 {R[0]['regime_engine_basis'] if R else None}")
# --- M16 其他沿用檢查（T10～T13、T15）
e_short = mk('e_short.csv', S0[(S0.index >= '2026-03-02') & (S0.index <= '2027-01-08')])
rc10, _ = mc('2026-12', e_short, D_MC / 'tr_T10.csv', ref=e_short)
rc11, _ = mc('2027-06', e_jan, D_MC / 'tr_T11.csv')
rc12, _ = mc('2026-11', e_jan, D_MC / 'tr_T12.csv')
R12 = rows(D_MC / 'tr_T12.csv')
rc15, _ = mc('2026-12', e_jan, D_MC / 'tr_x.txt')
rec(G, 'M16', 'T10/T11/T12/T15', '不足 261 列 → 2；日曆無該月 → 2；2026-11 counted False；tracker 非 .csv → 5',
    rc10 == 2 and rc11 == 2 and rc12 == 0 and R12 and R12[0]['counted'] == 'False' and '定版前' in R12[0]['note'] and rc15 == 5 and not (D_MC / 'tr_x.txt').exists(),
    f'rc {rc10}/{rc11}/{rc12}/{rc15}')
found = None
for sd in range(1, 400):
    s13 = pd.Series(100 * np.exp(np.cumsum(np.random.default_rng(1000 + sd).normal(0, 0.015, len(CAL_DAYS)))), index=CAL_DAYS)
    for m in pd.period_range('2026-08', '2027-01', freq='M'):
        d = s13[s13.index.to_period('M') == m].index[-1]; dp = s13[s13.index.to_period('M') == m - 1].index[-1]
        a, b = regime_mine(s13, dp), regime_mine(s13, d)
        if a != b and 'bull' not in (a, b):
            found = (str(m), a, b, sd); break
    if found:
        break
e13 = mk('e_T13.csv', s13)
rc13, _ = mc(found[0], e13, D_MC / 'tr_T13.csv', ref=e13)
R13 = rows(D_MC / 'tr_T13.csv')
rec(G, 'M17', 'T13', '盤整↔空頭：M3_switch False、M4_switch True', rc13 == 0 and R13[0]['M3_switch'] == 'False' and R13[0]['M4_switch'] == 'True', f'{found}')
# --- M18 正式 tracker 保護（不得建立正式檔）
rc1, out1 = mc('2026-12', e_jan, F.OFFICIAL_TRACKER)                                  # 帶 --calendar
rc2, out2 = mc('2026-12', e_jan, F.OFFICIAL_TRACKER, cal=None, now='2027-01-05T00:00:00Z')
rec(G, 'M18', '新增', '正式 tracker 帶替代日曆或 --now-utc → rc 5、正式 forward_tracker.csv 未建立', rc1 == 5 and rc2 == 5 and not F.OFFICIAL_TRACKER.exists(), f'rc {rc1}/{rc2}')
# --- M20 舊版（v1 欄位）tracker：v2 不追加（表頭不同 → rc 5、檔案不變）
trV1 = D_MC / 'tr_v1_format.csv'
shutil.copy2(FWD / 'selftest_pre_forward.csv', trV1)
bv = trV1.read_bytes()
rc, out = mc('2026-12', e_jan, trV1)
rec(G, 'M20', '新增', 'v1 格式的 tracker（表頭不同）→ rc 5、不追加、檔案不變', rc == 5 and trV1.read_bytes() == bv, out.splitlines()[-1][:120])
# --- M19 真實 0050 含息檔（本機既有，只到 2026-11-20）＋真實市場日曆冒煙測試（測試 tracker；定版前月份）
e_real = SL.E50_SPLICED
trR = D_MC / 'tr_real_smoke.csv'
rcR1, outR1 = mc('2026-10', e_real, trR, cal=None)
rcR2, outR2 = mc('2026-11', e_real, trR, cal=None)
R = rows(trR)
v1 = rows(FWD / 'selftest_pre_forward.csv')[0]
rec(G, 'M19', '真實冒煙', '真實檔 2026-10：日曆確認 10-30、環境與 v1 自測列相同（bull）、counted False；2026-11：日曆有 11-30 但 0050 檔只到 11-20 → rc 2',
    rcR1 == 0 and R and R[0]['decision_date'] == '2026-10-30' and R[0]['regime'] == v1['regime'] and abs(float(R[0]['ma200']) - float(v1['ma200'])) < 1e-9
    and R[0]['counted'] == 'False' and rcR2 == 2,
    f"rc {rcR1}/{rcR2}；{(R[0]['decision_date'], R[0]['confirm'], R[0]['regime'], R[0]['calendar_last_date'], R[0]['calendar_check']) if R else None}；11 月：{outR2.splitlines()[-1][:120]}")

# ====================================================================== 二、forward_eval_v2（合成；評估年 2022 中期、2023 主、2024、2025 最終；起點 2021-12-31）
G = '二 forward_eval_v5'
MX.END = SL.END = pd.Timestamp('2026-10-22')
D0 = L.make_synth(seed=5)


def craft(D0, amp, per, crash=0.25, rise=0.0003):
    """合成 0050：2021-06～2023 平穩小漲（E2、E3 不成立）→ 2024Q1 跌 25% → 2024 其餘在低檔正弦震盪 → 2025 起緩漲。"""
    D = dict(D0); IDX = D['IDX']; E = D['E50C'].copy(); r = np.random.default_rng(77)
    a, b, c, d = (int(np.searchsorted(IDX.values, np.datetime64(x))) for x in ('2021-06-01', '2024-01-01', '2024-04-01', '2025-01-01'))
    lv = E[a - 1]; base = None
    for t in range(a, len(E)):
        if t < b:
            lv *= np.exp(0.0005 + r.normal(0, 0.002))
        elif t < c:
            lv *= np.exp(np.log(1 - crash) / (c - b) + r.normal(0, 0.003))
        elif t >= d:
            lv *= np.exp(rise + r.normal(0, 0.002))
        E[t] = lv if not (c <= t < d) else base * (1 + amp * np.sin(2 * np.pi * (t - c) / per))
        if t == c - 1:
            base = lv
    ok = D['E50_OK']; h = np.where(~ok)[0]; E[h] = E[h[0] - 1]
    D['E50C'] = E; prev = np.r_[E[0], E[:-1]]
    D['E50O'] = prev * (1 + r.normal(0, 0.002, len(E))); D['E50O'][~ok] = prev[~ok]
    return D


DA = craft(D0, 0.06, 63)
DB = craft(D0, 0.08, 42)
FEA, FEB, FEC, FED = OUT / 'fe', OUT / 'fe_b', OUT / 'fe_c', OUT / 'fe_del'


def fe(key, out, D=None, commit_after=True, **kw):
    rc = FV.run('synthetic', key, out, code_file=CODE, D_synth=D, anchor_sim=sim_of(out), **kw)
    if commit_after:
        commit(out)                     # 模擬總監 commit
    return rc


def J(out, key):
    p = FV.json_path(out, key)
    return json.load(open(p, encoding='utf-8')) if p.exists() else None


# F1 順序：沒有前一評估日 JSON → 拒跑
rc = fe('2023-12-31', FEA, DA)
led = rows(FV.ledger_path(FEA))
rec(G, 'F1', '漏洞 1（延期未鎖定）', '先跑主評估（沒有中期 JSON）→ 拒跑、ledger 記 refused、沒有 JSON', rc == 5 and led[-1]['status'] == 'refused' and J(FEA, '2023-12-31') is None,
    led[-1]['reason'][:120])
# 名單當期留存（供 F 系列核對）：2021-12-31、2022-03-31 用 picks_snapshot 寫進同一資料夾
for sd in ('2021-12-31', '2022-03-31'):
    PS.run('synthetic', sd, FEA, code_file=CODE, D=DA, anchor_sim=sim_of(FEA)); commit(FEA)
rc = fe('2022-12-31', FEA, DA)
JA0 = J(FEA, '2022-12-31')
rec(G, 'F2', 'PREREG 六-3', '中期 2022：寫 JSON、verdict 只描述、不判定', rc == 0 and JA0 and all(JA0['final'][c]['status'] == 'interim' for c in ('M3', 'M4')),
    f"{JA0['overall'] if JA0 else None}；窗末 {JA0['window']['end'] if JA0 else None}")
rc = fe('2022-12-31', FEA, DA)
rec(G, 'F3', '漏洞 3（刪檔可重跑）', '同一評估日再跑 → 拒跑', rc == 5, rows(FV.ledger_path(FEA))[-1]['reason'][:100])
# F4 刪檔：另一資料夾跑中期後刪 JSON，再跑仍拒（ledger 有 written）
fe('2022-12-31', FED, DA)
FV.json_path(FED, '2022-12-31').unlink()
rc, o4 = cap(fe, '2022-12-31', FED, DA, commit_after=False)
rec(G, 'F4', '漏洞 3（刪檔可重跑）', '刪除 JSON 後重跑 → 仍拒跑（v3：已 commit 的 JSON 在工作目錄被刪 → 拒；ledger 有 written）', rc == 5 and not FV.json_path(FED, '2022-12-31').exists(), o4.splitlines()[-1][:160])
# F5 窗末鎖定：資料只到 12-15 → 拒；日曆沒有下一年日期 → 拒；面板與日曆不同 → 拒
rc1 = fe('2023-12-31', FEA, DA, synth_end='2023-12-15')
calX = FEA / 'cal_to_20231228.txt'; calX.write_text('\n'.join(d.strftime('%Y-%m-%d') for d in pd.bdate_range('2007-01-02', '2023-12-28')) + '\n', encoding='utf-8')
rc2 = fe('2023-12-31', FEA, DA, calendar=calX)
calY = FEA / 'cal_missing_20230615.txt'; calY.write_text('\n'.join(d.strftime('%Y-%m-%d') for d in pd.bdate_range('2007-01-02', '2026-10-22') if d != pd.Timestamp('2023-06-15')) + '\n', encoding='utf-8')
rc3 = fe('2023-12-31', FEA, DA, calendar=calY)
led = rows(FV.ledger_path(FEA))
# 對照：v1 evaluate 對「評估日 2023-12-31、資料只到 12-15」照跑（同月即可）
MX.END = SL.END = pd.Timestamp('2023-12-15')
Dv1 = F.truncate_synth(DA, '2023-12-15')
Rv1 = FE0.evaluate(Dv1, '2023-12-31', start='2021-12-31')
rec(G, 'F5', '漏洞 2（--data-end 同月即可）', '資料只到 2023-12-15 → 拒；日曆無 2024 日期（無法確認年底）→ 拒；面板與日曆差 1 日 → 拒（v1 同情境照跑、窗末 12-15）',
    (rc1, rc2, rc3) == (5, 5, 5) and J(FEA, '2023-12-31') is None,
    f"v2 拒絕原因：{led[-3]['reason'][:60]}／{led[-2]['reason'][:60]}／{led[-1]['reason'][:60]}；v1 窗末 {Rv1['window']['end']}")
# F6 主評估 2023（兩格都無法評估 → 暫定）
rc = fe('2023-12-31', FEA, DA)
JA1 = J(FEA, '2023-12-31')
rec(G, 'F6', 'PREREG 六-3', '主評估：窗末＝日曆該年最後交易日 2023-12-29；兩格無法評估 → pending、整體「暫定」；名單核對 2022-03-31 相同、其他沒有留存檔',
    rc == 0 and JA1['window']['end'] == '2023-12-29' and all(JA1['final'][c]['status'] == 'pending' for c in ('M3', 'M4')) and JA1['overall'].startswith('暫定')
    and JA1['picks_audit'].get('2022-03-31', {}).get('status') == '相同',
    f"{JA1['overall']}；E2_parts M3 {JA1['cells']['M3'].get('E2_parts')}；picks_audit {{{', '.join(f'{k}: {v['status']}' for k, v in JA1['picks_audit'].items())}}}")
# F7 前一 JSON 被改 → 拒；還原後才可跑
p1 = FV.json_path(FEA, '2023-12-31'); orig = p1.read_bytes()
p1.write_bytes(orig.replace('暫定'.encode(), '成立'.encode(), 1))
rc1 = fe('2024-12-31', FEA, DA, commit_after=False)
p1.write_bytes(orig)
rc2 = fe('2024-12-31', FEA, DA)
JA2 = J(FEA, '2024-12-31')
rec(G, 'F7', '漏洞 1', '前一評估日 JSON 被改（sha 與 ledger 不符）→ 拒跑；還原後 2024：M4 定案、M3 仍無法評估（延至 2025）', rc1 == 5 and rc2 == 0
    and JA2['final']['M4']['status'] == 'settled' and JA2['final']['M3']['status'] == 'pending',
    f"2024：M3 {JA2['final']['M3']['verdict']}、M4 {JA2['final']['M4']['verdict']}；整體 {JA2['overall']}")
# F8 最終 2025：M4 沿用 2024 定案（不重算、不寫新數字）；M3 仍無法評估 → 未能驗證（結案）
rc = fe('2025-12-31', FEA, DA)
JA3 = J(FEA, '2025-12-31')
MX.END = SL.END = pd.Timestamp('2025-12-31')
Rv1b = FE0.evaluate(F.truncate_synth(DA, '2025-12-31'), '2025-12-31', start='2021-12-31')
rec(G, 'F8', '漏洞 1', '最終日：已定案格（M4）沿用、無新數字；未定案格（M3）仍無法評估 → 未能驗證（結案）；整體合併',
    rc == 0 and JA3['cells']['M4'].get('locked') is True and 'strict' not in JA3['cells']['M4'] and JA3['final']['M4']['verdict'] == JA2['final']['M4']['verdict']
    and JA3['final']['M4']['settled_on'] == '2024-12-31' and JA3['final']['M3']['status'] == 'closed_unverified',
    f"M4 {JA3['final']['M4']}；M3 {JA3['final']['M3']['verdict']}；整體 {JA3['overall']}（v1 同日會把 M4 重判為 {Rv1b['cells']['M4']['verdict']}）")
rc = fe('2025-12-31', FEA, DA)
rec(G, 'F9', '漏洞 3', '最終日再跑 → 拒跑', rc == 5, rows(FV.ledger_path(FEA))[-1]['reason'][:80])
# F10 另一路徑：2025 時 M3 通過 → 部分成立
for k in ('2022-12-31', '2023-12-31', '2024-12-31', '2025-12-31'):
    rcb = fe(k, FEB, DB)
JB = J(FEB, '2025-12-31')
rec(G, 'F10', '漏洞 1（overall 合併）', '路徑 B：M4 2024 定案不通過（2025 沿用）、M3 2025 通過 → 整體「部分成立」', JB and JB['final']['M3']['verdict'] == '通過'
    and JB['cells']['M4'].get('locked') and JB['overall'] == '部分成立', f"{JB['final'] if JB else None}；{JB['overall'] if JB else None}")
# F11 兩格都已定案 → 拒跑之後的評估日（v1 會重判、判定翻轉）
fe('2022-12-31', FEC, None); fe('2023-12-31', FEC, None)
JC = J(FEC, '2023-12-31')
rc = fe('2024-12-31', FEC, None)
MX.END = SL.END = pd.Timestamp('2024-12-31')
Rv1c = FE0.evaluate(F.truncate_synth(D0, '2024-12-31'), '2024-12-31', start='2021-12-31')
rec(G, 'F11', '漏洞 1（MON-51 判定會翻轉）', '預設合成（seed 5）2023 兩格都定案 → 2024 拒跑', rc == 5 and all(JC['final'][c]['status'] == 'settled' for c in ('M3', 'M4')),
    f"2023 定案 {{M3: {JC['final']['M3']['verdict']}, M4: {JC['final']['M4']['verdict']}}}；v1 若 2024 重跑 M3 會變成 {Rv1c['cells']['M3']['verdict']}；v2 {rows(FV.ledger_path(FEC))[-1]['reason'][:60]}")
# F12 程式被改 → 拒；正式資料夾保護
tdir = FEA / 'tamper'; tdir.mkdir()
(tdir / 'forward_eval_v5.py').write_text((FWD / 'v5' / 'forward_eval_v5.py').read_text(encoding='utf-8') + '\n# tampered\n', encoding='utf-8')
cmd = PY + [str(tdir / 'forward_eval_v5.py'), '--synthetic', '--eval-date', '2022-12-31', '--out-dir', str(tdir), '--anchor-sim', str(OUT / 'sim' / 'tamper')] + (['--code-file', CODE] if CODE else [])
p = subprocess.run(cmd, capture_output=True, text=True, cwd=str(MIX5))
rc2 = FV.run('synthetic', '2027-12-31', F.FWD, code_file=CODE)
rec(G, 'F12', 'sha／正式資料夾', '被改的程式複本 → rc 5、無 JSON；對正式 forward/ 跑合成 → rc 5、forward/ 不產生 ledger／JSON',
    p.returncode == 5 and not FV.json_path(tdir, '2022-12-31').exists() and rc2 == 5 and not (F.FWD / 'forward_eval_v5_ledger.csv').exists(),
    f'rc {p.returncode}/{rc2}；{p.stdout.strip().splitlines()[-1][:120]}')
# F13 真實模式的資料閘門：沒有驗收 PASS → 拒；有驗收但面板未涵蓋 2027 年底 → 拒（只讀面板日期軸，不跑引擎）
FER = OUT / 'fe_real'
calR = FER / 'cal_synthetic_to_2028.txt'; calR.write_text('\n'.join(d.strftime('%Y-%m-%d') for d in pd.bdate_range('2026-01-02', '2028-03-31')) + '\n', encoding='utf-8')
rc1, r1 = cap(FV.run, 'real', '2027-12-31', FER, calendar=calR, code_file=CODE)

# ====================================================================== 三、picks_snapshot（合成）
G3 = '三 picks_snapshot_v5'
PK = OUT / 'pk'
rc = PS.run('synthetic', '2021-12-31', PK, code_file=CODE, D=D0, anchor_sim=sim_of(PK)); commit(PK)
p = PK / 'picks_2021-12-31.csv'
R = rows(p); b = p.read_bytes()
MX.END = SL.END = pd.Timestamp('2022-01-01')
mine, _ = PS.compute_picks(F.truncate_synth(D0, '2022-01-01'), pd.Timestamp('2021-12-31'))
JC0 = J(FEC, '2022-12-31')
rec(G3, 'P1', 'PREREG 八-4', '第一次：寫 version 1 共 10 列（記產生時間、sha）；名單＝forward_eval 同日 picks', rc == 0 and len(R) == 10 and set(r['version'] for r in R) == {'1'}
    and [r['code'] for r in R] == [x['code'] for x in JC0['picks']['2021-12-31']],
    f"{[r['code'] for r in R]}；generated_utc {R[0]['generated_utc']}；lag_days {R[0]['lag_days']}")
rc = PS.run('synthetic', '2021-12-31', PK, code_file=CODE, D=D0, anchor_sim=sim_of(PK)); commit(PK)
rec(G3, 'P2', 'PREREG 八-4', '重跑相同 → 不寫（rc 0、檔案位元組不變）', rc == 0 and p.read_bytes() == b, f'rc={rc}')
D2 = dict(D0); D2['PER'] = D0['PER'] * np.random.default_rng(3).uniform(0.3, 3, D0['PER'].shape)
rc = PS.run('synthetic', '2021-12-31', PK, code_file=CODE, D=D2, anchor_sim=sim_of(PK)); commit(PK)
R = rows(p)
rec(G3, 'P3', 'PREREG 八-4', '資料修正致名單不同 → 追加 version 2（rc 3）、version 1 不動（舊內容為前綴）', rc == 3 and p.read_bytes().startswith(b) and set(r['version'] for r in R) == {'1', '2'},
    f"v2 名單 {[r['code'] for r in R if r['version'] == '2']}")
rc4 = PS.run('synthetic', '2021-11-30', PK, code_file=CODE, D=D0, anchor_sim=sim_of(PK)); commit(PK)
rc5 = PS.run('synthetic', '2021-12-30', PK, code_file=CODE, D=D0, anchor_sim=sim_of(PK)); commit(PK)
rc6 = PS.run('synthetic', '2022-03-31', PK, code_file=CODE, D=F.truncate_synth(D0, '2022-03-30'), anchor_sim=sim_of(PK)); commit(PK)
rc7 = PS.run('synthetic', '2022-03-31', F.FWD, code_file=CODE, D=D0)
led = rows(PK / 'picks_ledger.csv')
rec(G3, 'P4', '新增', '非季底月 → 拒；非月底最後交易日 → 拒；面板不含訊號日 → 拒；正式資料夾跑合成 → 拒且不產生檔', (rc4, rc5, rc6, rc7) == (5, 5, 5, 5)
    and not (F.FWD / 'picks_ledger.csv').exists() and not list(F.FWD.glob('picks_*.csv')),
    ' ／ '.join(r['reason'][:50] for r in led if r['status'] == 'refused'))
rc8, r8 = cap(PS.run, 'real', '2026-12-31', PK, calendar=calR, code_file=CODE)

# ====================================================================== 四、acceptance_check（本機既有歷史資料；擾動複本放 scratchpad）
G4 = '四 acceptance_check_v5'
AC = OUT / 'ac'
AC_PY = FWD / 'v5' / 'acceptance_check_v5.py'


def acc(panel, e50, out):
    cmd = PY + [str(AC_PY), '--panel-cache', str(panel), '--e50', str(e50), '--out', str(out)] + (['--code-file', CODE] if CODE else [])
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=str(MIX5))
    return p.returncode, (p.stdout + p.stderr).strip()


t = time.time()
rcA, outA = acc(SL.CACHE, SL.E50_SPLICED, AC / 'acceptance_current_inputs.json')
JAc = json.load(open(AC / 'acceptance_current_inputs.json', encoding='utf-8'))
rec(G4, 'A1', 'MON-51 建議 5', '現有輸入（面板到 2026-10-22、含息檔到 11-20）重跑 → nav_hist.csv.gz 15 欄 4,619 日 CSV 逐位元組相同 → PASS',
    rcA == 0 and JAc['status'] == 'PASS' and JAc['A']['bytes_identical'], f"{outA.splitlines()[0]}（{time.time() - t:.0f} 秒）")
e_pert = SCR / 'e50_perturbed.csv'
df = pd.read_csv(SL.E50_SPLICED, dtype=str)
i = int(np.where(df['date'] == '2016-03-15')[0][0]); df.loc[i, 'adj'] = repr(float(df.loc[i, 'adj']) * 1.01)
df.to_csv(e_pert, index=False)
rcB, outB = acc(SL.CACHE, e_pert, AC / 'acceptance_e50_perturbed.json')
JB_ = json.load(open(AC / 'acceptance_e50_perturbed.json', encoding='utf-8'))
pc = SCR / 'panel_perturbed'; pc.mkdir()
z = dict(np.load(Path(SL.CACHE) / 'panel_cs.npz', allow_pickle=False))
IDXz = pd.DatetimeIndex(z['IDX']); ti = int(IDXz.get_loc(pd.Timestamp('2016-06-15')))
C = z['C'].copy(); nfin = int(np.isfinite(C[ti]).sum()); C[ti] = C[ti] * 1.03; z['C'] = C
np.savez(pc / 'panel_cs.npz', **z)
for f_ in ('innov.npz', 'e50_ohlc.csv'):
    shutil.copy2(Path(SL.CACHE) / f_, pc / f_)
rcC, outC = acc(pc, SL.E50_SPLICED, AC / 'acceptance_panel_perturbed.json')
JC_ = json.load(open(AC / 'acceptance_panel_perturbed.json', encoding='utf-8'))
rec(G4, 'A2', 'MON-51 建議 5', '含息檔 2016-03-15 改 1%、或面板 2016-06-15 全部收盤 ×1.03 → FAIL（rc 1），列出最大差與第一個差異日',
    rcB == 1 and JB_['status'] == 'FAIL' and rcC == 1 and JC_['status'] == 'FAIL',
    f"含息擾動：第一差異日 {JB_['A'].get('first_diff_date')}、最大差 {JB_['A'].get('max_abs_diff_all')}；面板擾動（{nfin} 檔）：第一差異日 {JC_['A'].get('first_diff_date')}、差異日數 {JC_['A'].get('n_days_diff')}")
rcD, outD = acc(SL.CACHE, SL.E50_SPLICED, AC / 'acceptance_current_inputs.json')
rec(G4, 'A3', '只新建', '同一輸出檔再跑 → 拒寫（rc 5）', rcD == 5, outD.splitlines()[-1][:80])
# 真實模式閘門（F13 續、P5）
# v3 真實模式不接受 --acceptance：以「驗收 FAIL 的 JSON」「驗收 PASS 的 JSON」兩情境各跑一次（JSON 只能經已 commit 的 forward/ ledger 生效；非正式資料夾一律拒）
rc2, r2 = cap(FV.run, 'real', '2027-12-31', FER, calendar=calR, code_file=CODE)
rc3, r3 = cap(FV.run, 'real', '2027-12-31', FER, calendar=calR, code_file=CODE)
rec(G, 'F13', '載入層閘門', '真實模式：無驗收紀錄 → 拒；驗收 FAIL／輸入 sha 不同 → 拒；驗收 PASS 但面板只到 2026-10-22（未涵蓋 2027 年底）→ 拒；皆不寫 JSON',
    (rc1, rc2, rc3) == (5, 5, 5) and not list(FER.glob('forward_eval_v2_*.json')), f'{r1[:50]}／{r2[:50]}／{r3[:70]}')
rc9, r9 = cap(PS.run, 'real', '2026-12-31', PK, calendar=calR, code_file=CODE)
rec(G3, 'P5', '載入層閘門', '真實模式：無驗收 → 拒；驗收 PASS 但面板不含 2026-12-31 → 拒', rc8 == 5 and rc9 == 5, f'{r8[:60]}／{r9[:80]}')

# ====================================================================== 五、正式檔未動
G5 = '五 正式紀錄檔'
fwd_after = {p.name: (sha(p), p.stat().st_mtime) for p in FWD.iterdir() if p.is_file()}
three = ('FORWARD_SPEC.txt', 'monthly_check_log.txt', 'selftest_pre_forward.csv')
new_official = [n for n in fwd_after if n not in fwd_before]
OFFICIAL_NEW = OFFICIAL_NEW + ['forward_eval_v5_ledger.csv', 'acceptance_v5_ledger.csv', 'inputs_registry_v5.csv']
rec(G5, 'Z1', 'T14', 'forward/ 既有全部檔（原三檔、v2 檔、v3 交付檔）sha 與 mtime 不變；forward/ 頂層沒有新增任何檔（無 forward_tracker.csv、ledger、picks、評估 JSON、驗收 JSON）',
    all(fwd_before[n] == fwd_after[n] for n in fwd_before) and not new_official and not any((FWD / n).exists() for n in OFFICIAL_NEW)
    and not any(F.is_record(n) for n in fwd_after),
    f"三檔 sha {[fwd_after[n][0][:12] for n in three]}；既有 {len(fwd_before)} 檔全同；新增 {new_official}")
pd.DataFrame(RES).to_csv(OUT.parent / 'test_v5_regression_results.csv', index=False)
print(f"結束 {F.utc_now()}：{sum(r['ok'] for r in RES)}／{len(RES)} 通過 → {OUT.parent / 'test_v5_regression_results.csv'}")
shutil.rmtree(SCR)
