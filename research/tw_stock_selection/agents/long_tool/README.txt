LONG-TOOL：2008～2026 長期引擎掛勾工具（longtool.py）
=====================================================
建立：2026-12-06（工程研究員，題號 LONG-TOOL）。不改任何既有檔、不連網、沒有 commit；一律 python3 -I -B。
狀態：初版驗收 36 項全過後，數據監控組 MON-07 判「有錯需修正」（MONITOR.txt 錯 1～5）。
      2026-12-06 已修正（第八節），驗收擴充為 56 項全過（longtool_check.json）。**要等監控組複查通過後才發給研究席使用。**

一、檔案
  longtool.py            工具本體（只讀 import s75lib／s10lib／s47lib／longlib；不寫任何檔）
  verify_longtool.py     驗收程式 → longtool_check.json（只寫這一個檔）
  longtool_check.json    驗收結果
  MONITOR.txt、monitor/   數據監控組 MON-07 的檢查（不是本題寫的）
  前提：連續面板快取 scratchpad/s75/cache_cont 要在。容器重置後先跑
        python3 -I -B ../s75_continuous_2008_2026/v3_2026-11-25_limit7/rebuild_cache.py（約 1 分鐘、0.9GB）。

二、做法（白話）
  不動原引擎檔案。工具在記憶體裡把 s10lib.simulate_s10 的原始碼複製一份，做 13 處字串替換後執行（同 s47lib、S57、build_base_v3 的做法）：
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
        .stats      引擎計數（n_buy、blk_limup 開盤漲停不買、blk_lot 整股買不起、blk_min 不到一半不買、shrunk 現金不足縮量、sell_defer_limdn 跌停順延、e50_cost…）
        .hook_warnings / .hook_warning_counts
                    size 掛勾開著時的警告清單／計數：'size_over_avail'（目標超過可用資金，引擎把預算縮到可用資金）、
                    'size_min_frac_skip'（實買不到目標一半而整筆不買）。原版本來就有這兩種情形，數目＝引擎計數（驗收 G2）。
        .account_log  帳戶掛勾每次回傳的動作（日期＋內容）
        .signals    每月名單（month、sig_date、targets）
        .meta       口徑、參數、哪些掛勾有開、引擎副本 sha256、執行秒數、峰值記憶體
  T.paths20(factory=None, **同 run 的參數) -> dict
      5 種本金（60／80／100／150／200 萬）× 位移 0～3 共 20 條，一次一條、跑完釋放；回傳每條的年化（日曆天口徑，同 results_v3）、回撤，及中位數、最小、最大、最差回撤。
      factory：有狀態的掛勾請給工廠函式（每條路徑呼叫一次，回傳掛勾 dict，例如 lambda: dict(account=make_ddcap())），狀態才不會帶到下一條。
  T.report(res_or_nav, n_trials, bench='base', sr_var_ann=0.25) -> dict
      = longlib.report：分段（2008-01～2015-06、2015-07～2018-12、2019-01～2026-10、全期）、訓練／驗證、七段空頭段內跌幅、逐年、Sharpe、Calmar、DSR。
      n_trials **必填、沒有預設**：一律填 agents/data_monitor/trial_ledger.csv 最後一列「累計試驗數」（加上本題格數）。不給會 TypeError、給 None 會 ValueError。
      bench：'base'（預設）＝**同一組參數**（version、cost、rule、shift、capital、sat_w、div、slots、sizing、lock、idle、band）但不加任何掛勾的原版帳戶，
             自動跑並快取（MON-07 錯 4 修正：MASK、shift≠0、改 div 等的無掛勾版本相對 base 差 0，驗收 G4）。
             'base' 只能配 run() 的結果；只給淨值 Series 時要自己傳 bench，否則 ValueError。也可給 '0050'、None 或任何 Series。
             有 bench 時多 'bench'、'vs_bench'（差，百分點）。
      年化 CAGR 是 245 日口徑（研究判定用）；CAGR_cal 是日曆天口徑（對外 23.50% 的寫法）。
  T.brief(rep)：把 report 縮成好印的小表。
  T.bench_nav(start_value=1e6)：0050 含息收盤（2008-01-02 起）。
  T.surge_rt(rule)：SURGE 排名表（selector 想用原分數時）。

四、掛勾（全部選填；每個掛勾收一個 ctx，回傳值如下）
  共同的 ctx 欄位（entry／exit／size／account）：
      P、t（列號）、date、version、mode（'account'｜'buy'｜'close'）、cash、v50（0050 部位市值）、B（底倉簿記）、
      pos：持股快照 {欄號: dict(v＝市值, sh＝股數, e＝進場列, sig＝訊號列, cost＝買進總成本, g＝持有期含息報酬指數(1＝進場價), gpk＝g 的最高, nm＝經過幾個換股月, flag, why)}
      nav_hist：到「前一天收盤」為止的淨值（ndarray）。改 ctx 不會改到引擎（都是複本）。
  各欄位是哪個時點的值（MON-07 錯 1 修正後；0050 真開盤價從 2015-01-05 才有，之前引擎以「當天收盤」當開盤）：
      ┌──────────┬───────────────────────────────┬──────────────────────────────────────────────┐
      │ 掛勾      │ 呼叫時點                         │ cash／v50／B／eq／sv                              │
      ├──────────┼───────────────────────────────┼──────────────────────────────────────────────┤
      │ account  │ 每天開盤、任何交易前               │ v50、B、cash、pos 一律是前一天收盤的值（工具把引擎已乘上的今天 0050 開盤除回去）；│
      │          │                               │ navO_today＝今天開盤估值，2015-01-05 前一律 NaN                         │
      │ entry    │ 執行日開盤、賣出與拉回之後、買進前    │ 2015-01-05 前 cash、v50、B 為 NaN；之後是開盤時點的真值                      │
      │ size     │ 同上、每一筆買進前                 │ 2015-01-05 前 cash、v50、B、eq、sv 為 NaN；之後是開盤時點的真值；                │
      │          │                               │ u（引擎自己的目標金額）照原引擎給，只能當金額基準，不要拿來當訊號                  │
      │ exit     │ 每天收盤                         │ 全部是當天收盤的值                                                    │
      └──────────┴───────────────────────────────┴──────────────────────────────────────────────┘
      引擎內部實際成交照舊（所以「無掛勾＝公布值」不受影響；驗收 G3 也確認加了探針掛勾結果逐位不變）。
      注意：entry／size 在換股日看到的 pos，已經過開盤的拉回減碼（減碼量由引擎依開盤估淨值決定）。exit 在訊號日收到的 pos 裡，排在目前這檔後面的持股 nm 還沒加 1。

  (1) selector(ctx) —— 選股函式替換。每個訊號日（訊號列 k，收盤後）呼叫一次。
      ctx：P、U、RT、k、t_exec（＝k＋1，執行日）、month（營收月）、date、score（該列 SURGE 分數，已套 15 日期限遮罩）、eligible（股池且有分數）、
           ranked_ma（股池＋還原收盤＞60 日線，依分數由高到低的欄號）、default_targets（原版名單，欄號）、default_keep（原版續抱集合＝ranked_ma 前 20）、shift
      回傳：None＝照原版；[代號字串或欄號, ...]＝新名單（順序＝買進優先順序；不可重複）；dict(targets=[...], keep=[...])＝另外換掉「續抱集合」
            （原版 E0：換股日不在 keep 的持股要賣；不給 keep 就沿用原版 L_MA 前 20 名）。
      注意：訊號日期不能改；回傳空 list＝當月不買（仍是換股日，照樣拉回底倉、照樣 E0 出場）；
            名單裡不在股池 U[k] 的股票引擎會直接略過；最多買 slots 檔（已持有的不重買）。只能用 ≤ k 的資料。
      例（S23 型：市場轉弱的月份新買改放 0050）：
          weak = {...訊號列 k 的集合...}
          T.run(selector=lambda c: [] if c.k in weak else None)          # 不買的錢引擎自動掃進 0050
      例（換選股：用自己的分數 myscore[t, j]）：
          def sel(c):
              s = myscore[c.k]; ok = np.flatnonzero(c.eligible & np.isfinite(s))
              return list(ok[np.argsort(-s[ok], kind='stable')][:10])
  (2) entry(ctx) —— 進場條件。每個執行日、買進前呼叫（候選＝當月名單扣掉已持有／當天剛賣的，已照名次排好）。
      ctx 另有：order（候選欄號 list）。
      回傳：**ctx.order 的子集合**（可刪、可重排；空 list＝今天不買）。加了不在 order 裡的股票（例如已持有的）、重複、或回傳 None → ValueError
            （MON-07 錯 2：舊版會直接蓋掉既有持股、錢憑空消失）。要換選股請用 selector。只能用 ≤ t−1 收盤的資料（t＝執行日，開盤成交）。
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
      ctx 另有：j、code、u（原版目標＝(開盤估淨值−B)÷div）、eq（開盤估淨值）、sv（衛星可用＝eq−B）、free（剩幾個空位）。
      回傳：這一檔的目標金額（元）。必須是**有限、≥ 0** 的數字（0＝這一檔不買）；NaN、負數、無限大、非數字 → ValueError（MON-07 錯 3）。
            之後仍照原引擎：可用資金不足就把預算縮到可用資金、整股進位、5% 成交值上限、**實買 < 目標一半整筆不買**。
            所以目標遠大於可用資金（例如 5×eq）時，幾乎每筆都會「不到一半不買」——工具會把這些記在 Result.hook_warnings，請一定要看。
      例（S51 S70_D8，每檔多押）：直接用參數 T.run(div=8)（已驗證＝s47lib.simulate_s47(ndiv=8)）；或 T.run(size=lambda c: c.u * 10 / 8)。
      例（單檔上限 12%）：T.run(size=lambda c: min(c.u, 0.12 * c.eq))   ← **錯誤示範（MON-07b R1 更正）**：2015-01-05 前 c.eq 是 NaN，Python 的 min(u, nan) 會默默回傳 u、不報錯，上限被跳過；c.cash > x 這類比較也會默默得到 False。
            2015 前請改用 nav_hist：T.run(size=lambda c: min(c.u, 0.12 * c.nav_hist[-1]))
  (5) account(ctx) —— 帳戶層規則。每個交易日開盤、任何交易之前呼叫。
      ctx 的 v50、B、cash、pos、nav_hist 全部是前一天收盤（見上表）；另有 navO_today（今天開盤估值，2015-01-05 前 NaN；
      只有開盤成交、且 2015-01-05 起的規則才可以用）。
      回傳 None 或 dict（可同時給多項）：
        flag='all' 或 [欄號,...]：今天開盤賣掉這些持股（原因記 why，預設 'account'）；
        block_buys=True：今天不買新股（只在換股日有意義；錢照樣掃進 0050＝「新買改放 0050」）；
        idle='e50'|'cash'：從今天起空位放 0050 或留現金（持續到下次改）。
      例（S8 型帳戶回撤上限，回撤 > 25% 清股、停買、留現金，回到 −10% 內恢復）——有狀態，寫成工廠函式：
          def make_ddcap(lo=-0.25, hi=-0.10):
              state = dict(on=False)
              def ddcap(c):
                  h = c.nav_hist; dd = h[-1] / h.max() - 1
                  if not state['on'] and dd < lo: state['on'] = True
                  elif state['on'] and dd > hi:
                      state['on'] = False; return {'idle': 'e50'}
                  return {'flag': 'all', 'why': 'ddcap', 'block_buys': True, 'idle': 'cash'} if state['on'] else None
              return ddcap
          T.run(account=make_ddcap())                                     # 每次 run 都呼叫 make_ddcap() 產生新的
          T.paths20(factory=lambda: dict(account=make_ddcap()))           # 每條路徑新的
      例（S54 型 0050 跌破 MA120 停買）：
          weak = P.E50 < 120 日均線（自己算，用 t−1）
          T.run(account=lambda c: {'block_buys': bool(weak[c.t - 1])})

  有狀態的掛勾（MON-07 錯 5）：工具本身沒有殘留狀態（驗收 F），但研究員寫的掛勾如果用模組層全域變數或同一個物件，
  狀態會從上一次 run 帶到下一次（連續 run、paths20 的 20 條路徑都會）。一律寫成工廠函式／class，每次 run（每條路徑）重建；paths20 用 factory=。

  不偷看提醒：工具不會檢查掛勾用了哪一天的資料（每個 ctx 都帶整個面板 P，含未來；MON-07 T2 偷看的 selector 年化 71%，照樣跑完）。
  selector 用 ≤ k、entry／account 用 ≤ t−1、exit 用 ≤ t（收盤），研究員自己負責；監控員請照這個時間點抽查。

五、驗收（longtool_check.json，56 項全過）
  A 不加掛勾＝公布：v3 與 v2 各自的 V_BRIDGE、V_MASK，逐日淨值（四捨五入到分）與 nav_2008_2026_v3／v2.csv.gz 差 0（4,618 天）、
    交易明細與 trades_v3／v2.csv.gz 逐筆相同（v3 V_BRIDGE 627 筆、v2 632 筆）、期末／年化／回撤／筆數與 results 檔相同；
    開盤淨值、個股比例、旗標與 long_base_v3 的 base_daily（v3／v2 × 嚴／×2 四份）相對差 < 1e-14；20 條路徑與 results_v3 逐條相同。
  B 參數直通＝既有引擎：div=8（S51 S70_D8）、idle='cash'（S54）、sat_w=0.6＋div=12 與 s47lib.simulate_s47 逐位相同；sizing='WN'＋lock（S8 主格寫法）與 s10lib.simulate_s10 逐位相同。
  C 掛勾換成與原版相同的函式（selector 回傳原名單／代號／加續抱集合、exit_replace 重寫 E0、entry 原樣、size 原樣、account 回 None 或 idle='e50'、全部一起、v2 也試）：結果逐位不變。
  D 會改變結果的掛勾（預期方向事先寫、跑完核對；其中 3 項初版預期寫得不精確，已在 json 的 original_expect 與程式註解照實記下原因後改寫）：
    D1 全期擋買 → 0 筆交易、第 3 天起逐日報酬與 0050 完全相同；D2 每檔金額減半 → 平均個股比例 0.42 倍、2020-10 前整股擋下變多；
    D3 月中停損 15% → 94 筆停損、平均持有 34.4→32.2 天、賣出都在觸發日之後；D4 回撤上限 25%（工廠函式版）→ 全期最大回撤 −49.9%→−33.5%（但年化 23.5%→9.1%，只是工具測試）；
    D5 只買前 5 名 → 平均持股檔數下降；D6 2010 前不進場 → 2010 前 0 筆。
  E report 不給試驗數會報錯；結果與 longlib 直接算相同。F 掛勾跑完再跑原版仍逐位相同（沒有殘留狀態）。
  G MON-07 修正（20 項）：
    G1 entry 回傳「加已持有」「重複第 1 名」「加不在候選的 2330」「None」→ 全部 ValueError；合法重排可跑。
    G2 size 回傳 NaN／負數／無限大／字串 → ValueError；回傳 0 → 0 筆；5×u → 有 size_over_avail 437、size_min_frac_skip 317 筆警告（＝引擎 blk_min），淨值恆正；
       原樣 c.u → 結果不變、警告數＝引擎計數。
    G3 account：ctx.B ＝前一天收盤 B（相對差 2e-16）、cash＋v50＋持股＝前一天收盤淨值（4e-16），navO_today 2015-01-05 前全 NaN、之後有限；
       entry／size：2015-01-05 前 cash、v50、B、eq、sv 全 NaN、之後有限；加探針掛勾結果逐位不變。
    G4 report(bench='base')：MASK、shift=2、sat_w=0.6＋div=12、idle='cash'、v2＋×2＋150 萬的無掛勾版本，相對 base 每一項差 0；只給 Series 用 'base' → ValueError。
    G5 工廠函式：兩次 run 各自新實例 → 結果相同；paths20(factory=...) 的 200萬|+3 路徑＝單獨用新實例跑的結果。

六、記憶體與執行時間（本容器，4 核）
  峰值記憶體約 1.34GB（面板載入就佔 1.3GB；之後每次 run 幾乎不增加）。單一程序上限 3GB：同一程序內「依序」跑多格沒問題，不要在同一程序平行開多份面板。
  面板載入約 5 秒；第一次某個 rule 的 SURGE 表約 1～2 秒（之後快取）；每次 run 約 0.3～1 秒（掛勾在 Python 逐筆呼叫，exit／account 掛勾約多 1～3 秒）；paths20 約 6～7 秒。
  驗收全部（約 100 次 run）約 41 秒。

七、已知限制（用這個工具的題目，報告都要照抄相關幾條）
  1. 股池只有上市（不含上櫃、創新板）；存活者偏誤：2013 起營收檔只有存活公司（偏樂觀），下市股只在面板有價格時才看得到（PLAN 第五節 4）。
  2. 2014 年以前除權息日報酬記 0（偏保守，PLAN 第五節 4）。
  3. 2020-10-26 以前只能買整張（引擎照原樣）：每檔金額小、或高價股，在 2020-10 前常買不起（stats['blk_lot']）。S51 這類「每檔金額不同」的題要註明。
  4. 0050 真開盤價從 2015-01-05 才有；之前引擎以開盤＝收盤代替（e50O＝e50C），所以 daily['navO'] 在 2015-01-05 前含當天 0050 收盤。
     掛勾 ctx 已處理（第四節表格）；但研究員若自己讀 Result.daily['navO']、P.E50O 做開盤規則，2015-01-05 前要照章程改收盤成交或寫明替代。
     引擎自己的買進金額 u（＝(開盤估淨值−B)÷10）在 2015-01-05 前也含當天 0050 收盤——這是原引擎與公布數字本來的做法，不是本工具造成的。
  5. 2015-06-01 前漲跌幅 7%（v3 已處理；v2 是全期 10% 的敏感度）。
  6. 2013 IFRS 斷點：V_BRIDGE 用 S71 的 B2 校正；重要題目另報 rule='MASK'（V_MASK）。
  7. 訊號日期固定（每月營收公布後的訊號列＋位移）；selector 只能換名單與續抱集合，不能換日期。月中只能賣、不能買（買進只發生在換股執行日）。
  8. 每個交易日只在「開盤」成交（買、賣、拉回）；沒有收盤成交模式（原引擎 exec_mode='open' 限定）。
  9. 帳戶掛勾的 flag 是「今天開盤賣」，決策只能用前一天收盤；開盤跌停的持股順延到可以賣的那天。
 10. 工具不檢查掛勾有沒有偷看未來資料（第四節最後一段）。
 11. DSR 一律要傳研究中心累計試驗數；本工具驗收（verify_longtool.py）裡用的試驗數（讀 trial_ledger.csv 最後一列）只是測試 report 機制，不是任何研究的試驗數。

八、MON-07 修正紀錄（2026-12-06）
  錯 1【中】account／entry／size 的 ctx 前視 → 選「(a) 改值＋NaN」的組合：account 的 v50、B 一律改成前一天收盤（全期都改，最乾淨，
        也和「只看前一天收盤」一致），navO_today 在 2015-01-05 前改 NaN；entry／size 在 2015-01-05 前 cash、v50、B、eq、sv 一律 NaN
        （這兩個掛勾在換股日開盤、拉回減碼之後，拉回量本身依含今天 0050 收盤的估值決定，無法乾淨地「除回去」，所以給 NaN 最安全）。
        引擎內部成交不變，「無掛勾＝公布值」驗收照過。README 原本寫「帳戶掛勾只看得到前一天收盤」在舊版不對，已依新行為改寫並寫明 2015-01-05。
  錯 2【中高】entry 回傳值檢查：必須是 ctx.order 的子集合且不重複，否則 ValueError（附原因與日期）。
  錯 3【低中】size 回傳 NaN／負數／非有限值／非數字 → ValueError；超過可用資金與「不到一半不買」記在 Result.hook_warnings／hook_warning_counts。
  錯 4【低中】report(bench='base') 改成同一組 12 個參數的無掛勾原版（快取）。
  錯 5【低】README 提醒有狀態掛勾要每次 run 重建；ddcap 範例改成工廠函式 make_ddcap()；paths20 新增 factory= 參數，每條路徑呼叫一次。

九、研究員使用規則（MON-07 MONITOR.txt 第六節 8 條；括號內是修正後工具已自動擋下或處理的部分）
  1. 工具完全不防前視（MON-07 T2：偷看的 selector 年化 71%、照樣跑完）。selector 只能用第 k 列（含）以前；entry、account 只能用 t−1 收盤
     以前；exit 只能用 t 收盤以前。不要從 ctx.P 拿 t+1 之後的列。監控員會抽查。
  2. 帳戶掛勾不要用 ctx.navO_today 做判斷（2015-01-05 起含今天開盤；之前已改 NaN）；要看帳戶水位就用 ctx.nav_hist（到前一天收盤）。
     （修正後 account 的 ctx.v50、ctx.B 已是前一天收盤；entry／size 的 v50、B、eq、sv、cash 在 2015-01-05 前為 NaN。）
     entry／size 不要用 v50、B、eq、sv、u 做「要不要買」的判斷（拿 u／eq 決定金額沒關係，原引擎本來就這樣做）。
  3. entry 掛勾只能回傳 ctx.order 的子集合（可刪、可重排），不能加股票、不能重複；要換選股請用 selector。（修正後違反會 ValueError。）
  4. size 掛勾一定回傳有限、非負的數字（修正後違反會 ValueError）；不要超過 ctx.sv，否則「實買 < 目標一半不買」會讓整筆不買
     （修正後會記在 Result.hook_warnings，一定要看）。
  5. 有狀態的掛勾（例如回撤上限）要寫成每次 run 都重新建立（工廠函式或 class），跑 paths20 前尤其要做到（用 factory=）；不要用模組層全域變數。
  6. 用 report 比原版時（修正後 bench='base' 已自動對齊 rule、shift、sat_w、div、slots、sizing、lock、idle、band、capital、version、cost）：
     如果想比的是別組參數的原版，就自己跑那組原版、把淨值當 bench 傳進去。
  7. 報告要照抄本 README 第七節的相關限制；DSR 的 n_trials 用 trial_ledger.csv 最後一列加上本題格數。
  8. 同一程序依序跑沒問題（1.34GB）；不要同時開兩份面板。

十、MON-07b 複查追加規則（2026-12-06，總監依監控報告）
  6.（改寫）2015-01-05 前，entry 與 size 掛勾不得讀 cash、v50、B、eq、sv（值為 NaN，比較與 min/max 會默默出錯而不報錯）；
     上限與比例一律用 c.nav_hist[-1]，例如 min(c.u, 0.12*c.nav_hist[-1])。u 只能當金額基準：只能乘常數或與 nav_hist 算出的上限取小，
     不得跨日比較或當門檻。帳戶掛勾不得用 navO_today 做判斷。
  9.（新增）每次 run 完必須看 res.hook_warning_counts，有警告就在 FINDINGS 寫出次數與原因。
  監控員檢查長期重跑題目時，必須逐一檢查掛勾是否違反第 1～9 條。


十一、總監補充（2026-12-06，LONG-S8 發現）
規則 10：bench='base' 會對齊 sat_w、slots、sizing 等參數。若測的就是這些參數本身（例如衛星 60%、每檔大小），vs_bench 會恆為 0，因為比的是同參數的原版自己。這種題目要明確傳 bench＝現行 W10_70 的淨值（例如 T.run() 不帶參數的結果），或自己相減。


【總監補充 2026-12-06，DATA-05 發現】2007-05～2009-12 從上櫃轉上市的約 40 檔，在 2008～2009 不在股池（asoul 上市檔沒有它們轉上市後的交易，data_panel 這段也沒有；共 15,656 個股票日 MK=0，2008～2009 每天約少 30～38 檔、占上市股 4～5%）；另 4733 在 2011～2014 缺 993 天、3080 整段缺（兩檔全期 SURGE 缺值，不影響選股）。2010-01-04 起由 data_panel 補齊，但 2010 年初暖機到 2010-03-11 訊號日才完成。影響估計：可能少約 6 筆進場（區間 3～8）、約 2 筆提前出場（含 2008-11 的 2033，2008 年報酬約少 1 個百分點），屬年報酬 ±1～2 個百分點的雜訊；2010-03 以後不受影響。本機無可補來源；證交所網站歷史查詢先前被擋（DATA-01），依規則不繞過，暫不補抓。詳見 agents/data05_pre2015_gap/REPORT.txt。
