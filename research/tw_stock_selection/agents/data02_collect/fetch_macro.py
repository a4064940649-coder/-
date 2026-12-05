#!/usr/bin/env python3
# DATA-02 資料席：國發會／中央銀行／主計總處 官方開放資料下載 → raw/ext_macro/
# 資料集清單取自 agents/data01_source_map/datagov_finance_datasets.json（已解析的 data.gov.tw 目錄；本程式不再抓 69MB 目錄）。
# 每個資料集的每個下載網址抓一次，原檔 gzip 存 raw/ext_macro/<機關>/<資料集編號>_<名稱>/<原檔名>.gz；紀錄 raw/ext_macro/fetch_log.jsonl。
# 規則：間隔 >= 3.2 秒；一般 curl 身分；403／429／5xx／驗證頁 ⇒ 該網址記為 blocked、不重試；同一主機被擋 2 次就整個主機停。
# 已存在的檔不重抓（--refresh 才重抓，用於每月更新；舊版保留為 .vYYYYMMDD.gz 以保存「當時公布值」）。
# 用法：python3 -I -B fetch_macro.py [--refresh]
import os, sys, json, time, gzip, hashlib, subprocess, datetime, re, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'raw', 'ext_macro')
CAT = os.path.join(ROOT, 'agents', 'data01_source_map', 'datagov_finance_datasets.json')
LOG = os.path.join(OUT, 'fetch_log.jsonl')
GAP = 3.2

PICK = {
    # 中央銀行
    '6024': 'cbc', '6533': 'cbc', '10755': 'cbc', '10756': 'cbc', '10754': 'cbc',
    '10783': 'cbc', '6022': 'cbc', '6023': 'cbc', '10808': 'cbc', '10832': 'cbc', '10840': 'cbc', '10847': 'cbc', '6550': 'cbc', '10359': 'cbc',
    '10797': 'cbc', '10818': 'cbc', '7232': 'cbc', '10817': 'cbc', '6563': 'cbc',
    '10804': 'cbc', '10805': 'cbc', '6559': 'cbc', '10786': 'cbc', '10749': 'cbc', '10836': 'cbc', '10835': 'cbc', '10837': 'cbc',
    '7230': 'cbc', '10795': 'cbc', '20470': 'cbc', '10748': 'cbc',
    # 國家發展委員會
    '6099': 'ndc', '39486': 'ndc', '34003': 'ndc', '34004': 'ndc', '27543': 'ndc', '31564': 'ndc', '55785': 'ndc', '55781': 'ndc',
    # 行政院主計總處（目錄裡只有進出口物價指數屬總體類）
    '8242': 'dgbas', '8243': 'dgbas', '14338': 'dgbas', '14340': 'dgbas',
}


def load_log():
    d = {}
    if os.path.exists(LOG):
        for l in open(LOG, encoding='utf-8'):
            try:
                r = json.loads(l); d[r['url']] = r
            except ValueError:
                pass
    return d


def safe(s):
    s = urllib.parse.unquote(s)
    s = re.sub(r'[^\w.\-()（）]+', '_', s)
    return s[-80:]


def dsdir(did, name):
    """每個資料集一個資料夾：<編號>_<名稱>（總目錄 build_catalog 以資料夾區分資料表）"""
    return '%s_%s' % (did, re.sub(r'[^\w（）()\-]+', '', name)[:30])


def main():
    refresh = '--refresh' in sys.argv
    cat = {x['id']: x for x in json.load(open(CAT, encoding='utf-8'))['datasets']}
    log = load_log()
    host_block = {}
    tmp = os.path.join(OUT, '.macro_tmp_download')
    os.makedirs(OUT, exist_ok=True)
    for did, org in PICK.items():
        x = cat.get(did)
        if not x:
            print('目錄沒有', did); continue
        urls = [u.strip() for u in x['url'].split(';') if u.strip()]
        fmts = [f.strip() for f in x['fmt'].split(';')]
        for i, u in enumerate(urls):
            host = urllib.parse.urlparse(u).netloc
            if host_block.get(host, 0) >= 2: continue
            ext = (fmts[i] if i < len(fmts) and fmts[i] else 'bin').lower()
            base = safe(os.path.basename(urllib.parse.urlparse(u).path)) if 'Download.ashx' not in u else 'download.%s' % ext
            if not base.lower().endswith('.' + ext): base += '.' + ext
            p = os.path.join(OUT, org, dsdir(did, x['name']), base + '.gz')
            if os.path.exists(p) and not refresh: continue
            if log.get(u, {}).get('result') == 'blocked' and not refresh: continue
            t0 = time.time()
            # 網址含中文：交給 curl 前做百分比編碼（保留 /:?&=;%）
            ue = urllib.parse.quote(u, safe=':/?&=;%~+')
            cp = subprocess.run(['curl', '-s', '-L', '--max-redirs', '3', '-o', tmp, '-w', '%{http_code}\t%{content_type}\t%{url_effective}', '--max-time', '120', ue],
                                capture_output=True, text=True)
            code, ctype, eff = (cp.stdout.split('\t') + ['', '', ''])[:3]
            body = open(tmp, 'rb').read() if os.path.exists(tmp) else b''
            rec = dict(id=did, org=org, name=x['name'], url=u, http=code, ctype=ctype, final_url=eff, bytes=len(body),
                       ts=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'), license=x.get('license', ''), freq=x.get('freq', ''))
            head = body[:3000].lower()
            looks_block = (b'<html' in head and ext not in ('html', 'xml') and (b'captcha' in head or '安全性考量'.encode() in body[:5000] or b'access denied' in head or b'forbidden' in head))
            if code == '200' and body and not looks_block:
                if os.path.exists(p) and refresh:
                    old = gzip.open(p).read()
                    if hashlib.sha256(old).hexdigest() != hashlib.sha256(body).hexdigest():
                        os.replace(p, p[:-3] + '.v%s.gz' % datetime.date.today().strftime('%Y%m%d'))
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with gzip.open(p + '.part', 'wb', compresslevel=9) as g: g.write(body)
                os.replace(p + '.part', p)
                rec.update(result='ok', file=os.path.relpath(p, OUT), sha256=hashlib.sha256(body).hexdigest())
            else:
                rec.update(result='blocked' if (code in ('403', '429') or code.startswith('5') or looks_block) else 'fail', head=body[:300].decode('utf-8', 'replace'))
                if rec['result'] == 'blocked': host_block[host] = host_block.get(host, 0) + 1
            with open(LOG, 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            print(did, i + 1, code, len(body), rec['result'], x['name'][:30], flush=True)
            time.sleep(max(0, GAP - (time.time() - t0)))
    if os.path.exists(tmp): os.remove(tmp)


if __name__ == '__main__':
    main()
