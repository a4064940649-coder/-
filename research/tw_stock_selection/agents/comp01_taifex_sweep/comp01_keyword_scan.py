import sys, json, gzip, re, io, os
from collections import defaultdict
import pandas as pd
REPO = '/home/user/-/'
KW = re.compile(r'(^|[^a-z])(tx|txo|mtx|tmf|txf|fut|futures|settle|settlement|fsp|basis|oi|open_?interest|pcr|put|call|lt_|large|top5|top10|iv|implied|premium|strike|vix|night|after_hours|exp_|N_|spread)([^a-z]|$)|結算|未平倉|大額|期貨|選擇權|夜盤|台指|臺指|價差|履約|權利金|逆價差|正價差', re.I)
cands = [l.rstrip('\n') for l in open(sys.argv[1]) if l.strip()]
out = open(sys.argv[2], 'w')
def isnum(v): return isinstance(v, (int, float)) and not isinstance(v, bool)
for path in cands:
    p = REPO + path
    base = path[:-3] if path.endswith('.gz') else path
    stats = defaultdict(lambda: [0, None])
    try:
        if base.endswith('.json') or base.endswith('.jsonl'):
            op = gzip.open if path.endswith('.gz') else open
            raw = op(p, 'rb').read().decode('utf-8', 'replace')
            if base.endswith('.jsonl'):
                o = [json.loads(x) for x in raw.splitlines() if x.strip().startswith(('{', '['))]
            else:
                o = json.loads(raw.replace('NaN', 'null').replace('-Infinity', 'null').replace('Infinity', 'null'))
            def walk(o, pth, hit):
                if isinstance(o, dict):
                    for k, v in o.items():
                        kk = str(k)
                        h = hit or bool(KW.search(kk))
                        walk(v, pth + '.' + (kk if not re.match(r'^(19|20)\d\d-?\d\d-?\d\d', kk) else '<date>'), h)
                elif isinstance(o, list):
                    for x in o: walk(x, pth + '[]', hit)
                elif isnum(o) and hit:
                    st = stats[pth]; st[0] += 1
                    if st[1] is None: st[1] = o
            walk(o, '$', False)
        elif base.endswith(('.csv', '.tsv')):
            df = pd.read_csv(p, sep='\t' if base.endswith('.tsv') else ',', low_memory=False, nrows=200000)
            for c in df.columns:
                if KW.search(str(c)) and pd.api.types.is_numeric_dtype(df[c]):
                    stats['col:' + str(c)] = [int(df[c].notna().sum()), df[c].dropna().iloc[0] if df[c].notna().any() else None]
        elif base.endswith('.parquet'):
            df = pd.read_parquet(p)
            for c in df.columns:
                if KW.search(str(c)) and pd.api.types.is_numeric_dtype(df[c]):
                    stats['col:' + str(c)] = [int(df[c].notna().sum()), df[c].dropna().iloc[0] if df[c].notna().any() else None]
        else:
            continue
    except Exception as e:
        out.write(json.dumps({'file': path, 'error': str(e)[:100]}) + '\n'); continue
    big = {k: v for k, v in stats.items() if v[0] >= 10}
    if big:
        out.write(json.dumps({'file': path, 'total': sum(v[0] for v in big.values()), 'paths': sorted(big.items(), key=lambda kv: -kv[1][0])[:40]}, ensure_ascii=False, default=str) + '\n')
