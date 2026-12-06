# 由 cbc/news/*.html（已下載的「金融情況」新聞稿）建 cbc_m1b_m2_vintage.csv。用法：python3 -I -B scripts/build_cbc_table.py <raw/ext_macro_vintage>
import sys, os, csv, re, hashlib, json, collections
BASE = sys.argv[1]
sys.path.insert(0, os.path.join(BASE, 'scripts'))
import cbc_parse as P
idx = {}
for r in csv.DictReader(open(os.path.join(BASE, 'cbc/cbc_news_index.csv'), encoding='utf-8')):
    if r['href']:
        h = r['href'] if r['href'].startswith('http') else 'https://www.cbc.gov.tw' + r['href']
        idx[P.__dict__.get('x', None) or os.path.basename(h)] = (r['date'], r['title'], h)
recs = []; bad = []
for fn in sorted(os.listdir(os.path.join(BASE, 'cbc/news'))):
    if not fn.endswith('.html'): continue
    if idx.get(fn, ('', '', ''))[1].startswith('提前發布'): continue  # 說明稿，非金融情況新聞稿
    raw = open(os.path.join(BASE, 'cbc/news', fn), 'rb').read()
    o, s = P.parse(raw.decode('utf-8', 'replace'))
    d, title, url = idx.get(fn, ('', '', ''))
    m = re.search(r'(\d{2,3})年(\d{1,2})月', title)
    dm_title = P.roc2iso(m.group(1), m.group(2)) if m else ''
    # 取值優先序：文字句（新聞稿正文）＞表；兩者不一致時取文字並在 note 記錄
    m1 = o.get('m1b_yoy_sentence', o.get('m1b_yoy_table')); m2 = o.get('m2_yoy_sentence', o.get('m2_yoy_table'))
    chk = ''
    if 'm1b_yoy_table' in o and 'm1b_yoy_sentence' in o:
        chk = 'table=sentence' if (o['m1b_yoy_table'], o['m2_yoy_table']) == (o['m1b_yoy_sentence'], o['m2_yoy_sentence']) else 'MISMATCH'
    elif 'm1b_yoy_table' in o: chk = 'table_only'
    elif 'm1b_yoy_sentence' in o: chk = 'sentence_only'
    rec = dict(file=fn, list_date=d, title=title, url=url, data_month=o.get('data_month') or dm_title, dm_title=dm_title,
               release_date=o.get('release_date_text') or d, m1b=m1, m2=m2, check=chk, daily_avg=o.get('mentions_daily_avg'),
               sha=hashlib.sha256(raw).hexdigest())
    if chk == 'MISMATCH': rec['mismatch'] = '文字 %s/%s；表 %s/%s' % (o['m1b_yoy_sentence'], o['m2_yoy_sentence'], o['m1b_yoy_table'], o['m2_yoy_table'])
    if m1 is None or m2 is None or rec['data_month'] != dm_title or chk == 'MISMATCH':
        rec['snippet'] = s[s.find('貨幣總計數'):s.find('貨幣總計數') + 300]; bad.append(rec)
    recs.append(rec)
by = collections.defaultdict(list)
for r in recs:
    if r['m1b'] is not None and r['m2'] is not None and r['data_month'] == r['dm_title']:
        by[r['data_month']].append(r)
rows = []
for dm in sorted(by):
    rs = sorted(by[dm], key=lambda r: r['release_date'])
    r = rs[0]
    note = []
    if len(rs) > 1: note.append('同資料月另有 %d 則：%s' % (len(rs) - 1, '；'.join('%s %s/%s' % (x['release_date'], x['m1b'], x['m2']) for x in rs[1:])))
    if r['check'] == 'MISMATCH': note.append('新聞稿文字與表不一致（%s），取文字' % r['mismatch'])
    elif r['check'] != 'table=sentence': note.append('解析：' + r['check'])
    if r['release_date'] != r['list_date']: note.append('清單日期 %s' % r['list_date'])
    rows.append({'data_month': dm, 'release_date': r['release_date'], 'm1b_yoy': r['m1b'], 'm2_yoy': r['m2'], '口徑': '日平均',
                 'source_url': r['url'], 'source_file_sha256': r['sha'], 'note': '；'.join(note)})
with open(os.path.join(BASE, 'cbc_m1b_m2_vintage.csv'), 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
json.dump(bad, open(os.path.join(BASE, 'cbc_parse_problems.json'), 'w'), ensure_ascii=False, indent=1)
print('releases', len(recs), 'rows', len(rows), rows[0]['data_month'], rows[-1]['data_month'], 'problems', len(bad))
for b in bad: print(b['file'], b['title'], b['m1b'], b['m2'], b['check'], b.get('snippet', '')[:200])
