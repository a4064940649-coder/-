# 抓 data.gov.tw 31564「臺灣景氣指標月刊」清單上的每期 PDF（ws.ndc.gov.tw，國發會官方網域）。
import sys, os, csv, collections
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchlib as F
rows = list(csv.reader(open(os.path.join(F.BASE, 'ndc/lists/31564_monthly_list.csv'), encoding='utf-8-sig')))[1:]
seen = collections.Counter()
for r in rows:
    seen[r[1]] += 1
    name = 'monthly_pdf/%s_%d.pdf' % (r[1], seen[r[1]])
    try:
        p, b, rec = F.fetch(r[4], 'ndc', name)
        print(name, rec.get('http', 'cached'), len(b), flush=True)
    except F.Blocked as e:
        print('BLOCKED', e); break
