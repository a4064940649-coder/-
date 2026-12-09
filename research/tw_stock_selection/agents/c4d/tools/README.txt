agents/c4d/tools：C4-D 定版前置工具（資料組＋GOV；PREREG v1.2 14.1(1)、15.1(0)(1)；D-077 ②④⑦⑧）
==========================================================================================
尚未經 MON-C4D-B 稽核；稽核前不作為 F 段正式管道。所有程式以 python3 -I -B 執行。

一、c4d_disp_fetch.py：每日處置名單抓取
  來源：只用上游 tw-stock-data（suspend.py）既有的兩個官方端點——證交所 rwd/zh/announcement/punish、櫃買 www/zh-tw/bulletin/disposal。
        主機白名單 www.twse.com.tw、www.tpex.org.tw；不跟重導；不讀 xq_scripts/site/disposal_alert.py 及其資料。
  查詢區間：起＝基準日 − 30 日曆日；終＝基準日之後第 10 個營業日（--ahead-bd；營業日扣 raw/official/twse_holiday 的休市日）。
  輸出（--out 目錄，append-only）：snapshots/<UTC>_<market>.csv（只有名單欄位）＋.sha256、SHA256SUMS、first_seen.csv（首次收到時間，UTC）、
        runs.jsonl（每次請求：HTTP 碼、原始回應 sha256、時間、間隔）、unfetched.jsonl（未取得）。原始回應不落檔；價格、本益比等欄位解析時丟棄。
  限流：相鄰請求 ≥ 3.2 秒。403／429／證交所 307／挑戰頁 → 記「未取得」、本站本次停止、不重試，結束碼 3；
        被擋後 24 小時內不發請求（冷卻），被擋累計 4 次（首次＋3 次重試，D-077 ④）後不再請求、回報總監；解除須總監裁定後人手編輯 .state/host_blocks.json。
  結束碼：0 全部取得；1 解析錯誤；2 其他未取得；3 被擋／冷卻／達上限。

  建議排程（台北時間，平日；cron 以 UTC 寫）：
    每個交易日盤後一次：18:40（UTC 10:40）  python3 -I -B c4d_disp_fetch.py --out agents/c4d/disp_pipeline
    週五與連假前一個交易日加查一次：22:40（UTC 14:40）  … --extra
      （runs.jsonl 每筆都有 needs_extra 欄：基準日的次一交易日距今 >1 日曆日即為 true，可用來核對加查有沒有漏跑）
    連假期間（非交易日）可再加跑一次 … --extra --asof <連假前最後交易日>，以補收連假中公告的更正。
  12 月整月核對（D-077 ④）用指定區間：… --start 2026-12-01 --end 2027-01-15（終點須涵蓋 12 月公告的最晚處置起日）。
  程式外已發生的被擋事件（例：2026-12-09T04:47:41Z 證交所 307）以 --register-block 記入，使冷卻與重試上限照算：
    … --register-block www.twse.com.tw 2026-12-09T04:47:41Z "HTTP 307（GOV_DATA_PREREQ 4.1）"

二、c4d_disp_verify.py：名單核對（D-077 ④ 通過標準）
  … c4d_disp_verify.py --a 官方名單 --b 管道名單 --from 2026-12-01 --to 2026-12-31 [--markets twse,tpex] [--report 檔]
  上市、上櫃分開，筆數相同且（代號, 公告日, 起日, 迄日）逐筆一致才通過；任一市場不符或兩邊皆 0 筆即不通過。
  可讀本工具快照、first_seen.csv、上游 disposal.csv(.gz)。結束碼 0 通過／1 不通過／2 輸入錯誤。

三、test_c4d_disp.py：單元測試（不連網；假傳輸層；暫存目錄自動刪除）
  python3 -I -B agents/c4d/tools/test_c4d_disp.py -v

四、c4d_v_calc.py：V_F10 正式產出（D-077 ②；PREREG 9.3、15.1(1)）
  cd agents/c4d/tools && python3 -I -B c4d_v_calc.py → agents/c4d/V_F10.txt（決定性；約 9 分鐘）
  import governance/c3_v_calc_v11.py、mix05_v_calc_v11.py 原檔（sha 核對，不修改）；資料截至 2026-08-07。

五、TEST_LOG.txt：測試與試跑紀錄。trial_run/：2026-12-09 試跑輸出（非正式管道資料）。
