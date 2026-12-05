# 讀 data.gov.tw 資料集總目錄（一次匯出的 CSV），挑出與台股研究有關的提供機關。用法：python3 -I -B parse_datagov_catalog.py <catalog.csv> <out.json>
import csv, sys, json, re, collections
csv.field_size_limit(10**9)
rows = list(csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')))
print('總資料集數', len(rows), list(rows[0].keys()))
ORG = re.compile('證券交易所|證券櫃檯買賣中心|期貨交易所|集中保管結算所|證券期貨局|金融監督管理委員會|中央銀行|國家發展委員會|財政部關務署|財政部統計處|經濟部統計處|主計總處')
KW = re.compile('股|證券|期貨|選擇權|權證|外資|融資|借券|ETF|基金|匯率|利率|景氣|外銷訂單|出口|進口|PMI|貨幣|債|集保|法人|投信|公開發行|上市|上櫃|興櫃')
c = collections.Counter(); keep = []
for r in rows:
    org = r.get('提供機關', '')
    if ORG.search(org):
        c[org] += 1
        if KW.search(r.get('資料集名稱', '')):
            keep.append({'id': r['資料集識別碼'], 'name': r['資料集名稱'], 'org': org, 'freq': r.get('更新頻率', ''), 'fmt': r.get('檔案格式', '')[:40],
                         'url': r.get('資料下載網址', '')[:300], 'license': r.get('授權方式', ''), 'desc': r.get('資料集描述', '')[:120]})
print(c.most_common(30)); print('留下', len(keep))
json.dump({'total': len(rows), 'by_org': dict(c), 'datasets': keep}, open(sys.argv[2], 'w'), ensure_ascii=False, indent=0)
