C4-D 逐日引擎（agents/c4d/engine/）v0.4
==========================================================================================================
依據：PREREG v2.0 草稿第 7.4、7.5 節，R-01～R-10、5.2 候選、第六節成本；D-085 ④（明文封存＋sha 鏈）、D-086 H-1～H-4、D-087 ②③④、D-088 ①、D-089；MON_AUDIT9_ENGINE、MON_AUDIT10；
     agents/c4d/ARCHIVE_FORMAT.txt（C4D-ARCHIVE-1，sha 0b062771…）；COST_RULES v1.3；o5 模型參數 agents/o_exec_capacity_tiers/data/model_spec.json（sha 3f313582…，啟動時核對）。
撰寫：C4-D 研究員，2026-12-09（UTC）。狀態：v0.4（MON_AUDIT10 E-1、D-2、N-1～N-3），MON 第十一輪 0 阻擋（D-091）；〇節格式對照已對齊 ARCHIVE_FORMAT（v2.1 只改 README 文字）。
紀律：只用合成資料開發與測試；沒有讀任何真實價格、nav、報酬或 2026-08-10 以後處置事件的結果；不連網；沒有動 tools/、governance；沒有 commit。
     CODE_C4D.sha256 於定版時寫入，本次未建立。

〇、格式對照（原為待對齊假設；資料組已寫入 agents/c4d/ARCHIVE_FORMAT.txt，sha 15f033f5…，MON 第十一輪判一致；本節只改文字，程式未改）
  A1 價格檔欄 no_compare（0／1；ARCHIVE_FORMAT 第三節第 1 項）：有成交且下列任一成立 → 1：當日有官方參考價列、前 20 個交易日無成交收盤
     （新上市、長期停止買賣後恢復交易）、漲跌價差空白、|close − change − 前一有成交日收盤| > 0.0051；無成交 → 0。缺欄 → error 2。
     ref_price：比價日（no_compare＝0）＝前一有成交日收盤（值取前收，不以 close − change 當參考價）；no_compare＝1 或無成交 → 空白。
  A2 官方參考價檔 inputs/<D>/ref_official.csv（ARCHIVE_FORMAT 5a；_init 為 7a；列入 MANIFEST）：欄 date,code,market,ref_price,kind,source,prev_close,upstream_blob，
     引擎只要求前六欄存在（多欄可容）。kind 只有除權息、減資、面額變更（引擎只記錄、不影響計算）；來源為上游上市／上櫃 exright、reduce、parvalue 六個目錄，
     以股數比例推導的列不收。新上市、恢復交易（非減資）沒有官方來源、不收，這些日子 no_compare＝1 → 不進場、出場順延（D-090 ②）。
     date＝適用交易日；ref_price 空白或 ≤ 0 → error 2。封存日 ≤ 適用日者才可用；同一鍵多筆（事前公告重複出現）取最晚封存者。
  A3 MANIFEST missing 可含 ref_official → 照常交易（該日不比價股無官方值即不進場、出場順延）。
  A4 SEALED_LOG 欄位：date,sha256,sha256_shares,engine_sha256,manifest_sha256,written_utc,status,error_code；status ∈ ok、env_mismatch。
  A5 config.json 必填 python_version（D-088 ①；引擎只用標準函式庫，無其他相依套件）。

一、檔案
  c4d_engine.py       引擎與指令列（daily／replay／compare）
  test_c4d_engine.py  合成測試（63 項；資料全由測試自行產生，日期在 2031 年、代號價格皆虛構）
  TEST_LOG.txt        測試執行紀錄與 sha

二、指令（每個指令都必帶 --config 與 --ops-log；每次執行不論成敗都在 OPS_LOG 追加一列：utc、cmd、arg、engine_sha256、python、exit_code、note）
  每日例行程序（封存輸入之後）：
    python3 -I c4d_engine.py daily --inputs agents/c4d/forward/inputs --config <cfg.json> --sealed-log <SEALED_LOG.csv> --ops-log <OPS_LOG.csv> --date YYYY-MM-DD
    → 自 strategy_start 只用 inputs/ 全部重播到 --date，把當日兩個 sha 追加到 SEALED_LOG
      （date、sha256、sha256_shares、engine_sha256、manifest_sha256、written_utc、status、error_code）：
      sha256＝完整正規化輸出（金額 0.01、價格 0.0001），只作完整性；sha256_shares＝股數層（成交日期、代號、方向、股數，持股，0050 股數，封存缺旗標）。
      不存、不印任何數值；終端只印「written <日> sha256 <sha>」或「error <碼>」。
      核對先前各日：股數 sha 不符 → error 6；只有完整 sha 不同（跨平台浮點）→ 照寫，OPS_LOG note 記日數（D-087 ④）。
      錯誤碼：2 輸入缺／格式錯（含 --date 不是封存日）、3 sha 或 MANIFEST 鏈不符、5 當日已寫過、6 先前 sha 不符、7 非評估日（replay／compare）。
  評估日（MON）：
    python3 -I c4d_engine.py replay --inputs … --config … --ops-log … --until YYYY-MM-DD --out r.json.gz [--variant base|stress|x2|stress_x2]
                                     [--late-gaps FREEZE 所列逾時缺日檔] [--paths P]
    python3 -I c4d_engine.py compare --config … --ops-log … --replay r.json.gz --sealed-log SEALED_LOG.csv [--ref-replay ref.json.gz]
    → 7.4(d) 容差（D-087 ④、D-088 ①）：股數 sha 須與 SEALED_LOG 逐日全等；只有完整 sha 不同的日子，須以 --ref-replay（在 config.python_version
      鎖定版本下的重播，其完整 sha 須與 SEALED_LOG 全等）逐日比對：股數完全一致、每日淨值差 ≤ 1 元。沒給或版本不符 → 結束碼 1（待核）。
      SEALED_LOG status＝env_mismatch 的日子（daily 執行時 Python 與鎖定版本不同）→ env_mismatch，判未完成並揭露。
      終端只印各類日數與日期（shares_mismatch、money_diff、money_unverified、ref_mismatch、tol_fail、env_mismatch、missing），不印數值。
    → H-3 兩次重播：一致性用（不加 --late-gaps、base）；判定用（加 --late-gaps）只供計算 r，compare 拒收（error 5）。--paths 只輸出指定帳戶（t_m 用），不產生 day_sha、不能 compare。
    → replay／compare 只在「config.eval_dates 中存在 e ≤ 今天（台北）且 --until ≤ e」時執行，否則 error 7 並記 OPS_LOG（note=refused）。
  config（JSON）：base_date、strategy_start、markets、eval_dates、python_version（必填）；exclude_name_strings（預設 ["-創","-DR"]）、rf_annual。

三、路徑與輸出
  8 條路徑＝P、N、L、A × COST_RULES 4.1、4.2。判定用兩版中較差者由評估程式取。壓力與×2 只由 replay --variant 產生。
  每日輸出：各路徑成交 [日, 代號, B/S, 股數, 價, 手續費, 稅, 滑價金額]、收盤淨值、持股、0050 股數、現金、準備金、記錄。

四、封存輸入格式（agents/c4d/ARCHIVE_FORMAT.txt「C4D-ARCHIVE-1」，D-087 定案；引擎對應）
  - MANIFEST.json：format 須為 C4D-ARCHIVE-1；prev_manifest_sha256＝上一個存在的封存日（或 _init）MANIFEST 的 sha → 否則 error 3；逐檔核 sha。
    引擎依 inputs/ 下的日期資料夾走訪（不再只依 _init 日曆），所以日曆尚未涵蓋的日期也能檢查鏈。
  - missing：含 prices 或未知類別 → 整日封存缺（檔案不用）；只有 etf_0050_events → 照常交易、該日不讀 0050 事件（除息延後，H-1）。
  - 日曆：_init/calendar.txt；之後年度由封存日的 calendar_<年>.txt 追加（只能接下一年；已涵蓋年度須相同，否則 error 2）。所在年度日曆尚未封存的日子 → 封存缺。
    向前查下一交易日（R-05 延長的「新起日 ≤ 現行迄日下一營業日」）只用當時已封存的日曆；查不到 → 只認重疊（新起日 ≤ 迄日），記錄「日曆不足」。
    出場到期改以「當日 > 迄日」判定、A 的 T+2 改以經過的交易日數計，都不需向前查日曆。
  - prices_<D>.csv.gz：code,market,open,close,value,ref_price,limit,no_compare,delisted（缺欄 → error 2；no_compare 見假設 A1）。
    當日參考價（D-089 B-3）：官方參考價檔有 → 用之；不比價而官方檔沒有 → 無（不進場、出場順延，記「無官方參考價」）；比價日 → ref_price；空白 → 無。
    v0.3 的「空白改用前一收盤」已刪除。漲跌停價一律以參考價 ±10% 依跳動自算；limit 欄不讀。σ60 的日報酬也用此參考價（無 → 該日不計）。
    delisted＝1 的列沒有價格也照收（下市後每日持續帶）；delisted＝1 卻有開收盤價 → 不認標示、照交易處理，記入重播輸出 anomalies 與 OPS_LOG（MON N-2、D-089 C-3）。
  - 0050 分割保護（D-089 A-1）：0050 開盤 < 前一個已接受封存日收盤 × 0.6，而其間沒有已封存的分割事件 → 該日封存缺（價格不用；同日公告與名單照用），
    直到分割事件封存為止。分割入帳只對除權前一交易日收盤後持股補 sh×(倍數−1) 股。
  - disp/<UTC>_<market>.csv、disp_upstream_firstseen.csv、lists/<feed>/<資料日>__*.csv：同 v0.2（取得時間取 MANIFEST acquired_utc）。
  - etf_0050_events.csv：date,kind,prev_close,ref_price,value,factor,source,prev_close_matches_daily；息 → value；分割 → factor（≥ 2 的整數，每 1 股變 factor 股），
    其他 kind 或非整數 factor → error 2。
  - _init/coverage.json：{"TWSE": {start, end}, "TPEX": {...}}；缺某市場 → 該市場回看資料缺（不進場）。

五、規則實作對照（PREREG 條文 → 程式）
  U-01 markets；U-02 sec_kind＝普通股、代號 ^[1-9]\d{3}$、名稱不含排除字串（-KY 保留）；U-03／R-10(c) pick_list(市場, 進場日, 公告日)：取得時間 < 進場日台北 09:00 且資料日期 ≥ 公告日；
  U-05 V60（60 個市場交易日、缺日成交值 0、不算有成交，C-S3）與有成交日數 ≥ 50；U-06 公告日收盤 ≥ 10；
  U-07 收到時間 < 起日台北 09:00（L 也以起日為準）；U-08 公告日 ≥ strategy_start；R-10(b) 公告日前 30 個營業日（不含當日）有任何其他處置公告 → 非第一次（_init 缺時間戳的歷史列也計入）；回看資料缺 → 全部帳戶不進場（H-2）；
  R-10(c) changed_method（名單命中）優先於 supervisory（督導會報字樣出現在原因、措施、內容或上游原因任一欄）；
  R-02 開盤漲停／無成交不買；R-03(a) 20 日均值大者先、代號小者先；R-03(b) 每個開盤：出場 → 進場 → 買回 0050；
  R-04 迄日下一交易日開盤出場、跌停或無成交順延（仍占名額）；迄日更正以出場日 09:00 前最後收到者為準；
  R-05(a) 新起日 ≤ 現行迄日下一營業日 → 延長（不動點迴圈，可連續延長；N 不適用）；R-05(b)／R-09 最近一份合格名單（資料日期 ≥ 前一交易日）命中 → 本開盤出場；
  R-06(a) 不重複持有；R-06(b) min(20 日均值, 進場當日成交值)×5%；R-06(c) 核定金額 < 目標一半不買；
  R-07 買進整股每筆 ≤ 9,000 股、零股一筆，同檔同日 ≤ 29,000 股；R-01 1 股單位、手續費每筆最低 20 元、0050 賣出股數 ceil 公式、零頭現金利率 0；
  5.2 A：準備金 7%、出場款先補準備金（T+2 才可用）、第二次以上只用已交割準備金；L：起日後第 2 個交易日（第 3 天）進場，已過迄日不進；
  6.3 4.1：max(0.1%＋0.5σ60√(Q/OA), 跳動/前收)＋零股價差（買賣都用買邊表，T6）；4.2：V60 分級與跳動取大、出場 D 級 0.70%、進場 D 級不買；
  R-09 下市（H-4）：首個帶 delisted 旗標的封存日，以最後收盤價結算、照該路徑出場成本（手續費、稅、滑價；壓力與×2 一併）；結算款在該開盤進場之後入帳、
    A 先補準備金；連續 20 個封存日無價格列也結算；
  7.4(c) 封存缺日：不成交、以最近封存價評價、出場順延、進場不順延；缺日上的除息與下市旗標於下一個可用封存開盤補處理（H-1）。


六、需要 MON 確認的實作解讀（全部取「不放寬」方向）
  1. 同一開盤資金順序（已寫入 v1.8 R-03(b)(5)）：先用帳上現金（含同開盤出場款），不足才依 R-01 公式賣 0050；每筆進場各自賣 0050。
  2. 買回 0050 只在有出場、0050 股利入帳、下市結算或 strategy_start 的開盤進行；其餘時間零頭現金留在帳上（R-01）。
  3. R-07 拆單與 29,000 股上限也套用 A 的第二次以上進場（v1.8 5.2 已寫明）。
  4. 回看資料缺：全部帳戶不進場（H-2，取代 v0.1 的「A 視為第二次以上」）。
  5. 回看涵蓋：_init/coverage.json 區間，加上每份處置快照的 [收到日−30, 收到日]，只計收到時間 < 判定截止者；窗內任一日未涵蓋 → 缺。
  6. o5 特徵：V60 缺日 0；名次取前一交易日 V60 ≥ 1,000 萬且收盤 ≥ 10 的排名；σ60 不足 40 個報酬取 0.05（v1.8）；進場 pick＝1、出場首日 drop＝1、
     任何順延日（含封存缺日造成者）兩者皆 0（O-1）。
  7. 4.2 進場 D 級 → 該路徑不買，兩版持倉可能不同。
  8. A 準備金只在已交割部分計息（日曆天複利）。
  9. 0050 除息（H-1）：入帳股數＝除息日前一交易日收盤持有股數（引擎保留每日 0050 股數紀錄）；除息日為封存缺日或資料晚到 → 於下一個資料可用的封存開盤補入帳；
     除息日 ≤ strategy_start 者不入帳。分割：factor > 1 視為股數倍數，否則取 1/factor（待資料組確認 factor 定義）。
  10. 封存缺日：inputs/<D> 無 MANIFEST、missing 含 prices 或未知類別、所在年度日曆未封存，或列在 --late-gaps。daily 不讀任何先前輸出，只重播。
      缺年度日曆期間的資料夾檔案不用（同其他封存缺；其中的處置快照與名單不補用），這是 7.4(c)「不得補做」的延伸，請 MON 確認。
  11. 下市（H-4、D-089 B-4）：結算價＝最後一個有價格列交易日的收盤；結算基準日＝其次一交易日（記入記錄）；實際入帳於第一個帶下市標示的封存日
      （標示依官方終止上市／上櫃日），或連續 20 個封存日無價格列後的第一個封存日。停止買賣期間照持有、報酬 0。
      不回溯改寫已記錄的日子（回溯會改變先前各日股數 sha、違反 PIT），所以名額與現金在入帳日才釋出。
  12. 一致性（D-087 ④）：股數層以 sha 全等判定（7.4(d) 要求股數完全一致）；淨值容差無法只靠 sha 驗證（逐日不存數值），
      所以金額 sha 不同的日子須以「鎖定版本參照重播」核對（D-088 ①）：參照重播的完整 sha 須重現 SEALED_LOG，再與評估重播比淨值差 ≤ 1 元。
  13. 0050 分割：依 ARCHIVE_FORMAT 定義 factor＝每 1 股變成的股數（v0.2 的「factor < 1 取倒數」已刪除，改為錯誤）。
  14. sec_kind（MON N-1）：同一事件任一版本 sec_kind 非空且非「普通股」→ 排除（取嚴）。
  15. 0050 分割保護的 0.6 門檻：日跌幅 40% 以上在 0050 只可能是分割；若真發生非分割的極端下跌，該日會被誤判為封存缺（揭露）。

七、已知限制
  - 明文封存：任何人都能直接讀 inputs/ 自行計算（D-085 ④ 已裁決接受、v1.8 12.12 揭露）；控制靠 OPS_LOG 與評估日前 replay／compare 拒絕。
  - daily 每天全部重播；合成 400 檔×250 日約 5 秒，真實量級（全市場、120 日歷史＋前推）尚未實測（不得用真實價格試跑，待 MON 安排）。
  - 參考價：恢復交易、新上市等日子若官方參考價檔沒收錄，該股當日不進場、出場順延（取嚴，可能讓部分事件少進場）。
  - benchlib.judge 串接（r 序列、兩版取較差）屬評估程式，不在本引擎。
