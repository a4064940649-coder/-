# 逐頁抓央行新聞稿清單（lp-302-1-<頁>-20.html），解析 編號／日期／連結／標題，到 2008-01-01 以前停。
import sys, os, re, csv
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchlib as F
OUT = os.path.join(F.BASE, 'cbc', 'cbc_news_index.csv')
def parse(t):
    return re.findall(r'<li><span class="num">(\d+)</span><time>([\d-]+)</time><a href="([^"]*)" title="([^"]*)"', t)
rows = []
STOP = sys.argv[3] if len(sys.argv) > 3 else '2007-12-01'
start, end = int(sys.argv[1]) if len(sys.argv) > 1 else 1, int(sys.argv[2]) if len(sys.argv) > 2 else 400
for pg in range(start, end + 1):
    try:
        p, b, r = F.fetch('https://www.cbc.gov.tw/tw/lp-302-1-%d-20.html' % pg, 'cbc', 'list/lp-302-1-%d-20.html' % pg)
    except F.Blocked as e:
        print('BLOCKED', e); break
    if r.get('result') not in (None, 'ok'): print('FAIL', pg, r.get('http')); break
    L = parse(b.decode('utf-8', 'replace'))
    if not L: print('no rows', pg); break
    rows += [(pg,) + x for x in L]
    print(pg, L[0][1], L[-1][1], len(L), flush=True)
    if L[-1][1] < STOP: break
with open(OUT, 'a', newline='', encoding='utf-8') as f:
    w = csv.writer(f)
    if f.tell() == 0: w.writerow(['page', 'num', 'date', 'href', 'title'])
    w.writerows(rows)
