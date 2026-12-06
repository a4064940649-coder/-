# 從 cbc/cbc_news_index.csv 挑出每月「金融情況」（貨幣總計數）新聞稿並下載；解析在 build_cbc_table.py（python3 -I -B）。
# 規則：同一資料月若有多則（更正稿），全部下載；表上以最早公布者為初值並列出其他。
import sys, os, csv, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchlib as F
idx = list(csv.DictReader(open(os.path.join(F.BASE, 'cbc/cbc_news_index.csv'), encoding='utf-8')))
pat = re.compile(sys.argv[1] if len(sys.argv) > 1 else r'(\d{2,3})年(\d{1,2})月(份)?(金融情況|貨幣總計數|金融情勢)')
sel = [r for r in idx if pat.search(r['title']) and r['href'] and r['date'] >= (sys.argv[2] if len(sys.argv) > 2 else '2008-01-01')]
print('selected', len(sel), flush=True)
for r in sorted(sel, key=lambda r: r['date']):
    href = r['href'] if r['href'].startswith('http') else 'https://www.cbc.gov.tw' + r['href']
    name = 'news/' + F.safe_name(os.path.basename(href))
    try:
        p, b, rec = F.fetch(href, 'cbc', name)
        print(r['date'], r['title'], rec.get('http', 'cached'), len(b), flush=True)
    except F.Blocked as e:
        print('BLOCKED', e, flush=True); break
