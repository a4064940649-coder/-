LONG-BASE：2008～2026 長期帳戶共用基底（v3 主口徑、v2 敏感度）＋共用小工具 longlib.py
=====================================================================================
建立：2026-12-06（工程研究員，題號 LONG-BASE）。不改任何既有檔、不連網；一律 python3 -I -B。

一、檔案
  base_daily_v3.csv.gz       主口徑基底：S75 連續帳戶 v3（2015-06-01 前漲跌幅 7%，2008-10-13～10-24 跌幅 3.5%）V_BRIDGE，100 萬、位移 0、嚴成本
  base_daily_v3_x2.csv.gz    同上，成本 ×2（引擎 COSTS['strict_x2']，做法同 S139 的 base_daily_x2）
  base_daily_v2.csv.gz       敏感度基底：v2（全期 10%）。內容＝S139 的 ../s139_hedge_2008_2026/base_daily.csv.gz（由同一程式重產，
                             各欄相對差 < 5e-10；差別只在 S139 寫檔留 10 位有效數字、這裡留 15 位，讀回四捨五入到分也和 v2 公布淨值逐日差 0）
  base_daily_v2_x2.csv.gz    v2 成本 ×2（對 S139 base_daily_x2.csv.gz 同上）
  build_base_v3.py           產生基底：python3 -I -B build_base_v3.py {v3|v2} {strict|strict_x2}
  base_check.json            四次產生的核對（併自 _chk_*.json）
  longlib.py                 共用成績單工具（用法見檔頭）
  verify_longlib.py          longlib 對 s75 v3／v2 公布值、S139、s134lib.dsr 的核對 → longlib_check.json
  s139_on_v3.py              S139 A／C 規則不改套到 v3（與 v2）基底 → s139_on_v3.json
  前提：連續面板快取 scratchpad/s75/cache_cont（../s75_continuous_2008_2026/build_panel.py；本次重建後 panel_check 與倉庫逐項相同）

二、基底欄位（每列＝一個交易日，2008-01-02～2026-10-22，共 4,618 列）
  date       交易日
  navC       帳戶收盤淨值（元，100 萬起）。v3 四捨五入到分＝../s75_continuous_2008_2026/v3_2026-11-25_limit7/nav_2008_2026_v3.csv.gz 的 V_BRIDGE
  navO       帳戶當天開盤、交易前的市值（持股×開盤價＋現金＋0050×開盤；引擎 eq_now(t)）。第一天 NaN
  stockfrac  收盤後個股市值 ÷ 帳戶淨值（其餘為 0050 與現金）。overlay 用「前一天」的值才不偷看
  e50C       0050 含息收盤指數（v2 銜接檔 e50_spliced.csv；v2、v3 相同）
  e50O       0050 含息開盤指數（2015 年前沒有開盤價，引擎以開盤＝收盤退路）
  exec_day   True＝SURGE 換股執行日（訊號日的次一交易日，開盤成交）
  sig_day    True＝SURGE 訊號日
  （欄位與 S139 base_daily.csv.gz 完全相同，可直接丟給 s135lib.overlay2）

三、核對結果
  v3 strict：記憶體淨值與讀回檔四捨五入到分，和 V_BRIDGE 逐日差 0（4,618 天）；全期年化 23.5017%、最大回撤 −49.9106%（2008-05-19→2008-11-20→2009-12-31）、
             期末 52,939,143、已出場 619 筆，與 results_v3.json 相同。
  v2 strict：與 v2 V_BRIDGE 逐日差 0；與 S139 基底各欄相對差 < 5e-10、旗標相同。x2 兩版也對 S139 x2 相同。
  longlib：55 項全過（全期／2008～2015H1／2019 起年化、回撤日期、期末、0050 年化、逐年 19 年、七段空頭（對公布淨值檔與 s75 results.json）、
           S139 的 CAGR／Sharpe／DSR／vol、s134lib.dsr 同式）。

四、口徑提醒
  longlib 的主 CAGR 是「年化 245 日」（Π(1+r)^(245/天數)−1），全期 v3＝23.44%；s75 公布的 23.50% 是日曆天寫法（365.25），longlib 另給 CAGR_cal 對帳。
  maxDD 含段前一天（基底日）；空頭段內跌幅照 s75 bear_block（段內第一天起算）。
  2015 年前 0050 沒有開盤價：開盤成交的 overlay 在 2015 年前請照章程事先寫明替代做法。

【MON-01 監控補註 2026-12-06】
- 2015-01-05 以前沒有 0050 開盤價，navO 裡的 0050 部分用當天收盤（e50O＝e50C）。拿 navO 決定開盤下單規模會小幅偷看；2015 前開盤成交的題目照章程改收盤成交。
- longlib 的 seg_table／train_valid／window 預設 n_trials＝1，DSR 不扣多重試驗；一律明確傳入研究中心累計試驗數，不得引用預設值算出的 DSR（longlib_check 的 0.869／1.0 只是工具驗證用）。
- 年化有兩種口徑：245 日（研究判定用）與日曆天（對外公布 23.50% 用），引用要寫明。


【總監補充 2026-12-06，MON-16 發現】longlib.bears() 的七段空頭是「段內」口徑：只在指定區間內找前高與谷底，谷底若在段外會被截斷。已知 2011 段真谷底在 2012-06-04（策略 −26.8%，段內 −24.7%），2018 段真谷底在 2019-01-04（−23.5%，段內 −22.4%）。比較各格相對深淺時，段內口徑仍可用（同一口徑）；但對外寫「最大跌幅」或「回復時間」時，要另用完整水下期（前高→谷底→回前高）並註明。
