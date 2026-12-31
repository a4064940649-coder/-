#!/usr/bin/env python3
"""python3 -I -B has_real.py <trades.csv> <fills_input.csv>　只印帳本與成交登錄檔有沒有「實際成交」；不印筆數、代號、日期、價格。"""
import csv, sys
KNOWN = {'real', 'paper_whole', 'paper_odd', 'paper_disp'}
def rows(p):
    with open(p, encoding='utf-8-sig', newline='') as f: return [x for x in csv.reader(f) if any(v.strip() for v in x)]
try:
    T, F = rows(sys.argv[1]), rows(sys.argv[2]); k = T[0].index('kind'); F[0].index('fill_px')
    v = {x[k].strip().lower() for x in T[1:]}; inp = len(F) > 1
except Exception:                                  # 不印錯誤內容，免得帶出資料
    print('讀不到或格式不對'); sys.exit(1)
if v - KNOWN: print('有不認得的類別，當成有'); sys.exit(10)
hit = 'real' in v or inp
print('有' if hit else '沒有'); sys.exit(10 if hit else 0)
