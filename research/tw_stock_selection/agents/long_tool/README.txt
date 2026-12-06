LONG-TOOL：2008～2026 長期引擎掛勾工具（longtool.py）
=====================================================
建立：2026-12-06（工程研究員，題號 LONG-TOOL）。不改任何既有檔、不連網、沒有 commit；一律 python3 -I -B。
狀態：驗收 36 項全過（longtool_check.json）。**要等數據監控組檢查（MONITOR.txt）通過後才發給研究席使用。**

一、檔案
  longtool.py            工具本體（只讀 import s75lib／s10lib／s47lib／longlib；不寫任何檔）
  verify_longtool.py     驗收程式 → longtool_check.json（只寫這一個檔）
  longtool_check.json    驗收結果
  前提：連續面板快取 scratchpad/s75/cache_cont 要在。容器重置後先跑
        python3 -I -B ../s75_continuous_2008_2026/v3_2026-11-25_limit7/rebuild_cache.py（約 1 分鐘、0.9GB）。

二、做法（白話）
  不動原引擎檔案。工具在記憶體裡把 s10lib.simulate_s10 的原始碼複製一份，做 11 處字串替換後執行（同 s47lib、S57、build_base_v3 的做法）：
  多記開盤淨值 navO、接上 s47 的「每檔份數 div」「空位留現金 idle」，以及五種掛勾。每一處替換都先檢查「原始碼裡剛好出現一次」，原引擎改版時會直接報錯，不會默默跑錯。
  掛勾都不給時，結果與原引擎逐位相同（見第五節）。
  面板只載入一次；v3／v2 只差漲跌停陣列（2015-06-01 前 7%、2008-10-13～10-24 跌幅 3.5%），切換口徑不必重載。

三、函式與簽名
  import sys; sys.path.insert(0, '<repo>/research/tw_stock_selection/agents/long_tool'); import longtool as T

  T.panel() -> (P, U)
      連續面板（2008-01-02～2026-10-22，上市、不含創新板）與股池布林矩陣 U[t, j]。掛勾要自己算訊號時用（P.C 收盤、P.O 開盤、P.G 還原收盤、
      P.E50 0050 含息、P.IDX 日期、P.COLS 代號、P.ci 代號→欄號、P.t0 第一個回測列）。
  T.run(version='v3', cost='strict', rule='B2', shift=0, capital=1e6,
        selector=None, entry=None, exit=None, exit_replace=False, size=None, account=None,
        sat_w=0.7, div=None, slots=10, sizing='W10', lock=False, idle='e50', band=0.10, keep_signal=False) -> Result
      version  'v3'（主口徑，預設）｜'v2'（敏感度：全期漲跌幅 10%）
      cost     'strict'（嚴成本，預設）｜'x2'（成本 ×2；= 引擎 COSTS['strict_x2']）
      rule     'B2'＝V_BRIDGE（預設）｜'MASK'＝V_MASK
      shift、capital：位移（訊號日往後 0～3 天）、本金
      sat_w、div、slots、sizing、lock、band：衛星比例、每檔＝衛星÷div（None＝照 sizing）、最多幾檔、'W10'|'W7'|'WN'、底倉鎖定、拉回帶寬
      idle     'e50'（空位買 0050，原版）｜'cash'（0050 只維持在底倉簿記 B，其餘留現金、利率 0；= S54 的寫法）
      Result 欄位：
        .nav        逐日收盤淨值（Series）
        .daily      DataFrame：navC（收盤淨值）、navO（當天開盤交易前市值）、stockfrac（收盤個股市值÷淨值）、B（底倉簿記）、npos（持股檔數）、
                    e50C／e50O（0050 含息收盤／開盤指數）、exec_day、sig_day
        .trades     交易明細（欄位同 trades_v3.csv.gz：sig_t ent_t exit_t cost proceeds why shares code ret pnl hold_days sig_date ent_date exit_date market score）
        .trades_j   同上多一欄 j（欄號）
        .stats      引擎計數（n_buy、blk_limup 開盤漲停不買、blk_lot 整股買不起、sell_defer_limdn 跌停順延、e50_cost、avg_npos…）
        .account_log  帳戶掛勾每次回傳的動作（日期＋內容）
        .signals    每月名單（month、sig_date、targets）
        .meta       口徑、參數、哪些掛勾有開、引擎副本 sha256、執行秒數、峰值記憶體
  T.paths20(**同 run 的參數) -> dict
      5 種本金（60／80／100／150／200 萬）× 位移 0～3 共 20 條，一次一條、跑完釋放；回傳每條的年化（日曆天口徑，同 results_v3）、回撤，及中位數、最小、最大、最差回撤。
  T.report(res_or_nav, n_trials, bench='base', sr_var_ann=0.25) -> dict
      = longlib.report：分段（2008-01～2015-06、2015-07～2018-12、2019-01～2026-10、全期）、訓練／驗證、七段空頭段內跌幅、逐年、Sharpe、Calmar、DSR。
      n_trials **必填、沒有預設**：一律填 agents/data_monitor/trial_ledger.csv 最後一列「累計試驗數」（加上本題格數）。不給會 TypeError、給 None 會 ValueError。
      bench：'base'＝同口徑（同 version、cost、本金）不加掛勾的原版帳戶（預設）｜'0050'｜None｜任何 Series。有 bench 時多 'bench'、'vs_bench'（差，百分點）。
      年化 CAGR 是 245 日口徑（研究判定用）；CAGR_cal 是日曆天口徑（對外 23.50% 的寫法）。
  T.brief(rep)：把 report 縮成好印的小表。
  T.bench_nav(start_value=1e6)：0050 含息收盤（2008-01-02 起）。
  T.surge_rt(rule)：SURGE 排名表（selector 想用原分數時）。

四、掛勾（全部選填；每個掛勾收一個 ctx，回傳值如下）
  共同的 ctx 欄位（entry／exit／size／account）：
      P、t（列號）、date、version、cash、v50（0050 部位市值）、B（底倉簿記）、
      pos：持股快照 {欄號: dict(v＝目前市值, sh＝股數, e＝進場列, sig＝訊號列, cost＝買進總成本, g＝持有期含息報酬指數(1＝進場價), gpk＝g 的最高, nm＝經過幾個換股月, flag, why)}
      nav_hist：到「前一天收盤」為止的淨值（ndarray）。改 ctx 不會改到引擎（都是複本）。

  (1) selector(ctx) —— 選股函式替換。每個訊號日（訊號列 k，收盤後）呼叫一次。
      ctx：P、U、RT、k、t_exec（＝k＋1，執行日）、month（營收月）、date、score（該列 SURGE 分數，已套 15 日期限遮罩）、eligible（股池且有分數）、
           ranked_ma（股池＋還原收盤＞60 日線，依分數由高到低的欄號）、default_targets（原版名單，欄號）、default_keep（原版續抱集合＝ranked_ma 前 20）、shift
      回傳：None＝照原版；[代號字串或欄號, ...]＝新名單（順序＝買進優先順序）；dict(targets=[...], keep=[...])＝另外換掉「續抱集合」
            （原版 E0：換股日不在 keep 的持股要賣；不給 keep 就沿用原版 L_MA 前 20 名）。
      注意：訊號日期不能改（照原版每月營收公布後的訊號列）；回傳空 list＝當月不買（仍是換股日，照樣拉回底倉、照樣 E0 出場）；
            名單裡不在股池 U[k] 的股票引擎會直接略過；最多買 slots 檔（已持有的不重買）。只能用 ≤ k 的資料。
      例（S23 型：市場轉弱的月份新買改放 0050）：
          weak = {...訊號列 k 的集合...}
          T.run(selector=lambda c: [] if c.k in weak else None)          # 不買的錢引擎自動掃進 0050
      例（換選股：用自己的分數 myscore[t, j]）：
          def sel(c):
              s = myscore[c.k]; ok = np.flatnonzero(c.eligible & np.isfinite(s))
              return list(ok[np.argsort(-s[ok], kind='stable')][:10])
  (2) entry(ctx) —— 進場條件。每個執行日、買進前呼叫（候選＝當月名單扣掉已持有／當天剛賣的，已照名次排好）。
      ctx 另有：order（候選欄號 list）。回傳：欄號 list（可刪、可重排；空 list＝今天不買）。只能用 ≤ t−1 收盤的資料（t＝執行日，開盤成交）。
      例：T.run(entry=lambda c: [j for j in c.order if P.RET20[c.t - 1, j] < 0.5])
  (3) exit(ctx) —— 出場條件（含月中出場）。每個交易日收盤、對每檔「還沒被標記要賣」的持股呼叫；標記後次一交易日開盤賣（開盤跌停或無開盤順延）。
      ctx 另有：j、code、p（這一檔的快照，v／g 已是今天收盤）、is_sig（今天是不是訊號日）、x_default（原版 E0 今天要不要賣）。
      回傳：False／None＝不賣；True＝賣（原因記 'hook'）；字串＝賣、原因記這個字串（不要用 'open_end'、'delist'）。
      exit_replace=False（預設）：原版 E0 先判斷，原版沒要賣的才問掛勾（＝「額外出場」）。exit_replace=True：完全不用原版條件，只用掛勾。
      月中賣出的錢掃進 0050，要到下個換股日才補買（原引擎行為）。
      例（S57 型 D_MA2：非換股日收盤跌破條件就賣）：
          MA2 = ...（布林矩陣 [t, j]，只用到 ≤ t 的資料）
          T.run(exit=lambda c: (not c.is_sig) and bool(MA2[c.t, c.j]) and 'ma2')
      例（停損 15%）：T.run(exit=lambda c: c.p['g'] < 0.85 and 'stop15')
  (4) size(ctx) —— 每筆買進金額／權重。每一筆買進前呼叫。
      ctx 另有：j、code、u（原版目標＝(開盤估淨值−B)÷div）、eq（開盤估淨值）、sv（衛星可用＝eq−B）、free（剩幾個空位）、order 不提供。
      回傳：這一檔的目標金額（元）。之後仍照原引擎：現金不足就縮、整股進位、5% 成交值上限、實買 < 目標一半不買。
      例（S51 S70_D8，每檔多押）：直接用參數 T.run(div=8)（已驗證＝s47lib.simulate_s47(ndiv=8)）；或 T.run(size=lambda c: c.u * 10 / 8)。
      例（單檔上限 12%）：T.run(size=lambda c: min(c.u, 0.12 * c.eq))
  (5) account(ctx) —— 帳戶層規則。每個交易日開盤、任何交易之前呼叫；只看得到前一天收盤以前的資料（nav_hist 最後一筆＝前一天收盤）。
      ctx 另有：navO_today（今天開盤估值；含今天開盤價，**只有開盤成交、且 2015 年後的規則才可以用**，2015 前 0050 開盤＝收盤會偷看）。
      回傳 None 或 dict（可同時給多項）：
        flag='all' 或 [欄號,...]：今天開盤賣掉這些持股（原因記 why，預設 'account'）；
        block_buys=True：今天不買新股（只在換股日有意義；錢照樣掃進 0050＝「新買改放 0050」）；
        idle='e50'|'cash'：從今天起空位放 0050 或留現金（持續到下次改）。
      例（S8 型帳戶回撤上限，回撤 > 25% 清股、停買、留現金，回到 −10% 內恢復）：見 verify_longtool.py 的 ddcap()。
      例（S54 型 0050 跌破 MA120 停買）：
          weak = P.E50 < 120 日均線（自己算，用 t−1）
          T.run(account=lambda c: {'block_buys': bool(weak[c.t - 1])})

  不偷看提醒：工具不會檢查掛勾用了哪一天的資料。selector 用 ≤ k、entry／account 用 ≤ t−1、exit 用 ≤ t（收盤），研究員自己負責；監控員請照這個時間點抽查。

五、驗收（longtool_check.json，36 項全過）
  A 不加掛勾＝公布：v3 與 v2 各自的 V_BRIDGE、V_MASK，逐日淨值（四捨五入到分）與 nav_2008_2026_v3／v2.csv.gz 差 0（4,618 天）、
    交易明細與 trades_v3／v2.csv.gz 逐筆相同（v3 V_BRIDGE 627 筆、v2 632 筆）、期末／年化／回撤／筆數與 results 檔相同；
    開盤淨值、個股比例、旗標與 long_base_v3 的 base_daily（v3／v2 × 嚴／×2 四份）相對差 < 1e-14；20 條路徑與 results_v3 逐條相同。
  B 參數直通＝既有引擎：div=8（S51 S70_D8）、idle='cash'（S54）、sat_w=0.6＋div=12 與 s47lib.simulate_s47 逐位相同；sizing='WN'＋lock（S8 主格寫法）與 s10lib.simulate_s10 逐位相同。
  C 掛勾換成與原版相同的函式（selector 回傳原名單／代號／加續抱集合、exit_replace 重寫 E0、entry 原樣、size 原樣、account 回 None 或 idle='e50'、全部一起、v2 也試）：結果逐位不變。
  D 會改變結果的掛勾（預期方向事先寫、跑完核對；其中 3 項初版預期寫得不精確，已在 json 的 original_expect 與程式註解照實記下原因後改寫）：
    D1 全期擋買 → 0 筆交易、第 3 天起逐日報酬與 0050 完全相同；D2 每檔金額減半 → 平均個股比例 0.42 倍、2020-10 前整股擋下變多；
    D3 月中停損 15% → 94 筆停損、平均持有 34.4→32.2 天、賣出都在觸發日之後；D4 回撤上限 25% → 全期最大回撤 −49.9%→−33.5%（但年化 23.5%→9.1%，只是工具測試）；
    D5 只買前 5 名 → 平均持股檔數下降；D6 2010 前不進場 → 2010 前 0 筆。
  E report 不給試驗數會報錯；結果與 longlib 直接算相同。F 掛勾跑完再跑原版仍逐位相同（沒有殘留狀態）。

六、記憶體與執行時間（本容器，4 核）
  峰值記憶體約 1.34GB（面板載入就佔 1.3GB；之後每次 run 幾乎不增加）。單一程序上限 3GB：同一程序內「依序」跑多格沒問題，不要在同一程序平行開多份面板。
  面板載入約 5 秒；第一次某個 rule 的 SURGE 表約 1～2 秒（之後快取）；每次 run 約 0.3～1 秒（掛勾在 Python 逐筆呼叫，exit 掛勾約多 1～3 秒）；paths20 約 7 秒。
  驗收全部（約 50 次 run）28 秒。

七、已知限制（用這個工具的題目，報告都要照抄相關幾條）
  1. 股池只有上市（不含上櫃、創新板）；存活者偏誤：2013 起營收檔只有存活公司（偏樂觀），下市股只在面板有價格時才看得到（PLAN 第五節 4）。
  2. 2014 年以前除權息日報酬記 0（偏保守，PLAN 第五節 4）。
  3. 2020-10-26 以前只能買整張（引擎照原樣）：每檔金額小、或高價股，在 2020-10 前常買不起（stats['blk_lot']）。S51 這類「每檔金額不同」的題要註明。
  4. 2015 年以前沒有 0050 開盤價：引擎以開盤＝收盤代替（e50O＝e50C），所以 navO 在 2015 前含當天 0050 收盤；開盤成交的帳戶規則在 2015 前要照章程改收盤成交或寫明替代。
  5. 2015-06-01 前漲跌幅 7%（v3 已處理；v2 是全期 10% 的敏感度）。
  6. 2013 IFRS 斷點：V_BRIDGE 用 S71 的 B2 校正；重要題目另報 rule='MASK'（V_MASK）。
  7. 訊號日期固定（每月營收公布後的訊號列＋位移）；selector 只能換名單與續抱集合，不能換日期。月中只能賣、不能買（買進只發生在換股執行日）。
  8. 每個交易日只在「開盤」成交（買、賣、拉回）；沒有收盤成交模式（原引擎 exec_mode='open' 限定）。
  9. 帳戶掛勾的 flag 是「今天開盤賣」，決策只能用前一天收盤；開盤跌停的持股順延到可以賣的那天。
 10. 工具不檢查掛勾有沒有偷看未來資料（第四節最後一段）。
 11. DSR 一律要傳研究中心累計試驗數；本工具驗收（verify_longtool.py）裡用的 4,249 只是測試 report 機制，不是任何研究的試驗數。
