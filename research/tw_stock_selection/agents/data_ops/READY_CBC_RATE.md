# 央行定存利率檔：12-29、01-11 各抓一次（D-444 ②；資料組）

- 只抓同一個央行網址，各 1 次；被擋（403、429、任何 3xx）就停、當天不再試。避開台北 08:00～08:50、18:15～19:10。
- 檔案放倉庫外 /home/user/cbc_rate/，**不進版控**；這裡只記雜湊與各銀行最新月份。
- 每次抓完回報總監：臺灣銀行有沒有 2025-12 以後的值。

```
cd /home/user/-/research/tw_stock_selection; O=/home/user/cbc_rate/$(TZ=Asia/Taipei date +%Y%m%d); mkdir -p $O
printf 'A13Rate.csv\thttps://www.cbc.gov.tw/public/data/OpenData/A13Rate.csv\n' > $O/list.tsv
python3 -I -B agents/data_ops/fetch_official.py $O $O/list.tsv; echo "結束碼 $?"; tail -1 $O/MANIFEST.csv
python3 -I -B - $O/A13Rate.csv <<'P'
import csv, sys, collections
c = collections.defaultdict(list)
for r in csv.DictReader(open(sys.argv[1], encoding='utf-8-sig')):
    if (r['年月'] or '').isdigit() and r['定存利率-一年期-機動']: c[r['銀行']].append((int(r['年月']), r['定存利率-一年期-機動']))
for k, v in c.items(): m, x = max(v); print(f'{k}：{m // 100 + 1911}-{m % 100:02d}（{x}%）')
P
```

抓到後先試轉檔（正式封包也用它；結束碼 4＝還沒有土地銀行 2026-12）：
`python3 -I -B agents/data_ops/rate_convert.py $O/A13Rate.csv $O/A13Rate_2027-01.csv.gz --month 2027-01`
從第二份利率包起，一律加 `--prev <上月的 A13Rate.csv.gz>`；不加時，少了舊月份程式不會說（稽核部 MON_PRE_AUDIT_FILL_CHECK.txt）。

| 抓取日 | 網站回應 | sha256 前 12 碼 | 臺灣銀行 | 合庫、第一、華南 | 土地銀行 |
|---|---|---|---|---|---|
| 2026-12-23（先前） | 200 | 7a0c1a37b14f | 2025-11 | 2025-11 | 2026-11 |
| 2026-12-29 10:07 | 200 | 7a0c1a37b14f（和 12-23 逐位元組相同） | 2025-11 | 2025-11 | 2026-11 |
| 2027-01-11 | | | | | |
