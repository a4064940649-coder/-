#!/usr/bin/env python3
# 每日累積程式（DATA-02 資料席，2026-12-05）
# 目的：官方 OpenAPI／開放資料裡有些端點「只給最新一天、沒有歷史」，每天存一份才能累積成歷史。
# 存放：research/tw_stock_selection/raw/ext_daily_snapshot/<端點>/<資料日>.csv.gz
#       資料日取自回傳內容的日期欄（出表日期／Date／資料日期…）；內容沒有日期欄的端點用台北時間的抓取日。
#       同一端點、同一資料日已存過就不覆寫；同一端點今天（台北日期）已成功抓過就不再打請求。
# 紀錄：raw/ext_daily_snapshot/fetch_log.jsonl（每個請求一列：端點、網址、HTTP、大小、sha256、資料日、結果）
# 規則：只抓公開端點；請求間隔 >= 3.2 秒；一般 curl 身分、不送任何個人資料；
#       遇 403／429／5xx／307 擋阻頁 ⇒ 該端點記為 blocked、之後不再自動打；同一主機當天其餘端點也跳過。
#
# 用法（一律 -I -B；不要在下載資料夾內執行）：
#   python3 -I -B research/tw_stock_selection/data_catalog/daily_snapshot.py            # 全部端點
#   python3 -I -B research/tw_stock_selection/data_catalog/daily_snapshot.py --only twse_t187ap42_L
#   python3 -I -B research/tw_stock_selection/data_catalog/daily_snapshot.py --list     # 列出端點與已存天數
# 被擋的端點：第一次被擋就記在 fetch_log.jsonl 並永久停用；同主機其他端點只跳過當天。
# 建議排程：每個交易日台北 18:00 後跑一次（期交所 Delta、權證、內部人日報當天傍晚更新；投信投顧公會淨值晚上更新，
#   若 18:00 抓到的是前一日淨值，資料日會照內容記為前一日，不會錯置）。集保 2-41 是月資料，每天跑也只會在換月後多存一份。
import os, sys, csv, io, json, gzip, time, hashlib, datetime, subprocess, re, urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.normpath(os.path.join(HERE, '..', 'raw', 'ext_daily_snapshot'))
LOG = os.path.join(OUT, 'fetch_log.jsonl')
GAP = 3.2
TPE = datetime.timezone(datetime.timedelta(hours=8))

# 名稱、網址、格式、說明（SOURCE_MAP 第六節建議的 8 個端點）
ENDPOINTS = [
    ('taifex_DailyOptionsDelta', 'https://openapi.taifex.com.tw/v1/DailyOptionsDelta', 'json', '期交所 選擇權每日 Delta 值（逐序列）'),
    ('twse_t187ap12_L', 'https://openapi.twse.com.tw/v1/opendata/t187ap12_L', 'json', '證交所 上市公司每日內部人持股轉讓事前申報表－持股轉讓日報表'),
    ('twse_t187ap13_L', 'https://openapi.twse.com.tw/v1/opendata/t187ap13_L', 'json', '證交所 上市公司每日內部人持股轉讓事前申報表－持股未轉讓日報表'),
    ('twse_t187ap42_L', 'https://openapi.twse.com.tw/v1/opendata/t187ap42_L', 'json', '證交所 上市認購(售)權證每日成交資料'),
    ('tpex_3insti_qfii', 'https://www.tpex.org.tw/openapi/v1/tpex_3insti_qfii', 'json', '櫃買 上櫃僑外資及陸資持股比例（逐股）'),
    ('tpex_bond_ISSBD5', 'https://www.tpex.org.tw/openapi/v1/bond_ISSBD5_data', 'json', '櫃買 轉(交)換公司債發行資料（發行條件、現行轉換價）'),
    ('sitca_fund_nav', 'https://www.sitca.org.tw/MemberK0000/F/03/nav.csv', 'csv', '投信投顧公會 境內基金（含 ETF）每日淨值'),
    ('tdcc_etf_2-41', 'https://opendata.tdcc.com.tw/getOD.ashx?id=2-41', 'csv', '集保結算所 ETF 集保月分析（月底保管數、受益人數）'),
]
DATE_KEYS = ['出表日期', 'Date', 'date', '資料日期', '日期', 'DataDate', '交易日期', '資料年月', 'TradeDate', '淨值日期', '統計年月', '年月']


def norm_date(s):
    s = str(s).strip().replace('/', '').replace('-', '').replace('.', '')
    if re.fullmatch(r'(19|20)\d{6}', s): return '%s-%s-%s' % (s[:4], s[4:6], s[6:8])
    if re.fullmatch(r'\d{7}', s): return '%04d-%s-%s' % (int(s[:3]) + 1911, s[3:5], s[5:7])  # 民國 YYYMMDD
    if re.fullmatch(r'(19|20)\d{4}', s): return '%s-%s' % (s[:4], s[4:6])                  # 年月
    if re.fullmatch(r'\d{5}', s): return '%04d-%s' % (int(s[:3]) + 1911, s[3:5])             # 民國 YYYMM
    return None


def decode(b):
    for e in ('utf-8-sig', 'cp950', 'big5'):
        try:
            return b.decode(e)
        except UnicodeDecodeError:
            pass
    return b.decode('utf-8', 'replace')


def to_rows(body, fmt):
    """回傳 (表頭, 列)；JSON 端點轉成 CSV（攤平一層），CSV 端點原樣解析。"""
    txt = decode(body)
    if fmt == 'json':
        d = json.loads(txt)
        if isinstance(d, dict):
            d = next((v for v in d.values() if isinstance(v, list)), [d])
        keys = []
        for r in d:
            for k in r:
                if k not in keys: keys.append(k)
        return keys, [[('' if r.get(k) is None else str(r.get(k))) for k in keys] for r in d]
    rows = [r for r in csv.reader(io.StringIO(txt)) if r]
    return rows[0], rows[1:]


def nodate_day(now):
    """內容沒有日期欄時的資料日：台北時間 15:00 以前抓的算前一個平日，15:00 以後算當天；週末往前推到週五（國定假日不處理，見 COVERAGE）。"""
    d = now.date() if now.hour >= 15 else now.date() - datetime.timedelta(days=1)
    while d.weekday() >= 5: d -= datetime.timedelta(days=1)
    return d.isoformat()


def data_date(hdr, rows, now):
    for k in DATE_KEYS:
        if k in hdr:
            i = hdr.index(k)
            ds = sorted({norm_date(r[i]) for r in rows if i < len(r)} - {None})
            if ds: return ds[-1], k, len(ds)
    return nodate_day(now), '（無日期欄：抓取時間推得的最近平日）', 0


def load_log():
    out = []
    if os.path.exists(LOG):
        for l in open(LOG, encoding='utf-8'):
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
    return out


def main():
    os.makedirs(OUT, exist_ok=True)
    only = sys.argv[sys.argv.index('--only') + 1] if '--only' in sys.argv else None
    log = load_log()
    # 曾經回擋阻頁的端點永久停用（不重試、不繞過）；確認對方解除後由人加 --retry-blocked 手動重試一次
    blocked_eps = {r['endpoint'] for r in log if r.get('result') == 'blocked'}
    if '--retry-blocked' in sys.argv and only: blocked_eps.discard(only)
    if '--list' in sys.argv:
        for name, url, fmt, desc in ENDPOINTS:
            d = os.path.join(OUT, name)
            fs = sorted(f for f in os.listdir(d) if f.endswith('.csv.gz')) if os.path.isdir(d) else []
            print('%-26s %4d 天  %s～%s  %s%s' % (name, len(fs), fs[0][:-7] if fs else '', fs[-1][:-7] if fs else '', desc, '（已停用：曾被擋）' if name in blocked_eps else ''))
        return
    now = datetime.datetime.now(TPE)
    today = now.date().isoformat()
    done_today = {r['endpoint'] for r in log if r.get('fetch_day') == today and r.get('result') in ('saved', 'same_date_exists', 'blocked')}
    # 今天（台北日期）有任何端點被擋的主機，當天其餘端點都跳過（跨次執行也算）
    bad_host = {urllib.parse.urlparse(r['url']).netloc for r in log if r.get('fetch_day') == today and r.get('result') == 'blocked'}
    tmp = os.path.join(OUT, '.snapshot_tmp_download')
    summary = []
    last = 0.0
    for name, url, fmt, desc in ENDPOINTS:
        if only and name != only: continue
        host = urllib.parse.urlparse(url).netloc
        if name in blocked_eps:
            summary.append((name, '已停用（曾被擋；要重試請人工確認後加 --only %s --retry-blocked）' % name)); continue
        if name in done_today:
            summary.append((name, '今天已抓過，跳過')); continue
        if host in bad_host:
            summary.append((name, '同主機今天被擋，跳過')); continue
        wait = GAP - (time.time() - last)
        if wait > 0: time.sleep(wait)
        last = time.time()
        cp = subprocess.run(['curl', '-s', '-L', '--max-redirs', '2', '-o', tmp, '-w', '%{http_code}\t%{content_type}', '--max-time', '180', url], capture_output=True, text=True)
        code, ctype = (cp.stdout.split('\t') + [''])[:2]
        body = open(tmp, 'rb').read() if os.path.exists(tmp) else b''
        rec = dict(endpoint=name, url=url, http=code, ctype=ctype, bytes=len(body), fetch_day=today, ts=datetime.datetime.now(TPE).isoformat(timespec='seconds'),
                   sha256=hashlib.sha256(body).hexdigest() if body else '')
        head = decode(body[:4000]).lower() if body else ''
        blocked = code in ('403', '429') or code.startswith('5') or ('<html' in head and ('captcha' in head or '安全性考量' in head or 'access denied' in head or 'request rejected' in head))
        try:
            if blocked: raise RuntimeError('blocked')
            if code != '200' or not body: raise ValueError('http %s' % code)
            hdr, rows = to_rows(body, fmt)
            if not rows: raise ValueError('0 列')
            dd, dk, nd = data_date(hdr, rows, now)
            rec.update(rows=len(rows), cols=len(hdr), data_date=dd, date_key=dk, n_dates=nd)
            p = os.path.join(OUT, name, '%s.csv.gz' % dd)
            if os.path.exists(p):
                rec['result'] = 'same_date_exists'
            else:
                os.makedirs(os.path.dirname(p), exist_ok=True)
                with gzip.open(p + '.part', 'wt', encoding='utf-8', newline='', compresslevel=9) as g:
                    w = csv.writer(g); w.writerow(hdr); w.writerows(rows)
                os.replace(p + '.part', p)
                rec['result'] = 'saved'; rec['file'] = os.path.relpath(p, OUT)
        except RuntimeError:
            rec.update(result='blocked', head=head[:200]); bad_host.add(host)
        except (ValueError, json.JSONDecodeError) as e:
            rec.update(result='fail', err=str(e)[:200], head=head[:200])
        with open(LOG, 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        summary.append((name, '%s %s 列 資料日 %s（%s）' % (rec['result'], rec.get('rows', ''), rec.get('data_date', ''), rec.get('date_key', rec.get('err', '')))))
    if os.path.exists(tmp): os.remove(tmp)
    for n, s in summary: print('%-26s %s' % (n, s))


if __name__ == '__main__':
    main()
