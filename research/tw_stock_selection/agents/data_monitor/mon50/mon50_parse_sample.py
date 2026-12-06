#!/usr/bin/env python3
"""MON-50 央行新聞稿初值抽查（監控員自寫；不 import DATA-06 的 cbc_parse）。一律 python3 -I -B；下載檔只當資料讀。
用法：python3 -I -B mon50_parse_sample.py <raw/ext_macro_vintage> <n_sample> <seed> > parse_sample_stdout.txt
(1) 全 232 列：依 source_file_sha256 找回 cbc/news 原檔、重算 sha256；檢查首行「民國年月日發布」＝release_date；
    檢查表上 M1B、M2 數字字串出現在「貨幣總計數」段；檢查標題資料月；公布日落在 M+1 月。
(2) 隨機抽 n 個月印出原文（發布日行、貨幣總計數段前 260 字、表格列），供人工比對。
"""
import sys, os, re, csv, html, hashlib, random
BASE = sys.argv[1]; N = int(sys.argv[2]); SEED = int(sys.argv[3])
FW = str.maketrans('０１２３４５６７８９．－％ＭＢ', '0123456789.-%MB')
news = os.path.join(BASE, 'cbc/news')
by_sha = {}
for fn in os.listdir(news):
    if fn.endswith('.html'):
        b = open(os.path.join(news, fn), 'rb').read()
        by_sha[hashlib.sha256(b).hexdigest()] = (fn, b)

def text(b):
    t = b.decode('utf-8', 'replace')
    t = re.sub(r'<script.*?</script>|<style.*?</style>', ' ', t, flags=re.S)
    t = html.unescape(re.sub(r'<[^>]+>', ' ', t)).replace('\xa0', ' ').replace('　', ' ')
    return re.sub(r'\s+', ' ', t).translate(FW)

rows = list(csv.DictReader(open(os.path.join(BASE, 'cbc_m1b_m2_vintage.csv'), encoding='utf-8')))
prob = []; out = {}
for r in rows:
    sha = r['source_file_sha256']
    if sha not in by_sha: prob.append((r['data_month'], 'sha 找不到原檔')); continue
    fn, b = by_sha[sha]; s = text(b); s1 = s.replace(' ', '')
    m = re.search(r'(\d{2,3})年(\d{1,2})月(\d{1,2})日發布', s1)
    rd = '%04d-%02d-%02d' % (int(m.group(1)) + 1911, int(m.group(2)), int(m.group(3))) if m else ''
    if rd != r['release_date']: prob.append((r['data_month'], '發布日', rd, r['release_date']))
    mt = re.search(r'(\d{2,3})年(\d{1,2})月(?:份)?金融情況', s1)
    dm = '%04d-%02d' % (int(mt.group(1)) + 1911, int(mt.group(2))) if mt else ''
    if dm != r['data_month']: prob.append((r['data_month'], '資料月', dm))
    a = s1.find('貨幣總計數'); sec = s1[a:a + 1500]
    def has(x):
        x = float(x)
        pats = {f'{x:.2f}', f'{x:.1f}' if abs(x * 10 - round(x * 10)) < 1e-9 else None, f'{x:g}'}
        return any(p and re.search(r'(?<![\d.])' + re.escape(p) + r'(?![\d])', sec) for p in pats)
    if not (has(r['m1b_yoy']) and has(r['m2_yoy'])): prob.append((r['data_month'], '數字不在貨幣總計數段', r['m1b_yoy'], r['m2_yoy']))
    y, mo = map(int, r['data_month'].split('-')); ny, nm = (y + (mo == 12), mo % 12 + 1)
    if r['release_date'][:7] != '%04d-%02d' % (ny, nm): prob.append((r['data_month'], '公布日不在 M+1 月', r['release_date']))
    out[r['data_month']] = (fn, s, rd)
print('列數', len(rows), '；原檔 sha 找得到', sum(1 for r in rows if r['source_file_sha256'] in by_sha), '；問題', len(prob))
for p in prob: print('  ', p)
days = sorted(int(r['release_date'][8:]) for r in rows)
print('公布日（M+1 月第幾日）min/中位/max：', days[0], days[len(days) // 2], days[-1])

random.seed(SEED)
pick = sorted(random.sample([r['data_month'] for r in rows], N))
print('\n抽樣月（seed=%d, n=%d）：' % (SEED, N), ' '.join(pick))
R = {r['data_month']: r for r in rows}
for dm in pick + ['2011-01']:
    fn, s, rd = out[dm]; r = R[dm]
    a = s.find('貨幣總計數')
    i = s.find('發布')
    tb = re.search(r'M\s*1\s*B[^。]{0,120}?M\s*2[^。]{0,60}', s[a + 200:]) if a >= 0 else None
    print('\n####', dm, '表上', r['release_date'], r['m1b_yoy'], r['m2_yoy'], '|', r['note'], '|', fn)
    print('  發布行：', s[max(0, i - 20):i + 4])
    print('  段落：', s[a:a + 260])
    if tb: print('  表/其他：', tb.group(0)[:200])
