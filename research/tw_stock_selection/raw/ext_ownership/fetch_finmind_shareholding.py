#!/usr/bin/env python3
"""外資持股逐日（個股全歷史 2004-02 起）：FinMind 開放資料 API 的 TaiwanStockShareholding（第三方轉存證交所 MI_QFIIS／櫃買 qfii）。
為何用第三方：證交所 www.twse.com.tw 的 MI_QFIIS 端點在 2026-12-05 本次連線第 2 發就回「因為安全性考量…」擋阻頁，依規則停用該站、改來源。
端點：https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockShareholding&data_id=<代號>&start_date=2004-01-01（不帶 token；免費層上限每小時 300 發）
一檔一發，回該檔全部歷史。存 finmind_shareholding/<代號>.csv.gz（欄位見 COLS；原 JSON 不留，太大）。沒資料的代號記在 _empty.txt。
規則：每發間隔 ≥ 13 秒（< 300 發／小時）；HTTP 非 200（含 402 用量上限）、不是 JSON、status≠200 → 立刻停（exit 3），不重試、不帶任何身分資料。
用法：python3 -I -B fetch_finmind_shareholding.py --codes codes_finmind.txt [--max-seconds 6000]"""
import argparse, csv, gzip, io, json, sys, time, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE / 'finmind_shareholding'
UA = 'research-data-fetch/1.0 (python-urllib)'
GAP = 13.0
COLS = ['date', 'stock_id', 'ForeignInvestmentShares', 'ForeignInvestmentRemainingShares', 'ForeignInvestmentSharesRatio', 'ForeignInvestmentRemainRatio',
        'ForeignInvestmentUpperLimitRatio', 'ChineseInvestmentUpperLimitRatio', 'NumberOfSharesIssued', 'RecentlyDeclareDate', 'note']


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--codes', required=True); ap.add_argument('--max-seconds', type=float, default=6000)
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    ef = OUT / '_empty.txt'
    empty = set(ef.read_text().split()) if ef.exists() else set()
    codes = [c.strip() for c in Path(a.codes).read_text().split() if c.strip()]
    t0 = time.time(); n = 0
    for c in codes:
        p = OUT / f'{c}.csv.gz'
        if p.exists() or c in empty:
            continue
        if time.time() - t0 > a.max_seconds:
            break
        url = f'https://api.finmindtrade.com/api/v4/data?dataset=TaiwanStockShareholding&data_id={c}&start_date=2004-01-01'
        body = None
        for k in range(2):
            try:
                with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=90) as r:
                    st, body = r.status, r.read()
                break
            except urllib.error.HTTPError as e:
                print('HTTP', e.code, c, '→ 停'); sys.exit(3)
            except Exception as e:
                if k == 1:
                    print('網路錯誤兩次，停', repr(e)); sys.exit(4)
                time.sleep(60)
        try:
            j = json.loads(body)
        except Exception:
            print('不是 JSON', c, body[:120], '→ 停'); sys.exit(3)
        if st != 200 or j.get('status') != 200:
            print('status 不對', c, st, j.get('status'), j.get('msg'), '→ 停'); sys.exit(3)
        rows = j.get('data') or []
        if not rows:
            empty.add(c); ef.write_text('\n'.join(sorted(empty)) + '\n')
        else:
            buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n'); w.writerow(COLS)
            for r in rows:
                w.writerow([r.get(k, '') for k in COLS])
            tmp = p.with_suffix('.tmp'); tmp.write_bytes(gzip.compress(buf.getvalue().encode(), mtime=0)); tmp.rename(p)
        n += 1
        if n % 25 == 0:
            print(n, c, len(rows), round(time.time() - t0), flush=True)
        time.sleep(GAP)
    print('done this run', n, 'elapsed', round(time.time() - t0))


if __name__ == '__main__':
    main()
