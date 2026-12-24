# N07b 訓練與驗證程式：對稽核部前三輪意見的逐項回應（送第四輪）

策略研究部，2026-12-25 台北 01:55。

- **前三輪**：MON_N07B_TRAIN_CODE.txt（第一輪，T1～T9、V1～V5）、MON_N07B_TRAIN_CODE_R2.txt（N1～N6）、MON_N07B_TRAIN_CODE_R3.txt（P1、P2）。
- **本版雜湊**：CODE_TRAIN.sha256 見文末；DEPS_TRAIN.sha256 1f87eee3c107…，未變。
- **F-CAP 不受影響**：fcaplib.py、fcap.py、test_fcap.py 與 CODE.sha256（bfad3736d7a7…）都沒動。
- **本輪只做了**：單元測試與三支 `--dry`，全部用合成資料。沒有執行任何正式步驟，沒有讀真實資料算報酬，沒有寫 RUN_LOG_TRAIN。

## 一、本輪新改（第三輪 P1、P2，以及測試時發現的三處）

| 項 | 改法 | 測試 |
|---|---|---|
| P1 下單一律整張 | 建籃日先把現有持股取整到最接近的整張。零頭（≤ 0.5 張）與 0050 對轉，記為 adjust_out／adjust_in：照滑價、手續費率與稅計成本，不收最低 20 元，不受 5% 上限，漲停不補、跌停不轉出。再以整張下單到目標張數。5% 上限取整到張，不足一張不成交：買單超過部分留 0050，賣單超過部分順延。當日無成交全部不動。順延賣單與 off→on 全部賣出都賣整數張；剩最後一張時，零頭以 adjust_clear 一併結清。換算比例 S 在建籃日、off→on 日、合格不足 20 檔的日子都更新 | test_cap_examples（一張 5 萬元：5% 上限 7.5 萬 → 買 1 張；1 萬 → 買 0 張）；test_rebuild_whole_lots（本格 100 萬→130 萬→80 萬，每次重建後持有＝目標張數，下單全為整數，換算調整 ≤ 0.5 張，股價不動時損益只等於成本）；test_orders_within_cap（成交張數不超過 5% 上限的筆數為 0）；test_sell_cap_5pct_deferred 已改回「不足一張全部順延」 |
| P2 K2b 誤判 | 比對時加上不在名單、但仍持有（賣不掉而順延）的部位現值，並另列檔數與金額。新名單中持有整張的檔，用「實際持有張數×收盤×1,000」比。50% 上限只看新名單的實際持有。另檢查：所有買賣單都是整數張；每次換算調整 ≤ 0.5 張 | test_k2b_with_limit_down_replaced（被換掉的股票跌停賣不掉時，K2b 仍判通過）；k_checks --dry：K2b ok，非整數張下單 0 筆，換算調整最大 0.30 張 |
| 測試時發現 ① | 減碼的張數公式原本用 round(現有)−目標。零頭被擋（漲停）時，會賣到低於目標。改為 floor(現有−目標) | test_hold_limit_up_not_sold：漲停時不加碼、不補零頭，減碼後仍有持股 |
| 測試時發現 ② | 「目標 0 張」的檔沒有持股時，filled 被標成 False。已更正 | TestN1 四例（本格金額不變、加倍、四倍、減半）全過 |
| 測試時發現 ③ | 全數賣出時的零頭結清，原本與換算調整共用同一類別；結清的零頭可能超過 0.5 張。改為另立類別 adjust_clear，報告分開列 | test_rebuild_whole_lots：adjust_clear 介於 0 與 1 張之間 |
| 成本與門禁的補測 | 每筆買賣成本＝金額×滑價＋max(手續費, 20 元)，賣出另加 0.3%；成本 ×2 時每筆都是兩倍。重建權重＝實買÷本格 0050 部位＝指數內權重（扣成本前）。CODE_TRAIN 不符、放行檔不存在、PREREG 不符，都會拒跑 | test_order_costs_formula、test_rebalance_weight_equals_bought、test_check_code_refuses_on_mismatch、test_release_missing_refuses、test_prereg_mismatch_refuses |

## 二、前兩輪各項的現況

| 輪次 | 項 | 現況 |
|---|---|---|
| 第一輪 | T1 停泊流量成本 | 自寫 swapped_basket：滑價＝f×0050 半跳動率＋(1−f)×籃子加權個股滑價；稅＝f×0.1%＋(1−f)×0.3%。有測試 |
| | T2 賣單 5% 上限 | 併入 P1，以整張計 |
| | T3 漲停續抱股 | 不加碼、不補零頭、可減碼，不得整檔賣掉 |
| | T4 輪流減張 | 依代號由大到小每檔輪流減一張（8、8、7、7、7） |
| | T5 固定 4 輪 | 最後一輪差距 > 1e-4 即停；訓練版與驗證版在訓練窗內淨值逐位相同 |
| | T6 K 門禁 | train 要求 K_CHECKS.json 已 commit、雜湊相符、各項全為真，含 N2、N4 兩項煙霧測試 |
| | T7 K1、K2 | 交易表逐欄相等；K2_engine、K2c 走引擎層 |
| | T8 煙霧測試 | 真面板、亂數分數、假轉弱日期，九種參數 |
| | T9 輸出 | 籃子交易表、權重差、主跑逐日淨值、第八節另報；換算調整筆數、金額及占下單金額比例另列 |
| | V1 RND5 重新抽樣 | 驗證窗第一次建籃前以同一種子重建 |
| | V2 先做會拒跑的檢查 | σ*、日曆、judge 都在跑路徑之前；judge 失敗先存檔再停 |
| | V3 凍結檔比對 | CODE_TRAIN、DEPS_TRAIN、PREREG、訓練結果雜湊；凍結格與 all_pass 一致 |
| | V4 縮放 | 最多 6 次，取誤差最小的一次 |
| | V5 記憶體與時段 | 快取逐路徑清除；記憶體 3GB 上限；跨入禁跑時段在路徑之間暫停 |
| 第二輪 | N1 比重與假損益 | 重建時拉回目標；逐日累加損益。之後再依 P1 改為整張 |
| | N2 | K2b 加驗（依 P2 再修）；N2_smoke_gaps：16 條路徑，迭代差距須 ≤ 1e-4 |
| | N3 | 存籃子日報酬與建籃權重；存 CUR、RND5、凍結格全期連續淨值 |
| | N4 | N4_smoke_validate：合成報酬跑 judge；含驗證窗的假轉弱日期走重新起跑與縮放 |
| | N5 | RND5 每一組之間也檢查禁跑時段 |
| | N6 | 縮放誤差 ±5% 停損涵蓋主跑、各路徑與 RND5 每一組 |
| | 建議 1～4 | 檔頭改寫、逐年報酬從起點算、交易表加 delist、K2b 把順延部位分開列：都已做 |

## 三、本輪測試紀錄

台北 2026-12-25 01:05～01:53，nice 19。開跑前用 pgrep 確認沒有其他 python 程式；一次只跑一支。全部用合成資料。

| 項 | 結果 | 耗時 |
|---|---|---|
| test_n07b.py | 45 項全過（重鎖前 01:53 重跑一次，仍為 45／45） | 約 20～29 秒 |
| test_fcap.py | 全過（F-CAP 程式沒動，只確認沒被影響） | 數秒 |
| k_checks.py --dry | 正常結束。K2 相對差 3.6e-15；K2b：權重差 1.1e-14pp、非整數張下單 0 筆、換算調整 16 筆（最大 0.30 張）、零頭結清 21 筆；最後一輪迭代差距 < 1e-9 | 不到 1 秒 |
| train.py --dry | 正常結束，16 條路徑；輸出 results_train、FROZEN、TRAIN_NAVS、TRAIN_BASKET_RET、交易表 | 21 秒 |
| validate.py --dry | **完整跑完**：16 條路徑全數算完，縮放 2,517 次，最大誤差 4.2%（未達 5% 停損），超過 1% 的有 271 次；輸出 results、VALID_NAVS、VALID_NAVS_CONT、VALID_BASKET_RET、交易表 | 248 秒 |

合成輸出放在 scratchpad/n07b/dry，紀錄放在 scratchpad/n07b/logs。依程序，結構檢查後即刪除。

## 四、仍待做（不屬本輪）

- 真實面板的 k_checks（含 T8、N2、N4）：須等 F-CAP 定出 C*、CSTAR.txt commit、稽核部核過本輪差異。
- F-CAP 若找不到 C*：本版保留，不送審。

## 本版雜湊（CODE_TRAIN.sha256 內容）

```
3926583df95d7963c8c18add9ea420f5c2c71e1920c33456ac7dc70f1cf7cedb  n07blib.py
7471500a20f20cc5c8969baa7436d17e6cb69694de05e9ff62efc5aa4289160d  train.py
4b7c0fc30487e66c375f0392fad8e5e4dcc6b4b39f2f9f4f6fb167a7624c607f  validate.py
2f0912e1cf805e54d3cf4b0f436218d088c3f3ab78d3c3f741b3657d2db58b4c  k_checks.py
e4ab980635792ff8ac1154dc05d357615cd87c1182450e52446d4c9653cf90cd  test_n07b.py
```
