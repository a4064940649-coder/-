#!/usr/bin/env python3
"""D-123 修正：做出新的臺灣50 PIT 成分檔 data/membership_fix.json（格式同 o_0050_tilt_pit/data/membership_pit.json：
{生效起算日: [代號...]}，o10 的 in0050() 以 searchsorted(side='right')−1 取「起算日 ≤ 訊號日」的最後一份名單）。
- 2013-12-20～2015-06-19：沿用原 membership_pit.json 的 7 份名單（原檔，不動）。
- 2015-09-18 起：agents/o_largecap_leg/tw50_members.json（官方調整倒推，含 2016-12-07、2018-04-30 臨時調整）。
  該檔語意：eff 日收盤生效、訊號日 d 的成分＝最後一個 eff < d 之後的名單（與 o_largecap_leg/lcore.py tw50_members() 相同：
  d ≤ eff 用 members_before）。轉成本檔格式時起算日＝eff＋1 日曆日，使 d＝eff 仍用舊名單、d > eff 用新名單。
- 2026-12 審核：本機沒有資料 → 需查證（不影響本題樣本：事件 A 日最晚 2026-09-01）。
只讀，寫 data/membership_fix.json 與 data/membership_diff.json。"""
import json
from pathlib import Path
import pandas as pd

HERE = Path(__file__).resolve().parent
AG = Path('/home/user/-/research/tw_stock_selection/agents')
OLD = json.load(open(AG / 'o_0050_tilt_pit' / 'data' / 'membership_pit.json'))
TW = json.load(open(AG / 'o_largecap_leg' / 'tw50_members.json', encoding='utf-8'))
assert TW['earliest_valid_eff'] == '2015-09-18' and not TW['issues']

steps = sorted([(s['eff'], s['members_before']) for s in TW['steps_backward']])
effs = [e for e, _ in steps]
after = {}
for i, e in enumerate(effs):
    after[e] = steps[i + 1][1] if i + 1 < len(steps) else TW['current_2026-10-09']
new = {k: sorted(v) for k, v in OLD.items()}                 # ≤2015-06-19 原樣
for e in effs:
    key = str((pd.Timestamp(e) + pd.Timedelta(days=1)).date())
    new[key] = sorted(after[e])
assert all(len(v) == 50 for v in new.values()), {k: len(v) for k, v in new.items() if len(v) != 50}
new = dict(sorted(new.items()))
json.dump(new, open(HERE / 'data' / 'membership_fix.json', 'w'), indent=1)

# 期別差異：每份新名單 vs 原程式在同一日實際用到的名單（原程式 2015-06-19 後永遠用 2015-06-19 名單）
old_dates = sorted(OLD)
def old_list(d):
    k = [x for x in old_dates if x <= d]
    return set(OLD[k[-1]]) if k else set()
diff = []
for k, v in new.items():
    o = old_list(k)
    diff.append(dict(start=k, n=len(v), added_vs_old=sorted(set(v) - o), dropped_vs_old=sorted(o - set(v))))
# 對 2015-09-18 前的實際名單核對（原 PIT 重建 vs 公開名單）
act0915 = set(after_before := [m for e, m in steps if e == '2015-09-18'][0])
chk = dict(pit_2015_06_19_minus_actual=sorted(set(OLD['2015-06-19']) - act0915),
           actual_minus_pit_2015_06_19=sorted(act0915 - set(OLD['2015-06-19'])))
json.dump(dict(periods=diff, pre_2015_09_check=chk, review_2026_12='需查證：本機 tw50_members.json 只到 2026-10-09 名單、'
               'raw tw50_changes.csv 最後一筆為 2026Q3 季審；本題事件 A 日最晚 2026-09-01，不受影響'),
          open(HERE / 'data' / 'membership_diff.json', 'w'), ensure_ascii=False, indent=1)
for r in diff:
    print(r['start'], r['n'], '+', ' '.join(r['added_vs_old']), '| -', ' '.join(r['dropped_vs_old']))
print(chk)
