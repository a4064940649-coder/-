#!/usr/bin/env python3
"""DATA-09 official-source fetcher (single process, sequential).
Usage: python3 -I -B fetch_official.py <source_name> <url> <out_filename> [--date YYYYMMDD] [--post-json '<json>']
- Saves raw bytes unchanged to raw/official/<source_name>/<UTC download date>/<out_filename>
- Never overwrites an existing file (refuses).
- Enforces >= 3.5 s between any two requests (global timestamp file).
- Generic User-Agent, no personal data.
- Stops (exit 3) on HTTP 403/429/451, proxy refusal, or captcha/WAF markers.
- Appends a line to raw/official/<source_name>/<date>/_fetch_log.jsonl (url, utc time, status, bytes, sha256).
"""
import sys, os, time, json, hashlib, datetime, urllib.request, urllib.error, ssl

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..'))
RAW = os.path.join(ROOT, 'raw', 'official')
STAMP = os.path.join(RAW, '.last_request_utc')
UA = 'research-data-fetcher/1.0 (python-urllib)'
MIN_GAP = 3.5
BLOCK_MARKERS = [b'captcha', b'CAPTCHA', b'Request Rejected', b'The requested URL was rejected',
                 b'Access Denied', b'cf-chl', b'Attention Required',
                 b'FOR SECURITY REASONS', '因為安全性考量'.encode('utf-8')]

def main():
    a = sys.argv[1:]
    date = None; post = None
    if '--post-json' in a:
        i = a.index('--post-json'); post = a[i+1].encode('utf-8'); del a[i:i+2]
    if '--date' in a:
        i = a.index('--date'); date = a[i+1]; del a[i:i+2]
    src, url, fname = a
    if '/' in fname or fname.startswith('.'):
        sys.exit('bad filename')
    now = datetime.datetime.now(datetime.timezone.utc)
    date = date or now.strftime('%Y%m%d')
    outdir = os.path.join(RAW, src, date)
    os.makedirs(outdir, exist_ok=True)
    out = os.path.join(outdir, fname)
    if os.path.exists(out):
        print('EXISTS (not overwritten):', out); return 0
    try:
        last = float(open(STAMP).read().strip())
    except Exception:
        last = 0.0
    wait = last + MIN_GAP - time.time()
    if wait > 0:
        time.sleep(wait)
    open(STAMP, 'w').write(str(time.time()))
    hdr = {'User-Agent': UA, 'Accept': '*/*'}
    if post is not None:
        hdr['Content-Type'] = 'application/json; charset=utf-8'
    req = urllib.request.Request(url, data=post, headers=hdr)
    t0 = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
    status, body, err, ctype, final = None, b'', None, '', url
    try:
        with urllib.request.urlopen(req, timeout=60, context=ssl.create_default_context(cafile=os.environ.get('SSL_CERT_FILE') or '/root/.ccr/ca-bundle.crt')) as r:
            status = r.status; body = r.read(); ctype = r.headers.get('Content-Type', ''); final = r.geturl()
    except urllib.error.HTTPError as e:
        status = e.code; body = e.read() or b''; err = str(e)
    except Exception as e:
        err = repr(e)
    blocked = status in (307, 403, 405, 407, 429, 451) or any(m in body[:20000] for m in BLOCK_MARKERS) or (err and ('407' in err or 'Tunnel' in err))
    rec = dict(url=url, post_body=(post.decode('utf-8') if post else None), final_url=final, utc=t0, status=status, bytes=len(body), sha256=hashlib.sha256(body).hexdigest(),
               content_type=ctype, file=fname, error=err, blocked=bool(blocked), user_agent=UA)
    with open(os.path.join(outdir, '_fetch_log.jsonl'), 'a') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')
    if status == 200 and not blocked and body:
        with open(out, 'wb') as f:
            f.write(body)
    print(json.dumps(rec, ensure_ascii=False))
    if blocked:
        print('BLOCKED - stop this source', file=sys.stderr); return 3
    return 0 if status == 200 else 2

if __name__ == '__main__':
    sys.exit(main())
