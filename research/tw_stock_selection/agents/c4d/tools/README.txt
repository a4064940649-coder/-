agents/c4d/tools：C4-D 定版前置工具（資料組＋GOV；PREREG v1.4 7.1、14.1(1)、15.1(0)(1)；D-077 ②④⑦⑧、D-078 M2、D-079 B-1～B-3、D-081 C-1／T-1／T-2）
==========================================================================================
MON-C4D-B1／B2 稽核後依 D-079、D-081 修訂；待 MON-C4D-B 複審，複審通過前不作為 F 段正式管道。所有程式以 python3 -I -B 執行。

一、c4d_disp_fetch.py：處置名單抓取
  來源：只用上游 tw-stock-data（suspend.py）既有的兩個官方端點——證交所 rwd/zh/announcement/punish、櫃買 www/zh-tw/bulletin/disposal。
        主機白名單 www.twse.com.tw、www.tpex.org.tw；不跟重導；不讀 xq_scripts/site/disposal_alert.py 及其資料。
        User-Agent 為中性字串「c4d-disp-fetch/1.1 (research data pipeline; curl)」，不偽裝瀏覽器（MON B-S5）。
  被擋分兩類（D-081 T-1）：證交所 307（限流）可依模式重試；403、429、挑戰頁＝硬擋，兩種模式都立即停止、不重試。
  模式（寫在輸出目錄 MODE 檔，不是執行參數，一經寫入不可改；兩種都沒有繞過參數，狀態目錄固定為 <out>/.state）：
    forward（前推；固定目錄 agents/c4d/disp_pipeline/；D-078 M2、D-079 B-1、D-081）：
      只接受 --slot 18:30／23:30／08:15／retry；基準日必須是執行當日（台北）；執行時間須在該排定時刻後 2 小時內且仍在同一台北日
      （retry 為任一排定時刻後 2 小時內）；查詢區間固定 −30 日、+10 營業日；manual、--start/--end、過去基準日、改區間一律拒絕、不發請求。
      證交所 307：同一台北查詢日首次＋最多 3 次重試（當日 307 滿 4 次即停；成功不歸零），重試與上次 307 間隔 ≥ 10 分鐘；
      硬擋：該站當日停止。兩者次一台北查詢日自動恢復，跨日不累計、不永久停止。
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
    證交所 307 後的同日重試（forward）：只接在最近一次回 307 的排定時段之後，各排 +10、+20、+30 分鐘三次 … --slot retry
      （與「首次＋3 次重試」一致）；最近一次請求不是 307（未被擋、已成功或硬擋）時 retry 不發請求。
      23:30 時段的重試必須在同一台北日（24:00 前）完成，故實際最多 +10、+20 兩次（基準日＝執行當日的限制所致，揭露）。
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
      與 c4d_disp_fetch.forward_schedule_check 同一函式），取其 first_seen 聯集（每鍵一次、首見取最早）；不合格快照只列份數、不計入。
  拒絕執行（結束碼 2）：兩側同目錄或互相包含、MODE 不符、同一快照 sha 出現在兩側（含不合格快照）、計入快照的 sha 與紀錄不符。
  通過＝上市、上櫃分開，筆數相同且（代號, 公告日, 起日, 迄日）逐筆一致；兩邊皆 0 筆不算通過。結束碼 0 通過／1 不通過。
  報告另列首見早於起日台北 09:00 的比例（參考，不影響判定）。

三、test_c4d_disp.py：單元測試（不連網；假傳輸層、假時鐘；暫存目錄自動刪除）
  python3 -I -B agents/c4d/tools/test_c4d_disp.py -v

四、c4d_v_calc.py：V_F10 正式產出（D-077 ②；PREREG 9.3、15.1(1)）
  cd agents/c4d/tools && python3 -I -B c4d_v_calc.py → agents/c4d/V_F10.txt（決定性；約 9 分鐘）
  import governance/c3_v_calc_v11.py、mix05_v_calc_v11.py 原檔（sha 核對，不修改）；資料截至 2026-08-07。

五、TEST_LOG.txt：測試、試跑與修訂紀錄。
