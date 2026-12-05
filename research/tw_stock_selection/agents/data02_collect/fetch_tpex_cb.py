#!/usr/bin/env python3
# DATA-02 資料席：櫃買中心「轉(交)換公司債買賣斷交易行情表」每日靜態 CSV 全歷史下載（可續傳）
#
# 來源：https://www.tpex.org.tw/storage/bond_zone/tradeinfo/cb/<西元年>/<年月>/RSta0113.<YYYYMMDD>-C.csv（cp950）
# 存放：raw/ext_cb/daily_orig/<年>/RSta0113.<YYYYMMDD>-C.csv.gz（官方原檔位元組，gzip 壓縮，不改內容）
# 紀錄：raw/ext_cb/fetch_log.jsonl（每個請求一列：日期、HTTP 狀態、大小、sha256、時間）
#
# 規則（研究中心底線）：
#   - 請求間隔 >= 3 秒（預設 3.2 秒）；一般 curl 預設身分，不偽裝。
#   - 已存在的日期、或紀錄裡已確認「無檔」（302 轉到 /errors）的日期不重抓。
#   - 遇 403／429／5xx／回傳 HTML 擋阻頁：立刻停（exit 3），寫進紀錄，不重試、不繞過。
# 用法：
#   python3 -I -B fetch_tpex_cb.py                      # 全部（2006-06-02 起到今天），新到舊
#   python3 -I -B fetch_tpex_cb.py --start 2018-01-01 --end 2018-12-31
#   python3 -I -B fetch_tpex_cb.py --max 500            # 最多打 500 個請求就停（分段跑）
# 交易日清單：agents/data02_collect/trading_days_twse_2004_2026.txt（上游 data/early/daily 檔名＋data/meta/calendar_twse.csv）；
#   清單最後一天之後到今天的週一～週五也會試（新交易日）。
import os, sys, time, json, gzip, hashlib, datetime, subprocess, argparse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, '..', '..'))
OUT = os.path.join(ROOT, 'raw', 'ext_cb')
ORIG = os.path.join(OUT, 'daily_orig')
LOG = os.path.join(OUT, 'fetch_log.jsonl')
TD = os.path.join(HERE, 'trading_days_twse_2004_2026.txt')
URL = 'https://www.tpex.org.tw/storage/bond_zone/tradeinfo/cb/{y}/{ym}/RSta0113.{d}-C.csv'
GAP = 3.2


def candidates(start, end):
    days = [l.strip() for l in open(TD) if l.strip()]
    last = datetime.date.fromisoformat(days[-1])
    d = last + datetime.timedelta(days=1)
    today = datetime.date.today()
    while d <= today:
        if d.weekday() < 5: days.append(d.isoformat())
        d += datetime.timedelta(days=1)
    return sorted((x for x in days if start <= x <= end), reverse=True)


def load_log():
    done = {}
    if os.path.exists(LOG):
        for l in open(LOG, encoding='utf-8'):
            try:
                r = json.loads(l)
            except ValueError:
                continue
            done[r['date']] = r
    return done


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--start', default='2006-06-02')
    ap.add_argument('--end', default=datetime.date.today().isoformat())
    ap.add_argument('--max', type=int, default=10 ** 9)
    a = ap.parse_args()
    os.makedirs(ORIG, exist_ok=True)
    done = load_log()
    todo = []
    for d in candidates(a.start, a.end):
        ymd = d.replace('-', '')
        p = os.path.join(ORIG, d[:4], 'RSta0113.%s-C.csv.gz' % ymd)
        if os.path.exists(p): continue
        if done.get(d, {}).get('result') == 'nofile': continue
        todo.append((d, ymd, p))
    print('待抓 %d 個交易日' % len(todo), flush=True)
    n = 0
    tmp = os.path.join(OUT, '.cb_tmp_download')
    for d, ymd, p in todo:
        if n >= a.max: break
        url = URL.format(y=d[:4], ym=ymd[:6], d=ymd)
        t0 = time.time()
        cp = subprocess.run(['curl', '-s', '-o', tmp, '-w', '%{http_code} %{redirect_url}', '--max-time', '60', url], capture_output=True, text=True)
        n += 1
        code, _, redir = cp.stdout.strip().partition(' ')
        rec = {'date': d, 'url': url, 'http': code, 'ts': datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')}
        body = open(tmp, 'rb').read() if os.path.exists(tmp) else b''
        if code == '200' and body.startswith(b'TITLE'):
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with gzip.open(p + '.part', 'wb', compresslevel=9) as g:
                g.write(body)
            os.replace(p + '.part', p)
            rec.update(result='ok', bytes=len(body), sha256=hashlib.sha256(body).hexdigest())
        elif code == '302' and redir.rstrip('/').endswith('/errors'):
            rec.update(result='nofile', redirect=redir)
        else:
            rec.update(result='blocked_or_unexpected', bytes=len(body), head=body[:200].decode('cp950', 'replace'), curl_rc=cp.returncode)
            with open(LOG, 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
            print('停止：%s 回 %s（%s）——不重試' % (d, code, rec['head'][:80]), flush=True)
            if os.path.exists(tmp): os.remove(tmp)
            sys.exit(3)
        with open(LOG, 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
        if n % 50 == 0: print('%s 已打 %d 個請求，最近 %s %s' % (datetime.datetime.now().strftime('%H:%M:%S'), n, d, rec['result']), flush=True)
        time.sleep(max(0, GAP - (time.time() - t0)) + 0.0)
    if os.path.exists(tmp): os.remove(tmp)
    print('完成本段：%d 個請求' % n, flush=True)


if __name__ == '__main__':
    main()
