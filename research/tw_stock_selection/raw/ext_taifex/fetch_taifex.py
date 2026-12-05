#!/usr/bin/env python3
"""期交所（TAIFEX）公開資料抓取程式（可重建）。用法：python3 -I -B fetch_taifex.py <工作> [...]
工作：fut opt large_fut large_opt pcr inst3y misc vix all
  fut＝期貨年度壓縮檔（全部期貨商品，官方「年度下載」）＋尚無年度檔的年份改抓 TX／MTX／TMF 逐月檔
  opt＝選擇權年度壓縮檔（只留 TXO 列、原樣逐月存；其他商品不留）＋尚無年度檔的年份改抓 TXO 逐月檔
規則：單線、每次請求間隔 >= 3.2 秒；只用官方網站「下載 CSV」功能背後的端點與官方 OpenAPI；
      不帶任何個人資料、不偽裝瀏覽器（User-Agent 用通用的程式名）；
      遇到 403／429／驗證碼／非預期內容就整支停下來，不重試、不換身分。
原始回應（Big5/MS950）原樣 gzip（mtime=0，sha256 可重現）存在 raw/<表>/…；已存在的月份不重抓（當月例外）。
抓取紀錄：fetch_log.jsonl（每個請求一列：時間、網址、參數、HTTP 狀態、位元組、sha256、結果）。
"""
import datetime as dt, gzip, hashlib, json, re, sys, tempfile, time, urllib.parse, urllib.request, urllib.error, zipfile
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


def fut_m(cid, start):
    monthly(f'fut_daily_{cid}', '3/futDataDown', start,
            lambda a, b: {'down_type': '1', 'commodity_id': cid, 'queryStartDate': a, 'queryEndDate': b}, '交易日期')


def opt_m(start):
    monthly('opt_daily_TXO', '3/optDataDown', start,
            lambda a, b: {'down_type': '1', 'commodity_id': 'TXO', 'queryStartDate': a, 'queryEndDate': b}, '交易日期')


def http_zip(url, data):
    """下載年度壓縮檔到暫存檔（不進記憶體）。回傳 (暫存路徑, 位元組, sha256) 或 None（官方回提示頁＝沒有這一年）。"""
    wait = GAP - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    req = urllib.request.Request(url, data=urllib.parse.urlencode(data).encode(), headers={'User-Agent': UA})
    h = hashlib.sha256()
    n = 0
    tmp = tempfile.NamedTemporaryFile(prefix='taifex_', suffix='.zip.tmp', dir=str(HERE), delete=False)
    try:
        with urllib.request.urlopen(req, timeout=900) as r:
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                tmp.write(chunk); h.update(chunk); n += len(chunk)
    except urllib.error.HTTPError as e:
        tmp.close(); Path(tmp.name).unlink()
        _last[0] = time.time()
        log({'url': url, 'data': data, 'http': e.code, 'result': 'http_error'})
        raise Blocked(f'HTTP {e.code} {url} {data}')
    tmp.close()
    _last[0] = time.time()
    path = Path(tmp.name)
    rec = {'url': url, 'data': data, 'http': 200, 'bytes': n, 'sha256_raw': h.hexdigest()}
    if not zipfile.is_zipfile(path):
        head = path.read_bytes()[:3000].decode('utf-8', errors='replace')
        path.unlink()
        if n < 2000 and 'alert(' in head:
            rec['result'] = 'nodata'; log(rec)
            return None
        rec['result'] = 'unexpected'; log(rec)
        raise Blocked(f'非預期回應（可能被擋）：{url} {data} {n} bytes')
    return path, rec


def fut_year():
    """期貨年度檔：raw/fut_annual/<年>.zip 原樣保存（全部期貨商品）。回傳第一個沒有年度檔的年份。"""
    d = RAW / 'fut_annual'
    d.mkdir(parents=True, exist_ok=True)
    for y in range(1998, TODAY.year + 1):
        out = d / f'{y}.zip'
        if out.exists():
            continue
        got = http_zip(BASE + '3/futDataDown', {'down_type': '2', 'his_year': str(y)})
        if got is None:
            print('fut_year 無年度檔', y, flush=True)
            return y
        path, rec = got
        path.replace(out)
        rec.update(result='ok', file=f'raw/fut_annual/{y}.zip'); log(rec)
        print('fut_year', y, rec['bytes'], flush=True)
    return TODAY.year + 1


def opt_year():
    """選擇權年度檔：只把 TXO 的列原樣（MS950）依月份寫到 raw/opt_daily_TXO/<年月>.csv.gz，壓縮檔本身不留（含全部個股選擇權，太大）。"""
    d = RAW / 'opt_daily_TXO'
    d.mkdir(parents=True, exist_ok=True)
    for y in range(2001, TODAY.year + 1):
        mark = d / f'{y}.annual_done'
        if mark.exists():
            continue
        got = http_zip(BASE + '3/optDataDown', {'down_type': '2', 'his_year': str(y)})
        if got is None:
            print('opt_year 無年度檔', y, flush=True)
            return y
        path, rec = got
        outs, counts, members = {}, {}, []
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                members.append([info.filename, info.file_size])
                with z.open(info) as fh:
                    header = fh.readline()
                    for line in fh:
                        parts = line.split(b',', 2)
                        if len(parts) < 3 or parts[1].strip() != b'TXO':
                            continue
                        m = re.match(rb'(\d{4})/(\d{1,2})/', parts[0].strip())
                        if not m:
                            continue
                        ym = f'{int(m.group(1))}{int(m.group(2)):02d}'
                        if ym not in outs:
                            fo = open(d / f'{ym}.csv.gz.tmp', 'wb')
                            g = gzip.GzipFile(filename='', mode='wb', fileobj=fo, mtime=0)
                            g.write(header)
                            outs[ym] = (fo, g); counts[ym] = 0
                        outs[ym][1].write(line)
                        counts[ym] += 1
        for ym, (fo, g) in outs.items():
            g.close(); fo.close()
            (d / f'{ym}.csv.gz.tmp').replace(d / f'{ym}.csv.gz')
        path.unlink()
        mark.write_text(json.dumps({'zip_sha256': rec['sha256_raw'], 'zip_bytes': rec['bytes'], 'members': members, 'txo_rows_by_month': counts}, ensure_ascii=False))
        rec.update(result='ok_txo_extracted', members=members, txo_rows=sum(counts.values()), months=len(counts)); log(rec)
        print('opt_year', y, rec['bytes'], sum(counts.values()), flush=True)
    return TODAY.year + 1


def job_fut():
    y = fut_year()
    for cid, first in [('TX', 1998), ('MTX', 2001), ('TMF', 2024)]:
        if y <= TODAY.year:
            fut_m(cid, (max(y, first), 1))


def job_opt():
    y = opt_year()
    if y <= TODAY.year:
        opt_m((max(y, 2001), 1))


def job_vix():
    """臺指選擇權波動率指數（官方每日下載區的逐月文字檔）。"""
    monthly_get = RAW / 'vix'
    monthly_get.mkdir(parents=True, exist_ok=True)
    n = {'ok': 0, 'missing': 0}
    first = TODAY.year * 12 + TODAY.month - 1 - 3   # 官方只放當月＋前 3 個月（2026-12-05 實測更早的月份檔不存在）
    for y, m, _, _ in months(first // 12, first % 12 + 1):
        out = monthly_get / f'{y}{m:02d}new.txt.gz'
        if out.exists() and (y, m) != (TODAY.year, TODAY.month):
            continue
        url = f'https://www.taifex.com.tw/file/taifex/Dailydownload/vix/log2data/{y}{m:02d}new.txt'
        wait = GAP - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': UA}), timeout=120) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            _last[0] = time.time()
            log({'url': url, 'http': e.code, 'result': 'missing' if e.code == 404 else 'http_error'})
            if e.code == 404:
                n['missing'] += 1
                continue
            raise Blocked(f'HTTP {e.code} {url}')
        _last[0] = time.time()
        if raw[:200].lstrip().lower().startswith((b'<!doctype', b'<html')):
            log({'url': url, 'http': 200, 'bytes': len(raw), 'result': 'missing_html'})
            n['missing'] += 1
            continue
        save_gz(out, raw)
        log({'url': url, 'http': 200, 'bytes': len(raw), 'sha256_raw': hashlib.sha256(raw).hexdigest(), 'result': 'ok', 'file': f'raw/vix/{out.name}'})
        n['ok'] += 1
    print('DONE vix', n, flush=True)


JOBS = {
    'fut': job_fut,    # 期貨每日行情（各到期月份、一般＋盤後時段、成交量、結算價、未沖銷契約數）
    'opt': job_opt,    # 臺指選擇權每日行情（全部履約價、全部到期別、一般＋盤後）
    'vix': job_vix,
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
        jobs = ['inst3y', 'misc', 'pcr', 'fut', 'large_fut', 'large_opt', 'opt', 'vix']
    for j in jobs:
        try:
            {'inst3y': inst3y, 'misc': misc, **JOBS}[j]()
        except Blocked as e:
            print('STOP（被擋或非預期回應，不重試）：', e, flush=True)
            sys.exit(2)


if __name__ == '__main__':
    main()
