# DATA-06 抓取共用：間隔 >=3 秒（跨程序以時間戳檔控制）、通用 UA、遇 403/429/挑戰頁即停該站、原始檔另存 sha256 與抓取時間。
import os, sys, json, time, hashlib, subprocess, datetime, urllib.parse, re
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # raw/ext_macro_vintage
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
GAP = 3.2
STAMP = os.path.join(BASE, 'scripts', '.last_request')
STOPFILE = os.path.join(BASE, 'scripts', '.stopped_hosts.json')

class Blocked(Exception): pass

def _stopped():
    try: return json.load(open(STOPFILE))
    except Exception: return {}

def _wait():
    # 跨程序鎖：同一時間只有一個程序能取得請求時段，確保相鄰兩次請求開始時間 >= GAP
    import fcntl
    with open(STAMP + '.lock', 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try: last = float(open(STAMP).read())
        except Exception: last = 0
        d = GAP - (time.time() - last)
        if d > 0: time.sleep(d)
        open(STAMP, 'w').write(str(time.time()))

def safe_name(s):
    return re.sub(r'[^0-9A-Za-z._\-一-鿿]', '_', s)[:150]

def fetch(url, source, relname, log_name='fetch_log.jsonl', save=True, overwrite=False):
    """抓一個 URL；成功回 (path, body, rec)。被擋丟 Blocked 並記錄停站。"""
    host = urllib.parse.urlparse(url).netloc
    st = _stopped()
    if host in st: raise Blocked('host stopped earlier: %s %s' % (host, st[host]))
    outdir = os.path.join(BASE, source); os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, relname)
    if save and os.path.exists(path) and not overwrite:
        body = open(path, 'rb').read()
        return path, body, {'cached': True}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    _wait()
    ue = urllib.parse.quote(url, safe=':/?&=;%~+#,')
    cp = subprocess.run(['curl', '-s', '-L', '--max-redirs', '3', '-A', UA, '-o', tmp, '-w', '%{http_code}\t%{content_type}\t%{url_effective}',
                         '--max-time', '120', ue], capture_output=True, text=True)
    code, ctype, eff = (cp.stdout.split('\t') + ['', '', ''])[:3]
    body = open(tmp, 'rb').read() if os.path.exists(tmp) else b''
    ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    sha = hashlib.sha256(body).hexdigest()
    head = body[:6000].lower()
    challenge = (b'cf-chl' in head or b'just a moment' in head or b'captcha' in head or b'attention required' in head
                 or '安全性考量'.encode() in body[:8000] or b'access denied' in head or b'request rejected' in head)
    rec = dict(url=url, http=code, ctype=ctype, final_url=eff, bytes=len(body), ts=ts, sha256=sha, curl_rc=cp.returncode,
               stderr=cp.stderr[-300:])
    blocked = code in ('403', '429') or challenge or (cp.returncode != 0 and 'proxy' in (cp.stderr or '').lower())
    if code == '200' and body and not blocked:
        if save:
            os.replace(tmp, path)
            open(path + '.sha256', 'w').write('%s  %s\n' % (sha, os.path.basename(path)))
            open(path + '.fetched_at', 'w').write(ts + '\t' + url + '\n')
            rec['file'] = os.path.relpath(path, BASE)
        else:
            os.remove(tmp)
        rec['result'] = 'ok'
    else:
        if os.path.exists(tmp): os.remove(tmp)
        rec['result'] = 'blocked' if blocked else 'fail'
        rec['head'] = body[:300].decode('utf-8', 'replace')
    with open(os.path.join(outdir, log_name), 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    if rec['result'] == 'blocked':
        st[host] = '%s %s %s' % (ts, code, url); json.dump(st, open(STOPFILE, 'w'), ensure_ascii=False, indent=1)
        raise Blocked('%s %s' % (code, url))
    return (path if rec['result'] == 'ok' and save else None), body, rec
