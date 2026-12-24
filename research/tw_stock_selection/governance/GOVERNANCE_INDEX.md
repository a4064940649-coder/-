# 治理文件總索引（GOVERNANCE_INDEX）

治理組（GOV），2026-12-24（台北）製表；同日依 MON_C4D_PREREG_V23 第九節、MON_C4D_PREREG_V24、D-357 更新（v3 生效列改引 D-342、補 N07b 附錄、C4-D v2.5、舊題核實 ERRATA）。

**用途**：一份看懂「該讀哪個檔」。
- 每列寫用途、現行狀態、sha256 前 12 碼（製表時實測），以及取代或被取代的關係。
- 本檔只是索引，不是規則。規則以各檔原文與 governance/DECISIONS.md 的生效列為準。
- 雜湊會隨檔案追加而變；引用時請重新實測。

**製表時帳尾**：序 413（DATAVER-PX-ERRATA）、正式 N 6,547、N_upper 12,401；trial_registry.csv sha256 dfc594162648…。

**讀法**：
- 標「**現行**」的才是要遵守或引用的版本。
- 標「只供追溯」的不得引用為口徑依據。
- 「草稿」「候選」未生效。

## 一、多重測試與試驗數口徑（先讀這裡）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/MULTIPLE_TESTING_SPEC.txt` | 多重測試方法規格 v1.3：DSR、PBO、RC／SPA、N 與 N_upper 定義（2.7）、帳本格式（第六節） | **現行**（FREEZE 鎖定，不得改） | 9f89103e5531 | — |
| `governance/MT_SUPPLEMENT_v3.txt` | 補充規則 v3＝v2 全文＋戊節「計數口徑統一」（成本×2、壓力情境、V3、時點變形、資料版本敏感度怎麼計） | **現行**（生效列 DECISIONS D-342，以定稿 commit 4c43ed9b 起算，D-354 S3；以生效列所記雜湊為準） | 1bb6f8df0067 | 取代 v2（v2 全文逐字保留在 v3 內） |
| `governance/MT_SUPPLEMENT_v3.sha256` | v3 雜湊檔 | **現行** | 708a1d1b3f39 | — |
| `governance/MT_SUPPLEMENT_v2.txt` | 補充規則 v2：甲 驗證窗、乙 同假說、丙 資料版本 DATAVER、丁 過渡 | 已生效（D-304）；與 v3 並行（D-342），v2 全文逐字保留在 v3 內；已引用 v2 的定版文件繼續有效 | d023b7c18835 | 取代 v1；由 v3 增補 |
| `governance/MT_SUPPLEMENT_v1.txt` | 補充規則 v1（甲、乙） | 只供追溯（全文併入 v2） | 1e83bdb64e72 | 由 v2 取代 |
| `governance/MT_SUPPLEMENT_v3_DRAFT_ADD_r2.txt` | 戊節草稿 r2 | 只供追溯 | dce12757c470 | 由 v3 取代 |
| `governance/MT_SUPPLEMENT_v3_DRAFT_ADD.txt` | 戊節草稿 r1 | 只供追溯 | a9e9fbecc0f8 | 由 r2、v3 取代 |
| `governance/MT_SUPPLEMENT_v2_DRAFT.txt` | v2 增補草稿 | 只供追溯 | 70e7984bdf25 | 由 v2 取代 |
| `governance/MULTIPLE_TESTING_SPEC_AMEND_DRAFT.txt` | v1 前身草稿 | 只供追溯 | 60b7c8cd0e0d | 由 v1 取代 |
| `governance/D333_SMALLN_REVIEW.txt` | MIX-05、C4-B、C4-D 小 N 檢視（D-333 ③） | 有錯，須連同 ERRATA 讀 | 3f68d8e0a00e | 由 ERRATA 更正 |
| `governance/D333_SMALLN_REVIEW_ERRATA.txt` | 上檔更正（K4、D4、規則變體、C4-B 揭露、C4-D +8／+20、序 403 家族名稱筆誤） | **現行** | ffed402ed30e | 更正 D333_SMALLN_REVIEW |
| `governance/D341_N_READ_CHECK.txt` | 正式 N 改變後各題怎麼讀帳尾 | **現行**（製表時點的核對紀錄） | eaf19e0dcfb9 | — |

## 二、帳本與帳本操作
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/trial_registry.csv` | 試驗帳本（只增不改；每列一題或一更正） | **現行**（帳尾見檔頭） | dfc594162648 | — |
| `governance/registry_chain.txt` | 帳本逐列鏈式雜湊 | **現行** | 454619f6ff99 | — |
| `governance/FREEZE.sha256` | 帳本前綴與鏈的錨點（累加凍結） | **現行** | bae9e66db7ab | — |
| `governance/gov03_registry.py` | 帳本程式：append_rows、verify、tail() | **現行**（不改） | 2e87bd1600ea | — |
| `governance/gov03_freeze.py` | 凍結程式：每次追加後執行 | **現行**（不改） | 33f363584911 | — |
| `governance/GOV03_OPS_NOTE.txt` | 帳本操作附註：對帳備註每列必寫全形「N_upper：a→b」、入帳程序、檢查程式 | **現行**（D-337 ②） | 4e4176c43ada | — |
| `governance/strategy_families.csv` | 家族代號表（F01～F17） | 參考（F10 列「272」為舊值，見 C4-D 9.1） | 5e747c287aca | — |
| `governance/DECISIONS.md` | 總監裁決紀錄（D-xxx）；生效列、定版雜湊都在這裡 | **現行**（總監寫，治理組不改） | 0a79ee67da75 | — |
| `governance/ORG.md` | 職位與分工 | 參考 | ec278a0d0a4c | — |
| `governance/WORKFLOW.md` | 七關流程（D-279） | 參考 | 0e1896363a6f | — |

## 三、驗證窗紀錄
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/VALIDATION_WINDOW_LOG.md` | 各期間被哪些題目、以何種用法用過（W1、W2、R2008、S-SURV、N07b…）；檔頭有資料版本說明段與兩個舊雜湊 | **現行**（只增不刪；新表格帶資料版本欄） | 92a92a81cccb | — |

## 四、各題的試驗數文件與入帳列

### 4.1 入帳列草稿與定稿（草稿入帳後，以帳本該列為準）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/R2008_REGISTRY_ROW_DRAFT.txt` | R2008 入帳列草稿 | 已入帳＝帳本序 397（以帳本為準） | 2bbb4fe6b886 | — |
| `governance/N07B_REGISTRY_ROW_DRAFT.txt` | N07b 入帳列草稿 | 已入帳＝帳本序 405（以帳本為準） | a345da03ab0d | — |
| `governance/DATAVER-REV-N0_DRAFT.txt` | DATAVER-REV-N0 樣板與登記列草稿 | 已入帳＝帳本序 390；實際說明檔見第五節 | 24af221750ae | — |
| `governance/R2008_DIV_SENS_TRIALS.txt` | R2008 除權息與 V_MASK 敏感度的試驗數 | 已裁（D-316） | 72a0b2b2332f | — |
| `governance/R2008_STRESS_TRIALS.txt` | R2008 壓力情境試驗數（序 401） | 有補充，須連同 ERRATA 讀 | f9f8b6823bd0 | 由 ERRATA 補充 |
| `governance/R2008_STRESS_TRIALS_ERRATA.txt` | 上檔補充（成本類前例原為不計；D-333 統一） | **現行** | a1375b2da6a6 | 補充 R2008_STRESS_TRIALS |
| `governance/C4D_V22_FREEZE_TODO_v2.txt` | C4-D v2.2 定版待辦 12 項（含總監裁定） | **現行** | 68ac706bb690 | 取代 C4D_V22_FREEZE_TODO.txt |
| `governance/C4D_V22_FREEZE_TODO.txt` | C4-D 定版待辦 v1 | 只供追溯 | 89b97fd3dd14 | 由 v2 取代 |
| `governance/C4D_PRIOR_TOPICS_CHECK.txt` | C4-D 舊處置題逐題核實（314 次） | 須連同 ERRATA 讀（「沒有一題被採用」不完整） | 238bdf2ec61b | 由 ERRATA 更正 |
| `governance/C4D_PRIOR_TOPICS_CHECK_ERRATA.txt` | 上檔更正：曾列入建議配置（上限 20%）、11-02 降為 0、11-04 結案並寫明不做新制版；S14、LONG-S14 處置腿揭露；序 292 位置 | **現行** | 5f8df134e564 | 更正 C4D_PRIOR_TOPICS_CHECK |
| `governance/SOP_DISPOSAL_NOTE_DRAFT.txt` | 選股SOP.md 註記文字草稿 | 只供追溯（已依 D-357 改用 MON 建議句加入選股SOP.md） | 890447fd43de | — |
| `governance/LEDGER_NOTE_ROWS_DRAFT.txt` | 帳本備註列草稿 12 列（序 123、132、141、146、149、159、163、209、211、216 結論欄放錯；序 372／380、383／405 矛盾） | 草稿，未入帳（入帳時點總監另定） | 2f9987453023 | — |

### 4.2 各題事前登記（PREREG）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `agents/r2008_redo/PREREG.txt` | R2008 定版 PREREG | **現行**（D-289）；帳本序 397；更正列序 401、402 | efcd68e60819 |  |
| `agents/r2008_redo/PERIODS.txt` | R2008 期間鎖定 | **現行**（D-327） | 38e56b7985fb |  |
| `agents/s_surv_bias/PREREG.txt` | S-SURV 定版 PREREG | **現行**（D-328）；帳本序 398 | d43036929f05 |  |
| `agents/n07b_bear_contra_cap/PREREG.txt` | N07b 定版 PREREG | **現行**（D-282）；帳本序 405；資料來源以 DATA_SOURCES_CHECK.md 與帳本列為準（PREREG 3.1 營收檔名誤列） | 1550f2195ff1 |  |
| `agents/n07b_bear_contra_cap/DATA_SOURCES_CHECK.md` | N07b 資料來源核對 | **現行**（須連同附錄 DATA_SOURCES_CHECK_ADD.md 讀） | c5c8271d414a |  |
| `agents/n07b_bear_contra_cap/DATA_SOURCES_CHECK_ADD.md` | N07b 資料來源核對附錄（處置與全額交割檔等，D-348 ①） | **現行**（DATA_SOURCES_CHECK.md 的附錄） | 6a145bfb30af |  |
| `agents/n07_bear_contra/PREREG.txt` | N07 定版 PREREG（F-CAP 不過、0 格結案） | 結案（序 387、388、389） | bd96ad311217 |  |
| `agents/mix05/PREREG.txt` | MIX-05 定版 PREREG | **現行**；更正列序 403、404 | 57ded5cacd56 |  |
| `agents/c4b/PREREG_v1.2.txt` | C4-B 定版 PREREG | **現行**（D-059） | 34ecae74f0bb |  |
| `agents/c4d/PREREG_v2.6_CANDIDATE.txt` | C4-D v2.6 定版候選稿（1.6 依 D-357 填入；本文甲案、第十八節乙案替換條文；仍待 1.5 描述性研究讀檔、12-30 後擇一管道、MON 整稿複核） | 候選，未定版 | cb7a0e454845 |  |
| `agents/c4d/PREREG_v2.5_CANDIDATE.txt` | C4-D v2.5 定版候選稿（D-357 採其 1.6 條文） | 只供追溯（由 v2.6 取代） | 494886068973 |  |
| `../../選股SOP.md` | 選股 SOP（研究倉庫根目錄）；處置股策略節第 88 行加〔2026-12 註記〕指到 D-357 | **現行**（註記依 D-357；原文未改） | 54d5bc5cffba |  |
| `agents/c4d/PREREG_v2.4_CANDIDATE.txt` | C4-D v2.4 定版候選稿 | 只供追溯（由 v2.5 取代） | aca7764aff93 |  |
| `agents/c4d/PREREG_v2.3_CANDIDATE.txt` | C4-D v2.3 定版候選稿 | 只供追溯（由 v2.4 取代） | be84ec475f6d |  |
| `agents/c4d/PREREG_v2.2_DRAFT.txt` | C4-D v2.2 草稿 | 草稿（v2.3 候選稿的底稿） | 47eb40c9690c |  |
| `governance/GOV07c_PREREG_DRAFT.txt` | GOV07c 確認題登記草稿 | 草稿，未登記 | 930651814507 |  |

## 五、資料版本（DATAVER）說明檔與帳本序號
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `agents/data_ops/dataver/REV-N0/DATAVER.txt` | DATAVER-REV-N0 說明檔 | 帳本序 390（入帳後不得修改） | 4b0a524f5223 |  |
| `agents/data_ops/dataver/REV-U1/DATAVER.txt` | DATAVER-REV-U1 說明檔 | 帳本序 391（入帳後不得修改） | 4b51579f110b |  |
| `agents/data_ops/dataver/REV-U2/DATAVER.txt` | DATAVER-REV-U2 說明檔 | 帳本序 392（入帳後不得修改） | ee32c33c4bef |  |
| `agents/data_ops/dataver/DIV-N0/DATAVER.txt` | DATAVER-DIV-N0 說明檔 | 帳本序 393（入帳後不得修改） | f7567af8a87b |  |
| `agents/data_ops/dataver/DIV-U1/DATAVER.txt` | DATAVER-DIV-U1 說明檔 | 帳本序 394（入帳後不得修改） | 86d33dc2a944 |  |
| `agents/data_ops/dataver/PX-N0/DATAVER.txt` | DATAVER-PX-N0 說明檔 | 帳本序 399（入帳後不得修改） | 69d40055b0a1 |  |
| `agents/data_ops/dataver/PX-U1/DATAVER.txt` | DATAVER-PX-U1 說明檔 | 帳本序 400（入帳後不得修改） | 756369d40da3 |  |
| `agents/data_ops/dataver/PX-OFF-N0/DATAVER.txt` | DATAVER-PX-OFF-N0 說明檔 | 帳本序 410（入帳後不得修改） | 2fe332b3ad1f |  |
| `agents/data_ops/dataver/IND-E50-RATE-OTH-N0/DATAVER.txt` | IND、E50、RATE、OTH 四列共用說明檔 | 帳本序 406～409（第 7 條 N07b 資料夾名筆誤，以帳本列為準） | 104879870abf |  |
| `agents/data_ops/dataver/AUX-N0/DATAVER.txt` | AUX-N0 草稿 | 只供追溯 | 2f3d063b0017 | 由 IND-E50-RATE-OTH-N0 與 PX-OFF-N0 取代 |

**ERRATA（說明檔入帳後不改，更正一律另存 ERRATA 並在帳本加備註列；引用該版本須同時引用全部 ERRATA）**
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `agents/data_ops/dataver/DIV-N0/ERRATA.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 395（DATAVER-DIV-ERRATA） | 5f5235171509 |  |
| `agents/data_ops/dataver/DIV-N0/ERRATA2.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 396（DATAVER-DIV-ERRATA2） | bbc7c9bfbb0d |  |
| `agents/data_ops/dataver/DIV-N0/ERRATA3.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 411（DATAVER-DIV-ERRATA3） | 6a011ca22495 |  |
| `agents/data_ops/dataver/DIV-N0/ERRATA4.txt` | 更正 DIV-N0 說明檔的文字 | 帳本序 411（DATAVER-DIV-ERRATA3（同列）） | a5e297ee576c |  |
| `agents/data_ops/dataver/DIV-U1/ERRATA.txt` | 更正 DIV-U1 說明檔的文字 | 帳本序 395（DATAVER-DIV-ERRATA） | f9bfe42ce717 |  |
| `agents/data_ops/dataver/DIV-U1/ERRATA2.txt` | 更正 DIV-U1 說明檔的文字 | 帳本序 396（DATAVER-DIV-ERRATA2） | 3cc81a52bd2e |  |
| `agents/data_ops/dataver/REV-N0/ERRATA.txt` | 更正 REV-N0 說明檔的文字 | 帳本序 412（DATAVER-REV-ERRATA） | 69b614951632 |  |
| `agents/data_ops/dataver/REV-N0/ERRATA2.txt` | 更正 REV-N0 說明檔的文字 | 帳本序 412（DATAVER-REV-ERRATA（同列）） | acf102167f93 |  |
| `agents/data_ops/dataver/PX-N0/ERRATA.txt` | 更正 PX-N0 說明檔的文字 | 帳本序 413（DATAVER-PX-ERRATA） | 8e6497e9a720 |  |

## 六、確認題（GOV07c）相關（未登記）
| 檔案 | 用途 | 現行狀態 | sha256 前 12 碼 | 取代／被取代 |
|---|---|---|---|---|
| `governance/GOV07c_PREREG_DRAFT.txt` | 登記文件草稿 | 草稿或參考（以 DECISIONS 為準） | 930651814507 |  |
| `governance/GOV07c_CHANGES.txt` | 版本變更紀錄 | 草稿或參考（以 DECISIONS 為準） | a9f87c120892 |  |
| `governance/GOV07c_OPEN_ITEMS.txt` | 待辦清單 | 草稿或參考（以 DECISIONS 為準） | 2552d5016216 |  |
| `governance/GOV07c_REMAINING.txt` | 登記前剩餘事項與順延排程（辛節 v2） | 草稿或參考（以 DECISIONS 為準） | 2bc85eab067d |  |
| `governance/GOV07c_AMEND_SPEC.txt` | 補列包規格 | 草稿或參考（以 DECISIONS 為準） | 04e1d5b0ee11 |  |
| `governance/GOV07c_PARAMS.json` | σ*、h₀、h_V 凍結參數 | 草稿或參考（以 DECISIONS 為準） | 0536222b76e3 |  |
| `governance/GOV07c_PENDING_RESOLUTION.txt` | 待定處的擬定案文字 | 草稿或參考（以 DECISIONS 為準） | bdb7d11e9bde |  |
| `governance/GOV07c_OWNER_DISCLOSURE_DRAFT.md` | 明講清單草稿 | 草稿或參考（以 DECISIONS 為準） | 146260dc04be |  |

## 七、怎麼用這份索引
- 要計試驗數：讀 MT_SPEC v1.3 第 2.7 節 → MT_SUPPLEMENT_v3 戊節 → 帳本前例（用 gov03_registry.tail() 讀帳尾）。
- 要入帳：照 GOV03_OPS_NOTE.txt；提交用 `git commit --only -m … -- <路徑>`（D-349）。
- 要選驗證窗或寫新題：查 VALIDATION_WINDOW_LOG.md，並引用它當時的雜湊（MT_SUPPLEMENT 甲.2 (c)）。
- 要引用資料：查第五節的帳本序號，並連同全部 ERRATA 引用（丙.5）。
- 本索引之後新增或取代的檔，由治理組在入帳或定稿時同步更新本檔（只增列、標註取代）。
