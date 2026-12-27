# 2026-12 月營收的申報期限有沒有延長：1/8、1/12 各查一次（資料組）

總監 2026-12-28 派工；對應每月檢核 X2（agents/strategy_monthly_check/CHECK_2027-01.md）。界線照 D-477 ②。

- 一般期限：1/10 是星期日，順延到 **1/11（一）**，所以 1/12 出名單、1/13 下單。
- 延長了而沒有人補進期限例外表，程式不會發現，會提早出名單。

| 日期 | 什麼時候查 | 結果 |
|---|---|---|
| 1/8（五） | 例行做完後，避開 08:00～08:50、18:15～19:10 | ☐ |
| 1/12（二） | RUNBOOK 第一輪第 0～5 段做完後、21:25 以前（放在第 5 段後面，萬一被擋不會影響第 5 段） | ☐ |

## 怎麼查

來源：證交所開放資料「證交所新聞」 https://openapi.twse.com.tw/v1/news/newsList （官方目錄檔列出的端點，欄位是標題、連結、日期；每日例行已在用同一站）。**這個端點還沒實際抓過**，一次給多少則、多久以前的，1/8 那次才知道。每次只抓 1 發。

```bash
cd /home/user/-/research/tw_stock_selection; T=$(TZ=Asia/Taipei date +%Y%m%d); O=/home/user/official_ext/rev_deadline/$T; mkdir -p $O
printf 'newsList.json\thttps://openapi.twse.com.tw/v1/news/newsList\n' > $O/list.tsv
python3 -I -B agents/data_ops/fetch_official.py $O $O/list.tsv; tail -1 $O/MANIFEST.csv
python3 -I -c "
import json,re; j=json.load(open('$O/newsList.json',encoding='utf-8-sig')); d=sorted(x['Date'] for x in j)
print('則數',len(j),'日期',d[0],'～',d[-1])
h=[x for x in j if re.search('營收|營業收入|申報期限|申報期間|財務業務',x['Title'])]
print('相關',len(h),'則'); [print(x['Date'],x['Title'],x['Url']) for x in h]"
```

- 被擋（403、429、任何轉址）就停，當天不再試，不換管道，報總監。原檔放倉庫外，這裡只記雜湊與則數。
- 只看標題找不到，不代表一定沒有：這份清單不含金管會自己的公告。金管會新聞稿頁的正確網址我們沒有查證過，不猜。
- 所以 1/8 請總監同時決定：要不要請產品擁有者用瀏覽器看一眼金管會新聞稿（約 2 分鐘），或給我們一個確認過的網址。

## 查到之後

**沒有延長**：在下面紀錄加一行「已查、無延長」，寫明查了哪裡、涵蓋哪幾天。**不要寫進期限例外表**（那份檔的雜湊被多處核對）。

**有延長**：
1. 立刻報總監。要有官方原文才能補表；新聞或只有標題不算。
2. 在 raw/rev_deadline_exceptions/deadline_exceptions.csv 加一列（2026-12，法定期限 2027-01-11，實際期限照公告；延長適用全體才寫 apply＝1，只限部分公司寫 0），並更新同資料夾 README 的更新紀錄與雜湊。舊列不動。
3. 若保險業等 15 日期限的公司也另有新期限，一併報總監，不自己改 ins15_list.csv。
4. 送稽核部核差異；同時通知治理組與策略研究員，因為確認題登記草稿與 N07b 的程式都認舊雜湊 c537ad07524d，改了會拒跑。
5. 出名單日、下單日會往後移，1/12 不出名單。新日期由總監公告，RUNBOOK 環境檔的日期跟著改。

## 紀錄

| 查核時間（台北） | 查了哪裡 | 涵蓋 | 檔案雜湊 | 結果 |
|---|---|---|---|---|
