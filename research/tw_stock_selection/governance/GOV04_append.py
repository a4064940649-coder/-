#!/usr/bin/env python3
"""GOV-04：逐題核對 o5 missing_members 中 39 個帳外來源（第 284 列 CORR-D018-O5_MISSING_MEMBERS 的 116 條下界）的實跑格數，
以更正列取代下界（D-022 開題；D-013 只增不改；MT_SPEC v1.2 6.0、6.1、2.7(b2)）。

用法（python3 -I -B，於 governance/ 內）：
  GOV04_append.py plan     只印合計，不寫檔
  GOV04_append.py csv      寫 GOV04_RECON.csv（每來源一列）
  GOV04_append.py append   經 gov03_registry.append_rows 追加 40 列（39 來源＋1 結案列）；先驗證、後追加、再補鏈；重複執行會拒絕
  GOV04_append.py freeze   更新 FREEZE.sha256：保留既有行，新增全檔 PREFIX、改 CHAIN 行與 registry_chain.txt 雜湊，納入 GOV04_* 檔

計數規則（與 GOV-03 第三節一致，取嚴）：
  N（正式）：原題報告了績效的候選規則／參數格（含主規格以外的敏感度格、事後補跑的新組態、組合格），即「可被挑選」的格。
  只入 N_upper：同一規則只換成交時點、資料版本、股池資料補充窗、前視診斷、描述用價差／分段組合、與既有帳列同規則的重算。
  不計：只換成本或現金利率、子期間切分、對照組（0050、等權、隨機、BASE 原策略）、純統計檢定（IC、迴歸配對篩選、置換檢定），
        後者另列在 GOV04_RECON.txt 第四節「待裁決」，不寫進帳（N_upper 只增不減，多計無法撤回、少計可再補）。
  每來源 N_upper 計入＝max(N＋只入 N_upper, 第 284 列對該來源的下界條數)；對帳備註的 N_upper 增量＝上式－下界，所以 N_upper 單調不減。
只讀 governance/ 內檔案；來源證據的路徑寫在每列（核對時讀的是 agents/<題>/ 與 output/、bt_*.py，不含任何候選策略報酬）。
"""
import csv, hashlib, io, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gov03_registry as GR  # noqa: E402

D = '2026-12-07'
N0, NU0 = 5676, 10741
ROW284 = 'CORR-D018-O5_MISSING_MEMBERS'
FAM = {
    'F01_SURGE_SELECT': 'SURGE 主策略選股定義', 'F04_SURGE_FILTER': 'SURGE 名單加條件過濾／重排', 'F05_REGIME_OVERLAY': '市場環境減碼層',
    'F07_INDEX_TIMING': '大盤獨立擇時（TX／0050）', 'F09_EVENT': '個股公司事件策略', 'F10_DISPOSAL': '處置股策略', 'F11_WEB_RULES': '網路／書籍規則',
    'F12_COMBO': '策略組合／窮舉組合', 'F13_MULTIFACTOR': '多因子選股混合', 'F15_STANDALONE_OTHER': '其他獨立策略',
}

# (來源, 帳列代號尾, 第284列下界k, N, 只入N_upper, 家族, 事前登記, PREREG_sha, 證據路徑, 計 N 的格, 只入 N_upper 的格, 不計／備註)
S = [
    ('output/bt_factor_search', 'BT_FACTOR_SEARCH', 43, 44, 44, 'F13_MULTIFACTOR', '是（程式 docstring 事前固定挑選規則，無 PREREG 檔）', '',
     'bt_factor_search.py；output/bt_factor_search.json（118 鍵）',
     'A 段 16 訊號＋B 段 27 訊號的 top30 組合共 43＋A:COMPOSITE 1（挑選期 t≥2 選格後合成）',
     '43 訊號的 Q5−Q1 五分位價差（選格門檻之一）＋B:REFERENCE_final_rule 1（52 週高點＋yoy3 主規則重算）',
     '早期大範圍「先挑選、再驗證」搜尋，選格性質明確'),
    ('output/bt_revenue_robust', 'BT_REVENUE_ROBUST', 8, 5, 7, 'F01_SURGE_SELECT', '是（docstring「事前列出，全部報告」）', '',
     'bt_revenue_robust.py；output/bt_revenue_robust.json',
     '檔數 n10／n20／n50、流動性前 200／500 共 5 個參數格',
     'R5_base 1（R5 舊資料重算）、52 週訊號延後一天 1、漲停改選下一名 1（成交）、剔除最好 1／3 檔 2（前視診斷）、R3 與 R5b 子期間對照 2',
     '成本 1%／1.5%、子期間、容量、隨機 30 檔對照不計；R5 的原始挑選在 bt_revenue.py（不在 39 來源內，見 TXT 第四節）'),
    ('output/bt_aggressive', 'BT_AGGRESSIVE', 8, 6, 1, 'F12_COMBO', '否', '',
     'bt_aggressive.py；output/bt_aggressive.json；agents/CENTER_REPORT_r1.md（引用其年化 92.9% 為標題數字後作廢）',
     '選股10 1＋選股／處置／0050 混合 5（挑出標題組合，選擇性質）',
     '處置股單腿 1（處置家族已有帳列，不確定是否同格）',
     '選股30＝bt_final_rule FINAL_R5 逐位同格，不重計；0050 為對照'),
    ('industry', 'INDUSTRY', 6, 101, 32, 'F15_STANDALONE_OTHER', '是（FINDINGS「5 項事前固定檢定」，無 PREREG 檔）', '',
     'agents/industry/（results_t1～t5.json、recheck_r1_0／r1_1.json、FINDINGS.md）',
     't1 營收循環 4 訊號×2 權重 8；t2 龍頭領先 60（價格 3 龍頭×3 規則×4 產業 36＋營收 3×2×4 24）；t3 領先落後 6 交易組態；t4 產業動能 9×2 18；t5 主策略產業遮罩 9',
     't1 上下 3 產業價差 4、t4 價差 9、t5 主策略重算 1 與 50/50 混合 3；recheck_r1_1 資料版本（剔除 9、補產業別 4、正交化 2）15',
     't2 ALWAYS_top20 對照 8 不計；t3 的 812 對×2 模型迴歸篩選屬模型內估計、不計（列待裁決）；IC 與置換檢定不計；t5 屬 F04（主表家族取多數）'),
    ('ml', 'ML', 4, 13, 39, 'F13_MULTIFACTOR', '否', '',
     'agents/ml/（results_price.json、recheck_r1_0／r1_1.json、FINDINGS.md）',
     'ridge、lgbm、lgbm_shallow、lgbm_top20、ens 5＋分數合成 4＋組合合成 4（重測補入 shallow 版）',
     '13 組態×（原面板開盤成交、修正面板收盤、修正面板開盤）3 種資料／成交版本＝39',
     'BASE_hi52、BASE_mom12_1 為對照；B 部分（基本面）未完成，無格'),
    ('seasonal_statarb', 'SEASONAL_STATARB', 4, 18, 31, 'F15_STANDALONE_OTHER', '是（各子題「事前固定」，無 PREREG 檔）', '',
     'agents/seasonal_statarb/（results.json、recheck_r1_0／r1_1.json、FINDINGS.md）',
     '同月季節性 3＋產業內反轉 4＋配對 3（主＋2 敏感度）＋農曆年擇時 2＋52 週高點月份濾網 3＋重測事後新濾網 3（Feb→0050、Feb→EW、FebDec→EW）',
     'Q5−Q1 價差 5、反轉 lag0 前視參考 1、0050 逐月 12＋7/8 月 1＋同池等權逐月 12（月份擇時篩選，未做成組合）',
     '成本壓力版、月份分段描述不計'),
    ('output/bt_final_rule', 'BT_FINAL_RULE', 4, 4, 3, 'F01_SURGE_SELECT', '否', '',
     'bt_final_rule.py；output/bt_final_rule.json',
     'FINAL_R5（加處置濾網）1＋敏感度 3（單月 yoy、52 週權重 0.33／0.67）',
     '核心／衛星 0050 混合 30／50／70% 3（描述，比照 S5 只入 N_upper）',
     ''),
    ('attention_disposal_mechanism', 'ATTENTION_DISPOSAL', 3, 10, 22, 'F10_DISPOSAL', '是（FINDINGS「事前固定規則」）', '',
     'agents/attention_disposal_mechanism/（results_A.json、results_B.json、FINDINGS.md）',
     '上市 B1、B2、B12 聯集、B4 持 5／10 日 5＋同 5 規則流動股版 5',
     'A 機制檢定 4 版（用到事後處置，前視）、B3 未被處置子集 6（事後條件）、上櫃 2025-09 起補充窗 10、R0 現行處置策略參考 2（處置家族已有帳列）',
     ''),
    ('etf_rebalance', 'ETF_REBALANCE', 2, 28, 36, 'F09_EVENT', '是（study.py 事前規則）', '',
     'agents/etf_rebalance/（results.json、robust_rows.csv、FINDINGS.md）',
     '4 檔 ETF×增／刪 8 組×交易規則 R1、R1b、R2 24＋R0（0056、臺灣50 增刪）4',
     '事件窗 CAR（pre20、截止→公告、公告→生效前、生效日、post20）36（含 pre20 前視窗）',
     'CAR50（對 0050）為基準變體、動能配對對照不計'),
    ('events', 'EVENTS', 2, 36, 34, 'F09_EVENT', '否（研究員中途停止）', '',
     'agents/events/（results.json、recheck_r1_0／r1_1.json、FINDINGS.md）',
     'IPO 日曆組合 6＋減資 4＋財報季交易 3＋除息日曆 10＋處置分組 10、流動股 1、出場時點 2',
     'IPO 事件分組 4、減資資料版本 2、除息未交易分組 6＋填息分組 4、處置 base 重現 1（處置家族已有帳列）、閒置 0050 版 11、重測去重疊／跌停延後／上櫃 6',
     'ev5 處置屬 F10，但本題為處置溢酬原始研究，分組與出場格未見於 O9／O13 等帳列，依較嚴原則入 N'),
    ('institutions', 'INSTITUTIONS', 2, 5, 18, 'F15_STANDALONE_OTHER', '是（bt_flows.py docstring「事前固定的檢定，全部報告」）', '',
     'agents/institutions/FINDINGS.md（只有文獻，無回測）；實際數字出自 bt_flows.py／output/bt_flows.json（inst_trust t1 0.77＝F1 t_Q5_Q1、inst_foreign t1 1.74＝F2 t_Q5_Q1）；bt_institution_horizons.py',
     'F1 投信五分位、F2 外資五分位、F3 前 300 投信比 30 檔、F4 R5＋投信、F5 R5 剔外資賣超 共 5',
     'F1、F2 的 Q5−Q1 價差 2、R5_same_window 重算 1、bt_institution_horizons 3 法人×5 時間尺度價差 15（D0 為前視）',
     'o5 來源標籤寫 institutions，但該資料夾無回測；依 t 值核對到 bt_flows'),
    ('short_term', 'SHORT_TERM', 2, 15, 22, 'F15_STANDALONE_OTHER', '是（results 內 description「事前固定」）', '',
     'agents/short_term/（results_r1.json、results_r2.json、results_recheck_r1_0／r1_1.json、FINDINGS.md）',
     'r1 隔夜／當沖／隔夜動能 Q5、Q1／次日當沖 Q1、Q5 共 6；r2 跳空 5 種×（當沖、持到次日收盤）9',
     '五分位表 Q2～Q4 3、跌停出場假設 naive／half 10、重測 exact／exact_half 6、盤中 −9% 停損 3',
     'r3_bigmove 未完成，無格；加總方式、拿掉大事件日屬同一組交易的診斷，不計'),
    ('technical', 'TECHNICAL', 2, 38, 13, 'F11_WEB_RULES', '是（「預設參數、事前固定」）', '',
     'agents/technical/（results.json、results_rules.json、results_composite.json、results_main_filter.json、recheck_r1_0／r1_1.json、FINDINGS.md）',
     '21 條經典規則＋探索合成 X1、X2 2＋主策略技術濾網 15',
     '主策略日頻重算 1、重測修正合成 B1～B5 5、超賣類進場價版本 3、存活者偏誤調整 4',
     '波動匹配現金混合 15 為對照，不計'),
    ('industry_revenue_long', 'INDUSTRY_REVENUE_LONG', 1, 12, 15, 'F04_SURGE_FILTER', '是（PREREG 寫入 results.json，無 sha）', '',
     'agents/industry_revenue_long/（results.json：PREREG、SELECT、VALIDATE、HOLDOUT、D_*）',
     'A 產業輪動 6＋B 主策略產業遮罩 3＋C 三腿 3',
     'D 上下游 4 對×h1～h3 IC 檢定 12（非組合，不確定）、粗分類資料版本 3',
     'MAIN_n30 為對照；滑價版本只換成本，不計'),
    ('insider_public', 'INSIDER_PUBLIC', 1, 10, 0, 'F09_EVENT', '否', '',
     'agents/insider_public/（results_tdcc.json、results_buyback.json、FINDINGS.md）',
     '集保大戶事件 3＋分組 2＋主策略交叉 2＋庫藏股持有 5／20／60 日 3',
     '—',
     '內部人申報、持股異動、質押三題無資料、未跑，0 格'),
    ('o_prepriced_growth', 'O_PREPRICED_GROWTH', 1, 24, 17, 'F15_STANDALONE_OTHER', '是（PREREG 2026-10-27T17:17:38Z）', '12017357a887893dcb9381b2fcfbdc3c1e1d3064ac8c3ecf90e38a85880f3f08',
     'agents/o_prepriced_growth/（iterations.json 24 版、explore.json、results.json、FINDINGS.md）',
     '3 營收訊號×4 區間×2 檔數 24 版（max-t 也用 24）',
     '探索期分組／子樣本 14、進場時點診斷 1、與主策略各半合成 2',
     '閘門未過，驗證期與保留期未開'),
    ('timing_daily', 'TIMING_DAILY', 1, 15, 15, 'F05_REGIME_OVERLAY', '是（PREREG 2026-10-27T04:59:35）', 'f601115ba5857667cbbb1b141d922ead3f554477a03be14a77144c0ba0dda6f5',
     'agents/timing_daily/（results.json：PREREG、results、POSTHOC_diagnostics）',
     '開關 S1～S5×對象 n30、n10、0050 共 15',
     't 日收盤成交理想版 15（PREREG 寫明只作敏感度）',
     '現金 1% 不計；LONG-TIMING（第 237 列）只計同 5 開關套在 V_BRIDGE 的 7 格，對象不同，不抵銷'),
    ('w12_dividend_month_premium', 'W12_DIVIDEND_MONTH_PREMIUM', 1, 10, 16, 'F11_WEB_RULES', '是（PREREG 寫入 results.json，無 sha）', '',
     'agents/w12_dividend_month_premium/results.json（main、annual_only、literal、official、exfix）',
     'main、annual_only 兩版×（全月份、6～9 月、其他月份、只做多現金、只做多閒置 0050）5＝10',
     '除息判定資料版本 literal、official、exfix 各 5 共 15、實際除息診斷（前視）1',
     ''),
    ('w12_ipo_secondary_listing_high', 'W12_IPO_SECONDARY', 1, 0, 0, 'F11_WEB_RULES', '否（未執行）', '',
     '無 agents/w12_ipo_secondary_listing_high/ 資料夾；只見於 agents/WEB_w12～w16_leftover.json 待辦清單；o5 註記「無 FINDINGS，記 0」',
     '—', '—',
     '實跑 0 格；第 284 列的 1 格下界依 N_upper 只增不減保留，不退回'),
    ('w12_turn_of_month_0050', 'W12_TURN_OF_MONTH_0050', 1, 7, 2, 'F07_INDEX_TIMING', '是（PREREG 2026-10-27T13:09:42，無 sha）', '',
     'agents/w12_turn_of_month_0050/results.json（S2S3_event 9 鍵）',
     '窗口 [-1,3]、[-1,2]、[-2,3]×標的 0050、股池 6＋加權指數 [-1,3] 1（比照 GOV-03 w12_pre_holiday 標的計入）',
     '股池隔日開盤成交 1、0050 剔除 2026-07 事件 1',
     '隨機對照、成本版不計'),
    ('w1_bias_reversion', 'W1_BIAS_REVERSION', 1, 48, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T04:22:55，無 sha）', '',
     'agents/w1_bias_reversion/results.json（results 48 組）', '3 乖離×2 觸發×2 濾網×4 出場＝48，全部報告', '—', ''),
    ('w1_granville_pullback_ma60', 'W1_GRANVILLE', 1, 12, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T04:17:01，無 sha）', '',
     'agents/w1_granville_pullback_ma60/results.json（results 12 組）', '4 均線／帶寬×3 出場＝12', '—', ''),
    ('w1_kd_high_passivation', 'W1_KD_HIGH_PASSIVATION', 1, 13, 3, 'F11_WEB_RULES', '是（PREREG 2026-10-27T04:56:53，無 sha）', '',
     'agents/w1_kd_high_passivation/results.json（results 13 組、truelow_check）', 'V1 N 3／5／10×出場 4＝12＋V2 1', '真實最低價版本重算 3（資料版本）', ''),
    ('w1_ma_squeeze_breakout', 'W1_MA_SQUEEZE', 1, 17, 1, 'F11_WEB_RULES', '是（PREREG 2026-10-27T04:45:56，無 sha）', '',
     'agents/w1_ma_squeeze_breakout/results.json（results 17 組）', '糾結 2×量 2×出場 4＝16＋糾結含當日敏感度 1', '訊號日收盤進場假想版 1（不可成交）', ''),
    ('w1_trust_first_buy_small', 'W1_TRUST_FIRST_BUY', 1, 5, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T04:24:21，無 sha）', '',
     'agents/w1_trust_first_buy_small/results.json（results 5 組）', 'FB_MCAP、FB_PROXY、FB_HOLD60、AD_MCAP、AD_PROXY 5', '—', ''),
    ('w1_tuyang_streak', 'W1_TUYANG_STREAK', 1, 7, 4, 'F11_WEB_RULES', '是（PREREG 2026-10-27T04:31:27，無 sha）', '',
     'agents/w1_tuyang_streak/results.json（results 6、CM、supplement_TWSE_TPEX）', '事件版 6＋月換股組合 CM 1', '上市＋上櫃 2025-12 起補充窗 4', 'CM 滑價版不計'),
    ('w3_volume_trough', 'W3_VOLUME_TROUGH', 1, 18, 3, 'F11_WEB_RULES', '是（PREREG 2026-10-27T12:42:04，無 sha）', '',
     'agents/w3_volume_trough/results.json（results 18 組、diagnostics_posthoc）', '版本 A／B×L 3×H 3＝18', '事後診斷：低點日開盤、低點日收盤（不可成交）、剔除跌停低點 3', '隨機安慰劑 2 為對照'),
    ('w4_bullish_engulfing_low', 'W4_BULLISH_ENGULFING', 1, 3, 2, 'F11_WEB_RULES', '是（PREREG 2026-10-27T06:08:25，無 sha）', '',
     'agents/w4_bullish_engulfing_low/results.json（results 5 組）', 'CONF、NOCONF、CONF_NOVOL 3', '空頭吞噬對照 BEAR_CONF、BEAR_NOCONF 2（賣出訊號對照，有報酬）', ''),
    ('w4_choke_volume_first_red', 'W4_CHOKE_VOLUME', 1, 4, 6, 'F11_WEB_RULES', '是（PREREG 2026-10-27T06:02:58，無 sha）', '',
     'agents/w4_choke_volume_first_red/results.json（results 4、diagnostics_posthoc）', 'CHOKE35、25、50、NH20 4', '事後診斷：低點先行、嚴格首紅、固定 5／10／20／40 日 6', ''),
    ('w4_chu_jiahong_strong_bar_ma5_exit', 'W4_CHU_STRONG_BAR', 1, 4, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T09:49:20，無 sha）', '',
     'agents/w4_chu_jiahong_strong_bar_ma5_exit/results.json（results 4 組）', 'PRIMARY、TP8、TP15、NOVOL 4', '—', ''),
    ('w4_climax_volume_black_exit', 'W4_CLIMAX_VOLUME_EXIT', 1, 18, 7, 'F11_WEB_RULES', '是（PREREG 2026-10-27T10:15:27，無 sha）', '',
     'agents/w4_climax_volume_black_exit/results.json（results 34 鍵）', 'n30：量 3×K 棒 2×閒置（現金、0050）2＝12＋n10 現金 6', '剔除 src3 1、2021 起營收資料版本 6', 'BASE 主策略、滑價 0.3%／壓力／毛報酬版只換成本，不計'),
    ('w4_dryup_volume_rebound', 'W4_DRYUP_VOLUME', 1, 5, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T06:12:49，無 sha）', '',
     'agents/w4_dryup_volume_rebound/results.json（results 5 組）', 'K40／50／60×H 共 5', '—', ''),
    ('w4_ma20_deduction_low', 'W4_MA20_DEDUCTION', 1, 12, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T05:43:39，無 sha）', '',
     'agents/w4_ma20_deduction_low/results.json（results 12 組）', 'K 2×濾網 2×出場 3＝12', '—', ''),
    ('w4_obv_leads_new_high', 'W4_OBV_LEADS', 1, 2, 4, 'F11_WEB_RULES', '是（PREREG 2026-10-27T06:03:05，無 sha）', '',
     'agents/w4_obv_leads_new_high/results.json（results 6 組）', 'MAIN、B 2', '固定 20 日診斷 2、頂背離／量價確認對照 2', ''),
    ('w4_tower_line_n3', 'W4_TOWER_LINE', 1, 11, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T10:08:23，無 sha）', '',
     'agents/w4_tower_line_n3/results.json（results 7、results_red_hold 4）', '事件版 7＋紅棒持有組合版 4', '—', ''),
    ('w4_vol_leads_price_vma_cross', 'W4_VOL_LEADS_PRICE', 1, 4, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T05:33:52，無 sha）', '',
     'agents/w4_vol_leads_price_vma_cross/results.json（results 4 組）', 'VL_H20、VL_H40、SYNC_H20、SYNC_H40 4', '—', ''),
    ('w4_vr_volume_ratio', 'W4_VR_VOLUME_RATIO', 1, 19, 5, 'F11_WEB_RULES', '是（PREREG 2026-10-27T06:12:43，無 sha）', '',
     'agents/w4_vr_volume_ratio/results.json（results 18、cross_section）', 'VR L 2×濾網 2×門檻 2×H 2＝16＋PSY 2＋橫斷面 Q1 判定格 1', '橫斷面 Q2～Q5 4、Q1−Q5 價差 1', ''),
    ('w4_w_bottom_neckline', 'W4_W_BOTTOM', 1, 4, 1, 'F11_WEB_RULES', '是（PREREG 2026-10-27T06:08:27，無 sha）', '',
     'agents/w4_w_bottom_neckline/results.json（results 4、diagnostics.lookahead）', 'VOL、NOVOL、RETEST、RETEST_NOVOL 4', '前視診斷 1', ''),
    ('w4_xiao_volume_dimple_attack', 'W4_XIAO_DIMPLE', 1, 5, 0, 'F11_WEB_RULES', '是（PREREG 2026-10-27T10:07:25，無 sha）', '',
     'agents/w4_xiao_volume_dimple_attack/results.json（results 5 組）', 'PRIMARY、ANCHOR_T、NO_A、HOLD20、NO_DIMPLE 5', '—', ''),
]


def table():
    out, nu = [], NU0
    for (src, tag, k, n, u, fam, pre, sha, ev, why_n, why_u, note) in S:
        cnt = n + u
        add = max(cnt, k) - k
        nu_prev, nu = nu, nu + add
        if n and u:
            belong = 'N＋N_upper'
        elif n:
            belong = 'N'
        elif u:
            belong = 'N_upper'
        else:
            belong = '無實跑（保留下界 1 於 N_upper）'
        out.append(dict(src=src, tag=tag, k=k, n=n, u=u, cnt=cnt, add=add, nu_prev=nu_prev, nu=nu, fam=fam, pre=pre, sha=sha,
                        ev=ev, why_n=why_n, why_u=why_u, note=note, belong=belong))
    return out


def check():
    t = table()
    assert len(t) == 39, len(t)
    assert sum(r['k'] for r in t) == 116
    assert len({r['src'] for r in t}) == 39
    assert sum(1 for r in t if r['src'].startswith('w')) == 22
    return t


def plan():
    t = check()
    dn = sum(r['n'] for r in t); du = sum(r['add'] for r in t)
    print(f'來源 {len(t)}；下界 {sum(r["k"] for r in t)}；計入 N {dn}；只入 N_upper {sum(r["u"] for r in t)}；實跑合計 {sum(r["cnt"] for r in t)}')
    print(f'N {N0:,}→{N0 + dn:,}；N_upper {NU0:,}→{NU0 + du:,}（增量 {du:,}＝實數 {sum(max(r["cnt"], r["k"]) for r in t):,}－下界 116）')
    for r in t:
        print(f'{r["src"]:40s} k={r["k"]:>2} N={r["n"]:>3} U={r["u"]:>3} 實跑={r["cnt"]:>3} ΔNU={r["add"]:>3} {r["belong"]} {r["fam"]}')


def write_csv(path=HERE / 'GOV04_RECON.csv'):
    t = check()
    cols = ['來源', '證據路徑', '實跑格數', '計入N', '只入N_upper', '第284列下界', 'N_upper增量', '建議歸屬', '已涵蓋情形', '家族', '事前登記', '理由']
    buf = io.StringIO(newline='')
    w = csv.writer(buf, lineterminator='\r\n')
    w.writerow(cols)
    for r in t:
        cov = '未涵蓋' if r['src'] != 'w12_ipo_secondary_listing_high' else '—（未執行）'
        if r['src'] in ('events', 'attention_disposal_mechanism', 'output/bt_aggressive', 'timing_daily', 'technical', 'output/bt_revenue_robust', 'institutions'):
            cov = '部分相關帳列存在，但格不同（見理由）；本來源格未涵蓋'
        why = f'計 N：{r["why_n"]}。只入 N_upper：{r["why_u"]}。' + (f'備註：{r["note"]}' if r['note'] else '')
        w.writerow([r['src'], r['ev'], r['cnt'], r['n'], r['u'], r['k'], r['add'], r['belong'], cov, r['fam'], r['pre'], why])
    Path(path).write_bytes(buf.getvalue().encode('utf8'))
    print(f'寫入 {path.name}：{len(t)} 列')


def rows():
    t = check()
    R = []
    for r in t:
        R.append(dict(
            題目代號=f'CORR-D022-{r["tag"]}', 日期=D, 家族=r['fam'], 家族名稱=FAM[r['fam']], 事前登記=r['pre'], PREREG_sha256=r['sha'],
            計入試驗數=r['n'], 實跑格數=r['cnt'],
            來源檔=f'{r["ev"]}；DECISIONS D-022（開 GOV-04）；governance/GOV04_RECON.csv、GOV04_RECON.txt',
            結論=(f'更正列：取代第 284 列（{ROW284}）對來源「{r["src"]}」所記下界 {r["k"]} 條（每條 1 格）；核實實跑 {r["cnt"]} 格，'
                 f'計入正式 N {r["n"]}（{r["why_n"]}），只入 N_upper {r["u"]}（{r["why_u"]}）' + (f'；{r["note"]}' if r['note'] else '')),
            MON稽核='否', 保存序列數估=0, 序列覆蓋='無（只有摘要統計；o5 以相似成員合成只作敏感度）', 序列檔='',
            對帳備註=(f'N +{r["n"]}；N_upper：{r["nu_prev"]:,}→{r["nu"]:,}（本來源計入 N_upper {max(r["cnt"], r["k"])}＝max(實數 {r["cnt"]}, 下界 {r["k"]})，'
                    f'扣第 284 列已計下界 {r["k"]}，增量 {r["add"]}）')))
    dn = sum(r['n'] for r in t); nu = t[-1]['nu']
    R.append(dict(
        題目代號='CORR-D022-O5_MISSING_CLOSE', 日期=D, 家族='—', 家族名稱='更正列（跨家族，結案）', 事前登記='不適用', PREREG_sha256='',
        計入試驗數=0, 實跑格數=0,
        來源檔='governance/GOV04_RECON.csv、GOV04_RECON.txt；DECISIONS D-022；MT_SPEC v1.2 2.7(b2)',
        結論=(f'更正列（結案）：第 284 列（{ROW284}）的 116 條下界已由本列之前 39 列（CORR-D022-*）逐來源以實數取代；'
             f'39 來源合計實跑 {sum(r["cnt"] for r in t)} 格，計入正式 N {dn}、只入 N_upper {sum(r["u"] for r in t)}；第 284 列不再代表待核下界；舊列一律不改'),
        MON稽核='否', 保存序列數估=0, 序列覆蓋='—', 序列檔='',
        對帳備註=(f'N +0（39 列合計 N {N0:,}→{N0 + dn:,}）；N_upper：{nu:,}→{nu:,}（39 列合計 {NU0:,}→{nu:,}；第 284 列 116 已在各列以「實數－下界」抵銷）')))
    return R, N0 + dn, nu


def append():
    last, _ = GR.last_row()
    if last['題目代號'] != ROW284 or last['序'] != '284':
        raise GR.RegistryError(f'帳尾不是第 284 列 {ROW284}（現為 {last["序"]} {last["題目代號"]}），拒絕追加')
    R, n_new, nu_new = rows()
    (head, nlines), seq, cum = GR.append_rows(R)
    if cum != n_new:
        raise GR.RegistryError(f'累計 N {cum} 與預期 {n_new} 不符')
    print(dict(appended=len(R), last_seq=seq, N=cum, N_upper=nu_new, chain_head=head, lines=nlines))


def freeze():
    v = GR.verify()
    lines = GR.raw_lines()
    full = hashlib.sha256(b''.join(lines)).hexdigest()
    import datetime
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    old = [s for s in (HERE / 'FREEZE.sha256').read_text(encoding='utf8').splitlines() if not (s.startswith('#') and 'GOV-04' in s and not s.startswith('# CHAIN '))]
    # 先確認既有非註解行全部仍相符（registry_chain.txt 除外，本次會改）
    for s in old:
        if s and not s.startswith('#'):
            h, f = s.split('  ', 1)
            if f != 'registry_chain.txt' and not f.startswith('GOV04_') and hashlib.sha256((HERE / f).read_bytes()).hexdigest() != h:
                raise SystemExit(f'FREEZE 既有行不符，拒絕更新：{f}')
    new_files = ['GOV04_append.py', 'GOV04_RECON.csv', 'GOV04_RECON.txt']
    out = []
    for s in old:
        if s.startswith('# CHAIN '):
            out.append(f'# PREFIX {full}  trial_registry.csv[行1-{len(lines)}]（GOV-04 追加第 285～{len(lines) - 1} 列後全檔；UTC {now}）')
            out.append(f'# CHAIN {v["chain_len"]} {v["head"]}  registry_chain.txt 最末鏈值（第 {v["chain_len"]} 行；GOV-04 更新）')
            continue
        if s and not s.startswith('#'):
            h, f = s.split('  ', 1)
            if f == 'registry_chain.txt':
                s = f'{hashlib.sha256((HERE / f).read_bytes()).hexdigest()}  {f}'
            if f in new_files:
                continue
        out.append(s)
    out.insert(1, f'# GOV-04 更新（D-022）：UTC {now}；追加第 285～{len(lines) - 1} 列，改 CHAIN 與 registry_chain.txt 行，新增 GOV04_* 三檔；其餘行沿用 GOV-03 定版。')
    for f in new_files:
        out.append(f'{hashlib.sha256((HERE / f).read_bytes()).hexdigest()}  {f}')
    (HERE / 'FREEZE.sha256').write_text('\n'.join(out) + '\n', encoding='utf8')
    print(f'FREEZE 更新：registry {len(lines)} 行，CHAIN {v["chain_len"]}，UTC {now}')


if __name__ == '__main__':
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'plan'
    try:
        {'plan': plan, 'csv': write_csv, 'append': append, 'freeze': freeze}[cmd]()
    except GR.RegistryError as e:
        print('拒絕：' + str(e), file=sys.stderr); sys.exit(2)
