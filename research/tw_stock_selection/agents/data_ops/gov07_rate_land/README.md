# 確認題利率改看土地銀行：修改稿（D-446；登記草稿 v0.4x 13.7 (a)(b1)(f)）

> **已套用（D-448，2026-12-26 台北 20:23）**：套用前舊版雜湊相符，套用後 10 檔與 AFTER.sha256 相符。
> 正式路徑重跑七套（20:23～20:33，不用掛載）：phase2 8、ruleupd 13、rate_land 7、forward_entry 19、judge 8、amend 11 全過、0 失敗；rehearse_daily 35 個交易日走完。
> 待稽核部核雜湊、重鎖。下面的套用指令只供追溯，不要再跑。

**結論：三支程式改好、測試全過，但還沒寫進正式檔。** T11（12-27 早上）跑完、稽核部核過這份差異，才套用並重鎖。

## 改了什麼
| 檔 | 改動 | 新雜湊 |
|---|---|---|
| fwd_archive.py | 只看土地銀行最新到哪個月；值是空白、「-」或缺利率欄時不封存（稽核部必改 1）；註解與錯誤訊息 | bf7b76bf2dba |
| fwd_bench.py | 新增 RATE_BANK＝土地銀行；3 處讀利率都帶銀行參數 | b8d331f387f5 |
| fwd_judge.py | 同上（2 處）；內含的 fwd_bench 雜湊換新；檔頭說明一處 | aa158aad8486 |
| 三支測試、連走演練 | 銀行名稱；拒收測試反過來（臺灣銀行有新月、土地銀行沒有 → 拒收） | 見 AFTER.sha256 |
| test_rate_land.py（新） | 7 項新測試 | 37959e13a168 |
| RUNBOOK_FORWARD.txt | 第一節加「3b. 每月利率」；第九節銀行名稱 | 73ecea610b18 |
| DATA_FILL_9_6_13_4.txt | 銀行名稱 | 47bbe19f199b |

沒動：benchlib_v14.py、fwd_guard.py（三支都仍通過它的檢查）、其餘鎖定程式。沒有做備援來源。

## 測試（2026-12-26 台北 19:12～19:22，補好必改 1 之後七套全部重跑；全是合成資料，只有央行利率檔是真的；沒讀前推資料，試驗數 +0）
| 測試 | 結果 |
|---|---|
| test_phase2、test_ruleupd、test_judge、test_amend、test_forward_entry | 8、13、8、11、19 項全過 |
| test_rate_land | 7 項全過 |
| rehearse_daily（連走 35 個開市日） | 全部走完 |

test_rate_land 對應治理組第八節「要特別測」：
1. 早年空值 1,348 日（到 2008-12-01），對照序列輸出沒有空值。
2. 12-23 的真實央行檔：標籤 2026-12 收；標籤 2027-01 拒收，因為央行還沒公布 2026-12。
3. 臺灣銀行另外補上 9% 的假值，對照序列逐位元組相同，對照與判定的逐日利率也相同。只有臺灣銀行補值時照樣拒收。
4. 缺 2027-01 就停（結束碼 4）、不留檔；補封後跑得完，和按時封存逐位元組相同。判定程式缺月記「未完成」由 test_judge 的 j5 測。
5. 土地銀行最新月有列但值空白 → 拒收（2）；值是「-」或缺利率欄 → 拒收（4）；都不留下利率包（稽核部 MON_RATE_LAND_CHECK.txt 必改 1，照逐字改法）。

第一次在複本資料夾跑時，test_phase2、test_ruleupd、test_forward_entry 有失敗，原因是複本的路徑是捷徑、又不在版控裡，和這次改動無關。改成用私有掛載把複本放在原路徑重跑，就全過；掛載只在測試行程內，正式檔沒有動。

## 怎麼套用（T11 跑完、稽核部核過之後）
```
cd /home/user/-/research/tw_stock_selection
sha256sum -c --quiet agents/data_ops/rev_base/GOV07_BEFORE_D446.sha256 && patch -p1 --dry-run < agents/data_ops/gov07_rate_land/gov07_rate_land.patch
patch -p1 < agents/data_ops/gov07_rate_land/gov07_rate_land.patch; sha256sum -c agents/data_ops/gov07_rate_land/AFTER.sha256
```
套用後在正式路徑重跑 7 套測試，再請稽核部重鎖、治理組更新登記草稿裡的雜湊。前推第一天（01-29）以前要封好標籤 2027-01 的利率包，內含 2026-12。
