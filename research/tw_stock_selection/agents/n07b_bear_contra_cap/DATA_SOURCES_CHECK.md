# N07b 資料來源核對（供治理組定稿入帳列）

策略研究部（策略研究員），2026-12-24（台北）。
- 對象：agents/n07b_bear_contra_cap/PREREG.txt（sha256 1550f2195ff195846401d2e0d365e16163d9e7bb9c8c124afac6f8a6e357e3d4，D-282 定版），以及 governance/N07B_REGISTRY_ROW_DRAFT.txt 三 (a) 的待填欄。
- 只做了三件事：讀檔、算 sha256、比較鍵與值。
  - 沒有算任何報酬，沒有建任何面板，沒有跑 F-CAP。
  - 沒有改 PREREG、governance/ 或帳本。
- raw/ 底下的 clone 只用 `git --no-optional-locks` 唯讀。
- 雜湊都是台北 2026-12-24 下午實測，原始輸出附在第四節。

## 一、結論

| # | PREREG 第三節的資料 | 實際被引擎讀的檔 | sha256（實測） | 資料版本登記 | 要治理組在入帳列處理的事 |
|---|---|---|---|---|---|
| 1 | 除權息 raw/twt49u/twse-exright（2014～2026） | 同一個目錄，即 cslib.TWT49U_DIR 的預設值，N07b 不改它 | SHA256SUMS c767c566e892b64754a2f51dd775e64176222fb703a176df65d96fc0ff09392f；156 個月檔逐檔相符 156/156 | **有：DATAVER-DIV-N0（序 393）**，連同 ERRATA（序 395）、ERRATA2（序 396） | 照草稿寫「＝DIV-N0」即可，已確認 |
| 2 | 官方日 K raw/jb7k6295r7-bot_tw-stock-data（git cat-file） | 由 s140lib.load() 經 cslib.build_panel 產生的 2015 年起官方面板，P0＝(2876, 2145, '2026-10-22') | 封存 clone HEAD 3223a615bf5856b66ba644fc6707369cd642e836（2026-12-03）；N07b 的快取還沒建，見二之 1 | **沒有專屬登記列。** DATAVER-PX-N0（序 399）只登記 S75、S154 兩份連續面板，並明寫「網站正式管線用的是 2015 年起的樣本內面板，不是這兩份」 | 來源檔欄要寫路徑、HEAD、P0 與截止日；另需決定要不要立新的資料版本列（二之 1） |
| 3 | 營收 agents/o_pead_margin_surprise_low_attention/data/rev_long.parquet | **引擎沒有讀這個檔。** SURGE 名單由 s19lib.rev_std 產生，讀的是 stlib.REV_CSV＝DATAVER-REV-N0 的檔 | 實際讀的 REV-N0 檔：02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898；rev_long.parquet 本身：0fadcb7fa244cfeafc02de9078651aa4b11148e1bd000a2487407d437ac4c56b | 實際讀的檔**有登記：DATAVER-REV-N0（序 390）**。rev_long.parquet 沒有登記，也不是同一個檔（二之 2） | 來源檔欄改寫「營收＝DATAVER-REV-N0（序 390）」，並註明 PREREG 3.1 的檔名寫錯、PREREG 不改（二之 2） |
| 4 | 0050 官方含息 raw/e50_tr_official/etf_0050_tr.csv | 同一個檔（cslib.E50_OFFICIAL_CSV，E50_SOURCE 開關打開） | ecfdd7538becb4c2cbcc80626dd4e9e8e7a8426e92c5c9c1a85ab3a942f21e7c；2015-01-05～2026-12-11，缺 2025-06 分割停牌 5 日 | 沒有資料版本列。序 397（R2008）的來源檔欄只寫了雜湊 | 照實填雜湊與起訖 |
| 5 | 定存 A13Rate.csv.gz（只用於 RB_HALF） | 同一個檔 | 9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba；最後一期 2025-11 | 沒有資料版本列。序 397 只寫了雜湊 | 照實填 |
| 6 | 減資 raw/twse_reduce/twse_reduce_events.csv | 同一個檔（cslib.REDUCE_CSV，REDUCE_FIX 打開） | 9044fa822fdcefa610232b08a79a1ed51a843f5e7d4e891af54f6b23ca2edd45；最後一筆 2026-11-23 | **DIV-N0 沒有記這個雜湊**：它第 2 條寫「本列只指上市除權息事件檔；減資另見第 10 (3) 條」，第 10 (3) 條只說明期間。這個雜湊目前只出現在 DIV-U1 的 DATAVER 與 div_info.json | 照實填雜湊。是否請資料組以勘誤列補進 DIV-N0，由總監決定 |
| 7 | 加權指數 agents/integrate_o6/data/taiex_twii.csv | 同一個檔（n04lib 有雜湊斷言） | 648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20，與 PREREG 3.3 及 cslib 那份逐位元組相同 | 沒有資料版本列（PREREG 有寫雜湊） | 照草稿 |

**引擎還會讀、但 PREREG 第三節沒有列的檔（建議一併寫入來源檔欄）**

| 檔 | 用途 | sha256 |
|---|---|---|
| raw/rev_deadline_exceptions/deadline_exceptions.csv | DEADLINE_FIX | c537ad07524d1f0f26de82a6a4d90589081497d1f0653e33aeb9698257520e33 |
| raw/rev_deadline_exceptions/ins15_list.csv | INS15_MASK | deca13fcfee6c5206c6c96cc2ff0d72034cc46e0e52213a0b89936edbae9dc16 |
| /home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv | s4lib 產業分類與創新板旗標 | 6edf1116538ee9d811710fe9f46a01009e5c948fcc7b77b170481afdb8046489 |
| agents/data02_collect/trading_days_twse_2004_2026.txt | 市場日曆（FEASIBILITY 用） | 6466220360b3422d64317547ab62c1663bd2701c9d16b291ac9bf9cf82c2a9f9 |

**N_upper 寫法（D-333）：PREREG 不必改，入帳列已涵蓋。**
- D-333 ② 廢止「成本 ×2、壓力情境不計」；D-341 ③ 已裁定 N07b 入帳列 N_upper 記 +15。
- N07B_REGISTRY_ROW_DRAFT.txt 第一節已逐項列出這 15 格。D-333 也寫明「已定版 PREREG 不追溯改」。
- 對帳備註要用全形「N_upper：a→b」，每列只寫一個箭頭。R2008 的 ledger_N_upper 取每列第一個箭頭，並要求前後列相接。草稿裡「PREREG 第十一節原寫 +3」用的是文字敘述，沒有箭頭，不會被誤讀，請維持這種寫法。
- 程式若也對 RND5 跑滑價壓力或「下市 ×0」壓力，各再 +1，結案列補計。這與草稿相同；寫 n07blib 時會在 CODE 說明裡寫死是否跑。

## 二、細節

### 二之 1　官方日 K 面板
- **讀法**：
  - s140lib.load() 依序經 s19lib、s10lib、s4lib，最後由 stlib／cslib 從封存 clone 的 HEAD:data/universe/daily 讀日檔，建成 panel_cs.npz。
  - 快取位置由 s140lib 指到 scratchpad/s140/cache。N07b PREREG 3.2 規定快取一律放 scratchpad/n07b，n07blib 要改指這個位置；目前還沒建。
- **截止日**：
  - clone 有 2,904 個日檔，2015-01-05～2026-12-03（N07 FEASIBILITY.json）。
  - 面板載入後截到 2026-10-22，共 2,876 日、2,145 個代號，對市場日曆缺 0 日、本機缺 blob 0。
- **與 PX-N0 所列組成檔 eng/cache/panel_cs.npz 的關係（逐陣列比對，不算報酬）**：
  - eng/cache/panel_cs.npz：e88c2642758d…，備份在 raw/ext_vendor/scratchpad_eng_cache，20 段接回後雜湊相符。
  - 現存的 scratchpad/s140/cache/panel_cs.npz：fe45bc80efdbc054d9f1f51367679d6d7a5907805aeb16411b089a05e21b6050，2,904 日 × 2,145 代號，建於 12-17。這和 N07b 將會建的面板同源、同 HEAD。
  - 兩檔前 2,876 日（到 2026-10-22）在共同的 2,142 個代號上，C、O、H、L、VOL、AMT、CHG、MK 八個陣列逐格相同（NaN 位置也相同）。IDX 前段相同。
  - 多出的 3 個代號（7848、7869、7889）到 2026-10-22 為止 C 全空、MK 全 0，對面板窗沒有影響。
  - 兩檔雜湊不同，是因為 s140 那份多了 2026-10-30 以後的日子與 3 個新代號。
  - e50_ohlc.csv：s140 那份 dc32812bb2b2…，比 eng/cache 那份（81e8f9819c2a…）多到 2026-12-03，前 2,875 列逐列相同。
- **需要治理組處理**：
  - 這份面板沒有資料版本列。可用的寫法：
    (a) 來源檔欄寫「封存 clone HEAD 3223a615、HEAD:data/universe/daily、P0＝(2876, 2145, '2026-10-22')、面板窗內與 PX-N0 組成檔 e88c2642 在共同代號上逐陣列相同」；
    (b) 請資料組另立 PX 類資料版本列。
  - 依 MT_SUPPLEMENT v2 丁.2、丁.4，N07b 定版早於 v2 生效，不適用丙.5 (a)(c)，所以 (a) 就足夠。是否走 (b) 由總監決定。
  - 不論哪一種，n07blib 建面板後都會把 panel_cs.npz 的實際雜湊寫進執行紀錄，並斷言 P0。

### 二之 2　營收：rev_long.parquet 不是引擎的輸入
- **程式實際讀的**：
  - s140lib.load() 第 67 行 `S, _ = s19lib.rev_std(P)`；s19lib.rev_std 第 65 行 `pd.read_csv(stlib.REV_CSV, …)`。
  - stlib.REV_CSV＝/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv，實測 02657e7c…＝DATAVER-REV-N0。
  - rev_std 另把營收月 < 2016-01 的分數一律設為缺值。
- **rev_long.parquet 在哪裡被讀**：
  - 只有 cslib.load_rev3（CANSLIM 的 RevYoY3）。s140lib、s19lib、s10lib、s4lib、n04lib、n07 fcap.py 都沒有呼叫它。
  - N07 的 FEASIBILITY 只檢查了它存在與大小（第 5 項「引擎其他輸入（只看存在與大小）」），PREREG 3.1 因此誤列成「SURGE 名單用」。
- **兩者是否同源**：
  - rev_long：MOPS 月營收彙總表當時值，2015-01～2026-10，252,580 列。
  - 以（營收月、代號）對 REV-N0 合併：兩邊都有 237,899 鍵、只在 rev_long 14,681 鍵、只在 N0 160,686 鍵（N0 從 2005-01 起）。
  - 兩邊都有的鍵中，rev 欄與 N0 的 revenue_k_twd 相差 ≤ 0.5 千元的占 99.99%。
  - 所以**不是同一個檔，也不是同一個資料版本**，只是多數值相同。
- **需要治理組處理**：
  - 入帳列的營收寫 DATAVER-REV-N0（序 390），並註明「PREREG 3.1 誤列 rev_long.parquet；引擎實際讀 REV-N0，PREREG 不改」。
  - n07blib 會斷言 stlib.REV_CSV 的路徑與雜湊等於 REV-N0，不符就拒跑。

### 二之 3　其他
- **0050 含息**：
  - 檔案一直往後追加，目前到 2026-12-11。日後再追加時雜湊會變。
  - 建議比照 S-SURV 3.8 的規則：只在檔尾追加、舊值逐筆相同者，記新雜湊與截止日；其他情形停止並報總監。
  - n07blib 會在啟動時核雜湊。
- **定存**：最後一期 2025-11，之後沿用最後一期（PREREG 3.4 已揭露）。
- **減資**：
  - 2015-08-24 起才有資料（DIV-N0 第 10 (3) 條）。N07b 的期間從 2015 年開始，2015-01～08 沒有減資來源。
  - 這是正式管線既有的限制，PREREG 第十二節「正式引擎既有限制照舊」已涵蓋。

## 三、不在本檔範圍
- F-CAP、train、validate 程式都還沒寫。
- 上述雜湊斷言會在寫 n07blib 時加入，並鎖進 CODE.sha256。

## 四、sha256sum 原始輸出（節錄）
```
c767c566e892b64754a2f51dd775e64176222fb703a176df65d96fc0ff09392f  raw/twt49u/SHA256SUMS        （sha256sum -c：156 行 OK）
e88c2642758d21dbd4c8d32cedaad73dd3d3947249627fd1d5315a50c06fe1f5  （raw/ext_vendor/scratchpad_eng_cache/panel_cs.npz.part.* 接回）
fe45bc80efdbc054d9f1f51367679d6d7a5907805aeb16411b089a05e21b6050  scratchpad/s140/cache/panel_cs.npz
dc32812bb2b2ad9a44e0a692f4da1348be156795f13f261e34aff64122485b20  scratchpad/s140/cache/e50_ohlc.csv
73a8fea6e9e7378fe2dbf4dde9b002f66ec0ef2c460e93fbf2b4437423364259  scratchpad/s140/cache/innov.npz
0fadcb7fa244cfeafc02de9078651aa4b11148e1bd000a2487407d437ac4c56b  agents/o_pead_margin_surprise_low_attention/data/rev_long.parquet
02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898  /home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv
ecfdd7538becb4c2cbcc80626dd4e9e8e7a8426e92c5c9c1a85ab3a942f21e7c  raw/e50_tr_official/etf_0050_tr.csv
9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba  raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz
9044fa822fdcefa610232b08a79a1ed51a843f5e7d4e891af54f6b23ca2edd45  raw/twse_reduce/twse_reduce_events.csv
648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20  agents/integrate_o6/data/taiex_twii.csv
648adb5c8c60cf20615403f38659d4d59d8cc6e51bfd3280a3d9199a15c10b20  /home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv
c537ad07524d1f0f26de82a6a4d90589081497d1f0653e33aeb9698257520e33  raw/rev_deadline_exceptions/deadline_exceptions.csv
deca13fcfee6c5206c6c96cc2ff0d72034cc46e0e52213a0b89936edbae9dc16  raw/rev_deadline_exceptions/ins15_list.csv
6edf1116538ee9d811710fe9f46a01009e5c948fcc7b77b170481afdb8046489  /home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv
6466220360b3422d64317547ab62c1663bd2701c9d16b291ac9bf9cf82c2a9f9  agents/data02_collect/trading_days_twse_2004_2026.txt
封存 clone：git --no-optional-locks rev-parse HEAD → 3223a615bf5856b66ba644fc6707369cd642e836（2026-12-03 17:59 UTC）
```
