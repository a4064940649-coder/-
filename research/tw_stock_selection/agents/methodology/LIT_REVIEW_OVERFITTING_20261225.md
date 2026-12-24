# 防過度擬合檢驗方法：文獻回顧與落差分析（2026-12-25）

方法論研究員（一次性工作），依 DECISIONS D-380。只做文獻查證與對照；沒有跑回測、沒有算任何報酬、沒有改既有檔案。
沒有開啟 live_tracking、o_forward_infra_live、mix05/forward、c4a/forward、任何前推淨值、xq_scripts/site/state、n04_regime_base 結果檔。
文中研究中心自己的數字全部抄自既有 FINDINGS（S52、S72、S75、S77、S147），不是本次算的。
書目只寫查得到的部分；查不到原文或搜尋結果互相矛盾的，標「需查證」，彙整在第六節。

## 一、結論（五行）

1. 主流的「多重測試校正」四件套（DSR、PBO、Reality Check、SPA）加上 Sharpe 打折、拔靴、滾動推進、交易打亂，研究中心都做過了；再換一種同類檢定（Romano-Wolf、假發現率、基金業的運氣實力拔靴），答案不會變，因為卡住的是同一件事：試了 6,547 次、只有一段歷史。
2. 最值得補的第一項：把 S72 的「隨機排名安慰劑」往前延伸到 2008～2018 與全期。它用的是每個月幾百檔股票的橫斷面，不是只靠一條淨值，能直接回答「2019 年以前營收排名有沒有選股力」。
3. 第二項：照學術文獻的原始定義（顧廣平 2010：未預期營收前 20% 減後 20%）原樣複製營收動能因子，分段看有無衰退。文獻說這個效應 1999～2020 一直在，研究中心卻是 2019 年後才明顯，兩邊對不上，要查清楚差在哪。這是回答「邏輯在哪裡」最直接的一項。
4. 第三項：用收縮估計（經驗貝氏）把「通過／不通過」改成「合理預期還剩多少」。DSR 在六千多次試驗下幾乎不可能過，再算一次沒有新資訊；收縮估計給的是可以拿來做決定的數字。
5. 全部做完也解決不了：歷史只有一段、制度會變、效應被更多人知道後會變弱。真正的新證據只有登記後的前推（GOV07c）。補做的檢驗本身也是多重檢定，所以每一項都要事前寫死、只做一次、結果不論好壞都留檔。

## 二、對照表

「做了沒」的檔案位置相對於 research/tw_stock_selection/。價值欄的「高、中、低」是指「補做能不能帶來新資訊」，不是方法本身好不好。

| 編號 | 方法 | 出處（連結見表後） | 研究中心做了沒（位置） | 補做價值與理由 | 資料與運算需求 | 會不會增加試驗次數 |
|---|---|---|---|---|---|---|
| 1 | Deflated Sharpe Ratio | Bailey 與 López de Prado 2014，Journal of Portfolio Management 40(5) [L1] | 已做。governance/MULTIPLE_TESTING_SPEC.txt 第二節、mtlib.dsr；agents/s52_snooping_adjusted_significance | 不需補。門檻由試驗數決定，重算不會變 | 無 | 否 |
| 2 | Probabilistic Sharpe Ratio | Bailey 與 López de Prado 2012，Journal of Risk 15(2) [L2] | 已做。mtlib.psr；governance/GOV07b_CONFIRMATORY_PROPOSAL.md 以 PSR 的 z 當判定量 | 不需補 | 無 | 否 |
| 3 | 最小回測長度與最短績效紀錄長度 | Bailey、Borwein、López de Prado、Zhu 2014，Notices of the AMS [L3]；最短紀錄長度見 [L2] | 部分。全倉庫找不到最小回測長度；governance/GOV07a_REACHABILITY_TABLE.txt 做了前推可達性，性質接近最短紀錄長度 | 中。純公式、幾乎零成本，能用一句話告訴產品擁有者「這麼多次試驗需要幾年資料才撐得住」 | 只要試驗數、年數、Sharpe | 否 |
| 4 | 回測過度擬合機率與組合式對稱交叉驗證 | Bailey、Borwein、López de Prado、Zhu 2017，Journal of Computational Finance 20(4) [L4] | 已做。MULTIPLE_TESTING_SPEC.txt 第三節、mtlib.pbo_cscv；agents/r2008_redo/PREREG.txt 第七節 | 不需補 | 無 | 否 |
| 5 | Reality Check | White 2000，Econometrica 68(5) [L5] | 已做。MULTIPLE_TESTING_SPEC.txt 第四節、mtlib.reality_check | 不需補 | 無 | 否 |
| 6 | SPA 檢定 | Hansen 2005，Journal of Business and Economic Statistics 23(4) [L6] | 已做。mtlib.spa；S52；agents/o_main_spa_breaks | 不需補 | 無 | 否 |
| 7 | Romano-Wolf 逐步多重檢定 | Romano 與 Wolf 2005，Econometrica 73(4) [L7] | 未做成主檢定。S52 文獻欄有引用；agents/integrate_o6、o_v7_listing_exec_engine 的程式有提到 | 低。它的第一步等同 Reality Check；最佳一格都沒被拒絕時，逐步法一格也不會多拒絕 | 既有族群序列即可 | 否 |
| 8 | Model Confidence Set | Hansen、Lunde、Nason 2011，Econometrica 79(2) [L8] | 未做（全倉庫無此詞） | 中。可正式回答「36 格或 45 格裡哪些格在統計上分不出高下」，把 S147「挑最佳格沒有可重複性」寫成有信賴水準的說法 | agents/r2008_redo/series、agents/s147_wfa_mc/out 的各格序列；拔靴約數分鐘 | 否（只用已入帳的格） |
| 9 | 因子 t 值門檻 3.0 | Harvey、Liu、Zhu 2016，Review of Financial Studies 29(1) [L9] | 已做到判讀層。S52 報了 t（iid 2.43、Newey-West 2.91），都低於 3 | 不需補。直接對照即可 | 無 | 否 |
| 10 | Sharpe 打折（haircut） | Harvey 與 Liu 2015，Journal of Portfolio Management 秋季號 [L10] | 已做。S52（當時試驗數 3,006；BHY 打折 95.7%）、agents/r52_replicate_s52 | 低。試驗數現在是 6,547，重算只會更嚴 | 無 | 否 |
| 11 | 發表後報酬衰退 | McLean 與 Pontiff 2016，Journal of Finance 71(1) [L11] | 部分。agents/o_shrink_core_satellite 用過衰退情境；R2008 切開發窗與保留窗是同一精神 | 高（併入第 28 項一起做）。目前沒有對「營收動能在台灣有沒有隨時間變弱」的直接檢定 | 見第 28 項 | 見第 28 項 |
| 12 | 組合式清洗交叉驗證、清洗與禁運期 | López de Prado 2018，Advances in Financial Machine Learning 第 7、12 章 [L12] | 未做（全倉庫無 purge、embargo、CPCV） | 中偏低。它是為機器學習模型設計的；本策略是少數參數的規則。能補的是：把滾動推進的「一條路徑」換成多條樣本外路徑的分布；52 週高點等回看窗確實需要清洗 | 36 格日序列；切塊重組，運算小 | 否（不新增格）；若要重跑引擎做清洗則另議 |
| 13 | 假發現率控制 | Benjamini 與 Hochberg 1995，JRSS B [L13]；Storey 2002，JRSS B 64(3) [L14] | 部分。S52 做了 Benjamini-Yekutieli 版；Storey 的 q 值與「真虛無比例」未做 | 低。假發現率回答的是「一批裡有幾成是假的」，本題是「這一條是不是真的」；族群高度相關也不合獨立假設 | 既有族群 p 值 | 否 |
| 14 | 用假發現率估「有實力的比例」 | Barras、Scaillet、Wermers 2010，Journal of Finance 65(1) [L15] | 未做 | 低。同上；後續文獻指出此法偏保守 | 既有族群 | 否 |
| 15 | 蒙地卡羅置換檢定、隨機排名安慰劑 | Aronson 2006，Evidence-Based Technical Analysis 第 8 章（轉述 Masters 的置換法）[L16] | 部分。agents/s72_surge_placebo：2019 年起、300 次隨機排名，單尾 p 0.0033；2008～2018 與全期未做 | 高。見第三節甲 | 需重跑引擎（S72 的做法延伸）；300～1,000 次 | 依 MULTIPLE_TESTING_SPEC 2.7(e) 置換屬純統計、不計；須治理組核定，循 S72 前例 |
| 16 | 交易順序打亂、隨機抽掉交易 | 業界慣用做法，無單一公認原始論文（需查證）；見 [L16] 同書 | 已做。agents/s147_wfa_mc（區塊打亂、抽掉 10% 交易） | 不需補 | 無 | 否 |
| 17 | 隨機進場基準 | 同上，無單一公認出處（需查證） | 已做於他題。agents/s136_event_sleeve/PREREG.txt、o_capmatched_selection；SURGE 本身由第 15 項涵蓋 | 併入第 15 項 | 同第 15 項 | 同第 15 項 |
| 18 | 貝氏與收縮估計 | Harvey 與 Liu 2018，Review of Financial Studies 31(7) [L17]；Jensen、Kelly、Pedersen 2023，Journal of Finance 78(5) [L18]；Chen 與 Zimmermann 2020，Review of Asset Pricing Studies 10(2) [L19] | 未做 | 高。見第三節丙。注意：沒有一篇「對單一策略 Sharpe 做貝氏收縮」的公認標準論文，以上三篇是最接近的 | 既有族群序列（S52 用的 2,410 條）；運算小 | 否 |
| 19 | Sharpe 差的穩健檢定 | Ledoit 與 Wolf 2008，Journal of Empirical Finance 15 [L20] | 已做。r2008_redo/PREREG.txt 5.1(2)；BENCH-01 的 W1 | 不需補 | 無 | 否 |
| 20 | 平穩拔靴與區塊長度 | Politis 與 Romano 1994 等（書目見 MULTIPLE_TESTING_SPEC.txt 參考文獻；本次未另查） | 已做。mtlib.stationary_bootstrap_indices | 不需補 | 無 | 否 |
| 21 | 橫斷面拔靴分離運氣與實力 | Fama 與 French 2010，Journal of Finance 65(5)；Kosowski、Timmermann、Wermers、White 2006，Journal of Finance [L21] | 未做 | 低。對象是「一群基金」，套到策略族群就等同 Reality Check 與 SPA | 既有族群 | 否 |
| 22 | 兼顧漏判的雙重拔靴（檢定力） | Harvey 與 Liu 2020，Journal of Finance 75(5) [L22] | 部分。GOV07 系列的可達性表做了前推的檢定力；回測端沒做 | 中。能回答「現有檢定在這種樣本長度下，真有實力時抓得到的機率多少」，避免把「沒過」讀成「沒效」 | 既有族群；雙重拔靴運算中等 | 否 |
| 23 | 更嚴的 t 門檻（3.4～3.8） | Chordia、Goyal、Saretto 2020，Review of Financial Studies 33(5) [L23]；Hou、Xue、Zhang 2020，同卷期 [L24] | 未做（只是判讀門檻） | 低。現有 t 連 3.0 都沒過，門檻再高不改結論 | 無 | 否 |
| 24 | 回測作業守則清單 | Arnott、Harvey、Markowitz 2019，Journal of Financial Data Science 1(1) [L25] | 部分。事前登記、試驗帳本、獨立重現已涵蓋多數條目；沒有逐條對照表 | 低。可花半天做一張逐條對照，當對外說明用 | 無 | 否 |
| 25 | 交易成本後是否還在 | Novy-Marx 與 Velikov 2016，Review of Financial Studies 29(1) [L26] | 已做。成本加倍、滑價情境（r2008_redo/PREREG.txt 第七節）；agents/long_s42 執行打折 | 不需補 | 無 | 否 |
| 26 | 往樣本以前的年代檢驗 | Linnainmaa 與 Roberts，Review of Financial Studies（卷期需查證）[L27] | 進行中。R2008 的 P 段（2008 年以前）；agents/s77_rule_from_early_period | 不需另補，等 R2008 | 無 | 已在帳 |
| 27 | 動能崩盤與波動縮放 | Daniel 與 Moskowitz 2016，Journal of Financial Economics 122(2) [L28]；Barroso 與 Santa-Clara 2015，同刊 116(1) [L29] | 部分。agents/n07_bear_contra、n07b_bear_contra_cap 的事前登記引用；agents/momentum_family | 中。本策略含 52 週高點（動能成分），文獻指出動能在「大跌後急彈」時崩盤且部分可預測；值得事前寫死一個條件檢定，不是新策略 | 既有淨值與大盤序列 | 只做描述檢定則否；若變成新規則則要計 |
| 28 | 照文獻原始定義複製營收動能因子 | 顧廣平 2010，管理學報 27(3) [T1]；黃翊閎 2021 臺大碩論 [T2] | 未找到原樣複製。agents/w3_revenue_sue 是只做多、自訂模型的版本，不是文獻的前 20% 減後 20% | 高。見第三節乙 | 月營收與股價面板（已有）；1～3 格 | 會。每一格都要入帳（定義照文獻、不調參） |

小計（共 28 項）：已做 11 項（1、2、4、5、6、9、10、16、19、20、25）；部分做或進行中 9 項（3、11、13、15、17、22、24、26、27）；未做 8 項（7、8、12、14、18、21、23、28）。
建議補做：高 3 項（第 15 項延伸、第 28 項併第 11 項、第 18 項）；中 5 項（3、8、12、22、27）；其餘為低或不需補。

### 出處連結

方法類
- [L1] https://papers.ssrn.com/abstract=2460551 （DOI 10.3905/jpm.2014.40.5.094）
- [L2] https://www.risk.net/journal-risk/2223785/sharpe-ratio-efficient-frontier
- [L3] https://carmamaths.org/jon/backtest.pdf （預印本；刊於 Notices of the AMS 2014 年 5 月號）
- [L4] https://www.risk.net/journal-of-computational-finance/2471206/the-probability-of-backtest-overfitting ；https://papers.ssrn.com/abstract=2326253
- [L5] https://www.econometricsociety.org/publications/econometrica/2000/09/01/reality-check-data-snooping
- [L6] DOI 10.1198/073500105000000063；工作論文版 https://economics.brown.edu/sites/g/files/dprerj726/files/papers/2003-9_paper.pdf （只讀到摘要層級）
- [L7] https://econpapers.repec.org/RePEc:ecm:emetrp:v:73:y:2005:i:4:p:1237-1282
- [L8] https://www.econometricsociety.org/publications/econometrica/2011/03/01/model-confidence-set
- [L9] https://www.nber.org/papers/w20592 ；https://econpapers.repec.org/RePEc:oup:rfinst:v:29:y:2016:i:1:p:5-68.
- [L10] https://people.duke.edu/~charvey/Research/Published_Papers/P120_Backtesting.PDF
- [L11] https://econpapers.repec.org/RePEc:bla:jfinan:v:71:y:2016:i:1:p:5-32
- [L12] https://www.oreilly.com/library/view/advances-in-financial/9781119482086/c12.xhtml （付費書，只讀到目錄）；次級說明 https://en.wikipedia.org/wiki/Purged_cross-validation
- [L13] 次級來源 https://www.stat.cmu.edu/~ryantibs/journalclub/benjamini_2010.pdf （作者回顧文；原文卷期頁碼需查證）
- [L14] https://academic.oup.com/jrsssb/article/64/3/479/7098513
- [L15] https://econpapers.repec.org/RePEc:bla:jfinan:v:65:y:2010:i:1:p:179-216
- [L16] https://www.oreilly.com/library/view/evidence-based-technical-analysis/9780470008744/xhtml/Chapter08.html
- [L17] https://econpapers.repec.org/RePEc:oup:rfinst:v:31:y:2018:i:7:p:2499-2552.
- [L18] https://www.nber.org/papers/w28432 ；https://research.cbs.dk/da/publications/is-there-a-replication-crisis-in-finance-4/
- [L19] https://ideas.repec.org/a/oup/rasset/v10y2020i2p249-289..html ；https://www.federalreserve.gov/econres/feds/publication-bias-and-the-cross-section-of-stock-returns.htm
- [L20] https://uzh.ch/cmsssl/econ/dam/jcr:ffffffff-935a-b0d6-0000-00007214c2bc/jef_2008pdf.pdf
- [L21] https://mba.tuck.dartmouth.edu/bespeneckbo/default/AFA611-Eckbo%20web%20site/AFA611-S8C-FamaFrench-LuckvSkill-JF10.pdf ；兩法比較 https://people.duke.edu/~charvey/Research/Published_Papers/P151_Luck_versus_skill.pdf
- [L22] https://econpapers.repec.org/RePEc:bla:jfinan:v:75:y:2020:i:5:p:2503-2553 ；https://arxiv.org/abs/2006.04269
- [L23] https://econpapers.repec.org/RePEc:oup:rfinst:v:33:y:2020:i:5:p:2134-2179.
- [L24] https://www.nber.org/papers/w23394
- [L25] https://people.duke.edu/~charvey/Research/Published_Papers/P138_A_backtesting_protocol.pdf
- [L26] https://www.nber.org/papers/w20721
- [L27] https://www.nber.org/papers/w22894.pdf
- [L28] https://www.nber.org/papers/w20439
- [L29] https://econpapers.repec.org/RePEc:eee:jfinec:v:116:y:2015:i:1:p:111-120

台灣月營收與盈餘漂移類（第五節用）
- [T1] 顧廣平 2010〈營收動能策略〉，管理學報 27(3)，267-289。https://teacher.tku.edu.tw/StfFdDtl.aspx?tid=294184 （只讀到摘要轉述）
- [T2] 黃翊閎 2021〈台股營收動能策略之風險模型驗證〉，臺灣大學財務金融學系碩士論文，DOI 10.6342/NTU202101117。https://tdr.lib.ntu.edu.tw/bitstream/123456789/80182/1/U0001-2406202100023100.pdf （已讀摘要、表 4-6、表 4-7、結論）
- [T3] 顧廣平 2017〈月營收宣告與行為偏誤〉，中山管理評論 25(1)，63-100，DOI 10.6160/2017.03.02。https://mgtr.cm.nsysu.edu.tw/Upload/Journal/131/M5a1e65b99ea1c/131_M5a1e65b99ea1c_Full.pdf （已讀摘要與緒論）
- [T4] Lai、Tsai、Lin、Lin〈Trading on Record-Breaking Monthly Revenue Announcements〉。https://papers.ssrn.com/sol3/papers.cfm?abstract_id=5345252 ；期刊版 https://www.sciencedirect.com/science/article/abs/pii/S154461232600440X （兩頁都擋自動讀取，只有搜尋摘錄）
- [T5] 〈Market reaction to monthly revenue momentum〉。https://link.springer.com/article/10.1007/s11156-025-01434-0 （讀取失敗，只有搜尋摘錄；作者與卷期需查證）
- [T6] Fu 與 Chen〈Investor sentiment and revenue surprises: The Taiwanese experience〉，EFMA 2013 年會論文。https://www.efmaefm.org/0EFMAMEETINGS/EFMA%20ANNUAL%20MEETINGS/2013-Reading/papers/EFMA2013_Submission_Fu_Chen_15May2013.pdf （讀取失敗，只有搜尋摘錄）
- [T7] Jegadeesh 與 Livnat 2006〈Revenue surprises and stock returns〉，Journal of Accounting and Economics 41，147-171。https://ideas.repec.org/a/eee/jaecon/v41y2006i1-2p147-171.html ；工作論文 https://pages.stern.nyu.edu/~jlivnat/JAE%20submission.pdf
- [T8] Bernard 與 Thomas 1989，Journal of Accounting Research 27（增刊），1-36。https://econpapers.repec.org/RePEc:bla:joares:v:27:y:1989:i::p:1-36
- [T9] 證券交易法第 36 條第 1 項第 3 款（每月十日以前公告並申報上月份營運情形）。總統府公報 https://www.president.gov.tw/PORTALS/0/BULLETINS/PAPER/PDF/7011-4.PDF ；現行條文請以全國法規資料庫為準

## 三、三個「高」價值項目的做法草案

共同規定：每一項另寫 PREREG 並存雜湊，寫完才寫程式；只跑一次；結果不論方向都存檔並寫進 FINDINGS；不得因結果改定義重跑。

### 甲、分段置換檢定：2019 年以前，營收排名有沒有選股力（延伸 S72）

- 要回答的問題：現行贏 0050 的幅度集中在 2019 年以後。這有兩種可能：（一）排名訊號早期就沒用；（二）排名一直有用，只是早期「殼」（季線、動能、集中持股、底倉）整體不賺。S72 只檢了 2019 年以後。
- 虛無假設：在 2008～2018（以及全期），把營收驚奇排名換成隨機排名、其餘規則完全不動，年化報酬的分布與現行無異；也就是排名沒有選股力。
- 檢定統計量：現行規則該期間年化報酬，減去隨機排名各次的年化報酬；p＝（隨機排名中不低於現行的次數＋1）÷（次數＋1），單尾。另報現行減隨機中位數的差。
- 用哪些序列：現行規則的連續帳戶（agents/s75_continuous_2008_2026 的口徑，V_BRIDGE 與 V_MASK 都報）；安慰劑沿用 agents/s72_surge_placebo 的產生方式。
- 事前寫死：
  - 期間切法：2008-01～2018-12、2019-01～2026-10、全期三段；主判定段是 2008～2018（與 R2008 的開發窗一致，不另挑切點）。
  - 隨機次數（建議 1,000）、亂數種子、隨機排名在哪一層洗（每個換股日、在通過其餘過濾的股池內洗），照 S72 原定義不改。
  - 判定線：p 小於 0.05 寫「2019 年以前排名有選股力」；否則寫「分不出來」。差距門檻沿用 S72 的 5 個百分點。
  - 2013-02～2016-01 的 IFRS 斷點處理方式（照 S75 兩種口徑並列）。
- 能回答：在固定殼的條件下，訊號本身早期是否有效。因為用到橫斷面，檢定力比單看一條淨值高得多。
- 不能回答：殼是不是過度擬合（殼是事後選的，安慰劑對它條件化）；也不能把六千多次試驗的選擇偏誤洗掉。通過只代表「排名不是擺設」，不代表整套規則未來會贏 0050。
- 試驗次數：置換屬統計步驟，建議不計；由治理組依 MULTIPLE_TESTING_SPEC 2.7(e) 與 S72 前例核定。

### 乙、照文獻定義原樣複製營收動能因子，並檢定有無隨時間變弱（合併 McLean 與 Pontiff 的做法）

- 要回答的問題：學術文獻說台灣營收動能 1999～2020 都在、發表後沒有明顯下降（見第五節）；研究中心的結果是 2019 年以前很弱。差別來自市場，還是來自研究中心自己加的規則（只做多、集中 4～10 檔、52 週高點、底倉、換股日）？
- 虛無假設：
  - H0a：文獻定義的因子（前 20% 減後 20%、每月換、等權）在 2008～2026 平均月報酬不大於 0。
  - H0b：該因子在 2019 年以後的平均月報酬，與 2008～2018 沒有差別（衰退或增強都算拒絕，雙尾）。
  - H0c：只做多的那一半（前 20% 減市場）在 2008～2018 平均月超額不大於 0。這一條最接近本策略實際能做的事。
- 檢定統計量：月報酬平均的 Newey-West t（落後期數事前寫死）；H0b 用加上期間虛擬變數的迴歸係數（McLean 與 Pontiff 的寫法：樣本內、樣本外、發表後）。門檻用 t 大於 3.0（Harvey、Liu、Zhu 的建議），同時報 2.0 供對照。
- 用哪些序列：月營收與股價面板（既有）；因子定義逐字照 [T1] 與 [T2]：未預期營收＝本期營收減去年同期，再減過去 24 個月該變動的平均，除以其標準差；單月營收版為主。
- 事前寫死：
  - 定義照文獻，一個參數都不調；只做一個主版本，另加「扣成本」「公告期限後才進場（每月 10 日後第一個交易日）」兩個必要的可交易性版本，共最多 3 格。
  - 分段點：2008-06（顧廣平樣本結束）、2010-06（發表）、2018-12（R2008 開發窗結束），都是外生日期。
  - 存活者偏誤處理方式照 agents/s_surv_bias 現行結論，不另發明。
- 能回答：效應是市場本來就有、還是研究中心規則造出來的；多空版與只做多版差多少；有沒有變弱。也給第三節丙一個不靠自家搜尋的先驗值。
- 不能回答：現行規則該不該改（這不是選規則的實驗，結果不得用來換規則）；空方那一半在台灣實務上放不放得出去。
- 試驗次數：會增加，最多 3 格，全數入帳。

### 丙、收縮估計：把「過不過」改成「合理預期還剩多少」

- 要回答的問題：全期對 0050 年化超額約 9 個百分點（23.50% 對 14.54%）。考慮到這是六千多次裡挑出來的，合理的事前預期該打幾折？
- 模型（兩種並列，事前寫死）：
  - 經驗貝氏常態收縮：把族群裡每條試驗的超額資訊比率看成「真值加雜訊」；真值的分布由族群估（平均、變異數），每條的後驗平均＝族群平均＋收縮係數×（觀察值減族群平均）。這是 Harvey 與 Liu 2018、Jensen 等 2023、Chen 與 Zimmermann 2020 共通的骨架。
  - 加上選擇修正：現行格是事後挑的最大值附近，後驗要對「被選中」條件化（Chen 與 Zimmermann 的發表偏誤修正即此意）。
- 虛無假設與統計量：這不是顯著性檢定。輸出是現行規則超額資訊比率的後驗平均與 90% 區間，以及「後驗大於 0 的機率」。
- 用哪些序列：S52 用過的廣族群（agents/o_main_spa_breaks/data/family_excess.parquet，2,410 條）與近親族群（S45～S48 的 97 格）；R2008 的 36 格。只讀既有序列。
- 事前寫死：
  - 族群取哪一個當主口徑（建議廣族群；近親族群並列），不得看了結果再選。
  - 頻率（月）、評估窗（全期與 2019 起）、雜訊變異的估法（用 Newey-West 標準誤）。
  - 另列一個「文獻先驗」版本：先驗平均取第三節乙的只做多因子結果；乙沒做完就不列。
  - 高度相關的處理：族群成員不獨立，收縮係數會偏；並列「有效試驗數」版本（mtlib.effective_n）。
- 能回答：給產品擁有者一個「打折後預期」的數字與區間，可與 S46「用家族中位數約 40% 當參考預期」互相對照。
- 不能回答：未來是否持續；模型假設（常態、同分布）錯的時候區間會太窄。
- 試驗次數：不增加。

### 中價值項目的一句話做法

- 第 3 項（最小回測長度）：代入試驗數 6,547 與 12,401、全期約 18.8 年，算出「要撐住這麼多次試驗所需年數」；公式以原文為準（本次搜尋到的公式摘錄有亂碼，需查證）。
- 第 8 項（Model Confidence Set）：對 R2008 的 36 格與 S147 的 45 格，以對基準的超額為損失，信賴水準 90% 與 75% 事前寫死，報「留在集合裡的格數」。
- 第 12 項（組合式清洗交叉驗證）：把 2008～2026 切成 N 塊、每次留 k 塊當測試，清洗長度取最長回看窗（52 週）加持有期，報樣本外 Sharpe 的分布而不是單一數字。
- 第 22 項（檢定力）：在族群裡植入已知大小的超額，重跑 SPA，報「真有每年 5、10 個百分點超額時被偵測到的機率」。
- 第 27 項（動能崩盤條件）：事前寫死「大盤過去 24 個月為負且當月反彈」的定義（照 Daniel 與 Moskowitz），只描述本策略在這些月份的超額，不設新規則。

## 四、反面觀點：全部做完仍解決不了的事

- 歷史只有一段。2008～2026 包含一次金融海嘯、一次 2020～2021 的資金行情與航運、一次 AI 行情。任何再抽樣（拔靴、置換、交叉驗證）都只是把同一段歷史重新排列，造不出沒發生過的環境。
- 試驗次數是不可逆的。6,547 次已經發生，DSR 與 SPA 的門檻只會更高。新檢驗不能把舊的選擇偏誤洗掉，只能換個角度描述。
- 制度會變。2013 年 IFRS 上路改了營收口徑；公告期限、漲跌幅（2015 年放寬到 10%）、當沖降稅、處置制度都動過。跨制度的平均數，分母裡混了不同的遊戲。
- 效應被知道後會變弱。McLean 與 Pontiff 的美國證據是發表後平均少 58%，其中約 26% 可歸給統計偏誤。台灣月營收現在是券商軟體與量化平台的標準功能，擁擠程度沒有公開資料可量。
- 規模與流動性。集中 4～10 檔的小型股策略，資金放大後成本曲線不是線性的；回測的成本加倍情境不等於實際衝擊。
- 再多做檢驗本身就是多重檢定。若做 10 種檢驗、挑過的那幾種來講，等於又做了一次選擇。對策：
  - 補做清單由總監一次裁定並登記；每一項事前寫明「什麼結果算支持、什麼算不支持」。
  - 全部結果（含不利的）都進同一份 FINDINGS；不得只報通過的。
  - 既有四方法「任一不過即不得宣稱校正後有效」（MULTIPLE_TESTING_SPEC P3）不因新檢驗而放寬。新檢驗只增加描述，不增加通過的途徑。
- 可檢定性的極限。即使真有每年 10 個百分點的超額、追蹤誤差 15～20%，要用新的獨立資料達到 t 大於 2 也需要大約 9～16 年。這不是方法問題，是算術。所以誠實的結論形式是「預期值與區間」，不是「已證實」。
- 方法本身也有爭議。PBO 與 DSR 的作者群高度重疊，學界並非全無異議；Jensen 等 2023 就主張「多數因子其實可複製」，與 Harvey 等的悲觀結論相反。引用任何一派都要知道另一派存在。

## 五、月營收效應的文獻摘要

只列查到原文或摘要的研究；每條註明讀到哪一層。

制度
- 證券交易法第 36 條規定公開發行公司每月 10 日以前公告並申報上月份營運情形 [T9]。顧廣平 2017 指出這是台灣特有的制度，頻率與時效遠高於季報 [T3]。
- 注意事件日：搜尋到的文獻回顧指出，過去不少研究直接把每月 10 日當事件日，但那是法定期限，不是各公司實際公告日（出處為搜尋摘錄，指向 [T3] 同一篇，需查證原文段落）。

台灣的實證
- 顧廣平 2010 [T1]（只讀摘要轉述）：用未預期營收做多空組合，持有 1～12 個月有顯著正報酬；控制產業、規模、未預期盈餘、風險後仍在；持有 25～36 個月出現顯著負的累積報酬（長期反轉），作者解讀為行為偏誤。
- 黃翊閎 2021 [T2]（已讀摘要與表）：1999-02～2020-12、263 個月，前 20% 減後 20%、每月第一個交易日換股。
  - 多空組合平均月報酬（單月營收版）：1999-02～2008-06 為 1.795%；2008-07～2020-12 為 1.348%；全期 1.540%。近 12 個月累計營收版全期 0.734%。
  - 月勝率（單月版）：前段 78%、後段 84%。
  - 作者結論：顧廣平 2010 樣本期間以外、以及發表以後，報酬沒有顯著下降；樣本外的夏普比率還略高。但「維持正報酬的月數」近年縮短，也就是效期變短。
  - Q 因子與五因子模型只能解釋一部分。
  - 限制：碩士論文、未經期刊審查；表中數字是多空、未見扣交易成本的版本；空方能否放空未處理。
- 顧廣平 2017 [T3]（已讀摘要）：連續好消息之後的平均報酬顯著低於連續壞消息之後，也就是對「連續」的營收消息有過度反應與反轉；同時確認未預期營收有資訊內涵。對本策略的提醒：把「連續幾個月成長」當加分條件，文獻方向是相反的。
- Lai 等〈Trading on Record-Breaking Monthly Revenue Announcements〉[T4]（只有搜尋摘錄）：營收創新高公告後，隔日開盤有過度反應（放空隔日開盤有短線異常報酬，公告前已漲一段的更明顯）；公告日收盤買進持有約 20 個交易日或一個月，扣交易成本後仍為顯著正報酬。
- 〈Market reaction to monthly revenue momentum〉[T5]（只有搜尋摘錄）：用年增率衡量，股價對月營收資訊的反應獨立於季營收公告。
- Fu 與 Chen 2013 [T6]（只有搜尋摘錄）：引用顧廣平 2010 的公告後漂移，討論其與投資人情緒的關係；用月持有期，抓不到公告後頭幾天。

美國的對照
- Jegadeesh 與 Livnat 2006 [T7]（讀到工作論文摘要）：盈餘公告日的股價反應與當期及過去的營收驚奇顯著相關；營收驚奇大的股票在公告後仍有顯著異常報酬。效應大小未讀到原表，需查證。
- Bernard 與 Thomas 1989 [T8]：盈餘公告後漂移的經典研究，問題意識是「延遲反應還是風險溢酬」。漂移最早由 Ball 與 Brown 1968 指出（本次只從次級來源確認，書目需查證）。

是否衰退、成本後是否還在
- 台灣：就查到的範圍，到 2020 年沒有顯著衰退的證據，但效期變短 [T2]；創新高事件扣成本後仍為正 [T4，摘錄層級]。2021 年以後沒有查到經審查的研究。
- 美國整體因子：發表後平均少 58% [L11]；但「完全消失」的假說被拒絕。

與本策略結果是否相符
- 相符的部分：
  - 效應存在且方向一致：研究中心 S72 的安慰劑顯示 2019 年起超額幾乎全部來自營收排名。
  - 效期短：文獻說近年效期縮短；本策略每月換股，與此一致。
  - 公告後隔日有過度反應 [T4]：與研究中心對進場時點（公告期限後再進場）的謹慎一致。
- 不相符、需要解釋的部分：
  - 文獻的多空報酬在 1999～2008 最強（每月約 1.8%），2008～2020 仍有約 1.35%。研究中心的連續帳戶卻是 2008～2018 對 0050 只小贏且不顯著、2019 年後才大贏（S75）。兩邊時間型態相反。
  - 可能原因（都還沒檢定，不得當結論）：文獻是多空，一半報酬可能來自放不出去的空方；文獻是幾百檔等權，本策略只持 4～10 檔；文獻多半未扣成本與漲停買不到；文獻每月第一個交易日換股，資訊時點與本策略不同；本策略另加 52 週高點與趨勢過濾，早期這個殼不賺。
  - 這正是第三節乙要查的事。在查清楚之前，不宜用「文獻支持」來替 2019 年後的高報酬背書：文獻支持的是「有這個效應」，量級是多空每月 1～2%、扣成本前；不是只做多每年贏大盤十幾個百分點。

## 六、標「需查證」的項目清單

- 最小回測長度的確切公式：搜尋摘錄有亂碼，未逐字核對原文 [L3]。
- 組合式清洗交叉驗證的演算法細節：書為付費內容，只讀到目錄；次級來源稱方法於 2017 年提出，書出版於 2018 年 [L12]。
- Benjamini 與 Hochberg 1995 的卷期頁碼：只確認了題名、期刊、年份 [L13]。
- Barras 等 2010 與 Storey 估計法的關係：讀到的摘要沒有提 [L15]。
- Masters 置換法的原始出處：只見 Aronson 書中轉述 [L16]。
- 交易順序打亂、隨機進場基準：找不到單一公認的原始論文。
- Kosowski 等 2006 的卷期：搜尋結果給的卷號與年份對不上 [L21]。
- Linnainmaa 與 Roberts 的正式卷期：只確認工作論文與期刊名 [L27]。
- Harvey 與 Liu〈Lucky Factors〉、López de Prado 與 Lewis 關於用分群估有效試驗數的論文：搜尋沒有回傳書目，本文未引用其內容。
- Ball 與 Brown 1968：只從次級來源確認。
- Jegadeesh 與 Livnat 2006 的效應大小：只讀到工作論文摘要 [T7]。
- 顧廣平 2010：只讀到摘要轉述，未讀原表 [T1]。
- [T4]、[T5]、[T6]：網站擋自動讀取或讀取失敗，內容只到搜尋摘錄；[T5] 的作者、卷期未確認。
- 「過去研究多以每月 10 日為事件日」一句：來自搜尋摘錄，未在 [T3] 原文定位到段落。
- 第四節「需要 9～16 年」是用 t 約等於資訊比率乘以年數開根號的粗估，不是本次計算的結果；正式數字請以 GOV07 系列可達性表為準。
- 另有一篇量化平台的部落格文章談台股營收公告漂移（未經審查），本文沒有採用其數字。

## 七、本次沒有做的事

- 沒有跑任何回測或統計；第三節全部是草案。
- 沒有逐一打開 6,547 次試驗的各題檔案；「做了沒」是用關鍵字搜尋加上讀治理規格與幾份代表性 FINDINGS 判斷的，可能漏掉個別題目裡的小規模做法。
- 臺大機構典藏以外的台灣學位論文（華藝、博碩士論文網）只看到題名，沒有讀內容，未列入第五節。
