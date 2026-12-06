# 國發會：重新抓 data.gov.tw 上國發會發布的「臺灣景氣指標月刊」「最新景氣概況新聞稿」清單 CSV（ws.ndc.gov.tw 官方網域），供找初值。
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetchlib as F
U = {'31564_monthly_list.csv': 'https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvMC85ODYyL2ZiNmYyNmZlLWE0YzctNGYzOC04M2MwLTc4NjFmYmRjZjYzZi5jc3Y%3d&n=6Ie654Gj5pmv5rCj5oyH5qiZ5pyI5YiKLmNzdg%3d%3d&icon=..csv',
     '27543_press_list.csv': 'https://ws.ndc.gov.tw/Download.ashx?u=LzAwMS9hZG1pbmlzdHJhdG9yLzEwL3JlbGZpbGUvNTc4MS8yNTEzOS85MThmYjdmMi00MTY1LTQ0ZjUtYjIzOC01NDc4NWQ0ODBlZTEuY3N2&n=5pyA5paw5pmv5rCj5qaC5rOB5paw6IGe56i%2fLmNzdg%3d%3d&icon=.csv'}
for k, u in U.items():
    try:
        p, b, r = F.fetch(u, 'ndc', 'lists/' + k)
        print(k, r.get('http'), r.get('bytes'), r.get('result'))
    except F.Blocked as e:
        print('BLOCKED', e); break
