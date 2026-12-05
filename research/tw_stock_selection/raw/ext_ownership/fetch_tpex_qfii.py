#!/usr/bin/env python3
"""上櫃「僑外資及陸資持股比例排行表」逐日（櫃買中心官方頁面的 JSON 端點；名為排行表但是全名單）。
端點：https://www.tpex.org.tw/www/zh-tw/insti/qfii?date=YYYY/MM/DD&response=json（官方最早 2007-05-02）
原始回應逐位元 gzip 存到 tpex_qfii_daily/<年>/<YYYYMMDD>.json.gz；0 列的日子（非交易日）記在 tpex_qfii_daily/_empty.txt。
規則：每發間隔 ≥ 4 秒；HTTP 非 200、不是 JSON、stat 不是 ok、回應日期≠請求日期 → 立刻停（exit 3），不重試、不繞過。
      只有連線逾時／連線中斷可在 60 秒後重試 1 次。可重跑：已存在或已記為空的日子跳過。
用法：python3 -I -B fetch_tpex_qfii.py --start 2007-05-02 --end 2026-12-04 [--max-seconds 6000] [--order desc]
日曆：trading_days.txt（2015 起本機日 K 的交易日）＋更早用週一到週五。"""
import argparse, datetime as dt, gzip, json, sys, time, urllib.request
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE / 'tpex_qfii_daily'
UA = 'research-data-fetch/1.0 (python-urllib)'
GAP = 4.0


def days(a, b):
    cal = [l.strip() for l in (HERE / 'trading_days.txt').read_text().split() if l.strip()]
    c0 = dt.date.fromisoformat(cal[0])
    out = [dt.date.fromisoformat(x) for x in cal]
    d = a
    while d < c0:
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return sorted(x for x in set(out) if a <= x <= b)


def get(url):
    for k in range(2):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=40) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as e:
            return e.code, b''
        except Exception as e:  # 逾時／斷線
            if k == 1:
                print('網路錯誤兩次，停', repr(e)); sys.exit(4)
            time.sleep(60)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', default='2007-05-02'); ap.add_argument('--end', required=True)
    ap.add_argument('--max-seconds', type=float, default=6000); ap.add_argument('--order', default='desc')
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    ef = OUT / '_empty.txt'
    empty = set(ef.read_text().split()) if ef.exists() else set()
    ds = days(dt.date.fromisoformat(a.start), dt.date.fromisoformat(a.end))
    if a.order == 'desc':
        ds = ds[::-1]
    t0 = time.time(); n = 0
    for d in ds:
        key = d.strftime('%Y%m%d'); p = OUT / str(d.year) / f'{key}.json.gz'
        if p.exists() or key in empty:
            continue
        if time.time() - t0 > a.max_seconds:
            break
        st, body = get(f'https://www.tpex.org.tw/www/zh-tw/insti/qfii?date={d:%Y/%m/%d}&response=json')
        if st != 200:
            print('HTTP', st, key, '→ 停'); sys.exit(3)
        try:
            j = json.loads(body)
        except Exception:
            print('不是 JSON（可能是擋阻頁）', key, body[:120], '→ 停'); sys.exit(3)
        if j.get('stat') != 'ok' or str(j.get('date')) != key:
            print('stat／日期不符', key, j.get('stat'), j.get('date'), '→ 停'); sys.exit(3)
        rows = j['tables'][0]['data'] if j.get('tables') else []
        if not rows:
            empty.add(key); ef.write_text('\n'.join(sorted(empty)) + '\n')
        else:
            p.parent.mkdir(exist_ok=True)
            tmp = p.with_suffix('.tmp'); tmp.write_bytes(gzip.compress(body, mtime=0)); tmp.rename(p)
        n += 1
        if n % 100 == 0:
            print(n, key, len(rows), round(time.time() - t0), flush=True)
        time.sleep(GAP)
    print('done this run', n, 'elapsed', round(time.time() - t0))


if __name__ == '__main__':
    main()
