# DATA-06 抓取共用（DATA-08 修訂，2026-12-06）：
#   - 主機白名單：只允許 https://www.cbc.gov.tw、https://ws.ndc.gov.tw（本資料夾程式實際用到的官方主機只有這兩個；
#     data.gov.tw 未被任何程式請求——國發會清單 CSV 的下載點本身就在 ws.ndc.gov.tw——故不列入）。
#     其他主機（含 www.ndc.gov.tw、index.ndc.gov.tw：Cloudflare 403、已知不抓）一律拒絕、不發請求，記錄於該來源抓取紀錄
#     （result=rejected_host）與 scripts/request_lock_log.jsonl，並丟 HostRejected。重導也逐跳檢查（不用 curl -L，自己跟、最多 3 跳）。
#   - 跨程序互斥：每次請求（含每一跳重導）在 scripts/.fetch.lock 上取得 fcntl 排他鎖，「等候間隔→發請求→收完」整段持鎖，
#     同一時間全機只有一個請求在進行；相鄰請求開始時間 ≥ GAP 秒（上次開始時間存 scripts/.last_request）。
#     每次請求的 pid、等鎖秒數、與上一次請求開始的間隔記在抓取紀錄與 scripts/request_lock_log.jsonl。
#   - 通用 UA、遇 403/429/挑戰頁即停該站（scripts/.stopped_hosts.json）、原始檔另存 sha256 與抓取時間。
# 歷史：fetchlib.py 第一版（17:16 前）只有時間戳檔、沒有鎖；檔案鎖在 17:21 才加入，且只鎖「等候」不鎖「請求」。
#       17:16:48～17:17:52 曾有三個抓取程序並行（見 SOURCE.txt）。本版改為整段持鎖。
import os, sys, json, time, hashlib, subprocess, datetime, urllib.parse, re, contextlib
BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))   # raw/ext_macro_vintage
UA = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36'
GAP = 3.2                       # 相鄰請求開始間隔下限（秒）；規則為 ≥3 秒，留 0.2 秒餘裕
MAX_HOPS = 3                    # 最多跟 3 次重導
ALLOWED_HOSTS = ('www.cbc.gov.tw', 'ws.ndc.gov.tw')
KNOWN_BLOCKED = ('www.ndc.gov.tw', 'index.ndc.gov.tw')   # Cloudflare 403（總監實測）；不在白名單，另標記原因
SCRIPTS = os.path.join(BASE, 'scripts')
STAMP = os.path.join(SCRIPTS, '.last_request')
LOCKFILE = os.path.join(SCRIPTS, '.fetch.lock')
LOCKLOG = os.path.join(SCRIPTS, 'request_lock_log.jsonl')
STOPFILE = os.path.join(SCRIPTS, '.stopped_hosts.json')

class Blocked(Exception): pass
class HostRejected(Exception): pass

def _now_iso(t=None):
    return datetime.datetime.fromtimestamp(t if t is not None else time.time(), datetime.timezone.utc).isoformat(timespec='milliseconds')

def _stopped():
    try: return json.load(open(STOPFILE))
    except Exception: return {}

def check_url(url):
    """白名單檢查；回 (ok, host, reason)。只收 https、預設埠、無帳密、主機在 ALLOWED_HOSTS。"""
    try: u = urllib.parse.urlsplit(url)
    except Exception as e: return False, '', 'URL 無法解析：%s' % e
    host = (u.hostname or '').lower()
    if u.scheme != 'https': return False, host, '非 https（%s）' % u.scheme
    if u.username or u.password: return False, host, 'URL 含帳密'
    try: port = u.port
    except ValueError: return False, host, '埠號不合法'
    if port not in (None, 443): return False, host, '非預設埠 %s' % port
    if host in KNOWN_BLOCKED: return False, host, '已知被擋主機（Cloudflare 403），依規則不請求'
    if host not in ALLOWED_HOSTS: return False, host, '主機不在白名單 %s' % (ALLOWED_HOSTS,)
    return True, host, ''

def _locklog(rec):
    try:
        with open(LOCKLOG, 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    except Exception as e:
        print('寫 request_lock_log 失敗：', e, file=sys.stderr)

def _reject(url, host, reason, outdir, log_name, src_url=None):
    rec = dict(url=url, host=host, ts=_now_iso(), pid=os.getpid(), result='rejected_host', reason=reason)
    if src_url and src_url != url: rec['redirect_from'] = src_url
    if outdir:
        os.makedirs(outdir, exist_ok=True)
        with open(os.path.join(outdir, log_name), 'a', encoding='utf-8') as f: f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    _locklog(rec)
    print('拒絕請求（主機白名單）：', host, reason, url, file=sys.stderr, flush=True)
    raise HostRejected('%s %s %s' % (host, reason, url))

@contextlib.contextmanager
def _slot(url):
    """跨程序互斥：整段請求持有 LOCKFILE 排他鎖；開始時間與上一次請求開始至少相隔 GAP 秒。"""
    import fcntl
    os.makedirs(os.path.dirname(LOCKFILE), exist_ok=True)
    t0 = time.time()
    with open(LOCKFILE, 'a') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        t_lock = time.time()
        try: last = float(open(STAMP).read())
        except Exception: last = 0.0
        d = GAP - (time.time() - last)
        if d > 0: time.sleep(d)
        start = time.time()
        with open(STAMP, 'w') as f: f.write('%.6f' % start)
        info = dict(pid=os.getpid(), start_ts=_now_iso(start), lock_wait_s=round(t_lock - t0, 3), gap_sleep_s=round(max(d, 0), 3),
                    gap_prev_start_s=(round(start - last, 3) if last else None))
        try:
            yield info
        finally:
            info['end_ts'] = _now_iso()
            _locklog(dict(info, url=url, result='request'))
            fcntl.flock(lk, fcntl.LOCK_UN)

def _curl_once(url, tmp):
    """發一次請求（不跟重導）；回 (http_code, content_type, redirect_url, curl_rc, stderr)。測試時可替換成讀本機檔的假函式。"""
    ue = urllib.parse.quote(url, safe=':/?&=;%~+#,')
    cp = subprocess.run(['curl', '-s', '--proto', '=https', '-A', UA, '-o', tmp, '-w', '%{http_code}\t%{content_type}\t%{redirect_url}',
                         '--max-time', '120', ue], capture_output=True, text=True)
    code, ctype, redir = (cp.stdout.split('\t') + ['', '', ''])[:3]
    return code, ctype, redir, cp.returncode, cp.stderr

def safe_name(s):
    return re.sub(r'[^0-9A-Za-z._\-一-鿿]', '_', s)[:150]

def fetch(url, source, relname, log_name='fetch_log.jsonl', save=True, overwrite=False):
    """抓一個 URL；成功回 (path, body, rec)。主機不在白名單丟 HostRejected（不發請求）；被擋丟 Blocked 並記錄停站。"""
    outdir = os.path.join(BASE, source)
    ok, host, why = check_url(url)
    if not ok: _reject(url, host, why, outdir, log_name)
    st = _stopped()
    if host in st: raise Blocked('host stopped earlier: %s %s' % (host, st[host]))
    os.makedirs(outdir, exist_ok=True)
    path = os.path.join(outdir, relname)
    if save and os.path.exists(path) and not overwrite:
        body = open(path, 'rb').read()
        return path, body, {'cached': True}
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.part'
    cur, hops, locks = url, [], []
    while True:
        with _slot(cur) as info:
            code, ctype, redir, rc, err = _curl_once(cur, tmp)
        locks.append(dict(info))
        if code in ('301', '302', '303', '307', '308') and redir:
            nxt = urllib.parse.urljoin(cur, redir)
            hops.append(dict(url=cur, http=code, location=nxt))
            if len(hops) > MAX_HOPS: code = 'too_many_redirects'; break
            ok2, h2, why2 = check_url(nxt)
            if not ok2:
                if os.path.exists(tmp): os.remove(tmp)
                _reject(nxt, h2, why2 + '（重導目的地）', outdir, log_name, src_url=url)
            if h2 in _stopped():
                if os.path.exists(tmp): os.remove(tmp)
                raise Blocked('host stopped earlier: %s' % h2)
            cur = nxt
            continue
        break
    body = open(tmp, 'rb').read() if os.path.exists(tmp) else b''
    ts = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    sha = hashlib.sha256(body).hexdigest()
    head = body[:6000].lower()
    challenge = (b'cf-chl' in head or b'just a moment' in head or b'captcha' in head or b'attention required' in head
                 or '安全性考量'.encode() in body[:8000] or b'access denied' in head or b'request rejected' in head)
    rec = dict(url=url, http=code, ctype=ctype, final_url=cur, bytes=len(body), ts=ts, sha256=sha, curl_rc=rc,
               stderr=(err or '')[-300:], pid=os.getpid(), start_ts=locks[0]['start_ts'], lock_wait_s=locks[0]['lock_wait_s'],
               gap_prev_start_s=locks[0]['gap_prev_start_s'])
    if hops: rec['hops'] = hops; rec['hop_locks'] = locks[1:]
    blocked = code in ('403', '429') or challenge or (rc != 0 and 'proxy' in (err or '').lower())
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
        bh = urllib.parse.urlsplit(cur).hostname or host
        st = _stopped(); st[bh] = '%s %s %s' % (ts, code, cur); json.dump(st, open(STOPFILE, 'w'), ensure_ascii=False, indent=1)
        raise Blocked('%s %s' % (code, cur))
    return (path if rec['result'] == 'ok' and save else None), body, rec
