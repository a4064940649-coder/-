agents/c4d/tools：C4-D 定版前置工具（資料組＋GOV；PREREG v1.4 7.1、14.1(1)、15.1(0)(1)；D-077 ②④⑦⑧、D-078 M2、D-079 B-1～B-3、D-081 T-1／T-2、D-082 ②）
==========================================================================================
MON-C4D-B1～B3 稽核後依 D-079、D-081、D-082 修訂；待 MON-C4D-B 複審，複審通過前不作為 F 段正式管道。所有程式以 python3 -I -B 執行。

一、c4d_disp_fetch.py：處置名單抓取
  來源：只用上游 tw-stock-data（suspend.py）既有的兩個官方端點——證交所 rwd/zh/announcement/punish、櫃買 www/zh-tw/bulletin/disposal。
        主機白名單 www.twse.com.tw、www.tpex.org.tw；不跟重導；不讀 xq_scripts/site/disposal_alert.py 及其資料。
        User-Agent 為中性字串「c4d-disp-fetch/1.1 (research data pipeline; curl)」，不偽裝瀏覽器（MON B-S5）。
  被擋分兩類（D-081 T-1）：證交所 307（限流）可依模式重試；403、429、挑戰頁＝硬擋，兩種模式都立即停止、不重試。
  模式（寫在輸出目錄 MODE 檔，不是執行參數，一經寫入不可改；兩種都沒有繞過參數，狀態目錄固定為 <out>/.state）：
    forward（前推；固定目錄 agents/c4d/disp_pipeline/；D-078 M2、D-079 B-1、D-081）：
      只接受 --slot 18:30／23:30／08:15／retry；基準日必須是執行當日（台北）；執行時間須在該排定時刻後 2 小時內且仍在同一台北日
      （retry 為任一排定時刻後 2 小時內）；查詢區間固定 −30 日、+10 營業日；manual、--start/--end、過去基準日、改區間一律拒絕、不發請求。
      上限以時段計（D-082 ②）：每站每個排定時段（台北日＋18:30／23:30／08:15）只能執行一次，重複執行拒絕、不發請求（runs 記 refused_duplicate）；
      每時段＝首次 1 次＋只對證交所 307 最多 3 次重試（--slot retry，與本時段上次請求間隔 ≥ 10 分鐘），須在排定後 2 小時內且同一台北日；
      成功即結束該時段；所有請求（含成功、失敗）都計入該時段 4 次上限。每日請求上限＝當日時段數 × 4。
      硬擋：該站當日停止。全部次一台北查詢日自動恢復，跨日不累計、不永久停止。
      當日重試用完仍失敗 → 依 14.1(1) 以上游備份為收到來源，上游也無則依 8.6(d) 記缺口（不屬本程式）。
    prefreeze（定版前核對；固定目錄 agents/c4d/verify_official/；PREREG 7.1(i)、D-077 ④、D-081）：只用 --slot manual。
      只在三窗內請求（UTC）：W1 2027-01-04T02:00～01-29T16:00、W2 02-01T02:00～02-28T16:00、W3 03-01T02:00～03-31T16:00；
      2027-01-01 前、各窗起始時刻前、窗與窗之間、W3 結束後一律拒絕。每窗每站最多 4 次請求（首次＋3 次重試），相鄰請求間隔 ≥ 24 小時；
      硬擋 → 該站本窗停止，紀錄寫明「須回報總監」。窗切換自動歸零，不需人手。
    其他目錄（測試、試跑）須先 --init-mode forward|prefreeze（只可一次；固定目錄不可用）。trial_run/ 為修訂前的試跑輸出，沒有 MODE 檔，不再使用。
  查詢區間：起＝基準日 − 30 日曆日；終＝基準日之後第 10 個營業日（扣 raw/official/twse_holiday 的休市日）。
  輸出（append-only）：snapshots/<UTC>_<market>.csv（只有名單欄位）＋.sha256、SHA256SUMS、first_seen.csv（快照寫成功後才追加首見鍵）、
        runs.jsonl（每筆含 mode、slot、range_kind）、unfetched.jsonl（未取得，含解析錯誤）、vanished.jsonl（前次有、本次應涵蓋卻消失的鍵）。
        原始回應不落檔，只記 sha256；價格、本益比等欄位解析時丟棄。
  間隔：相鄰請求 ≥ 3.2 秒（跨程序檔案鎖）。結束碼：0 取得（或 retry 時段無需重試）；1 解析錯誤；2 其他未取得；3 被擋／冷卻／達上限。

  排程（v1.3／v1.4 14.1(1) 寫死、列入 15.2；台北時間；cron 以 UTC 寫，台北＝UTC＋8）：
    每個交易日 18:30（UTC 10:30）：
      python3 -I -B agents/c4d/tools/c4d_disp_fetch.py --out agents/c4d/disp_pipeline --slot 18:30
    週五與連假前一個交易日 23:30（UTC 15:30）：
      … --out agents/c4d/disp_pipeline --slot 23:30 --extra
    每個交易日開盤前 08:15（UTC 00:15；--asof 用當日台北日期，即預設值）：
      … --out agents/c4d/disp_pipeline --slot 08:15
    證交所 307 後的重試（forward；D-491，2026-12-31 08:15 時段起）：每次在本時段上次實際請求的紀錄時間＋10 分 10 秒發出 … --slot retry。
      要等幾秒由 c4d_retry_wait.py 算（只讀 runs.jsonl、不連網；印「秒數 時刻」或 STOP）；指令與最晚時刻見 RUNBOOK 第二節「補試」。
      2026-12-30 以前是固定 +10、+20、+30 分鐘；工具從請求完成起算滿 10 分鐘，所以第一次重試實際都沒發出。成功率統計以生效日分段。
      retry 只在本時段最近一次請求是證交所 307 時才發請求；本時段已成功、未執行、硬擋，或已達 4 次（首次＋3 次重試）時不發請求。
      例（週五，三時段都遇 307）：08:15 首次＋約 08:26／08:36／08:46 三次重試＝4；18:30 首次（常在 18:33 完成）＋約 18:43／18:53／19:03＝4；
      23:30 首次（常在 23:32 完成）＋約 23:42／23:52＝3（再下一次會跨到次一台北日，不可重試；其餘由次日 08:15 時段收取）；當日合計 11 ≤ 3 × 4。
    runs.jsonl 的 slot、asof、needs_extra 欄供 MON 每月核對是否漏跑（needs_extra＝true 的日子應有 23:30）。
    管道須盡早上線，最晚 2027-01-04 前（D-081）。上線前的 12 月公告由上線後每日快照的回看區間（−30 日）涵蓋，不做回補；
      這些鍵的首見時間晚於起日，核對報告的「首見早於起日台北 09:00」比例會反映（只參考）。
    休市表目前有 2015、2019、2024～2027 年；2027 年底前須補 2028 年檔，否則跨年 +10 營業日少扣休市日（查詢範圍變短，保守方向；runs 記缺少年份）。

二、c4d_disp_verify.py：12 月整月核對（D-077 ④、D-079 B-3）
  python3 -I -B agents/c4d/tools/c4d_disp_verify.py --from 2026-12-01 --to 2026-12-31 [--report 檔]
  兩側目錄寫死，不接受路徑參數：
    官方側＝agents/c4d/verify_official/（prefreeze）：MON 於窗 1 起（2027-01-04T02:00Z 後）執行
      python3 -I -B agents/c4d/tools/c4d_disp_fetch.py --out agents/c4d/verify_official --slot manual --start 2026-12-01 --end 2027-01-15
      （終點須涵蓋 12 月公告的最晚處置起日）；只用 prefreeze、指定區間、請求時刻在三窗內的取得快照，每市場取涵蓋該月的最後一份，保留同鍵重複列。
    管道側＝agents/c4d/disp_pipeline/（forward）：只計符合前推排定條件的快照（slot、基準日＝請求當日、排定時刻後 2 小時內；
      與 c4d_disp_fetch.forward_schedule_check 同一函式），每鍵一次、首見取含該鍵的合格快照最早收到時間（不採信快照內 first_seen 欄）；
      不合格快照只列份數、不計入。
      D-083 G-1：快照須已 git commit，且第一次 commit 時間早於「收到後次一交易日台北 09:00」（扣證交所休市日；例：週五 18:30 快照
      須在週一 09:00 前 commit）；未 commit 或逾時一律不計入、只列份數。缺當年休市日檔 → 拒絕。
      D-083 G-2：同站同時段「實際發出請求」的排定執行 >1 次或該時段請求 >4 次 → 只作廢該時段全部快照並在報告揭露（時段與原因），
      其他時段照常核對；被工具擋下、未發請求的紀錄（refused_duplicate、retry 略過、gate 拒絕）不算多次執行。
      須在 repo 工作樹內執行（以 git log --diff-filter=A --format=%cI 取第一次 commit 時間）；報告記 git 版本與 HEAD。
      commit 時間為 committer date，可由提交者設定，屬弱證據（MON G-S1）。
    只讀彙總（MON G-S2）：python3 -I -B agents/c4d/tools/c4d_disp_verify.py --from 2026-12-01 --to 2026-12-31 --summary
      依管道側 runs.jsonl 列每日各時段×市場：首次結果、重試數、各結果（HTTP 碼）、重複觸發被拒數、retry 略過數；不做核對、不寫檔。
  拒絕執行（結束碼 2）：兩側同目錄或互相包含、MODE 不符、同一快照 sha 出現在兩側（含不合格快照）、計入快照的 sha 與紀錄不符。
  通過＝上市、上櫃分開，筆數相同且（代號, 公告日, 起日, 迄日）逐筆一致；兩邊皆 0 筆不算通過。結束碼 0 通過／1 不通過。
  報告另列首見早於起日台北 09:00 的比例（參考，不影響判定）。

三、test_c4d_disp.py：單元測試（不連網；假傳輸層、假時鐘；暫存目錄自動刪除）
  python3 -I -B agents/c4d/tools/test_c4d_disp.py -v

四、c4d_v_calc.py：V_F10 正式產出（D-077 ②；PREREG 9.3、15.1(1)）
  cd agents/c4d/tools && python3 -I -B c4d_v_calc.py → agents/c4d/V_F10.txt（決定性；約 9 分鐘）
  import governance/c3_v_calc_v11.py、mix05_v_calc_v11.py 原檔（sha 核對，不修改）；資料截至 2026-08-07。

五、c4d_list_snap.py：全額交割／變更交易方法名單取得時間戳＋上游處置逐列首見（P7、P8；D-084 ②）
  $PY agents/c4d/tools/c4d_list_snap.py --repo agents/c4d/forward/upstream [--no-fetch]     → agents/c4d/list_pipeline/（只追加）
  $PY agents/c4d/tools/c4d_list_snap.py --pick tpex 2027-01-05 2027-01-04      → U-03／R-09 該用的名單檔（或「名單缺」）
  只讀上游 clone 的 git 物件（data/universe/fulldelivery、data/universe/chtm、data/meta/disposal.csv、data/meta/delisted.csv；
  另補抓 exright／etfsplit／reduce／parvalue／otcexright／otcreduce／otcparvalue 新檔內容供 c4d_e50_events.py 與封存的 ref_official），不連官方端點；
  D-089 C-1：clone 或輸出位於 raw/ 底下一律拒絕；所有 git 指令（含 fetch）帶 GIT_NO_LAZY_FETCH=1 與 -c gc.auto=0 -c maintenance.auto=false；
  每次 ≤ 2 次網路動作、間隔 ≥ 3.2 秒；403／429／307 → 未取得、結束碼 3、不重試。詳見檔頭說明與 agents/c4d/DATA_PREREQ_R8.txt。
  測試：python3 -I -B -W error::ResourceWarning agents/c4d/tools/test_c4d_list.py（本機假上游 git 倉庫，不連網）。
  trial_list_run/ 為 2026-12-09 試跑輸出。

六、c4d_archive_inputs.py：7.4(a) 每日封存輸入（格式寫死於 agents/c4d/ARCHIVE_FORMAT.txt；明文＋MANIFEST sha 鏈）
  $PY agents/c4d/tools/c4d_archive_inputs.py --date D                 → agents/c4d/forward/inputs/D/＋INPUT_LOG.csv（只追加）
  $PY agents/c4d/tools/c4d_archive_inputs.py --init --strategy-start S → inputs/_init/（一次）
  價格來源：agents/c4d/forward/tsd_extra/daily（D-087 ①：update_daily.py --out 導出的 C4-D 專用複本，不 commit；共用 raw/tsd_extra 不讀不寫）。
  第十輪（D-089）：no_compare 欄＋ref_price＝前一有成交收盤（B-3）；官方參考價檔 ref_official.csv（只讀專用 clone agents/c4d/forward/upstream，
  raw/ 底下拒絕；不連網）；下市旗標以代號＋市場、旗標日後無價格列（C-3）；次年休市日檔一到即附 calendar_<年>.txt（C-2）。
  測試：python3 -I -B -W error::ResourceWarning agents/c4d/tools/test_c4d_archive.py（合成資料；以引擎 Inputs 實讀核對，不改引擎）。

六之一、c4d_e50_events.py：0050 除息／分割事件檔（D-087 ①；取代 build_raw_archives.py --install）
  $PY agents/c4d/tools/c4d_e50_events.py --tsd agents/c4d/forward/upstream → agents/c4d/forward/derived/etf_0050_events.csv（＋build.json）
  輸入只讀（raw/twt49u、上游 exright／etfsplit、指名檔作歷史基準）；輸出或 --tsd 在 raw/ 底下即拒絕（D-089 C-1）；既有事件不符 → 結束碼 4 不寫。
  測試：python3 -I -B -W error::ResourceWarning agents/c4d/tools/test_c4d_e50.py

七、RUNBOOK.txt：排程執行者每時段的確切指令、commit／push、失敗記錄。

八、TEST_LOG.txt：測試、試跑與修訂紀錄。
