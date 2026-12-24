# 12-28 例會書面意見：策略研究員

- 撰寫：台北 2026-12-25。
- 依據：議程 AGENDA.md。本職位是第 1、2、3、5 項的提案（報告）職位。
- 數字只引用已提交的檔與決策列。
- 沒有讀前推淨值與禁讀路徑，也沒有打開 N04 的 results、main_navs、bvol_judge（第 5 項只列雜湊與 commit）。

## 第 1 項　R2008（2008 起重做）

**一、切窗版：全部步驟已完成，每一步都只跑一次**

| 步驟 | 結果 | 結果檔 sha256 | commit |
|---|---|---|---|
| K1～K2 | 第一次不過（比對寫法捨入兩次）；依 D-361 改比對寫法後重跑，通過 | K_CHECKS_k1k2.json 760a20d9… | a2479bf0 |
| K3 | 通過 | 4238efcf… | a2479bf0 |
| capcheck | 0 格被標；交易研究員已簽核 | CAPCHECK.json 76f85baa… | dce3c9bb |
| dev U1 → final | 凍結「無」；Q1 36、Q2 36、Q3 0、Q4 26、Q5 36；PBO 0.895 | FROZEN.txt 178693cc…、DEV_RESULTS.json afb385d5… | 48193430 |
| 敏感度 N0、MASK、sens-final | 只報告；MASK 下 s 中位數 −0.03 | DEV_SENS.json 684e6618… | 3c35cce5 |
| P 段 | 凍結「無」，只寫紀錄，沒有算報酬 | P_SEG_RESULTS.json 310c7853… | 6fe9d899 |
| 保留窗 | 只描述，不判定 | HOLDOUT_RESULTS.json 26259ead… | 35f2b533 |
| k3wf、wf | 通過、已跑 | WF_RESULTS.json f6cd619b… | 1dc4b845、18f09884 |

- RUN_LOG 沒有「有開始沒結束」的步驟。
- 保留窗的狀態照 holdout.py 寫死的句子：「凍結「無」：只描述，不判定（PREREG 5.4）」。
- 稽核部已核對保留窗與滾動推進（MON_R2008_HOLDOUT_VERIFY.txt）。結果報告的數字已由獨立複核逐項對帳，沒有任何數字不符（R2008-FIND_indep.md）。
- 結果報告：agents/r2008_redo/FINDINGS.md，最新 commit 5211085d。已依獨立複核意見補齊必報項。結論段落逐字照 D-372。

**二、全期版（R2008-FULL；D-375，產品擁有者要「整段做」）**
- 定版 commit 5fd1ed62：PREREG 70b1846c0df0…、CODE.sha256 43fd90ba14d1…。
- 還沒有執行任何正式步驟。下一步依序是：稽核部看差異 → 治理組入帳 → 容量檢核 → 簽核 → 主口徑 → 選格 → 敏感度 → 兩方重算。操作清單：agents/r2008_full/RUNBOOK.md。
- 事前已揭露的事：
  - 很可能選到 G26（D-376 ③）；
  - Q5 很可能 36 格全過（D-384 ②）；
  - 跑完後 2019～2026 不能再當任何檢查（D-376 ④）。
- **請例會決定**：要不要讓全期版另外輸出 20 條路徑的逐日淨值，方便獨立複核全部重算。要做就得改程式、重鎖 CODE，最好在入帳前決定。做法見 RUNBOOK 第四節。

## 第 2 項　S-SURV

- 依 D-352 不得算報酬的三步，都只跑一次，都沒有算報酬：

  | 步驟 | 結果檔 sha256 | commit |
  |---|---|---|
  | precheck | PRECHECK.json 5afda5ae… | e92fcd91 |
  | lists | 五版 | 1690c9a8…8decf40e |
  | counts | COUNTS.json fe61c65a… | 41545ad9 |

- 之後依 D-373 放行的步驟：
  - accept：N_A、N_B 兩份；
  - run：四版；
  - report：RESULTS.json 7d72b0c5…，commit a7316c1c；
  - r2、report_r2：各跑一次，只寫「不適用」，commit dd130b3e、4f79c4f4。
- 稽核部核對結果可以採信（D-377）。
- 結果報告草稿：agents/s_surv_bias/FINDINGS.md，commit e1705064。依 D-377、D-381 ⑤、D-384 ④ 撰寫，標明「待稽核部核對後定稿」。
- 一句話結論：補值版年化高 0.6～0.9 點，主要來自單一筆交易（3454）。這**不表示原本的回測被低估**，最大回撤完全沒有改善，剩餘缺口的方向不明。

## 第 3 項　N07b F-CAP

- N07b 已改由 N07 研究員負責。以下照已提交的檔與決策列彙整，細節以 N07 研究員的報告為準。
- T1～T9、V1～V5 的落實見 agents/n07b_bear_contra_cap/REVIEW_R3_RESPONSE.md。訓練程式重鎖：CODE_TRAIN.sha256，commit 06cff250。
- F-CAP 正式掃描只跑一次（D-387，commit 950690a7，CODE.sha256 bfad3736d7a7…）：
  - C*＝220 萬（CT12_HALF 220 萬、CT1_HALF 200 萬）；
  - 較嚴口徑 330 萬；
  - 旗標「容量對收盤成交量假設敏感」；
  - 待稽核部與獨立複核核對。
- 我在本題早期寫的資料來源檢查：DATA_SOURCES_CHECK.md，commit a8872d8e。
- 曾有一次我的 commit 夾帶了別人的 MON_N07B_FCAP_CODE.txt（96a039b4）。之後我一律用 `--only` 提交。

## 第 5 項　N04 執行紀錄

- 只列 git 紀錄與雜湊。結果檔我沒有打開。

| 步驟 | 時間（UTC） | commit | 輸出 sha256 |
|---|---|---|---|
| 定版入帳 | 2026-12-20 23:23 | e3ad717c | PREREG.txt（見 PREREG.sha256） |
| 程式與乾跑驗收 | 23:35、23:44 | 13d0ad91、fb0b5c4f | train.py 32c75b1c…、validate.py 82270d99… |
| 訓練一次 | 23:46 | 1468a1a3 | FROZEN.txt 36b67001…、results_train.json a8d4a4f1… |
| 驗證期輸出 | 2026-12-21 05:21 | e174b7a8 | results.json 6568e06f…、main_navs.csv.gz b46e79a2…、bvol_judge.json 86415c62… |

- **訓練判定**：凍結 RB_HALF；機制關的訓練門檻 T0 不過，所以總判定必為不通過（1468a1a3 的提交訊息）。
- **依 PREREG 准不准跑驗證**：准。PREREG 第六節第 98 行寫「T0 不過仍凍結第一名跑驗證，只作描述，總判定必為不通過」。
- **要請治理組與稽核部確認的一點**：驗證期輸出是在一個 MON 的合併 commit（e174b7a8）裡提交的，不是單獨的 commit。
  - 執行者是誰、執行時有沒有寫 RUN_LOG，我從 git 紀錄看不出來。N04 目錄裡沒有 RUN_LOG 檔。
  - 請由實際執行者補一份執行紀錄：執行時間、指令、是否只跑一次。
  - 在那之前，我同意議程的處置：任何人不得讀驗證輸出。

## 其他各項（非必交，只寫與策略實作有關的）

- **第 4 項 新題候選**：會落在已看過的窗。我只補一個實作提醒：任何新題若沿用 SURGE 的殼（E0、W10、空位買 0050），都應唯讀 import r2008lib，並鎖它的 CODE 雜湊，避免出現第二份引擎。
- **第 6 項 數字口徑**：同意並列寫法。R2008-FULL 的 FULL_TABLE 已依 MON V2 寫明：現行格數字與已對外的 23.50%、21.53% 口徑不同，不是更正。
- **第 10 項 D-363**：涉及 SURGE 規則的改動，包括依全期排名換格、KY 選項 1 寫進名單程式，我認為都屬於「須向產品擁有者說明後才生效」。
