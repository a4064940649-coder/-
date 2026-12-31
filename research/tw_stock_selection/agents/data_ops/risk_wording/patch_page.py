#!/usr/bin/env python3
"""python3 -I -B patch_page.py <現行 index.html（4784b425b34e）> <輸出檔>
網站文字小修：(1)「不買最賺的 5 檔」照程式實際做法改寫；(2) 20 種情況寫明是另一個帳戶。不改數字。原文找不到（或不只一處）就停。"""
import sys
CH = [
('完全不買最賺的 5 檔會降到', '事後拿掉最賺的 5 筆交易（那幾檔只在當時持有的那段期間不准買，也不補別檔；其他時候照買）會降到'),
('<li><b>換不同本金、晚幾天下單</b>：20 種情況的 20 年平均每年報酬在', '<li><b>換不同本金、晚幾天出名單</b>（用的是 2006 年 1 月就開張的帳戶，不是上面主要數字那個 2006-10-20 開張的帳戶）：本金 60 萬～200 萬，出名單和下單一起晚 0～3 天，共 20 種情況。20 年平均每年報酬在'),
]
if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    s = open(sys.argv[1], encoding='utf-8').read()
    for a, b in CH:
        if s.count(a) != 1: sys.exit(f'停：頁面裡找到 {s.count(a)} 處：{a[:50]}')
        s = s.replace(a, b)
    open(sys.argv[2], 'w', encoding='utf-8').write(s); print('改好', len(CH), '處')
