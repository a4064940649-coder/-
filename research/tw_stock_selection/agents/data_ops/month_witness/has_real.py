#!/usr/bin/env python3
"""python3 -I -B has_real.py <trades.csv>　只印帳本有沒有「實際成交」類的列；不印筆數、代號、日期、價格。"""
import csv, sys
try:
    with open(sys.argv[1], encoding='utf-8-sig', newline='') as f:
        r = csv.reader(f); k = next(r).index('kind'); known = {'real', 'paper_whole', 'paper_odd'}; hit = odd = False
        for x in r:
            v = x[k].strip().lower(); hit |= v == 'real'; odd |= v not in known
except Exception:                                  # 不印錯誤內容，免得帶出資料
    print('讀不到或格式不對'); sys.exit(1)
if odd: print('有不認得的類別，當成有'); sys.exit(10)
print('有' if hit else '沒有'); sys.exit(10 if hit else 0)
