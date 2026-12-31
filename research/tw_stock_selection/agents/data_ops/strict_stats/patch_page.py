#!/usr/bin/env python3
"""python3 -I -B patch_page.py <套過 nav20 兩批的 index.html（9cb9d3b8a644）> <輸出檔>
風險提示補上 20 年主要帳戶的滾動 12 個月落後、勝率、賺賠、最賺 5 筆占比；折疊區拿掉對應的近年兩條。數字由 result.json 帶入；原文找不到就停。"""
import importlib.util, json, sys
from pathlib import Path
H = Path(__file__).resolve().parent
_s = importlib.util.spec_from_file_location('nav20_patch', H.parent / 'nav20/patch_page.py'); _m = importlib.util.module_from_spec(_s); _s.loader.exec_module(_m)
r = json.load(open(H / 'result.json', encoding='utf-8')); c = r['已出場']
CH = [
('、0050 ' + _m.L('0050', '2012') + '。</li>', None, '、0050 ' + _m.L('0050', '2012') + f"。滾動 12 個月（252 個交易日）看，最多落後 0050 {-r['R1最多落後_百分點']:.1f} 個百分點（到 {r['R1日期']}），約 {r['R2落後比例%']:.1f}% 的時間是落後的。</li>"),
('（2008～2026，627 筆交易）：只有 47.8% 的交易賺錢；報酬率最高的 32 筆就占了選股損益的七成。', None, f"（20 年，{c['筆數']} 筆已出場的交易）：只有 {c['T1勝率%']:.1f}% 的交易賺錢，賺的平均 +{c['T2賺的平均%']:.1f}%，賠的平均 −{-c['T3賠的平均%']:.1f}%。最賺 5 筆占已出場損益 {c['T4最賺5筆占比%']:.1f}%；這是用金額算的，帳戶後來變大很多，所以最賺的幾筆自然集中在最近，不能解讀成 20 年只靠這 5 筆。"),
('        <li><b>2015-07 起，落後 0050 的情形</b>：', '，賠的平均 ' + _m.R('賠的平均') + '。</li>\n', ''),
('<p class="note">每一條後面標了數字有沒有經過獨立重現；', None, '<p class="note">這裡用的是 2008 年起的帳戶（627 筆交易），和上面「風險提示」的 20 年帳戶（689 筆）不是同一個，所以勝率差一點。「大贏家」和「這 32 筆」指報酬率最高的 32 筆，占選股損益的七成。每一條後面標了數字有沒有經過獨立重現；'),
('下面這些還沒有算過 20 年版本。', None, '下面這些是近年的回測，大多還沒有算過 20 年版本。'),
('；627 筆交易與 32 筆大贏家出自', None, '；20 年的滾動落後、勝率與賺賠出自 agents/data_ops/strict_stats/（資料組、數據稽核部、獨立複核三方各自算，結果相同）；627 筆交易與 32 筆大贏家出自'),
]
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    s = _m.patch(open(sys.argv[1], encoding='utf-8').read(), CH); open(sys.argv[2], 'w', encoding='utf-8').write(s); print('改好', len(CH), '處')
