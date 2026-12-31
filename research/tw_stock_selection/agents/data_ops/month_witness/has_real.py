#!/usr/bin/env python3
"""python3 -I -B has_real.py <trades.csv> <fills_input.csv>　只印三行「有／沒有」；不印類別名稱、筆數、代號、日期、價格。
paper_ 開頭一律算模擬成交；real 算實際成交；其餘（含空白）算不認得。結束碼：0 三行都是「沒有」；10 有任何一行「有」；1 有檔讀不到。"""
import csv, sys


def rows(p, col):
    with open(p, encoding='utf-8-sig', newline='') as f: r = [x for x in csv.reader(f) if any(v.strip() for v in x)]
    k = r[0].index(col); return r[1:], k


def kinds():
    r, k = rows(sys.argv[1], 'kind'); v = {x[k].strip().lower() for x in r}
    return 'real' in v, any(x != 'real' and not x.startswith('paper_') for x in v)


def safe(f, n):
    try: return f()
    except Exception: return (None,) * n             # 不印錯誤內容，免得帶出資料


real, other = safe(kinds, 2); fills, = safe(lambda: (len(rows(sys.argv[2], 'fill_px')[0]) > 0,), 1); a = (real, fills, other)
for n, x in zip(('實際成交類', '成交登錄檔', '其他不認得的類別'), a): print(n + '：' + {True: '有', False: '沒有', None: '讀不到或格式不對'}[x])
sys.exit(10 if True in a else 1 if None in a else 0)
