# 1/13 處置提示修改稿的演練計畫（資料組，2026-12-25 台北晚上；送稽核部看過再跑）

- 對象：GUIDE_DISP_CONFIRM_DRAFT_r2_20261225.md 的 make_guide.py、owner_orders.py 修改。
- 依稽核部 MON_GUIDE_DISP_DRAFT_REVIEW.txt 第三節改寫。r1 寫的做法測不到新加的那一步：make_guide.py 看到「演練」下單表會當作不存在，正式分支就不會跑。
- **最晚 1/6 完成**，趕上 1/7 的演練（r3b 的 P3）。

## 一、原則

- 全部放暫存資料夾。用假的帳戶檔與假下單表，**不讀、不拷貝正式帳戶資料夾 xq_scripts/site/state/owner，也不寫 xq_scripts/site/data**。
- 程式修改先套在暫存區的程式複本上，現行程式不改。只有演練全過、稽核部核過、總監核准後才換上。
- 假資料由 drill_guide_disp/make_fake_owner.py 產生：
  - 代號用 X9901～X9904 這類假代號（r2：原用 9902、9904，稽核部指出是真的上市股票，已換掉）；0050 用真代號，因為 make_guide 以它判斷底倉。
  - case6 的假帳戶是空手（holdings.csv 只有表頭）、現金自編，因為 owner_orders.py 要用真日 K 算價，假代號會查不到價。
  - 金額、股數都是自編的整數。
  - 價格沿用 P5 範例（收盤 100／51／30.8，掛單價 90.1／56.0／33.8），已照現行跳動單位核過。
  - 正式下單表 json 的「演練」欄設 False，正式分支才會跑。
  - 程式會拒寫路徑含 site/state 或 site/data 的資料夾，輸出資料夾已存在也拒跑。這兩項已實測。

## 二、步驟（全部在暫存區）

1. 產生假資料：`python3 -I -B agents/trading/2027-01/drill_guide_disp/make_fake_owner.py <暫存>/fake`
2. 建兩份程式樹 `<暫存>/old/` 與 `<暫存>/new/`，照原樣建出 xq_scripts/site/ 的結構（r2 改，依稽核部第 3 點）：
   - owner_orders.py 要 import 同資料夾的 monthly_rebalance.py，預設路徑也是靠相對位置找，所以每份樹都要有 `xq_scripts/site/`；
   - 把現行 xq_scripts/site/ 底下的 *.py 複製進去，**不複製 state/ 和 data/**；
   - 旁邊建一個指向 /home/user/-/research 的符號連結，讓相對路徑（名單程式、名單資料夾、twt49u 封存）照原樣找得到。這個連結只讀；
   - 再照修改稿 r2 第一節改 `<暫存>/new/xq_scripts/site/` 那一份，改完記下兩份程式的雜湊。
3. 情形 1～5：對每個 case，在各自的資料夾分別用舊程式和新程式跑一次：

   ```
   python3 -I -B <暫存>/old/make_guide.py <暫存>/fake/caseN/data <暫存>/fake/caseN/owner
   ```

   - 每次先把 data 夾整個複製一份，新舊兩邊各用一份，因為程式會寫 guide.json 和 guide_orders.json 到 data 夾。
   - 用一支小程式逐列比對新舊兩份 guide.json 的 rows 和 meta，結果寫到 `<暫存>/report.json`。
4. 情形 6：owner_orders.py 演練模式，新舊各跑一次：

   ```
   python3 -I -B <暫存>/old/xq_scripts/site/owner_orders.py --month 2026-12 --tsd <tsd> --state-dir <暫存>/fake/case6/owner --out-dir <暫存>/out6_old --drill-signal-date <日K最後一天的前一個交易日>
   ```

   - 新程式同樣跑一次，輸出到 `<暫存>/out6_new`。
   - r2 改，依稽核部第 4 點：
     - `--month` 用 2026-12，因為 2027-01 還沒有營收。
     - `--drill-signal-date` 用日 K 最後一天的前一個交易日，下單表上才會顯示實際日期。
     - `<tsd>` 用每日例行更新的那一份；新舊兩次用同一份，中間不更新。
   - 這一步要讀日 K 倉庫算名單，所以排在允許的時段，跑前先確認 pgrep。
   - 比對兩份 .txt 和 .json。
5. 重跑既有測試：`python3 -I -B <暫存>/new/test_owner_tools.py`。
   - 測試檔要複製到 `<暫存>/new/`，因為它用 HERE 載入同資料夾的程式。
   - 其他會 import make_guide.py 或 owner_orders.py 的測試也一起跑。
6. 產物只留在暫存區，不進倉庫。比對結果摘要寫進本資料夾新的 DRILL_RESULT 檔，只記情形、結果和雜湊。

## 三、六種情形與判準（照稽核部第三節）

| # | 情形 | 假資料 | 應看到 |
|---|---|---|---|
| 1 | 名單已出、還沒到下單日 | case1：今天 1/12，有正式下單表 | 新列在「確認錢夠」之後、「送整張的單」之前，共多 1 列。「確認錢夠」多「有處置股的，今晚先備足…」一句。「看開盤」多例外括號。其他列逐字不變 |
| 2 | 下單日當天 | case2：今天 1/13，有正式下單表 | 同上，時間欄是「1/13 08:15～08:20」 |
| 3 | 訊號日白天 | case3：今天 1/12，沒有下單表 | 只有「照正式下單表下單」那一列多一句，其他逐字不變 |
| 4 | 平常等待日 | case4：今天 12/28 | guide.json 新舊逐字相同 |
| 5 | 下單日但沒有下單表 | case5：今天 1/13，orders 是空的 | 新舊逐字相同，仍寫「先問我」 |
| 6 | owner_orders.py 演練模式 | case6 的假帳戶檔 | 「五、」下多「0.」一行，1～8 點逐字不變；下單表的股數、價格、金額逐位相同；其他段落逐字不變 |

- guide_orders.json（下單表）在 1～5 的新舊兩份都要逐位元組相同，因為修改只動步驟文字。
- 任何一項不符：停下，回報稽核部，不換上。

## 四、要稽核部確認的（r2：稽核部已回覆，見 MON_GUIDE_DISP_R2_REVIEW.txt）

- 稽核部回覆：情形 1～5 的假資料能觸發各分支，他已試跑過，都符合判準。情形 6 照本版第二節第 2、4 步跑。
- 依稽核部意見，計畫改完這 3 處就可以跑，不必再送審計畫；**演練結果要送稽核部**，換上正式檔仍要總監核准。

（以下是 r1 原列的問題，保留作紀錄）

1. 假資料的設計（make_fake_owner.py）是否足以觸發 1～5 的各分支。case1 用「今天＝訊號日晚上、已有正式下單表」代表「名單已出、還沒到下單日」。
2. 情形 6 要讀日 K 倉庫。用每日例行第 1 步更新的那份 `<tsd>` 是否可以，或改用固定 commit。
3. 稽核部核可後，資料組在 1/6 前排允許時段跑，並把結果送稽核部。
