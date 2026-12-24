# 立新題前的既有研究檢索守則（一頁）

方法論研究員，2026-12-25。依 D-390。適用所有職位。**每個新題的事前登記都要附第五節的檢索紀錄；沒附的，稽核部退回。**

## 一、為什麼要有這張表

2026-12-25 的文獻回顧把三件已經做過的事寫成「未做」，總監據此立了題（D-386），其中兩項其實早有結果（LONG-S72、o_shrink_core_satellite）。錯在三點：
- 只搜了英文術語，沒搜中文說法與題目代號。
- 只看了 governance 與幾份代表性 FINDINGS，沒查索引與帳本。
- 以為「同一題的長期重跑」不存在，沒看 long_ 開頭的資料夾。

倉庫的 agents 下有五百多個資料夾。沒有任何單一索引收齊全部研究（例：帳本沒有「收縮」；StepM 只出現在結果檔裡）。所以要多處交叉查。

## 二、必查的五個地方（全部都要查，缺一不可）

| 編號 | 查哪裡 | 看什麼欄位或內容 |
|---|---|---|
| 1 | governance/trial_registry.csv | 題目代號、家族名稱、來源檔、結論、對帳備註 |
| 2 | agents/docs_index/RESEARCH_INDEX.md、agents/INDEX.txt、agents/BACKLOG.md | 題名與一句話結論 |
| 3 | agents/long00_rerun_inventory/inventory.csv | 某題有沒有 2008 年起的長期重跑版 |
| 4 | agents 的資料夾名稱 | 見第三節的開頭字樣 |
| 5 | 全文搜尋 agents 與 governance | 副檔名要含 md、txt、json、py、csv；只搜 md 會漏掉結果檔裡的方法 |

另查：governance/DECISIONS.md（是否已有裁定）、governance/VALIDATION_WINDOW_LOG.md（該期間被誰用過）、governance/strategy_families.csv（家族歸屬）。
禁讀目錄照舊不得開啟：live_tracking、o_forward_infra_live、任何 forward 子資料夾與前推淨值、n04_regime_base 結果檔、xq_scripts/site/state。全文搜尋時要排除。

## 三、資料夾開頭字樣（同一題常有好幾個分身）

| 開頭 | 是什麼 | 提醒 |
|---|---|---|
| s 加數字 | 策略研究主系列（2015-07 起的正式引擎為主） | 找到 s72，就要再找 long_s72、r72、rep |
| long_ | 同一題搬到 2008 年起長期引擎的重跑 | **最容易漏**。原題說「只做到 2015 年後」不代表長期版沒做 |
| r 加數字、rep_、replicate | 獨立重現 | 結論可能與原題不同，要一起讀 |
| o_、original_o、integrate_o | 另一條主策略線（o 系列）與方法題 | 方法類（收縮、SPA、結構斷點、容量）多在這裡 |
| w 加數字 | 網路與書本規則的檢驗 | 常含文獻複製 |
| mon_、audit、data_monitor | 稽核與監控的重算 | 常有對原題的更正 |
| n 加數字、new、mix、c 加數字、gov | 新候選、組合、確認題 | 看事前登記與 ERRATA |
| ERRATA、MONITOR、REVIEW 檔 | 各資料夾內的更正與審查 | **FINDINGS 的結論可能已被審查改判**（例：o_shrink_core_satellite 審查後判「不可用」） |

## 四、關鍵字要中英文與別名一起搜

每個概念至少搜：中文正式名、中文口語、英文全名、英文縮寫、作者名、研究中心內部代號。常用對照：

| 概念 | 要一起搜的字 |
|---|---|
| 安慰劑、置換 | 安慰劑、隨機排名、隨機選股、隨機進場、亂數、置換、placebo、permut、shuffle、random、P1、RND |
| 收縮估計 | 收縮、貝氏、經驗貝氏、贏家詛咒、shrink、bayes、NPMLE、Tweedie、g-modeling、Efron |
| 多重檢定 | DSR、PSR、PBO、CSCV、SPA、Reality、StepM、Romano、Hansen、White、haircut、打折、BHY、Holm、Bonferroni、有效試驗數、Li-Ji、Nyholt |
| 營收訊號 | 營收動能、營收驚奇、未預期營收、SURGE、SUS、SUE、RMOM、YoY、年增、rev_tables、rev_family |
| 因子歸因 | 因子、歸因、三因子、四因子、五因子、alpha、SMB、HML、MOM |
| 樣本外與滾動 | 滾動推進、WFA、WFE、walk、保留窗、holdout、開發窗、訓練段、驗證段 |
| 衰退與存活 | 發表後、衰退、McLean、存活者、倖存者、下市、surv |
| 回撤與打亂 | 蒙地卡羅、打亂、區塊、bootstrap、拔靴、MC |
| 成本與容量 | 成本、滑價、容量、衝擊、FIX、GROW、位移、換股日 |

搜到一個題目代號後，**再用那個代號搜一輪**（例：搜到 S72，就搜 s72、S72、LONG-S72、R72）。

## 五、檢索紀錄（附在每份事前登記；照填）

```
檢索日期與檢索人：
本題一句話（要做什麼）：
概念與搜過的字（中、英、縮寫、作者、代號，全部列出）：
第二節五個地方各自的命中數：1＿ 2＿ 3＿ 4＿ 5＿
全文搜尋的指令或範圍（含副檔名與排除的目錄）：
命中的既有研究（資料夾、日期、一句話結論、是否有 long_ 版、是否有重現、是否有 ERRATA 或審查改判）：
與本題的差別（逐題一句；若沒有差別，本題不立）：
已讀的檔案（FINDINGS、PREREG、ERRATA、MONITOR、程式；逐一列出）：
沒有讀、只看檔名的：
結論：本題是（全新／既有研究的延伸／重複，不立題）：
```

## 六、三條底線

1. 要寫「研究中心沒做過」之前，第二節五個地方必須全部查過，而且中英文都搜過；否則只能寫「在某某範圍內沒找到」。
2. 引用既有研究的結論前，先看同資料夾的 ERRATA、MONITOR、審查段與重現結果。
3. 描述現行規則怎麼算，以程式為準，不以文件的轉述為準（例：現行分數是營收金額的年增額，不是年增率；見 s2lib.rev_tables）。
