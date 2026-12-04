#!/usr/bin/env python3
"""寫 PREREG.json 與 PREREG.sha256、code.sha256（在任何報酬計算之前執行）。python3 -I -B prereg_write.py"""
import json, hashlib, sys
from pathlib import Path
H = Path(__file__).resolve().parent
sys.path.insert(0, str(H))
import s115lib as L

P = dict(
    id='S115', title='財報季效應：財報法定截止日後窗口的營收強勢股', written='2026-12-04',
    origin='events/FINDINGS.md 第 12 行；events/ev3_earnings.py A 部分（post 窗 Q5 對等權池：2021～2023 9 窗 t 3.49、2024～2026 8 窗 t 2.80，未扣成本、未對 0050）。',
    not_duplicate='S11＝季報 EPS 驚喜（SUE）每季換股；S95＝主策略交易在季報月／公告後 ≤10 天進場的比較；S99 inventory 沒有「截止日後營收強勢股」。本題訊號只用月營收年增率，時點用財報法定截止日。',
    honest_note='驗證期 2021～2026 正是 ev3 發現此現象的資料（樣本內）；訓練期 2015～2020 對原發現而言才是全新資料。兩段都照使用者規定的流程報。',
    rules=L.__doc__,
    cells={k: v['text'] for k, v in L.CELLS.items()},
    cost=dict(commission='0.1425%×0.28 買賣各一次', tax='0.3%（賣）', slippage='每邊 0.3%＋半個跳動點（跳動點依成交價級距）',
              limit='進場日開盤 ≥ 漲停價＝買不到（該檔不買，其餘等權）；出場日開盤 ≤ 跌停價或無成交＝順延下一日開盤；之後無成交（下市）用最後收盤'),
    periods=dict(train='截止年 2015～2020（24 窗）', valid='截止年 2021～2026，出場日須 ≤ 2026-10-22（面板終點）；只跑一次'),
    metric='每窗超額＝策略扣成本後報酬（D＋1 開盤 → D＋1＋H 開盤，等權）− 0050 含息報酬（D 收盤 → D＋H 收盤）。組合 t＝逐窗超額的平均 ÷ 標準誤（n＝窗數）。',
    selection_rule='訓練期 6 格中，取逐窗淨超額 t 值最高的一格凍結（同分取平均較高者）。若該格訓練期平均淨超額 ≤ 0，仍凍結並跑驗證，但先記為「訓練期即不及格」。',
    decision_rule=dict(
        pass_all_four=['驗證期每窗淨超額平均 > 0', '贏 0050 的窗口比例 ≥ 60%', '組合 t ≥ 2', '拿掉逐筆淨報酬最高 5 筆後重算，每窗淨超額平均仍 > 0'],
        verdict='四項全過＝通過（可列入候選，仍需獨立複製）；任一不過＝不通過。',
    ),
    extra_reports=['與現行 SURGE（official_nav/out_v2/trades_E0.csv，E0｜W10_70 標準路徑）的持股重疊：本策略持股日中，同一天 SURGE 也持有同檔的比例；反向比例',
                   '本策略持有日的日報酬與 SURGE 日報酬（navs E0|W10_70）相關、兩者減 0050 後相關',
                   '原定義診斷（未扣成本）：Q5 對股池等權的逐窗超額（同 ev3 口徑，選股固定於 D）'],
    trials='+6 格',
)
txt = json.dumps(P, ensure_ascii=False, indent=1)
(H / 'PREREG.json').write_text(txt, encoding='utf-8')
(H / 'PREREG.sha256').write_text(hashlib.sha256(txt.encode()).hexdigest() + '  PREREG.json\n')
code = ''.join(f"{hashlib.sha256((H / f).read_bytes()).hexdigest()}  {f}\n" for f in ('s115lib.py', 'data_check.py', 'prereg_write.py'))
(H / 'code.sha256').write_text(code)
print((H / 'PREREG.sha256').read_text(), code)
