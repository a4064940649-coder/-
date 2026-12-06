#!/usr/bin/env python3
"""MON-54 monthly_check_v3（12-31 首判）獨立攻擊＋正式模式只讀驗證。
測試模式：tracker、日曆、0050 檔都在 scratchpad/mon54_mc（--tracker 非 forward_tracker.csv、--calendar／--cross-calendar 為合成檔）。
0050 含息檔：凍結 e50_spliced.csv（到 11-20）＋tsd_extra 0050 收盤比延伸到 12-04（真實）＋12-07～2027-01-08 合成隨機漫步（種子 54）。
合成日曆：主日曆（真實，到 12-04）＋12-07～12-31 平日＋2027-01-04～01-08。
正式模式（forward/）只跑：monthly_check_v3 --dry、以及一定被拒、不會寫檔的 picks／acceptance／forward_eval 正式呼叫；前後核對 forward/ 頂層檔 sha＋mtime。
輸出：mc_results.csv。python3 -I -B mon54_mc_attacks.py"""
import os, sys, csv, glob, shutil, hashlib, subprocess
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = RS / 'agents/data_monitor/mon54'
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon54_mc')
E50 = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
PY = ['python3', '-I', '-B', '-W', 'ignore']
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
sys.path.insert(0, str(FWD)); sys.path.insert(0, str(MIX5))
sys.pycache_prefix = '/nonexistent/mon54_no_pyc'
import fwdv3lib as F  # noqa: E402

RES = []
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
snap = lambda: {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
FWD0 = snap()


def rec(i, grp, what, expect, got, defect, detail):
    RES.append(dict(id=i, group=grp, attack=what, expect_safe=expect, observed=got, defect=defect, detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'★缺陷' if defect else '防住'}] {i} {what} → {got}；{str(detail)[:300]}", flush=True)


def run(args):
    p = subprocess.run([str(a) for a in args], cwd=MIX5, capture_output=True, text=True, timeout=1800)
    return p.returncode, (p.stdout + p.stderr).strip()


# ---------------------------------------------------------------- 輸入
cal_real = F.load_calendar_primary()['dates']
syn = list(pd.bdate_range('2026-12-07', '2026-12-31')) + list(pd.bdate_range('2027-01-04', '2027-01-08'))
CAL = sorted(set(cal_real[cal_real <= '2026-12-04']) | set(syn))
rows = []
for f in sorted(glob.glob(str(RS / 'raw/tsd_extra/daily/2026/2026-1[12].parquet'))):
    x = pd.read_parquet(f, columns=['date', 'code', 'open', 'high', 'low', 'close'])
    rows.append(x[x['code'] == '0050'])
t = pd.concat(rows); t['date'] = pd.to_datetime(t['date'].astype(str)); t = t.set_index('date').sort_index()
e = pd.read_csv(E50, parse_dates=['date']).set_index('date')['adj']
for d in t.index[t.index > e.index[-1]]:
    prev = t.index[t.index < d][-1]
    e.loc[d] = e.iloc[-1] * t.loc[d, 'close'] / t.loc[prev, 'close']
rng = np.random.default_rng(54)
ohlc = t[['open', 'high', 'low', 'close']].copy()
for d in [x for x in syn]:
    r = rng.normal(0.004, 0.012)
    c = ohlc['close'].iloc[-1] * (1 + r); o = ohlc['close'].iloc[-1] * (1 + rng.normal(0, 0.004))
    ohlc.loc[d] = [o, max(o, c) * 1.003, min(o, c) * 0.997, c]
    e.loc[d] = e.iloc[-1] * (1 + r)
e = e.sort_index()


def wcal(name, dates):
    p = SCR / name; p.write_text(''.join(f'{pd.Timestamp(d).date()}\n' for d in sorted(dates))); return p


def we50(name, ser):
    p = SCR / name; ser.rename('adj').rename_axis('date').reset_index().assign(date=lambda x: x['date'].dt.strftime('%Y-%m-%d')).to_csv(p, index=False); return p


def wohlc(name, df):
    p = SCR / name; df.rename_axis('date').reset_index().assign(date=lambda x: x['date'].dt.strftime('%Y-%m-%d')).to_csv(p, index=False); return p


C_FULL = wcal('cal_full.txt', CAL)
C_1231 = wcal('cal_to1231.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-31')])
C_HOL = wcal('cal_hol1231.txt', [d for d in CAL if d != pd.Timestamp('2026-12-31')])
E_1231 = we50('e50_to1231.csv', e[e.index <= '2026-12-31'])
E_0104 = we50('e50_to0104.csv', e[e.index <= '2027-01-04'])
O_0104 = wohlc('ohlc_to0104.csv', ohlc[ohlc.index <= '2027-01-04'])
NOW1231 = '2026-12-31T10:00:00Z'; NOW0104 = '2027-01-04T10:00:00Z'
N = [0]


def mc(e50p, cal, cross, now, *extra, month='2026-12', tracker=None):
    N[0] += 1
    tr = tracker or (SCR / f'trk_{N[0]:02d}.csv')
    rc, o = run(PY + ['forward/monthly_check_v3.py', '--month', month, '--e50', e50p, '--tracker', tr, '--calendar', cal, '--cross-calendar', cross,
                      '--now-utc', now, *extra])
    rws = F.read_rows(tr) if Path(tr).exists() else []
    return rc, o, rws, tr


def dec(rws, typ='decision'):
    r = [x for x in rws if x['row_type'] == typ]
    return r[0] if r else {}


# ---------------------------------------------------------------- M01 正常首判（12-31 晚）＋01-04 執行列
rc, o, rws, tr = mc(E_1231, C_1231, C_1231, NOW1231)
d0 = dec(rws)
rec('M01', '首判流程', '12-31 晚：主＝交叉日曆到 12-31、含息檔到 12-31', 'rc0 decision（confirm＝last_calendar_day）', f"rc{rc} {d0.get('decision_date')} {d0.get('regime')} {d0.get('confirm')}",
    not (rc == 0 and d0.get('decision_date') == '2026-12-31'), o.splitlines()[0] if o else '')
REG0 = d0.get('regime')
rc, o, rws, _ = mc(E_0104, C_FULL, C_FULL, NOW0104, '--ohlc', O_0104, tracker=tr)
ex = dec(rws, 'execution')
rec('M01b', '首判流程', '01-04 晚：同 tracker 加 --ohlc 重跑', 'rc0、decision 一致不重寫、execution 01-04',
    f"rc{rc} 列 {[x['row_type'] for x in rws]} exec {ex.get('exec_date')}", not (rc == 0 and ex.get('exec_date') == '2027-01-04' and len(rws) == 2), o[-300:])

# ---------------------------------------------------------------- 三-4 停牌規則：漏列被當停牌
e_no1231 = e[(e.index <= '2027-01-04') & (e.index != '2026-12-31')]
E_NO = we50('e50_no1231.csv', e_no1231)
rc, o, rws, _ = mc(E_NO, C_FULL, C_FULL, NOW0104, '--ohlc', O_0104)
d = dec(rws)
rec('M02', '0050 停牌規則', '含息檔漏 12-31（OHLC 檔與 tsd 都顯示 0050 當日有成交），但已有 01-04', 'rc4／rc2（資料缺漏不得當停牌）',
    f"rc{rc} {d.get('decision_date')} {d.get('regime')} close {d.get('e50_tr_close')}", rc == 0, d.get('note', o[-300:]))
e_nodec = e[(e.index <= '2027-01-04') & ~((e.index >= '2026-12-01') & (e.index <= '2026-12-31'))]
E_NODEC = we50('e50_nodec.csv', e_nodec)
rc, o, rws, _ = mc(E_NODEC, C_FULL, C_FULL, NOW0104)
d = dec(rws)
rec('M03', '0050 停牌規則', '含息檔整個 12 月（21 個交易日）都沒有列、但有 01-04', 'rc4（不可能是停牌）',
    f"rc{rc} {d.get('decision_date')} {d.get('regime')} close {d.get('e50_tr_close')}（11-30 收 {e.loc['2026-11-30']:.4f}）", rc == 0, d.get('note', o[-300:]))
rc, o, rws, _ = mc(we50('e50_no1231_noafter.csv', e[e.index <= '2026-12-30']), C_FULL, C_FULL, NOW0104)
rec('M04', '0050 停牌規則', '含息檔只到 12-30（之後無列）', 'rc2', f'rc{rc}', rc != 2, o[-200:])
# 回補：停牌判定後含息檔補上 12-31 → mismatch 留痕（三-4 (d)）
rc1, o1, rws, trh = mc(E_NO, C_FULL, C_FULL, NOW0104)
rc2_, o2, rws2, _ = mc(E_0104, C_FULL, C_FULL, NOW0104, tracker=trh)
rec('M04b', '0050 停牌規則', '先以漏列版（12-31 無列、有 01-04）寫 halted_ffill，再以補上 12-31 的檔重跑', 'SPEC 三-4 (d)：重跑會產生 mismatch 列（rc3）留痕',
    f"rc{rc1}→rc{rc2_} 列 {[x['row_type'] for x in rws2]}（舊列 close {dec(rws).get('e50_tr_close')}、新檔 12-31 收 {e.loc['2026-12-31']:.4f}）",
    rc2_ == 0 and 'mismatch' not in [x['row_type'] for x in rws2], 'KEYS 只比 decision_date／regime／權重，收盤、均線不同但環境相同即「一致」→ 無任何留痕；halted_ffill 列永遠留在 tracker')

# ---------------------------------------------------------------- 月中漏列（非月底）
e_gap = e[(e.index <= '2026-12-31') & ~((e.index >= '2026-12-10') & (e.index <= '2026-12-24'))]
rc, o, rws, _ = mc(we50('e50_gap1210_1224.csv', e_gap), C_1231, C_1231, NOW1231)
d = dec(rws)
rec('M05', '含息檔完整性', '含息檔漏 12-10～12-24（11 個交易日），12-31 有列', 'rc4（含息檔應涵蓋判斷日前 260 個交易日的每一日或明示停牌）',
    f"rc{rc} {d.get('regime')}（正常 {REG0}）ma200 {d.get('ma200')} ret60 {d.get('ret60')}", rc == 0, f"note＝「{d.get('note', '')}」")

# ---------------------------------------------------------------- ≤10-22 歷史被改（月檢不核對 0050 含息檔歷史）
x = e[e.index <= '2026-12-31'].copy()
pos = np.arange(len(x)); k = len(x) - 1
win = (pos >= k - 200) & (pos <= k - 62)
for mult in (1.10, 1.25, 1.5, 0.8, 0.6):
    y = x.copy(); y[win] = y[win] * mult
    rc, o, rws, _ = mc(we50(f'e50_hist_x{mult}.csv', y), C_1231, C_1231, NOW1231)
    d = dec(rws)
    if rc == 0 and d.get('regime') != REG0:
        break
rec('M06', '含息檔完整性', f'含息檔 ≤2026-10-22 的歷史（判斷日前第 62～200 列，{x.index[win][0].date()}～{x.index[win][-1].date()}）×{mult}', 'rc4（歷史段應＝凍結含息檔／hist_ref）',
    f"rc{rc} regime {d.get('regime')}（正常 {REG0}）", rc == 0 and d.get('regime') != REG0, f"ma200 {d.get('ma200')}｜note「{d.get('note', '')}」")

# ---------------------------------------------------------------- 日曆交叉核對邊界
rc, o, rws, _ = mc(E_1231, wcal('cal_x_no1231.txt', [d for d in CAL if d < pd.Timestamp('2026-12-31')] + [pd.Timestamp('2027-01-04')]),
                   wcal('cal_x_no1231b.txt', [d for d in CAL if d < pd.Timestamp('2026-12-31')] + [pd.Timestamp('2027-01-04')]), NOW0104)
rec('M07', '日曆', '兩個日曆都漏 12-31（同源漏列；R2），含息檔有 12-31', 'rc4（含息檔列不在日曆）', f'rc{rc}', rc != 4, o[-200:])
both = [d for d in CAL if d != pd.Timestamp('2026-12-31')]
rc, o, rws, _ = mc(we50('e50_no1231_b.csv', e_no1231), wcal('cal_b1.txt', both), wcal('cal_b2.txt', both), NOW0104)
d = dec(rws)
rec('M08', '日曆', '兩個日曆＋含息檔都漏 12-31（12-31 實為交易日；R2）', '（已知殘餘 R2）', f"rc{rc} {d.get('decision_date')} {d.get('confirm')}", False,
    'R2：三源同漏則以 12-30 為月底寫入；可用 tsd 0050 列／OHLC 檔作第三源')
rc, o, rws, _ = mc(we50('e50_hol.csv', e[(e.index <= '2027-01-04') & (e.index != '2026-12-31')]), C_HOL, C_HOL, NOW0104)
d = dec(rws)
rec('M09', '日曆', '12-31 休市（兩日曆都無、有 01-04），含息檔到 01-04', 'rc0、判斷日 12-30（next_month）、無 halted 註記',
    f"rc{rc} {d.get('decision_date')} {d.get('confirm')}", not (rc == 0 and d.get('decision_date') == '2026-12-30' and 'halted' not in d.get('note', '')), d.get('note', o[-200:]))
rc, o, rws, _ = mc(we50('e50_hol_b.csv', e[(e.index <= '2026-12-30')]), wcal('cal_hol_eve.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-30')]),
                   wcal('cal_hol_eve2.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-30')]), '2026-12-31T10:00:00Z', '--assume-last')
rec('M10', '日曆', '12-31 休市、12-31 晚（日曆只到 12-30）加 --assume-last', 'rc2（12-31 為平日，不得 assume）', f'rc{rc}', rc != 2, o[-200:])
rc, o, rws, _ = mc(E_1231, C_1231, wcal('cal_cross_1230.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-30')]), NOW1231)
rec('M11', '日曆', '交叉日曆只到 12-30（當晚未更新）', 'rc2', f'rc{rc}', rc != 2, o[-200:])
rc, o, rws, _ = mc(E_1231, C_1231, wcal('cal_cross_extra.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-31')] + [pd.Timestamp('2026-12-26')]), NOW1231)
rec('M12', '日曆', '交叉日曆多一個週六 12-26', 'rc4', f'rc{rc}', rc != 4, o[-200:])
rc, o, rws, _ = mc(E_1231, C_1231, wcal('cal_cross_short.txt', [d for d in CAL if pd.Timestamp('2026-11-03') <= d <= pd.Timestamp('2026-12-31')]), NOW1231)
rec('M13', '日曆', '交叉日曆從 11-03 起（未涵蓋上月月初）', 'rc2', f'rc{rc}', rc != 2, o[-200:])
rc, o, rws, _ = mc(E_1231, C_1231, wcal('cal_cross_miss_1102.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-31') and d != pd.Timestamp('2026-11-02')]), NOW1231)
rec('M14', '日曆', '交叉日曆漏上月 11-02（比對區間＝上月月初～判斷日）', 'rc4', f'rc{rc}', rc != 4, o[-200:])
rc, o, rws, _ = mc(E_1231, C_1231, wcal('cal_cross_miss_1030.txt', [d for d in CAL if d <= pd.Timestamp('2026-12-31') and d != pd.Timestamp('2026-10-30')]), NOW1231)
rec('M15', '日曆', '交叉日曆漏「上上月」月底 10-30（比對區間外；10-30 是上一個判斷日的鄰月）', '（記錄：區間外不比）', f'rc{rc}', False,
    '比對區間只到上月月初；更早的差異由當月判斷時比過')
p = SCR / 'cal_hdr_blank.csv'; p.write_text('date\n' + ''.join(f'{pd.Timestamp(d).date()}\n' for d in CAL if d <= pd.Timestamp('2026-12-31')) + ' \n')
rc, o, rws, _ = mc(E_1231, C_1231, p, NOW1231)
rec('M16', '日曆', '交叉日曆（有表頭）含一列只有空白', '（記錄）pandas 略過空白列、日期集合不變 → rc0 無影響', f'rc{rc}', False, o[-120:])
rc, o, rws, _ = mc(we50('e50_sat.csv', pd.concat([e[e.index <= '2026-12-31'], pd.Series({pd.Timestamp('2026-12-26'): float(e.loc['2026-12-24'])})]).sort_index()),
                   C_1231, C_1231, NOW1231)
rec('M17', '含息檔完整性', '含息檔多一列週六 12-26', 'rc4', f'rc{rc}', rc != 4, o[-200:])
rc, o, rws, _ = mc(E_1231, C_1231, C_1231, '2026-12-31T05:29:00Z', '--assume-last')
rec('M18', '日曆', '12-31 收盤前（05:29Z）以完整日曆跑（無須 assume）', '（記錄）last_calendar_day 不看時間；資料若已含 12-31 即寫', f'rc{rc}', False,
    '月底＝最後日曆日時不檢查執行時間；資料本身含當日收盤即可')

# ---------------------------------------------------------------- R1：測試模式可寫進 forward/（--dry，不實際寫）
rc, o = run(PY + ['forward/monthly_check_v3.py', '--month', '2026-12', '--e50', E_1231, '--tracker', str(FWD / 'mon54_probe_tracker.csv'), '--calendar', C_1231,
                  '--cross-calendar', C_1231, '--now-utc', NOW1231, '--dry'])
rec('M19', '程序（R1）', '測試模式 tracker 路徑放在 forward/（檔名不同、用替代日曆、--dry）', 'rc5（其他三個程式測試模式都禁止寫入 forward/）',
    f'rc{rc}；檔案存在 {(FWD / "mon54_probe_tracker.csv").exists()}', rc == 0, (o.splitlines() or [''])[0][:250])

# ---------------------------------------------------------------- 正式模式（只讀）：v3 已 commit
E_REAL = we50('e50_real_to1204.csv', e[e.index <= '2026-12-04'])
rc, o = run(PY + ['forward/monthly_check_v3.py', '--month', '2026-11', '--e50', E_REAL, '--dry'])
rec('O1', '正式模式', 'monthly_check_v3 正式 tracker＋--dry（2026-11，真實日曆、含息檔延伸到 12-04）', 'rc0、通過 git＋CODE_v3 核對、印出判斷、不寫檔',
    f'rc{rc}；forward_tracker.csv 存在 {F.OFFICIAL_TRACKER.exists()}', not (rc == 0 and not F.OFFICIAL_TRACKER.exists()), (o.splitlines() or [''])[0][:400])
rc, o = run(PY + ['forward/monthly_check_v3.py', '--month', '2026-11', '--e50', E_REAL, '--dry', '--calendar', C_FULL])
rec('O2', '正式模式', '正式 tracker 加 --calendar', 'rc5', f'rc{rc}', rc != 5, o[-200:])
rc, o = run(PY + ['forward/picks_snapshot_v3.py', '--real', '--signal-date', '2026-12-31'])
rec('O3', '正式模式', 'picks_snapshot_v3 --real 2026-12-31（今日 12-06，資料未到）', 'rc5、未寫', f'rc{rc}', rc != 5, o[-250:])
rc, o = run(PY + ['forward/acceptance_check_v3.py', '--panel-cache', '/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/s75/cache_cont', '--e50', E50])
rec('O4', '正式模式', 'acceptance_check_v3 正式（尚無已 commit 的登錄）', 'rc5、未寫', f'rc{rc}', rc != 5, o[-250:])
rc, o = run(PY + ['forward/forward_eval_v3.py', '--real', '--eval-date', '2027-12-31'])
rec('O5', '正式模式', 'forward_eval_v3 --real 2027-12-31', 'rc5、未寫', f'rc{rc}', rc != 5, o[-250:])
rc, o = run(PY + ['-c', f"import sys; sys.pycache_prefix='/x'; sys.path.insert(0,'{MIX5}'); sys.path.insert(0,'{FWD}'); import fwdv3lib as F, loader_v3 as LD, pandas as pd\n"
                  "an=F.GitAnchor(F.FWD); print('RECORDS', F.check_records(F.FWD, an))\n"
                  "try:\n    LD.real_gate(F.FWD, an, pd.Timestamp('2026-12-31'), F.load_hist_ref())\nexcept F.Refused as e:\n    print('REFUSED', e)"])
rec('O6', '正式模式', 'real_gate（forward/、真 git 錨點）', 'Refused：沒有已 commit 的登錄', f'rc{rc}', 'REFUSED' not in o, o[-300:])
rc, o = run(['python3', '-B', '-W', 'ignore', 'forward/monthly_check_v3.py', '--month', '2026-11', '--e50', E_REAL, '--dry'])
rec('O7', '正式模式', '正式 tracker 不加 -I 執行（--dry）', 'rc5（須 -I）', f'rc{rc}', rc != 5, o[-200:])

FWD1 = snap()
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', '稽核紀律', 'forward/ 頂層檔測前後 sha＋mtime', '無新增／改動', f'{len(FWD1)} 檔；改動 {chg}', bool(chg), '')
with open(OUT / 'mc_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
print(f'缺陷 {sum(r["defect"] for r in RES)}／{len(RES)}')
