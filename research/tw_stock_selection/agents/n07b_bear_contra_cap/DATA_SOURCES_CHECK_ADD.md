# N07b 資料來源核對：附錄（F-CAP 另讀的名單檔）

策略研究部，2026-12-24（台北）。本檔補 DATA_SOURCES_CHECK.md 第一節的表格，內容照稽核部 agents/mon_gov07c/MON_N07B_FCAP_CODE_R2.txt 第六節（D-348），原檔不改。

這三類名單只用來**計算命中數**：不參與選股，也不影響 C*（D-346 B1）。三類檔都已列入 fcap.py 的雜湊門禁，檔案有任何變動就拒跑。

## F-CAP 另讀的名單檔

| 檔 | 市場與判法 | 涵蓋 | 列數（全檔／訓練窗） | sha256 |
|---|---|---|---|---|
| raw/ext_ownership/upstream_tsd/data/meta/disposal.csv.gz | 上市（證交所）＋上櫃（櫃買）處置。執行日落在 start_date～end_date（含兩端）就算命中 | 公告日 2010-12-13～2026-12-03 | 全檔 6,544（上市 2,687、上櫃 3,857）／處置期間與訓練窗重疊者 2,617（上市 1,205、上櫃 1,412） | 448dd1dda4b7992d25672ed6974138f2bc424240f058cf81bc25067411e93e8d |
| raw/tsd_extra/fulldelivery_twse/<年>/<年>.parquet | 上市全額交割。執行日當天在名單上就算命中 | 檔案 2015-01-05～2026-12-11；本題只讀 2016～2021 | 全檔 54,289／六個年檔 31,508 | 六個年檔的雜湊見 fcap.py 的 FD_SHA（下表） |
| raw/tsd_extra/chtm_tpex/<年>/<年>.parquet | 上櫃。執行日當天 changed＝1（變更交易方法）或 managed＝1（管理股票）就算命中 | 同上 | 全檔 95,177／六個年檔 54,943 | 同上 |

**年檔 sha256（＝fcap.py FD_SHA）**

| 年 | fulldelivery_twse | chtm_tpex |
|---|---|---|
| 2016 | ba0d361fa8e32dc8ceb84c38f2bcc59b62fcd945c6d67670095b32b700bab02b | e61743ea1ed8cc986a5391e98977628a6bf95872e4aaf6918f935e5b53b33b32 |
| 2017 | 024b906a7fc670824a47182a8757878536dc19609f5a44cdc915162251899486 | 0d39ef667e480d07d1324caf931707917c9c960fb8780aa4ccd8c128fac7c3b4 |
| 2018 | aeeed6edc7e7eee6efc80906aad6b975c64a03eb2964e10ab7f689013154f92a | 492b803e0dda43ac82af8d58330e72eed8c3bf8d5ea12ca86b0fa82c1dd9d2e0 |
| 2019 | 8e99c641e248230e9544f03b4e80c8777391454bd5a4a307cf42bd4b82b37fa9 | f6b6d64227439cc6a3d3080c773e93db1b9cb3382770635def10116a78ee797d |
| 2020 | 2a62d9b24505380c1fb8972d56a30e18ed43a344a257a65c7f61dd6e44c401be | 54828e58a8879dd4ff4ea40da1022f7561c3cec610f6d6ddc0944de081d2b56e |
| 2021 | 62e2ed9cb8abccd326731afa8e7472dcf10d16bc7a4b550394fab455551ed98c | b6c2d6e999dddba4da13d3ed38eb5ac50fc406d9828c2f4d7ca0659d810dbc44 |

## 附註

- **處置檔不在 git 內，須保全這份本機檔。**
  - 本機路徑：/home/user/-/research/tw_stock_selection/raw/ext_ownership/upstream_tsd/data/meta/disposal.csv.gz。
  - 不在 git 內的原因：raw/ext_ownership/.gitignore 排除了 upstream_tsd/。
  - 雜湊另記在 raw/ext_ownership/SHA256SUMS.txt 第 841 行，值為 448dd1dda4b7…，與上表相同。
  - 日後要重現 F-CAP，必須保有這份逐位元組相同的檔。
- 兩份全額交割檔都在 git 內，最後一次修改是 commit 2e71c5a4（2026-12-11）。
- 2016～2021 每個交易日兩份名單都有資料，缺 0 天（稽核部實核）。不會有「缺檔被當成沒有命中」的情形。
- 只讀 2016～2021 是因為訓練窗為 2016-01-29～2021-12-30，建籃執行日全落在這段內，而判法只看執行日當天。2015 年檔用不到，不是漏讀。
- 處置檔含 ETF 等非普通股代號，但只有面板內的代號會拿來比對。
- 2015-01-05 以前倉庫沒有全額交割名單，寫「未排除」；本題不受影響。
