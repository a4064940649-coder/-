#!/usr/bin/env python3
"""FinMind 公開 API（USStockPrice，不帶金鑰；免費額度每小時 300 次、與籌碼席共用 → 本程式只送 7 次請求）。
執行：python3 -I -B fetch_finmind.py     間隔 4 秒；回 402／403／429 就停。輸出 raw_dl/finmind/*.json＋fetch_manifest_finmind.json"""
import hashlib, json, subprocess, time
from datetime import datetime, timezone
from pathlib import Path
HERE = Path(__file__).resolve().parent
out = HERE / 'raw_dl/finmind'; out.mkdir(parents=True, exist_ok=True)
man = []
for did, nm in [('^SOX', 'SOX'), ('TSM', 'TSM'), ('^GSPC', 'SPX'), ('^DJI', 'DJI'), ('^NDX', 'NDX'), ('^IXIC', 'IXIC'), ('^VIX', 'VIX')]:
    url = f'https://api.finmindtrade.com/api/v4/data?dataset=USStockPrice&data_id={did.replace("^", "%5E")}&start_date=1990-01-01'
    f = out / f'USStockPrice_{nm}.json'
    p = subprocess.run(['curl', '-sS', '-m', '120', '-o', str(f), '-w', '%{http_code}', url], capture_output=True, text=True)
    code = p.stdout.strip()[-3:]
    rec = {'source': 'finmind', 'file': f'raw_dl/finmind/{f.name}', 'url': url, 'http': code,
           'fetched_utc': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')}
    if p.returncode == 0 and code == '200':
        b = f.read_bytes(); rec.update(status='ok', bytes=len(b), sha256=hashlib.sha256(b).hexdigest())
        try:
            rec['rows'] = len(json.loads(b).get('data', []))
        except Exception:
            rec['rows'] = None
    else:
        rec.update(status='failed', curl_rc=p.returncode)
        if f.exists():
            f.unlink()
    man.append(rec); print(rec['status'], nm, rec.get('bytes'), rec.get('rows'), code, flush=True)
    if code in ('402', '403', '429'):
        break
    time.sleep(4)
(HERE / 'fetch_manifest_finmind.json').write_text(json.dumps({'files': man}, ensure_ascii=False, indent=1))
