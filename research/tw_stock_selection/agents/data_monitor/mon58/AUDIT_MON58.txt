MON-58 稽核報告：BENCH-01 v1.3（benchmark/）與 GOV-02（governance/，MULTIPLE_TESTING_SPEC v1.1）
稽核組：數據監控組　日期：2026-12-07　方式：獨立重寫＋對抗式探針（只用 0050／現金／合成資料，未看任何候選策略報酬）
================================================================================

〇、結論（一句）
  附條件可用：數值核心（B-VOL、B-0050、rf、σ̂、LW Sharpe 差、NW t、DSR、PBO、RC／SPA）經獨立實作逐項重現無誤，
  但 judge() 的「v1.3 且 v1.2 底線」與「p_eff＝max(原始 p, 校正 p)」可被靜默繞過（G1、G2），
  且 MT_SPEC／帳本未依 D-016／D-017 更新（G5），修完 2 項阻斷、並補齊 G3～G6 前，不得用於任何定版「打贏」判定。
  缺陷計數：阻斷 2、重要 6、次要 6（共 14）。

一、正確性（獨立實作 indep_lib.py，不 import benchlib／mtlib）
  1.1 基準序列（check_bench_series.py → evidence/series_cmp.json）
      依 SPEC 文字重寫：日曆（2015 前 e50 日期 ∪ 2015 起 trading_days）、rf（t−1 所屬月牌告、日曆天複利、2025-11 後沿用）、
      σ̂（最後 63 個實際成交日對數報酬、ddof1）、月底判斷 d→d＋1 收盤成交（停牌順延）、手續費 0.0399%／最低 20 元、滑價 0.1%、賣方稅 0.1%。
      與 benchmark/out/bench_daily.csv（4,637 日）逐日比較：rf、B0050、BVOL10/15/20、曝險 x、σ̂ 最大絕對差 ≤5×10⁻¹¹（CSV 有效位數），日期索引完全相同。
      全期指標：B-0050 CAGR 13.04%、Sharpe 0.639、MDD −52.4%；B-VOL15 10.91%／0.688／−27.2%；與 metrics.json 一致。
      run_bench.py 於 scratch 鏡像重跑，bench_daily.csv sha256＝5d7419c5…（＝FREEZE）。
  1.2 統計量（compare_stats.py、spa_mid.py、lw_size_mc.py → evidence/）
      | 項目 | 比對 | 結果 |
      | LW HAC Sharpe 差（Bartlett、q＝floor(4(T/100)^(2/9))） | 20 組 GARCH 合成＋12 組 0050 真實（B-0050 對 B-VOL10/15/20，4 窗） | |Δz| ≤ 3×10⁻¹⁵；q＝0 時與 Memmel iid z 差 0.002（3.610 vs 3.612） |
      | NW t（超額） | 同上 | 完全相同 |
      | LW 水準（獨立實作，GARCH，T 1,900，400 次） | ρ 0.5／0.9 | 拒絕率 5.0%／3.75%（名目 5%）——與 SPEC「4～7%」一致 |
      | DSR | BLdP 2014 原文例＋8 組 N×V | 原文例 0.90040、SR0 0.11317 重現；|Δ|＝0 |
      | DSR 門檻表（MT_SPEC 2.4） | 達 0.95 所需年化 SR（T 1,900） | 2.440／2.445／2.529（V 0.25）、1.335／1.337／1.371（V 0.04）全部重現；N 9,857：2.532／1.372 |
      | PBO（CSCV，S＝16，12,870 組） | 噪音／一條真有效／漸增 | 三例 PBO 與 logit 中位數完全相同（0.5972／0／0.0408） |
      | RC、SPA p_l／p_c／p_u | 8 組（含 p 0.01～0.3 中段），各 B 4,000～5,000、不同亂數 | 差異全在 MC 誤差內（最大 2.3 SE）；平穩拔靴實現平均區塊 8.02（目標 8） |
      | MDE 表（MT_SPEC 4.6(e)） | T 1,900、ρ 0.7 | 手算 0.70（只 W1）、1.35（N_missing 1,298）重現 |
      判定：公式與實作正確。原作者測試在 scratch 鏡像重跑：benchlib 44/44、mtlib 24/24 通過；h1_counterexample_v13.csv 雜湊重現。

二、無前視、成本、日曆、除權息、現金利率
  2.1 無前視：截斷探針（trunc_lookahead_probe.py）在 2011-08、2016-06、2020-03、2025-06 截斷 e50，σ*＝10%／20% 的 B-VOL 於截斷月以前
      逐日差＝0。判斷日 d 收盤決定、d＋1 收盤成交；σ̂ 只用 ≤d。σ*、σ0050_train、σ0050_preOOS、h 都只用樣本外前資料。通過。
  2.2 成本：與 COST_RULES 第三節一致（獨立實作逐日重現）。成本×2、最低手續費皆正確。
  2.3 日曆：2015 起 0050 有成交而日曆沒有的日子＝0；日曆有而 0050 無成交＝2025-06-11～17（分割停牌，報酬 0、順延成交）。
      2015 前以 e50 自身日期為日曆（含 10 個週六補班日，屬實），與 COST_RULES 6.1「不得用 0050 日期當市場日曆」字面衝突（已揭露的限制，G12）。
  2.4 除權息：2015-01～2026-11 以 raw/tsd_extra 原始收盤比對，含息報酬與原始報酬在 22 個除息日差 0.5%～3.2%（與 0050 配息量級相符），
      2025-06-18 分割 4:1 已還原（原始 −74.8%，含息 +0.86%）。2015 前無原始價可對（限制）。
  2.5 現金利率：臺銀一年期機動 2001-01～2025-11 無缺月；2025-12 起沿用最後值（SPEC 已寫明）。缺月處理以 ffill；
      注意「t−1 所屬月份牌告」用的是該月月資料，月中調息時月初幾天會用到月底才公布的值（<1 個月的微小前視，影響可忽略，G13）。

三、可操縱性（manip_probe.py、manip_probe2.py → evidence/manip*.json；全部為 0050 合成策略）
  3.1 judge() 的「v1.3 且 v1.2 底線」不是不可繞過：
      (a) judge(with_v12_floor=False) 直接關掉底線；輸出 verdict 仍寫「打贏」，只有 v12_floor＝None 可見（G2）。
      (b) judge(alpha=0.5)：同一序列、同一 p_adj（0.4）由「未打贏」變「打贏」；alpha 不寫入輸出，無從稽核（G2）。
      (c) p_adj＝{'BVOL': NaN, …}：Python max(p_raw, NaN) 回傳 p_raw，且 NaN「不是 None」→ final＝True、verdict「打贏」。
          例：p_raw 0.0003、p_adj 0.4 → 未打贏；p_adj NaN → 定版「打贏」（v1.2 底線同樣中招）（G1）。
      (d) 直接呼叫 evaluate()：σ*、σ0050_train、σ0050_preOOS、bvol_ret、bvol_ref_ret 全由呼叫端給，程式不驗證與 SPEC 建構一致；
          風險漂移例中誠實 judge＝H2「未打贏」（BVOL:W3），evaluate 以自選 B-VOL(0.21) 當 bvol_ret 與 bvol_ref_ret、σ 任填 → S「打贏」（G3）。
  3.2 訓練段／樣本外宣告未驗證（G4）：
      - train_end 可晚於 oos_start（訓練段 2009-12～2022-12、樣本外 2018～2026 照算，不報錯）。
      - 策略序列有 8 年樣本外前資料，但只要把訓練段宣告成 <126 日即只走「宣告 σ*」組，G-M3 的實現值組不會出現：
        同一風險漂移序列（訓練 k 0.6、樣本外 k 1.0）誠實 → H2 未打贏；訓練段改 2017-08-04～12-29（84 日）＋宣告 σ* 0.18 → S「打贏」，
        v1.2 底線也「打贏」。
  3.3 分支邊界：0.8 ≤ VR ≤ 1.25 含邊界入 S、非有限即報錯——與 SPEC 一致；H1 門檻 max(σ0050_train, σ0050_preOOS) 已堵住
      v1.2 以平靜訓練段換 H1 的路（宣告 σ* 0.10～0.16 的例子 v1.2 走 H1、v1.3 走 H2）。
  3.4 缺值：compare／evaluate／judge 對缺值、缺日、日期不一致一律報錯（通過）；但 excess_full_calendar 未執行 SPEC 4.5 的
      「≤2% 且不連續超過 5 日」限制，30% 缺日照補 0（G10）——補 0 使競爭者均值趨 0，SPA 族群變弱、候選 p 偏小。
  3.5 SPA 區塊長度：mtlib.spa／reality_check 自動 L＝「前 50 欄」PW 長度中位數，MT_SPEC 4.3 寫「各欄」。同一 120 欄矩陣只改欄序，
      L 由 1.30 變 15.09（全欄中位數 7.64），p_c 0.005→0.003（G7）。

四、帳本
  4.1 trial_registry.csv 275 列逐列重算：計入試驗數合計 4,922＝最後一列累計 N；逐列累計無一錯；序號連續。
      保存序列數估合計 3,803（完整 3,474＋部分 329）、覆蓋分類與 MT_SPEC 5.1 一致。reconciliation.csv A～F 合計 156＝4,922−4,766。
  4.2 N_upper：4,922＋14＋16＋80＋9＋60＋4,553＝9,654（重現）；＋LONG-S32 乾跑 200＋S51 3＝9,857（D-016 裁定值）。
      但 MT_SPEC v1.1 與 registry 第 275 列（CORR-D011）仍寫 9,654，且無 CORR-D016 更正列（G5）。
      p_bonf：D-016 定 N_missing＝1,298，但以 MT_SPEC 4.6(b) 公式在 N_upper 9,857 下為 9,857−(3,803＋4,553)＝1,501；
      即使 LONG-S32 200 條乾跑序列納入族群也只到 1,301（S51 無存序列）。3,803 又是「上限估計」，使 N_missing 偏小（G8）。
  4.3 只增不改：head -n 275 sha256＝c4a17512…＝FREEZE PREFIX；git 歷史 61e9fc4b→74dec093→現行，前 274 列未改（凍結前 6d5ffcb1→61e9fc4b
      的 5 處修改發生在 D-013 之前）。但機制只「事後可偵測」：build_registry.py 無任何防重跑保護（重跑即整檔重寫並丟失第 275 列）、
      PREFIX 只涵蓋 1～275 行，之後新增列在下次重算雜湊前可被改，FREEZE 檔本身亦可改（G9）。
  4.4 FREEZE：benchmark 9 檔、governance 5 檔 sha256 -c 全部 OK；benchlib_v12.py 雜湊＝v1.2 benchlib.py 雜湊（逐字凍結屬實）。
      未納入：benchmark/out/metrics.json、excess_format_example.csv、review/；governance/test/、demo_mtlib.py（G14）。

五、統計規格與 D-011～D-017 一致性
  一致：D-011（N 4,922）、D-012（DSR 兩口徑、SPA 納入全部已存序列）、D-013（只增不改文字）、D-015 O1～O4／Q1～Q5（d 與 d̃ 取嚴、V 取最大、
        月／日頻分跑、全日曆補 0 規則、PW 頻寬只作敏感度）、D-016 BENCH 部分（H1 收緊、報錯、B-VOL_REF、雙 σ*、對數口徑、UTC）。
  不一致／矛盾（G5）：
   (1) D-016 影響欄寫「MT_SPEC v1.2」（N_upper 9,857、p_bonf 1,298、對數口徑），D-017 卻記「MT_SPEC v1.1」為已完成前置；MT_SPEC 仍 v1.1。
   (2) D-017：B-VOL_REF 入族群（每策略每窗 3 檢定）「MT_SPEC 下版補記」——未補；MT_SPEC 1.4／5.6 的 p_adj 只定義 {BVOL, B0050}，
       judge() 卻要 p_adj['BVOL_REF'] 才給定版判定 → 依規格不可能產生合規的定版結論，只能「暫定」或臨場自訂。
   (3) MT_SPEC 1.6：σ_b,train 用「日簡單報酬」、B-0050 用 sigma_0050（指數）；BENCH 4.5／D-016 G-L1 為對數口徑、judge 用 B-0050 帳戶報酬。
   (4) MT_SPEC 9.2「NaN 會落入 L 分支」、4.4c「BENCH 交集版」皆為 v1.2 舊敘述，v1.3 已改為報錯。
   (5) COST_RULES 6.1（不得以 0050 日期作日曆）與 BENCH 2.1（2015 前以 e50 日期作日曆）字面衝突（限制已揭露）。
  mtlib 實作落後於規格（G6）：dsr_dual_report 只有 n_full（無 N_upper、DSR_hist）、無 5.6 p_adj 合成、無 p_bonf、無 d／d̃ 取嚴、
  無 0.5L／L／2L 取最大、無「T<1,000 用 max(p_u, p_c)」，spa 預設 B＝1,000（判定需 ≥10,000）；校正 p 須人工組合，自由度大。

六、缺陷表
| 編號 | 等級 | 缺陷 | 重現 | 建議修法 |
| G1 | 阻斷 | p_adj 含 NaN 時 p_eff＝原始 p 且 final＝True，校正 p 被靜默丟棄（compare 與 v1.2 底線皆同） | manip_probe.py A1 vs A2：p_adj 0.4→未打贏；NaN→定版打贏 | compare 內 p_adj 必須為有限且 0≤p≤1，否則 BenchInputError；final 條件改為「三個 p_adj 皆有限」 |
| G2 | 阻斷 | judge 可 alpha≠0.05、with_v12_floor=False，輸出不記 alpha，verdict 不標底線關閉 → 「v1.3 且 v1.2 底線」可被繞過 | manip_probe.py B0/B1（alpha 0.5 翻成打贏）；C | 移除 alpha、with_v12_floor 參數（或固定 0.05／True，非預設值即報錯）；輸出寫入 alpha、底線狀態與 benchlib／benchlib_v12 雜湊 |
| G3 | 重要 | evaluate()/compare() 公開且信任呼叫端給的 σ 與基準序列；D-017「一律呼叫 judge」只靠紀律 | manip_probe2.py：誠實 judge H2 未打贏；evaluate 自選輸入→S 打贏 | evaluate 改私有（_evaluate）或要求 judge 產生的簽章；PREREG／MON 只接受 judge JSON（含輸入 sha256、程式 sha256） |
| G4 | 重要 | 訓練段／樣本外窗不驗證：可重疊；可宣告 <126 日訓練段而只走宣告 σ*，即使策略序列有多年樣本外前資料 | manip_probe.py D；manip_probe2.py：84 日訓練＋宣告 0.18 → 由未打贏變打贏 | 強制 train_end < oos_start、訓練窗須落在 strategy_ret 內；只要樣本外前資料 ≥126 日即一律建實現值組（窗＝策略首日～樣本外前一日）；宣告值組輸出標旗；PREREG 訓練窗與 judge 參數由 MON 核對 |
| G5 | 重要 | MT_SPEC 與帳本未依 D-016／D-017 更新（N_upper 9,654 vs 9,857、無 CORR-D016 列、B-VOL_REF 的 p_adj 未定義、h 口徑簡單 vs 對數、舊敘述）；D-016 與 D-017 對 MT_SPEC 版本記載矛盾 | 見第四、五節 | 出 MT_SPEC v1.2：補 BVOL_REF 的 p_adj 程序、h 統一對數與 judge 同源、N_upper 9,857；registry 追加 CORR-D016 更正列；DECISIONS 更正 D-017 文字 |
| G6 | 重要 | mtlib 未實作 v1.1 判定管線（N_upper／DSR_hist、p_bonf、5.6 合成、d／d̃ 取嚴、0.5L～2L 取最大、T<1000 規則、B≥10,000），校正 p 需人工組合 | 讀碼：mtlib.py 309 行無上述函式 | 新增 mtlib.p_adj_pipeline(輸入檔清單, PREREG 參數) 一站式輸出 p_adj 三欄與全部中間值，B<10,000 或參數缺漏即報錯；加測試 |
| G7 | 重要 | SPA／RC 自動區塊長度只取前 50 欄中位數（規格：各欄），欄序可移動 L 與 p | compare_stats.py spa_column_order：L 1.30 vs 15.09，p_c 0.005 vs 0.003 | 改用全部欄（或固定以候選欄＋全欄中位數取較大者）；L 寫入 PREREG／輸出 |
| G8 | 次要 | p_bonf 的 N_missing 1,298 與公式不符（N_upper 9,857 下應 ≥1,301，LONG-S32 未入族群時 1,501）；3,803 為上限估計 | reg 重算（第四節） | N_missing 一律以「實際進 SPA 族群的欄數」於執行時計算，不用固定值；D-016 數字更正 |
| G9 | 重要 | 只增不改無預防機制：build_registry.py 可重跑覆寫（會丟第 275 列）、PREFIX 只涵蓋 275 行、FREEZE 可改 | 讀碼 build_registry.py 383 行直接 'w' 寫檔 | build_registry.py 開頭加「偵測 FREEZE 存在即拒絕執行」；改逐列鏈式雜湊（每列含前一列 hash）；MON 例行驗證腳本 |
| G10 | 次要 | excess_full_calendar 未檢查 ≤2%／≤5 連續缺日；全日曆版無 excess_voladj | manip_probe.py G：30% 缺日照補 0 | 程式內檢查並報錯；補 d̃ 欄 |
| G11 | 次要 | 訓練窗起點不含首日、σ0050_train 用整個宣告窗（即使策略在窗內只有部分日）；宣告值組未標「σ* 為宣告值」；provisional 時頂層 beat 仍可能為 True | benchlib.judge 讀碼 | 統一窗定義；輸出加 sigma_source 旗標；provisional 時 beat 設 None |
| G12 | 次要 | 2015 前以 e50 日期當市場日曆，與 COST_RULES 6.1 衝突；2015 前 0050 停牌無法偵測 | 第二節 2.3 | 待 DATA-09 官方歷史休市表補齊後另開版本；先在 SPEC 明列例外 |
| G13 | 次要 | rf 用 t−1 所屬月「月資料」，月中調息時有 <1 月前視；2025-12 後平推 | indep 重現 | 改用前一月牌告（保守、無前視）或公告日生效；影響極小，記揭露即可 |
| G14 | 次要 | FREEZE 未涵蓋 out/metrics.json、excess_format_example.csv、out/review/、governance/test/、demo_mtlib.py | sha256 清單 | 補入雜湊或註明非凍結 |

七、使用條件（附條件可用）
  C1 G1、G2 修正並重跑測試、更新 FREEZE 前，judge 輸出不得作為定版結論。
  C2 G5、G6 完成（MT_SPEC v1.2＋p_adj 一站式程式）前，所有判定只能是「暫定」；不得人工拼湊 p_adj['BVOL_REF']。
  C3 每題 PREREG 須寫明訓練窗、樣本外窗、σ* 來源與 judge 呼叫參數；MON 以 judge JSON（含輸入／程式雜湊）核對（G3、G4）。
  C4 帳本新增列前先修 G9 的防重跑保護。

八、紀律聲明
  只寫 agents/data_monitor/mon58/；未修改任何標的檔（標的測試、run_bench 僅在 scratch 鏡像重跑）。未讀 live_tracking、o_forward_infra_live、
  o_g8p2a_protocol_addendum、agents/mix05/forward、任何 TAIFEX 檔（git status 輸出列出一個 mix05/forward 檔名，未開啟）。未執行 build_registry.py。
  未看任何候選策略（C1／C2／C3／MIX-07）報酬；探針全為 0050＋合成雜訊。不連網；python3 -I -B；未 commit。

九、檔案
  indep_lib.py（獨立實作）、check_bench_series.py、compare_stats.py、spa_mid.py、lw_size_mc.py、manip_probe.py、manip_probe2.py、
  trunc_lookahead_probe.py、evidence/（series_cmp.json、stats_cmp.json、spa_mid.json、lw_size.json、manip.json、manip2.json、rerun_tests_summary.txt）。
