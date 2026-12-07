MON-58R 複核報告：MON-58 缺陷 G1～G14 修正狀況＋對修正的對抗測試（BENCH-01 v1.4／MT_SPEC v1.2、mtlib、帳本 GOV-03）
稽核組：數據監控組　日期：2026-12-07　依據：mon58/AUDIT_MON58.txt、DECISIONS D-019～D-022
方式：原探針同一合成策略重跑＋新攻擊；只用 0050＋合成雜訊與合成延伸資料，未看任何候選策略報酬。全部執行在 scratch 鏡像。

〇、結論（一句）
  附條件可用：G1～G3、G5～G8、G10～G14 已修，G4、G9 部分修好。數值與 rf 修改經獨立重算無誤，帳本 N＝5,676、N_upper＝10,741 也重現。
  但對修正本身的攻擊找到 1 項阻斷：延伸資料清單可以用日期格式注入改寫歷史資料（H1）。C3 的 F 段要用 data_ext，所以 H1 修好之前，
  F 段判定不可用。另有 4 項重要缺陷屬「輸入沒有綁定」：策略起點、p_adj 來源、管線輸入、帳本錨點（H2～H5）。
  新缺陷計數：阻斷 1、重要 4、次要 6（共 11）。

一、原探針重跑（reprobe_g.py → evidence/reprobe_g.json；probe_floor_trunc.py、probe_g7.py）
| 項 | 狀態 | 證據 |
| G1 | 已修 | 原例 s＝0.75×0050＋α：p_adj 0.4 → 未打贏（定版）。全 NaN、全 None、單鍵 NaN、numpy NaN、缺鍵 → 一律「暫定」，beat＝None、final＝False，兩個底線同樣是暫定。inf、負值、多餘鍵（BVOLREF）→ BenchInputError。compare 已無 verdict，NaN 時 p_adj_missing＝True。殘留：bool 與字串會被當成數值接受（H8）。 |
| G2 | 已修 | judge 簽章只有 (strategy_ret, train_start, train_end, oos_start, oos_end, declared_sigma, p_adj, with_sensitivity, data_ext)；傳入 alpha、with_v12_floor、D 都是 TypeError。輸出寫入 alpha、floors、序列 sha 與程式 sha。在行程內改寫 B.ALPHA＝0.5 可以生效，但輸出會記成 alpha 0.5，可以稽核（MON 核對 alpha＝0.05 即可）。 |
| G3 | 已修 | evaluate 已不公開，_evaluate 不輸出 verdict；judge 不接受外部序列（傳入 bvol_ret 是 TypeError）。殘留：judge 收的 p_adj 沒有來源綁定（H3）。 |
| G4 | 部分 | 窗重疊、訓練迄＝評估起、評估窗超出序列都會報錯。MON-58 的 84 日訓練段＋宣告 0.18：v1.3 底線判打贏，v1.4 因 realized_preoos（σ 0.101，分支 H2，BVOL:W3 不過）判未打贏，已堵。宣告 σ* 0.08～0.25 的網格全部同時建 realized_preoos。但「策略序列從哪天開始」仍由呼叫端決定，截短歷史就能改變判定（H2）。 |
| G5 | 已修 | MT_SPEC v1.2：N_upper 10,741、BVOL_REF 入族群、p_adj 三欄（5.6(a)(b)(b2)）、h 用對數並從 judge 讀取（1.6）、9.2 與 4.4c 已更新、D-016 與 D-017 的版本記載已說明。registry 第 276 列為 CORR-D016。DSR 門檻表我獨立重算：E[max]/√V 為 3.720（N 5,676）／3.878（N 10,741）；年化 V 0.25 時所需 SR 2.463／2.532／2.542，V 0.04 時 1.344／1.372／1.376，全部相符。殘留舊敘述見 H9。 |
| G6 | 已修 | mtlib.p_adj_pipeline 已實作。B＝9,999、B＝1,000、缺 V、缺 d̃、族群為空、候選含 NaN、alpha 0.10、族群缺一個近似版本、候選缺一個 variant → 一律「暫定」，p_adj_final＝None（probe_pipeline P1～P3a）。N 為負數時報錯。殘留：輸入沒有綁定（H4）。 |
| G7 | 已修 | 打亂欄序後 L 相同（10.57），p_c 也相同。舊規則（只看前 50 欄）L 為 1.27（probe_g7）。 |
| G8 | 已修 | N_missing 改在執行時以族群 trial_ids 計算、兩口徑取較大。GOV03_RECON 記的 max(5,676−3,804, 10,741−8,357)＝2,384，我重算相符。殘留：trial_ids 由呼叫端提供（H4）。 |
| G9 | 部分 | refuse_if_frozen 有四道條件：FREEZE、CORR 列、PREFIX、鏈檔，任一成立即拒絕；四道全部移除才會放行（R5）。逐列鏈可偵測改列（R1）。但只截短鏈檔時 verify 照樣通過；把鏈重建並重新凍結即可完全洗白（R2、R3；H5）。 |
| G10 | 已修 | 缺日 30%、連續 6 日、窗頭與窗尾各缺 40 日 → 報錯；缺 1%、連續 5 日 → 接受並補 0，且有 d̃ 欄。 |
| G11 | 已修 | 暫定時 beat＝None（另有 beat_provisional）；有 sigma_source 與 h_source 旗標。σ0050_train 取宣告窗，已在 SPEC 4.5 明定（R23）。 |
| G12 | 已修 | SPEC 2.1 已列為例外。calendar_crosscheck 共 31 日差異：2015 前 7 日（6 日颱風停市＋2014-12-27），2015 起 24 日，與 SPEC 文字一致。 |
| G13 | 已修 | 獨立實作改用前一月牌告後，25 個調息月全部在下一個月才反映（indep_v14.json）。 |
| G14 | 已修 | 兩份 FREEZE 的 -c 全部 OK，涵蓋 out/、review/、test/、demo。殘留：凍結了非確定性輸出（H10）。 |
另外確認三個底線都有執行，而且接到最終判定（probe_floor_trunc W0～W2）：
  - 只把 v1.2 改成未打贏 → 最終未打贏；只把 v1.3 改成未打贏 → 最終未打贏；v1.3 拋例外 → BenchInputError，不給判定。
  - 載入的檔案確實是 benchlib_v13.py 與 benchlib_v12.py。兩檔雜湊等於 git 中 v1.3（ad2b8ac7，2ec9a540…）與 v1.2（2aa209a7，83a95957…）的 benchlib.py。
  - 強制 h 為 0.3、1、3 時 v1.3 判定都不變，_safe_h 只影響報告欄。
標的測試在鏡像重跑：benchlib 63/63、test_gov03 57/57、test_mtlib 24/24。run_bench 重跑後 out/ 逐位元相同，只有 run_log.txt 的時間戳不同（evidence/rerun_tests_summary.txt）。

二、對新增機制的攻擊
2.1 延伸資料清單 judge(data_ext)（probe_ext.py → evidence/probe_ext.json）
  擋得住的：版本檔竄改但清單 sha 不改（X2）、重疊段數值差 1%（X3）、重疊段少一日（X4）。
  可接受的：只重疊 1 日（X5，屬設計）、只延伸 e50（X6）、只延伸 trading_days（X7，日曆不超過 e50，無害）。
  ★X9／X10 日期格式注入（H1，阻斷）：load_extension 用「日期字串」比大小判斷新舊（d > a_end）。新增列如果改寫成「Nov 23 2026」這類格式，
    全部都排在 '2026-11-20' 之後，被當成新增日，再由 pd.to_datetime 解析。用這個方法可以夾帶任意歷史日期：
    - 2020-06-06（週六）假價格 ×1.5：日曆不變，但 σ̂ 被扭曲，B-VOL15 有 66 日曝險改變（最大 0.70），2020 下半年淨值成長 1.352 → 1.231。
    - 2010-06-06（週日）：2015 前的日曆直接多出這一日，B-0050 日報酬最大差 32%。
    - judge 端到端（X11）：同一合成策略，B-VOL 的 W1 原始 p 由 0.305 變 0.171，σ_ref 也改變。v1.3／v1.2 底線用的是同一個被注入的載入函式，三層一起中招。
    - 輸出 info 只顯示 new_days＝10，new_first＝"Dec 01 2026"、new_last＝"Nov 30 2026"，沒有任何警示。
  X8（次要，H7）：e50 延伸檔漏掉一個交易日（日曆裡有）→ 被靜默當成 0050 停牌（報酬 0、順延成交）。
  X2b（次要，H7）：清單的 sha 由清單自己宣告，改檔後同步改清單即通過；外部錨點只能靠 PREREG。
2.2 variants 與 p_adj 取最大（probe_pipeline.py → evidence/probe_pipeline.json；合成候選 T＝698，有 declared 與 realized_preoos 兩組）
  - 候選缺一個 variant → 暫定（P3a，擋住）。
  - 但把 judge JSON 刪掉一個 variant，並只給剩下那組的候選 → 「定版」（P3b／P3c）。管線不驗證 judge JSON 是不是 judge 原始輸出
    （無簽章、不核 sha、不重建 variants）。
  - 把 judge JSON 的 p_raw 改成 1% → 定版，p_adj 1.0 → 0.80（P7）。
  - 候選 excess 不比對 judge 的序列雜湊，只比對長度（P4 照樣定版；本例因 p_bonf 飽和看不出差異）。
  - prereg 的 N、N_upper 不核對帳本：填 N＝1 → 定版，p_adj 由 1.0 降到 0.31（P5）。
  - 族群灌入 280 個假 trial_id（極負欄）→ N_missing 由 280 變 0，p_adj 下降（P6b）。
  - B 填字串 '10000' 也接受（P2f，無害）。
  - judge 端：pipeline 判「暫定」（B＝1000）時給的 p_adj_provisional，回填 judge 仍得到 final＝True、定版判定（P1c）。
    judge 不記錄 p_adj 來源，也無法辨別（H3）。另外 p_adj＝{False,…} 等同 0，可得「打贏」（G1_A9）。
2.3 p_adj_pipeline「暫定」條件：B<10,000、缺值、NaN、alpha≠0.05 都確實只出「暫定」，p_adj_final＝None（見 G6）。
    但「暫定」只約束 pipeline 自己的輸出，judge 端不受約束（H3）。
2.4 策略起點（H2；probe_floor_trunc T0～T2）
  合成策略在 2017 年前 k＝0.6、2017 年起 k＝1.0：
  - 完整歷史誠實判定：realized σ 0.105，分支 H2，BVOL:W3 不過 → 未打贏。
  - 截短到 2017-01-03 起並宣告 0.16～0.20：realized_preoos 仍然 0.107，結果未打贏。
  - 截短到 2017-08-01 起（評估窗前只剩不到 126 日）＋宣告 0.18：改建 ex_post 組（σ 0.224，即樣本外實現值，風險剛好對齊）→ S 分支，
    兩個底線也都打贏 → 最終「打贏」（p_adj＝0 的情境）。
  SPEC 稱 ex_post「只會更嚴」，前提是它「加在」realized_preoos 之上。截短歷史時它「取代」了 realized_preoos，在風險漂移的情況反而較易。
  judge 無從得知策略真正的首日。
2.5 registry 鏈式雜湊與防重跑（probe_registry.py → evidence/probe_registry.json，在複本上執行）
  R1 改第 280 列（N 6→1）：verify 偵測到；但 FREEZE -c 照樣通過，因為 registry 本身不在 -c 內。
  R2 改列＋把鏈檔截到 275 行：verify 通過（它只核鏈檔列出的行數），FREEZE 的 registry_chain.txt 不符。
  R3 改列＋刪鏈檔＋write_chain＋gov03_freeze.py：verify 與 FREEZE -c 全部通過，PREFIX 1～275 不變，等於完全洗白。
  R4／R4b 手寫的不一致列（序 999、計入 −700、累計N 1）補鏈後 verify 通過；append_rows 接受負的計入試驗數（N→4,976）。
  R5 refuse_if_frozen：要同時刪 FREEZE、刪鏈檔、截到 275 行才放行；LF 改寫也會被拒。
  現況外部錨點（請記入 DECISIONS）：trial_registry.csv sha256 d1ebd1372481bb4cae28924d61f0ac67ee9bff3730308c5add47e8366e47d2e8；
    鏈最末（第 285 行）0516dac00db26a3123e9d4b46b212557c72c346cadb287ff74ae4e982606dd13；
    registry_chain.txt d160a20f…6997；governance/FREEZE.sha256 78849119…b5ae。

三、v1.4 示範輸出獨立重算（indep_v14.py → evidence/indep_v14.json；用 mon58/indep_lib.py，不 import benchlib）
  - rf 改用前一月牌告後，與 out/bench_daily.csv（11f6c93b…）逐日最大差：rf 5×10⁻¹⁴，報酬 5×10⁻¹²，曝險 5×10⁻¹¹，日期索引完全相同。
    以 v1.3 rf 同法重現 v1.3 檔（5d7419c5…）。
  - 變化是否合理：現金年化 1.3124%→1.3163%（＋0.004pp）。逐年 rf 差：2008～09 降息期＋0.08／＋0.05pp，2022 升息期 −0.05pp，方向正確（前一月牌告落後一個月）。
    B-VOL10／15／20 CAGR 約＋0.005pp、Sharpe 變動 ≤6×10⁻⁵、MDD 變動 ≤0.015pp；B-0050 CAGR −0.00003pp。
    都在 SPEC「≤0.06pp」內，metrics.json 四捨五入值相同。合理。

四、帳本
  - 重算 284 列：計入試驗數合計 5,676＝最後一列累計N；逐列累計無錯、序號連續。verify 通過，PREFIX 1～275＝c4a17512…，全檔＝d1ebd137…（FREEZE 所記）。
  - N_upper＝9,857＋72＋642＋10＋6＋18＋20＋0＋116＝10,741（第 276～284 列對帳備註逐列鏈接一致）；正式 N＝4,922＋754＝5,676。
  - 依據核對（只數鍵，不看報酬）：
    - w3_rsrs PREREG grid 72，results.variants 72 鍵
    - zheng2 grid_neighborhood 630 列，DSR n_trials＝630；main 中 contra_only、trend_only、no_leverage 共 3 格，j1～j5＋syn×3＋open 共 9 格
    - adr25 為 8＋Q 版 2
    - w4 為 ADD、S1～S3、KD、KD_same 共 6 格
    - w12_pre_holiday 的 S2S3_event 18 鍵＝15（5 窗×3 標的）＋pool_open 2＋前視 1
    - ffboll 18 鍵
    - missing_members 121 條中，5 題各 1 條
    - breadth_derisk 200 條，F_long 全為 False（屬 FAM-SHORT 4,553）
    全部相符。
  - 不一致（次要，H11）：RECON 自訂「只換現金利率不計」，但 w4 的 S3_cash0（現金 0%）計入 N，ffboll 的「現金 1%」計入 N_upper。
    方向較嚴，不需改數，只需在文件說明。

五、新缺陷表
| 編號 | 等級 | 缺陷 | 重現 | 建議修法 |
| H1 | 阻斷（限使用 data_ext 的判定，C3 F 段） | load_extension 以字串比較日期，非 ISO 格式的新增列可夾帶任意歷史日期；改寫 σ̂、2015 前日曆、σ0050_train，三層底線同時中招，輸出無警示 | probe_ext X9／X10／X11 | 新增列日期以 ^\d{4}-\d{2}-\d{2}$ 嚴格解析，用 Timestamp 比較，必須 > 原檔最後日；e50 新增日須屬於（原＋延伸）日曆；版本檔改為「原檔逐位元前綴＋新增列」；加測試 |
| H2 | 重要 | 策略首日由呼叫端決定：截短歷史可以挑 realized_preoos 窗，或讓它消失改走 ex_post（樣本外對齊），把未打贏翻成打贏 | probe_floor_trunc T0 vs T2 | PREREG 凍結策略首日與完整序列 sha256；judge 加必要參數 strategy_start，並與序列首日核對；MON 依 PREREG 重跑 judge |
| H3 | 重要 | judge 收 p_adj 不驗證來源：管線「暫定」的 provisional 值、False、字串都能變成 final 判定；輸出也不記錄管線雜湊 | P1c；G1_A7／A9 | p_adj 改為只收 p_adj_pipeline 的輸出物件（含 status＝定版、輸入雜湊），judge 核對其中的 judge 版本與序列 sha；拒絕 bool 與 str |
| H4 | 重要 | p_adj_pipeline 不綁定輸入：judge JSON 可以刪 variant、改 p_raw；候選 d 不比對 judge 序列；N、N_upper、V 不核對帳本；trial_ids 不核對帳本 | P3b／P3c／P5／P6b／P7 | 管線內部重跑 judge，或核對 judge_json 的 sha256 與 variants 集合；由 strategy_ret 與 benchlib 自行重建 d、d̃；N 讀 registry 最後一列，N_upper 做成機器可讀；trial_ids 須為 registry／族群檔的子集 |
| H5 | 重要 | 鏈式雜湊沒有外部錨點：刪鏈檔→重建鏈→重新凍結即完全洗白；verify 不核對 FREEZE 的 CHAIN／PREFIX 行，截短鏈檔也通過 | R2、R3 | verify 一併核對 FREEZE 的 CHAIN 行數、鏈頭與 PREFIX 全檔；鏈頭定期寫入 DECISIONS 或 MON 報告（本報告第 2.5 節已記）；gov03_freeze 在鏈頭與舊 FREEZE 不連續時拒絕 |
| H6 | 次要 | verify 不檢查列內算術（序、累計N）；append_rows 接受負的計入試驗數，也不要求裁決編號 | R4、R4b | verify 加逐列算術檢查；負增量須以 CORR-D### 代號並引用裁決 |
| H7 | 次要 | e50 延伸漏交易日時被靜默當成停牌；清單 sha 是自我宣告 | X8、X2b | 延伸期停牌日須在清單明列；清單 sha 須寫入 PREREG，由 judge 核對 |
| H8 | 次要 | _padj_value 接受 bool 與數字字串 | G1_A7、A9 | 只收 int、float 型別（排除 bool） |
| H9 | 次要 | MT_SPEC v1.2 本文殘留舊敘述（1.4「兩個檔」「回填 benchlib.evaluate」；5.6 第 256 行 evaluate(p_adj＝{BVOL,B0050})）；registry 無 N_upper 欄 | 讀檔 | 舊段落標「v1.1 原文、已由下段取代」；registry 新增 N_upper 欄或另立機器可讀檔 |
| H10 | 次要 | FREEZE 凍結非確定性輸出（benchmark out/run_log.txt 時間戳；governance test/test_results.json、test_log.txt 耗時），重跑後 -c 必不符 | rerun_tests_summary | 輸出去掉時間欄位，或在 FREEZE 註明這些檔不重現 |
| H11 | 次要 | GOV03_RECON 計數原則與實作不一致（現金利率版有一題計入 N、一題計入 N_upper） | 第四節 | 文件註明採較嚴，或改列 |

六、使用條件（C3 定版判定：附條件可用）
  K1 H1 修好並加測試之前，不得使用 data_ext 的判定（C3 F 段）。若必須先做，MON 須逐位元核對版本檔＝原檔＋ISO 新增列，並獨立重建基準。
  K2 C3 PREREG 寫明策略首日（含 H 段無前史的設計）、完整序列 sha256、judge 全部參數。MON 依 PREREG 重跑 judge，比對 judge_json（H2）。
  K3 校正 p 只能由 MON 在獨立重跑下產生：MON 自行產生 judge JSON 與候選 d／d̃，N＝5,676、N_upper＝10,741 讀帳本，trial_ids 對帳本。
     回填 judge 的 p_adj 必須逐值等於 p_adj_final（H3、H4）。
  K4 帳本錨點以本報告第 2.5 節記錄的雜湊為準。之後每次追加，都由 MON 執行 verify 並核對 FREEZE CHAIN 行與 git 歷史（H5）。
  在 K1～K4 之下：不使用 data_ext 的判定（例如 C3 D 段、H 段）可作定版。

七、紀律聲明
  - 只寫 agents/data_monitor/mon58r/，未修改任何標的檔（git status 確認 benchmark／governance／data_monitor 無變更）。
  - 測試、run_bench、探針都在 scratch 鏡像或複本執行。
  - 未執行真的 build_registry.py：只在複本呼叫 refuse_if_frozen；test_gov03 自身在系統暫存複本執行其 G9-01，該複本被凍結保護拒絕。
  - 未讀 live_tracking、o_forward_infra_live、o_g8p2a_protocol_addendum、agents/mix05/forward、TAIFEX 檔。
  - 只讀了 6 個對帳題的 PREREG／結果鍵名與列數，未看報酬數值。
  - 未看任何候選策略報酬。不連網；python3 -I -B；git 只讀，未 commit。scratch 暫存（mon58r_*）完工已刪除。

八、檔案（agents/data_monitor/mon58r/）
  AUDIT_MON58R.txt（本檔）
  reprobe_g.py、probe_ext.py、probe_pipeline.py、probe_floor_trunc.py、probe_registry.py、probe_g7.py、indep_v14.py
  evidence/：reprobe_g.json、probe_ext.json、probe_pipeline.json、probe_floor_trunc.json、probe_registry.json、probe_g7.json、indep_v14.json、rerun_tests_summary.txt
  （json 內的 scratch 路徑僅為當時執行位置，檔案已刪除）
