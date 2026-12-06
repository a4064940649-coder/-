#!/usr/bin/env python3
"""MON-55 補充：N12（事後修正 12-31 收盤 → mismatch 留痕）、N15（12-31 休市）、tracker 中既有 v3 列的處理。測試模式 monthly_check_v4。
python3 -I -B mon55_extra.py（須在 mon55_data_e2e.py 之後；使用其 scratchpad 輸入）。輸出 extra_results.csv。"""
import csv, shutil, subprocess
from pathlib import Path
import pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'
OUT = RS / 'agents/data_monitor/mon55'
D = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon55/data')
X = D.parent / 'extra'
if X.exists():
    shutil.rmtree(X)
X.mkdir()
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []


def rec(i, grp, what, expect, got, defect, detail):
    RES.append(dict(id=i, group=grp, attack=what, expect_safe=expect, observed=got, defect=defect, detail=str(detail)[:900]))
    print(f"[{'★缺陷' if defect else '防住／通過'}] {i} {what} → {got}；{str(detail)[:250]}", flush=True)


def mc(e50, tracker, cal, now, tsd=D / 'tsd', extra=()):
    p = subprocess.run([str(a) for a in PY + ['forward/monthly_check_v4.py', '--month', '2026-12', '--e50', e50, '--tracker', tracker, '--calendar', cal,
                                              '--cross-calendar', cal, '--now-utc', now, '--tsd-daily', tsd, *extra]], cwd=MIX5, capture_output=True, text=True)
    rows = list(csv.DictReader(open(tracker, encoding='utf-8'))) if Path(tracker).exists() else []
    return p.returncode, (p.stdout + p.stderr).strip(), rows


e = pd.read_csv(D / 'e50_1231.csv', dtype=str)
# N12：12-31 晚寫入後，資料組次日修正 12-31 含息收盤（+0.3%）→ 重跑應寫 mismatch（rc3），原列不動
tr = X / 'trk_n12.csv'; shutil.copy2(D / 'trk_main.csv', tr); tr.write_text(''.join(tr.read_text().splitlines(True)[:2]))
e2 = e.copy(); e2.loc[e2['date'] == '2026-12-31', 'adj'] = repr(float(e2.loc[e2['date'] == '2026-12-31', 'adj'].iloc[0]) * 1.003)
p = X / 'e50_n12.csv'; e2.to_csv(p, index=False)
rc, o, rows = mc(p, tr, D / 'cal_1231.txt', '2027-01-01T03:00:00Z')
rec('X01', 'N12', '12-31 decision 已寫；隔天資料組修正 12-31 含息收盤 +0.3%（環境不變）後重跑', 'rc3、追加 mismatch 列、原列不動', f"rc{rc}；列 {[r['row_type'] for r in rows]}",
    not (rc == 3 and [r['row_type'] for r in rows] == ['decision', 'mismatch']), next((x for x in o.splitlines() if '不一致' in x), '')[:250])
rc, o, rows = mc(p, tr, D / 'cal_1231.txt', '2027-01-01T04:00:00Z')
rec('X02', 'N12', '同一修正檔再跑一次', 'rc3、不重複追加 mismatch', f"rc{rc}；列 {[r['row_type'] for r in rows]}", [r['row_type'] for r in rows].count('mismatch') != 1, '')
# N15：12-31 被宣布休市（日曆沒有 12-31；含息檔也沒有 12-31）
cal = X / 'cal_hol.txt'
cal.write_text(''.join(x + '\n' for x in (D / 'cal_0104.txt').read_text().split() if x != '2026-12-31'))
e3 = e[e['date'] != '2026-12-31']; p3 = X / 'e50_hol.csv'; e3.to_csv(p3, index=False)
tsd_h = X / 'tsd_hol'; shutil.copytree(D / 'tsd', tsd_h)
f = tsd_h / '2026' / '2026-12.parquet'; t = pd.read_parquet(f); t[t['date'].astype(str).str[:10] != '2026-12-31'].to_parquet(f, index=False)
rc, o, rows = mc(p3, X / 'trk_n15.csv', cal, '2027-01-04T10:00:00Z', tsd=tsd_h)
r = rows[0] if rows else {}
rec('X03', 'N15', '12-31 休市（主／交叉日曆、tsd、含息檔都沒有 12-31，日曆已有 01-04）', 'rc0；decision 12-30、counted False、note 記 N15',
    f"rc{rc} {r.get('decision_date')} counted {r.get('counted')} N15 {'N15' in r.get('note', '')}",
    not (rc == 0 and r.get('decision_date') == '2026-12-30' and r.get('counted') == 'False' and 'N15' in r.get('note', '')), r.get('note', '')[:200])
# 既有 tracker 內有 counted＝True 的 v3 列（例如有人誤用停用的 v3 寫了 12 月）：正式模式才核對 → 測試模式只觀察
tr4 = X / 'trk_v3.csv'; shutil.copy2(D / 'trk_main.csv', tr4)
txt = tr4.read_text().splitlines(True); txt[1] = txt[1].replace('monthly_check_v4', 'monthly_check_v3'); tr4.write_text(''.join(txt[:2]))
rc, o, rows = mc(D / 'e50_1231.csv', tr4, D / 'cal_1231.txt', '2026-12-31T14:00:00Z')
rec('X04', '程序（觀察）', '測試 tracker 已有一列 counted＝True 的 monthly_check_v3 decision（v3 停用後誤用）', '正式模式 rc5；測試模式不核對（觀察）', f'rc{rc}', False,
    '正式模式的 bad_v 核對只在 official 分支（monthly_check_v4.run），測試模式照比對 → 一致則 rc0；屬設計，記錄供總監了解')
with open(OUT / 'extra_results.csv', 'w', newline='', encoding='utf-8') as fh:
    w = csv.DictWriter(fh, fieldnames=['id', 'group', 'attack', 'expect_safe', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
