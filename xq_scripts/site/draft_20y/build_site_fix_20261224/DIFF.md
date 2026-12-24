# 網站兩支程式的修改稿（稽核部 W1、W6；資料組，2026-12-24 台北晚上）

依據：research/tw_stock_selection/agents/mon_gov07c/MON_SITE_GUIDE_FIX.txt（commit 322f9b3a）的 W1、W6，以及交易研究員 r2 修改稿 xq_scripts/site/draft_20y/guide_fix_20261224/index_r2.html（commit d74cc2d3，sha256 f82f9a163832…）。

**現行程式都沒有覆蓋**，只另存在本資料夾。最晚 2027-01-08 前上線，上線前要先送 MON 核差異。

## 一、check_limits_live.py（W1）

| | 現行 | 修改稿 |
|---|---|---|
| 檔 | xq_scripts/site/draft_20y/check_limits_live.py，sha256 43425f5ebc60b9122739942b051b716d776aaedd1a1d60802a8c1a65f5f2977d | 本資料夾 check_limits_live.py，sha256 c699faf453fbd2825ea526a5497654632c5231e98d2b679cc280483e7064e646 |
| 第 42 行（NEW_4_5 清單第 7 句） | `'研究中心正在準備兩個研究來釐清，兩個都還沒開始跑：',` | `'研究中心正在做兩個研究來釐清（2026-12-24 的狀態：兩個都還沒有成績）：',` |

- 只改這一句，其他 53 項檢查一字未動。diff 只有第 42 行一行。
- 新句和 r2 第 452 行的頁面句（原第 445 行）逐字相同。

**實跑結果**（longrun.json 用 xq_scripts/site/data/longrun.json，sha256 f330343dccb0…）

| 檢查程式 | 頁面 | 結果 |
|---|---|---|
| 現行 | 現行 index.html | 54／54，結束碼 0 |
| 現行 | r2 index_r2.html | 53／54，結束碼 1（就是 MON 指出的那一句） |
| **修改稿** | **r2 index_r2.html** | **54／54，結束碼 0** |
| 修改稿 | 現行 index.html | 53／54，結束碼 1（預期如此：現行頁還是舊句） |

修改稿必須和 r2 頁面同時上線。只換其中一個，檢查就會少過 1 項。

## 二、build_site_data.py（W6）

| | 現行 | 修改稿 |
|---|---|---|
| 檔 | xq_scripts/site/build_site_data.py，sha256 ab0dab7e2800654e71d21d337502e11fd8325bd3407cb2d8375bac50de6dbcd8 | 本資料夾 build_site_data.py，sha256 c977fe60c68fc2706d89705ac191c4069bbffcd26272e08d6f7303de91a6dd31 |
| 第 176 行（階段 exec，下單日名單已更新） | 照下面的賣出與買進清單，開盤先賣後買。 | 照最上面的正式下單表，開盤先賣後買。 |
| 第 180 行（階段 exec_pending，下單日名單還沒更新） | 今天開盤要換股，但本頁的名單還沒更新到這個月，請用 XQ 20、21 號的結果下單。 | 今天開盤要換股，但本頁的名單還沒更新到這個月。先等，不要照舊表或試算下單；等不到就先問研究中心。 |

- 兩處都用整句文字比對定位，各恰好出現 1 次才替換。diff 只有這兩行，沒有改任何判斷條件、階段名稱或資料。

**「1/13 早上誤寫成『今天是出名單日』」**
- 這一句在 build_site_data.py 裡找不到，只出現在頁面 index.html 的 `<p class="warnbox st-pending">`。
- 頁面的 script（現行第 665 行，r2 第 672 行）在 sig_pending 與 exec_pending 兩種階段都會顯示同一個 warnbox，所以 1/13 下單日早上名單還沒更新時，也會顯示「今天是出名單日」。
- MON 要求 script 逐字不變，所以不改 script、也不改程式的階段名稱。改由 r2 第 251 行把這句改成兩種日子都成立的句子：「新名單還沒更新到本頁（出名單日晚上 22 點後才會出來）。還沒出現就先等，不要照舊表或試算下單；下單日早上還沒有，就先問研究中心。」
- 程式這邊，exec_pending 的狀態說明（第 180 行）改成與頁面、STEPS 一致。兩者合起來，1/13 早上就不會再出現「出名單日」的說法。

**乾跑**（只讀倉庫內檔，輸出放 scratchpad/site_fix_dry/，不寫網站資料夾）
- 輸入：research/tw_stock_selection/agents/s18_live_list/lists/2026-11.csv、2026-11_backtest_holdings.csv、2026-11.json，以及 xq_scripts/site/profit.json。
- 下次訊號日 2026-12-11、下次執行日 2026-12-14。
- 今天日期取 6 個，涵蓋全部 5 種階段：11-05 idle、11-11 sig、11-12 exec、11-20 idle、12-11 sig_pending、12-14 exec_pending。
- 現行與修改稿各跑一次，比對輸出的 7 個資料集（actions、holdings、nav、risk、status、top20、yearly）：
  - 每個資料集的 meta 都內嵌產生程式的全文，所以檔案**不是逐位元相同**；內嵌的程式全文只差第 176、180 兩行。
  - 去掉內嵌程式全文後：
    - 11-12（exec）只有 status 的「說明」換成第 176 行新句；
    - 12-14（exec_pending）只有 status 的「說明」換成第 180 行新句；
    - 其餘 4 天、其餘 6 個資料集的 rows 與 meta 完全相同。
- **限制**：每日例行是 13 個參數的完整模式，會讀官方日 K 倉庫與 xq_scripts/site/state 的段落表和持股檔。依規定資料組不讀 state，所以完整模式沒有乾跑。
  - 修改只動狀態說明的兩個字串常數，完整模式多出來的計算不會經過這兩行。
  - 上線前請由可讀 state 的人用完整模式各跑一次 exec、exec_pending，核對同樣只有這兩句不同。
- site 資料夾內沒有涵蓋 build_site_data.py 的既有測試（test_live_tr.py、test_owner_tools.py、test_disposal_alert.py 都不讀它），所以沒有既有測試可跑。

## 三、上線步驟（建議）

1. MON 核本差異。
2. r2 頁面與修改後的 check_limits_live.py 同時上線，重跑 54／54。
3. build_site_data.py：上線前核對現行檔仍是 ab0dab7e2800…，不是就停；再覆蓋成修改稿。下一次每日建置後，看 status.json 的說明欄。
4. 最晚 2027-01-08。
