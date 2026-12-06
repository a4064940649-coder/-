#!/usr/bin/env python3
"""MON-51 monthly_check.py 合成資料測試（只用合成 0050 含息／OHLC 檔；輸出全部在 mon51/mc_test/，不碰 agents/mix05/forward/）。
python3 -I -B mon51_mc_test.py > mc_test_stdout.txt
以子程序執行研究員的 monthly_check.py（python3 -I -B，--tracker 指到 mon51/mc_test/），環境另以本檔自寫公式核對。"""
import sys, os, csv, hashlib, subprocess, shutil
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
MC = HERE.parent.parent / 'mix05' / 'monthly_check.py'
FWD = HERE.parent.parent / 'mix05' / 'forward'
OUT = HERE / 'mc_test'
if OUT.exists():
    shutil.rmtree(OUT)
OUT.mkdir()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
fwd_before = {p.name: (sha(p), p.stat().st_mtime) for p in FWD.iterdir()}
code_sha = dict(l.split()[::-1] for l in open(MC.parent / 'CODE.sha256', encoding='utf-8') if l.strip() and not l.startswith('#'))
print('monthly_check.py sha256', sha(MC), '＝CODE.sha256', sha(MC) == code_sha['monthly_check.py'])
src = MC.read_text(encoding='utf-8')
print('程式碼含網路模組（urllib／requests／socket／http）：', any(k in src for k in ('urllib', 'requests', 'socket', 'http.client')))

rng = np.random.default_rng(51)
days = pd.bdate_range('2025-06-02', '2027-02-26')


def mk(path, s, ohlc=None):
    pd.DataFrame({'date': s.index.strftime('%Y-%m-%d'), 'adj': s.values}).to_csv(path, index=False)
    if ohlc is not None:
        ohlc.to_csv(str(path).replace('.csv', '_ohlc.csv'), index=False)


def walk(drift=0.0006, vol=0.012, seed=1):
    r = np.random.default_rng(seed).normal(drift, vol, len(days))
    return pd.Series(100 * np.exp(np.cumsum(r)), index=days)


def ohlc_of(s):
    raw = s / 2.0
    o = raw.shift(1).fillna(raw.iloc[0]) * (1 + rng.normal(0, 0.003, len(s)))
    return pd.DataFrame({'date': s.index.strftime('%Y-%m-%d'), 'open': o.values, 'high': np.maximum(o, raw).values * 1.002,
                         'low': np.minimum(o, raw).values * 0.998, 'close': raw.values})


def regime_mine(s, d):
    x = s[s.index <= pd.Timestamp(d)].to_numpy()
    ma = x[-200:].mean(); r = x[-1] / x[-61] - 1
    return 'bull' if (x[-1] > ma and r > 0) else ('bear' if (x[-1] < ma and r < 0) else 'range')


def run(month, e50, tracker, *extra, ohlc=None):
    cmd = ['python3', '-I', '-B', str(MC), '--month', month, '--e50', str(e50), '--tracker', str(tracker),
           '--ohlc', str(ohlc) if ohlc else str(OUT / 'no_such_ohlc.csv'), *extra]
    p = subprocess.run(cmd, capture_output=True, text=True, cwd=str(OUT))
    return p.returncode, (p.stdout + p.stderr).strip()


def rows(tr):
    if not Path(tr).exists():
        return []
    return list(csv.DictReader(open(tr, newline='', encoding='utf-8')))


res = []
def rec(name, ok, detail):
    res.append(dict(test=name, ok=ok, detail=detail.replace('\n', ' / ')[:600]))
    print(f"[{'通過' if ok else '發現'}] {name}：{detail}")


s0 = walk(seed=1)
ol = ohlc_of(s0)
# ---- T1 12 月資料只到 12-31、無下月、未給 --assume-last → 拒寫
e1 = OUT / 'e_T1.csv'; mk(e1, s0[s0.index <= '2026-12-31'])
tr = OUT / 'tr_main.csv'
rc, out = run('2026-12', e1, tr)
rec('T1 無下月資料且未 --assume-last → 回傳 2、不寫檔', rc == 2 and not tr.exists(), f'rc={rc}；{out}')
# ---- T2 --assume-last → 1 列 decision；環境＝自寫公式
rc, out = run('2026-12', e1, tr, '--assume-last')
R = rows(tr)
rec('T2 --assume-last 寫 1 列 decision、counted True、季底 True、環境＝自寫公式',
    rc == 0 and len(R) == 1 and R[0]['row_type'] == 'decision' and R[0]['counted'] == 'True' and R[0]['quarter_end'] == 'True' and R[0]['regime'] == regime_mine(s0, '2026-12-31')
    and R[0]['confirm'] == 'manual_assume_last', f"rc={rc}；列 {len(R)}；regime {R[0]['regime'] if R else None}／自寫 {regime_mine(s0, '2026-12-31')}")
b2 = tr.read_bytes()
# ---- T3 下月資料＋OHLC 到 → 不重寫 decision、補 execution（含息開盤＝開÷收×含息收）
e3 = OUT / 'e_T3.csv'; mk(e3, s0[s0.index <= '2027-01-08'], ol)
rc, out = run('2026-12', e3, tr, ohlc=OUT / 'e_T3_ohlc.csv')
R = rows(tr); ex = [r for r in R if r['row_type'] == 'execution']
o = ol.set_index('date').loc['2027-01-01'] if '2027-01-01' in set(ol.date) else None
ed = ex[0]['exec_date'] if ex else None
okpx = bool(ex) and abs(float(ex[0]['e50_tr_open']) - float(ol.set_index('date').loc[ed, 'open']) / float(ol.set_index('date').loc[ed, 'close']) * float(s0.loc[ed])) < 1e-6
rec('T3 重跑：decision 不重寫、補 execution 一列、價格正確、檔頭以前內容不變（只追加）',
    rc == 0 and len(R) == 2 and len(ex) == 1 and okpx and tr.read_bytes().startswith(b2), f'rc={rc}；列 {len(R)}；執行日 {ed}（2027-01-01 為合成工作日）')
b3 = tr.read_bytes()
# ---- T4 第三次 → 不寫
rc, out = run('2026-12', e3, tr, ohlc=OUT / 'e_T3_ohlc.csv')
rec('T4 第三次跑：不寫任何列', rc == 0 and tr.read_bytes() == b3, f'rc={rc}')
# ---- T5 資料被改（環境不同）→ mismatch 列、回傳 3、原列不動；再跑一次
s5 = s0.copy(); s5.loc['2026-11-01':'2026-12-31'] *= np.linspace(1, 0.6, len(s5.loc['2026-11-01':'2026-12-31']))
e5 = OUT / 'e_T5.csv'; mk(e5, s5[s5.index <= '2027-01-08'])
rc, out = run('2026-12', e5, tr)
R = rows(tr)
rec('T5 資料修正致環境不同：寫 mismatch 列、回傳 3、原 decision 列不變',
    rc == 3 and [r['row_type'] for r in R] == ['decision', 'execution', 'mismatch'] and tr.read_bytes().startswith(b3), f"rc={rc}；新環境 {regime_mine(s5, '2026-12-31')}；列型 {[r['row_type'] for r in R]}")
rc, out = run('2026-12', e5, tr)
R = rows(tr)
rec('T5b 同一份修正資料再跑：又追加一列相同 mismatch（重複列）', False if sum(r['row_type'] == 'mismatch' for r in R) > 1 else True,
    f"rc={rc}；mismatch 列數 {sum(r['row_type'] == 'mismatch' for r in R)}（每跑一次就多一列；不影響判定，但 tracker 會累積重複）")
# ---- T6 過早 --assume-last（12-30 當成月底），之後真資料含 12-31 → 同月第二列 decision、無 mismatch
tr6 = OUT / 'tr_T6.csv'
e6a = OUT / 'e_T6a.csv'; mk(e6a, s0[s0.index <= '2026-12-30'])
rc1, out1 = run('2026-12', e6a, tr6, '--assume-last')
rc2, out2 = run('2026-12', e3, tr6)
R = rows(tr6); dec = [r for r in R if r['row_type'] == 'decision']
rec('T6 誤用 --assume-last（12-30 非月底）後，正確資料到：同月出現兩列 decision 且沒有 mismatch 列',
    not (len(dec) == 2 and not any(r['row_type'] == 'mismatch' for r in R)),
    f"rc {rc1}/{rc2}；decision 列 {[(r['decision_date'], r['regime'], r['confirm']) for r in dec]}；mismatch {sum(r['row_type']=='mismatch' for r in R)}（比對鍵是 decision_date 不是月份）")
# ---- T7 檔案缺真正最後交易日（12-31 缺列、已有 1 月資料）→ 以 12-30 判斷、file_has_next_month，無警告
tr7 = OUT / 'tr_T7.csv'
s7 = s0[(s0.index <= '2027-01-08') & (s0.index != '2026-12-31')]
e7 = OUT / 'e_T7.csv'; mk(e7, s7)
rc, out = run('2026-12', e7, tr7)
R = rows(tr7)
rec('T7 0050 檔缺月底當日（停牌或資料漏列）：程式以檔內最後一列（12-30）判斷且標 file_has_next_month、無任何警告',
    not (rc == 0 and R and R[0]['decision_date'] == '2026-12-30'), f"rc={rc}；decision_date {R[0]['decision_date'] if R else None} confirm {R[0]['confirm'] if R else None}（沒有交易所日曆核對；要到 forward_eval 的 tracker_audit 才會發現）")
# ---- T8 月底當日含息值為空白（NaN）→ 被 dropna 默默丟掉
tr8 = OUT / 'tr_T8.csv'
s8 = s0[s0.index <= '2027-01-08'].copy(); s8.loc['2026-12-31'] = np.nan
e8 = OUT / 'e_T8.csv'; mk(e8, s8)
rc, out = run('2026-12', e8, tr8)
R = rows(tr8)
rec('T8 月底當日 adj 為空白：該列被丟棄、以前一日判斷、無警告', not (rc == 0 and R and R[0]['decision_date'] == '2026-12-30'), f"rc={rc}；decision_date {R[0]['decision_date'] if R else None}")
# ---- T9 重複日期：取最後一列、無警告
tr9 = OUT / 'tr_T9.csv'
s9 = s0[s0.index <= '2027-01-08']
df9 = pd.DataFrame({'date': s9.index.strftime('%Y-%m-%d'), 'adj': s9.values})
df9 = pd.concat([df9, pd.DataFrame({'date': ['2026-12-31'], 'adj': [s9.loc['2026-12-31'] * 0.5]})], ignore_index=True)
e9 = OUT / 'e_T9.csv'; df9.to_csv(e9, index=False)
rc, out = run('2026-12', e9, tr9)
R = rows(tr9)
rec('T9 同一日期兩列（不同值）：靜默取檔案中較後一列、無警告', not (rc == 0 and R and abs(float(R[0]['e50_tr_close']) - s9.loc['2026-12-31'] * 0.5) < 1e-6),
    f"rc={rc}；採用值 {R[0]['e50_tr_close'] if R else None}（原值 {s9.loc['2026-12-31']:.4f}、重複列 {s9.loc['2026-12-31']*0.5:.4f}）")
# ---- T10 資料不足 261 列
tr10 = OUT / 'tr_T10.csv'
e10 = OUT / 'e_T10.csv'; mk(e10, s0[(s0.index >= '2026-03-02') & (s0.index <= '2027-01-08')])
rc, out = run('2026-12', e10, tr10)
rec('T10 不足 200＋60 列 → 回傳 2、不寫', rc == 2 and not tr10.exists(), f'rc={rc}；{out}（PREREG 寫「錯誤」，程式為回傳 2＝資料不足，可接受）')
# ---- T11 檔內沒有該月
rc, out = run('2027-06', e3, OUT / 'tr_T11.csv')
rec('T11 檔內沒有該月 → 回傳 2、不寫', rc == 2 and not (OUT / 'tr_T11.csv').exists(), f'rc={rc}；{out}')
# ---- T12 定版前月份 counted False
tr12 = OUT / 'tr_T12.csv'
rc, out = run('2026-11', e3, tr12)
R = rows(tr12)
rec('T12 2026-11（定版前）counted False、note 標示', rc == 0 and R and R[0]['counted'] == 'False' and '定版前' in R[0]['note'], f"rc={rc}；counted {R[0]['counted'] if R else None}")
# ---- T13 M3 切換只看目標：盤整→空頭 M3 不算切換、M4 算
tr13 = OUT / 'tr_T13.csv'
found = None
for sd in range(1, 300):
    s13 = walk(drift=0.0, vol=0.015, seed=1000 + sd)
    for m in pd.period_range('2026-08', '2027-01', freq='M'):
        d = s13[s13.index.to_period('M') == m].index[-1]; dp = s13[s13.index.to_period('M') == m - 1].index[-1]
        a, b = regime_mine(s13, dp), regime_mine(s13, d)
        if a != b and 'bull' not in (a, b):
            found = (str(m), a, b, sd); break
    if found:
        break
if found:
    e13 = OUT / 'e_T13.csv'; mk(e13, s13)
    rc, out = run(found[0], e13, tr13)
    R = rows(tr13)
    rec('T13 盤整↔空頭：M3_switch False、M4_switch True', rc == 0 and R[0]['M3_switch'] == 'False' and R[0]['M4_switch'] == 'True', f'{found}；M3 {R[0]["M3_switch"]} M4 {R[0]["M4_switch"]}')
else:
    rec('T13 盤整↔空頭（合成序列沒有出現，未測）', True, '跳過')
# ---- T14 只寫 tracker：其他資料夾不動
fwd_after = {p.name: (sha(p), p.stat().st_mtime) for p in FWD.iterdir()}
rec('T14 agents/mix05/forward/ 全部檔案 sha 與 mtime 未變', fwd_before == fwd_after, f'{len(fwd_after)} 檔')
rc, out = run('2026-12', e3, OUT / 'tr_x.txt')
rec('T15 tracker 不是 .csv → 拒絕（assert）', rc != 0 and not (OUT / 'tr_x.txt').exists(), f'rc={rc}')
# ---- T16 script_sha256／prereg_sha256 欄位
R = rows(tr)
rec('T16 列內 script_sha256＝CODE.sha256、prereg_sha256＝PREREG.sha256（但程式只記錄、不比對；被改也照寫）',
    R[0]['script_sha256'] == code_sha['monthly_check.py'] and R[0]['prereg_sha256'] == open(MC.parent / 'PREREG.sha256').read().split()[0], 'OK')
pd.DataFrame(res).to_csv(HERE / 'mc_test_results.csv', index=False)
print(f"合計 {sum(r['ok'] for r in res)}／{len(res)} 項符合預期；「發現」＝程式行為與 PREREG／穩健設計不符或有漏洞")
