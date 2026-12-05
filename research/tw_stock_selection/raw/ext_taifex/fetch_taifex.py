#!/usr/bin/env python3
"""期交所（TAIFEX）公開資料抓取程式（可重建）。用法：python3 -I -B fetch_taifex.py <工作> [...]
工作：fut_TX fut_MTX fut_TMF opt_TXO large_fut large_opt pcr inst3y misc all
規則：單線、每次請求間隔 >= 3.2 秒；只用官方網站「下載 CSV」功能背後的端點與官方 OpenAPI；
      不帶任何個人資料、不偽裝瀏覽器（User-Agent 用通用的程式名）；
      遇到 403／429／驗證碼／非預期內容就整支停下來，不重試、不換身分。
原始回應（Big5/MS950）原樣 gzip（mtime=0，sha256 可重現）存在 raw/<表>/…；已存在的月份不重抓（當月例外）。
抓取紀錄：fetch_log.jsonl（每個請求一列：時間、網址、參數、HTTP 狀態、位元組、sha256、結果）。
"""
import datetime as dt, gzip, hashlib, json, sys, time, urllib.parse, urllib.request, urllib.error
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / 'raw'
LOG = HERE / 'fetch_log.jsonl'
BASE = 'https://www.taifex.com.tw/cht/'
UA = 'python-urllib (research data fetch; public CSV download)'
GAP = 3.2
TODAY = dt.date.today()
_last = [0.0]


class Blocked(Exception):
    pass


def log(rec):
    rec['ts'] = dt.datetime.now(dt.timezone.utc).isoformat(timespec='seconds')
    with LOG.open('a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def http(url, data=None):
    wait = GAP - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers={'User-Agent': UA})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            raw = r.read()
            code, ctype = r.status, r.headers.get('Content-Type', '')
    except urllib.error.HTTPError as e:
        _last[0] = time.time()
        log({'url': url, 'data': data, 'http': e.code, 'result': 'http_error'})
        raise Blocked(f'HTTP {e.code} {url} {data}')
    _last[0] = time.time()
    return code, ctype, raw


def save_gz(path, raw):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + '.tmp')
    with open(tmp, 'wb') as fh:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fh, mtime=0) as g:
            g.write(raw)
    tmp.replace(path)


def fetch_csv(ep, data, out, head_prefix):
    """下載一個 CSV。回傳 'ok'／'nodata'。內容不是 CSV 也不是已知的「查無資料／日期錯誤」頁面時視為被擋。"""
    url = BASE + ep
    code, ctype, raw = http(url, data)
    text_head = raw[:300].decode('big5', errors='replace').lstrip('﻿').lstrip()
    rec = {'url': url, 'data': data, 'http': code, 'bytes': len(raw), 'sha256_raw': hashlib.sha256(raw).hexdigest()}
    if text_head.startswith(head_prefix):
        nrows = raw.count(b'\n') - 1
        if nrows <= 0:
            rec['result'] = 'nodata'
            log(rec)
            return 'nodata'
        save_gz(out, raw)
        rec.update(result='ok', file=str(out.relative_to(HERE)), rows=nrows)
        log(rec)
        return 'ok'
    low = raw[:3000].decode('utf-8', errors='replace')
    if code == 200 and len(raw) < 2000 and 'alert(' in low:
        # 官方對「區間內沒有資料／超出可查區間」回的小型提示頁
        rec['result'] = 'nodata'
        rec['msg'] = ' '.join(low.split())[-200:]
        log(rec)
        return 'nodata'
    rec['result'] = 'unexpected'
    log(rec)
    raise Blocked(f'非預期回應（可能被擋）：{url} {data} HTTP {code} {ctype} {len(raw)} bytes')


def months(y0, m0):
    y, m = y0, m0
    while (y, m) <= (TODAY.year, TODAY.month):
        last = (dt.date(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))
        yield y, m, f'{y}/{m:02d}/01', f'{last:%Y/%m/%d}'
        y, m = (y + (m == 12), m % 12 + 1)


def monthly(job, ep, start, mk_data, head):
    n = {'ok': 0, 'nodata': 0, 'skip': 0}
    for y, m, d0, d1 in months(*start):
        out = RAW / job / f'{y}{m:02d}.csv.gz'
        cur = (y, m) == (TODAY.year, TODAY.month)
        if out.exists() and not cur:
            n['skip'] += 1
            continue
        r = fetch_csv(ep, mk_data(d0, d1), out, head)
        n[r] += 1
        if (n['ok'] + n['nodata']) % 20 == 0:
            print(job, y, m, n, flush=True)
    print('DONE', job, n, flush=True)


def fut(cid, start):
    monthly(f'fut_daily_{cid}', '3/futDataDown', start,
            lambda a, b: {'down_type': '1', 'commodity_id': cid, 'queryStartDate': a, 'queryEndDate': b}, '交易日期')


JOBS = {
    # 期貨每日行情（含各到期月份、一般＋盤後時段、成交量、結算價、未沖銷契約數）
    'fut_TX': lambda: fut('TX', (1998, 7)),
    'fut_MTX': lambda: fut('MTX', (2001, 4)),
    'fut_TMF': lambda: fut('TMF', (2024, 7)),
    # 臺指選擇權每日行情（全部履約價、全部到期別、一般＋盤後）
    'opt_TXO': lambda: monthly('opt_daily_TXO', '3/optDataDown', (2001, 12),
                               lambda a, b: {'down_type': '1', 'commodity_id': 'TXO', 'queryStartDate': a, 'queryEndDate': b}, '交易日期'),
    # 大額交易人未沖銷部位結構（期貨／選擇權，全部商品）
    'large_fut': lambda: monthly('large_fut', '3/largeTraderFutDown', (2004, 7),
                                 lambda a, b: {'queryStartDate': a, 'queryEndDate': b}, '日期'),
    'large_opt': lambda: monthly('large_opt', '3/largeTraderOptDown', (2004, 7),
                                 lambda a, b: {'queryStartDate': a, 'queryEndDate': b}, '日期'),
    # 臺指選擇權 Put/Call 比（成交量比、未平倉比）
    'pcr': lambda: monthly('pcr', '3/pcRatioDown', (2001, 12),
                           lambda a, b: {'queryStartDate': a, 'queryEndDate': b}, '日期'),
}


def inst3y():
    """三大法人（官方只開放近三年；更早的日期官方回「DateTime error」，不強求）。分成每段 <= 1 年抓。"""
    a = dt.date(TODAY.year - 3, TODAY.month, TODAY.day)
    cuts = [a, dt.date(a.year + 1, 1, 1), dt.date(a.year + 2, 1, 1), dt.date(a.year + 3, 1, 1), TODAY + dt.timedelta(days=1)]
    for name, ep, extra in [
        ('inst_fut_by_product', '3/futContractsDateDown', {'commodityId': ''}),       # 期貨：依商品×身份別
        ('inst_opt_by_product', '3/optContractsDateDown', {'commodityId': ''}),       # 選擇權：依商品×身份別（買賣權合計）
        ('inst_opt_callput', '3/callsAndPutsDateDown', {'commodityId': ''}),          # 選擇權：依商品×買賣權×身份別
        ('inst_total', '3/totalTableDateDown', {}),                                   # 總表：依身份別
        ('inst_futopt_split', '3/futAndOptDateDown', {}),                             # 區分期貨與選擇權二類
    ]:
        for lo, hi in zip(cuts[:-1], cuts[1:]):
            hi = hi - dt.timedelta(days=1)
            if list((RAW / 'inst_official_3y').glob(f'{name}_{lo:%Y%m%d}_*.csv.gz')) and hi < TODAY:
                continue
            for back in range(6):  # 迄日若還沒有資料（假日、當日未公布）官方會拒絕整段，往前退一天再問，最多 5 次
                h2 = hi - dt.timedelta(days=back)
                rng = {'queryStartDate': f'{lo:%Y/%m/%d}', 'queryEndDate': f'{h2:%Y/%m/%d}'}
                r = fetch_csv(ep, dict(rng, **extra), RAW / 'inst_official_3y' / f'{name}_{lo:%Y%m%d}_{h2:%Y%m%d}.csv.gz', '日期')
                print(name, lo, h2, r, flush=True)
                if r == 'ok' or hi < TODAY:
                    break


def misc():
    """保證金（只有現行值）、最後結算價（HTML 表）、OpenAPI 最新一日快照。"""
    d = RAW / 'misc'
    d.mkdir(parents=True, exist_ok=True)
    for name, url, data in [
        ('margin_index_current.csv', BASE + '5/indexMargingDown', None),
        ('fsp_index_futures.html', BASE + '5/futIndxFSP',
         {'start_year': '1998', 'start_month': '01', 'end_year': str(TODAY.year), 'end_month': f'{TODAY.month:02d}', 'commodityIds': '1'}),
        ('fsp_index_options.html', BASE + '5/optIndxFSP',
         {'start_year': '2001', 'start_month': '01', 'end_year': str(TODAY.year), 'end_month': f'{TODAY.month:02d}', 'commodityIds': '2'}),
    ]:
        code, ctype, raw = http(url, data)
        save_gz(d / (name + '.gz'), raw)
        log({'url': url, 'data': data, 'http': code, 'bytes': len(raw), 'sha256_raw': hashlib.sha256(raw).hexdigest(),
             'result': 'saved', 'file': f'raw/misc/{name}.gz'})
        print(name, code, len(raw), flush=True)


def main():
    jobs = sys.argv[1:]
    if jobs == ['all']:
        jobs = ['inst3y', 'misc', 'pcr', 'fut_TX', 'fut_MTX', 'fut_TMF', 'large_fut', 'large_opt', 'opt_TXO']
    for j in jobs:
        try:
            {'inst3y': inst3y, 'misc': misc, **JOBS}[j]()
        except Blocked as e:
            print('STOP（被擋或非預期回應，不重試）：', e, flush=True)
            sys.exit(2)


if __name__ == '__main__':
    main()
