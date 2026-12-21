#!/usr/bin/env python3
"""D-227 official-source fetcher (derived from fetch_official.py; single process, sequential).
Usage: python3 -I -B fetch_d227.py <source> <url> <out_filename> [--date YYYYMMDD] [--post-form 'k=v&k2=v2'] [--post-json '<json>']
Differences from fetch_official.py:
- Does NOT follow redirects: any 3xx is logged and treated as BLOCKED (stop the source).
- Global gap >= 3.5 s between requests (shared stamp file with fetch_official.py).
- Refuses to run in Taipei 18:15-19:10 daily and Friday 23:15-23:59.
- Refuses any further request to a source once it has been blocked (raw/official/<source>/<date>/_BLOCKED).
- Same generic User-Agent; no personal data.
- Bodies > 5 MB are saved gzip-compressed (<name>.gz); if still > 5 MB, split into .partNN chunks.
"""
import sys, os, time, json, hashlib, datetime, urllib.request, urllib.error, ssl, gzip

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
RAW = os.path.join(ROOT, 'raw', 'official')
STAMP = os.path.join(RAW, '.last_request_utc')
UA = 'research-data-fetcher/1.0 (python-urllib)'
MIN_GAP = 3.5
MAXB = 5 * 1000 * 1000
BLOCK_MARKERS = [b'captcha', b'CAPTCHA', b'Request Rejected', b'The requested URL was rejected',
                 b'Access Denied', b'cf-chl', b'Attention Required',
                 b'FOR SECURITY REASONS', '因為安全性考量'.encode('utf-8')]

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None

def quiet_now():
    t = datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=8)))
    m = t.hour * 60 + t.minute
    if 18 * 60 + 15 <= m < 19 * 60 + 10: return True
    if t.weekday() == 4 and m >= 23 * 60 + 15: return True
    return False

def main():
    a = sys.argv[1:]
    date = None; post = None; ctype_req = None
    for flag, ct in (('--post-json', 'application/json; charset=utf-8'), ('--post-form', 'application/x-www-form-urlencoded')):
        if flag in a:
            i = a.index(flag); post = a[i+1].encode('utf-8'); ctype_req = ct; del a[i:i+2]
    if '--date' in a:
        i = a.index('--date'); date = a[i+1]; del a[i:i+2]
    src, url, fname = a
    if '/' in fname or fname.startswith('.'):
        sys.exit('bad filename')
    date = date or datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d')
    outdir = os.path.join(RAW, src, date)
    os.makedirs(outdir, exist_ok=True)
    if os.path.exists(os.path.join(outdir, '_BLOCKED')):
        print('SOURCE BLOCKED earlier - refusing', file=sys.stderr); return 3
    out = os.path.join(outdir, fname)
    if any(os.path.exists(p) for p in (out, out + '.gz', out + '.gz.part00')):
        print('EXISTS (not overwritten):', out); return 0
    try:
        last = float(open(STAMP).read().strip())
    except Exception:
        last = 0.0
    wait = last + MIN_GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    if quiet_now():
        print('QUIET WINDOW (Taipei) - not sending', file=sys.stderr); return 4
    open(STAMP, 'w').write(str(time.time()))
    hdr = {'User-Agent': UA, 'Accept': '*/*'}
    if ctype_req: hdr['Content-Type'] = ctype_req
    req = urllib.request.Request(url, data=post, headers=hdr)
    opener = urllib.request.build_opener(NoRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or '/root/.ccr/ca-bundle.crt')))
    t0 = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    status, body, err, ctype, loc = None, b'', None, '', None
    try:
        with opener.open(req, timeout=120) as r:
            status = r.status; body = r.read(); ctype = r.headers.get('Content-Type', '')
    except urllib.error.HTTPError as e:
        status = e.code; err = str(e); loc = e.headers.get('Location') if e.headers else None
        try: body = e.read() or b''
        except Exception: body = b''
    except Exception as e:
        err = repr(e)
    blocked = (status is not None and (300 <= status < 400 or status in (401, 403, 405, 407, 429, 451))) \
        or any(m in body[:20000] for m in BLOCK_MARKERS) or bool(err and ('407' in err or 'Tunnel' in err))
    files = []
    if status == 200 and not blocked and body:
        if len(body) <= MAXB:
            open(out, 'wb').write(body); files = [fname]
        else:
            gz = gzip.compress(body, 9)
            if len(gz) <= MAXB:
                open(out + '.gz', 'wb').write(gz); files = [fname + '.gz']
            else:
                for k in range(0, len(gz), MAXB - 1000):
                    p = '%s.gz.part%02d' % (fname, k // (MAXB - 1000))
                    open(os.path.join(outdir, p), 'wb').write(gz[k:k + MAXB - 1000]); files.append(p)
    rec = dict(url=url, post_body=(post.decode('utf-8') if post else None), final_url=url, location=loc, utc=t0, status=status,
               bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), content_type=ctype, file=fname,
               saved_as=files, error=err, blocked=bool(blocked), user_agent=UA)
    with open(os.path.join(outdir, '_fetch_log.jsonl'), 'a') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    print(json.dumps({k: rec[k] for k in ('url', 'post_body', 'status', 'bytes', 'blocked', 'location', 'error', 'saved_as')}, ensure_ascii=False))
    if blocked:
        open(os.path.join(outdir, '_BLOCKED'), 'w').write(t0 + ' ' + url + '\n')
        print('BLOCKED - stop this source', file=sys.stderr); return 3
    return 0 if status == 200 else 2

if __name__ == '__main__':
    sys.exit(main())
