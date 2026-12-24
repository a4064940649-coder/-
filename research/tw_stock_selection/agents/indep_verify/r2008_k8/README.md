# R2008 K8 獨立版（獨立複核研究員；D-330 ④）

- 撰寫：台北 2026-12-24 12:20～12:40，白天只做輕量計算。名單程式約 3 秒、自測約 13 秒，nice 19。
- **沒有看 agents/r2008_redo/r2008lib.py、dev.py 的實作。**
- 規則只取自文件：
  - R2008 PREREG（efcd68e60819…）3.3、第四節、第五節；
  - PERIODS.txt（38e56b7985fb…，程式會核對雜湊）；
  - MON_R2008_CODE.txt 六 (3)、(5)、(6)；
  - governance/GOV07c_RULES_TEXT_DRAFT.txt 第 2～6、15 節；
  - agents/long_s17/PREREG.txt 第三節；
  - agents/s71_ifrs_bridge_oos/SPEC.json 的 B2 公式。
- B-VOL 與 σ* 呼叫 benchmark/benchlib.py（MON 准用）。
- 不算任何策略報酬，不讀禁讀路徑。

## 檔案

| 檔 | 內容 |
|---|---|
| k8_stats.py | ① 統計量與選格（s、σ*、NW 標準誤、Sharpe 差三種標準誤、Q1～Q5、鄰格、s̃、36 格表、凍結格） |
| k8_lists.py | ② 每月選股名單（A1／A2／A3 × B1／B2 × C3／C2／C1 × 位移 0～3）；只產名單 |
| selftest_result.json | k8_stats.py selftest 的輸出：固定種子亂數淨值，36 格 × 20 條路徑，加假容量旗標 |
| lists_U1_B2.csv.gz | 名單主口徑：DIV-U1、V_BRIDGE（B2），營收月 2008-01～2018-11，位移 0～3 |
| lists_N0_B2.csv.gz | 名單敏感度：DIV-N0、V_BRIDGE（B2） |
| SHA256SUMS | 以上各檔的 sha256 |

## ① k8_stats.py

```
python3 -I -B k8_stats.py run <research 目錄> <navs.csv(.gz)> <capflags.json> <輸出.json> [--boot 10000]
python3 -I -B k8_stats.py selftest <research 目錄> <輸出目錄>
```

### 輸入

- **navs.csv**：長表，欄位 `cell,cap,shift,date,nav`。
  - cell：G01～G36，依 PREREG 第四節格表。
  - cap：萬元，100、150、200、300、500。
  - shift：0～3。
  - nav：帳戶收盤淨值，已扣成本。
  - 每條路徑要含 DEV_START 當天，以及開發窗內每個面板交易日。
- **capflags.json**：`{"G01": false, …}`，true 表示「容量不可執行」，Q5 不過。

### 算法（寫死）

1. 開發窗與 Q4 兩段的起訖讀 PERIODS.txt，並核對 PERIODS.sha256。
2. 報酬：r_t＝ln(NAV_t／NAV_{t−1})。第一個報酬日是 DEV_START 的下一個交易日，最後一個是 DEV_END。
3. σ*：benchlib.sigma_star_from_returns(主跑簡單報酬, DEV_START, DEV_END)。主跑＝200 萬、位移 0。
4. B-VOL：benchlib.Data(start=DEV_START) 加 benchlib.b_vol(D, σ*)，月調整。
   - 每格一條 B-VOL，該格 20 條路徑都對它算。
   - B-VOL 淨值取在面板交易日上（兩邊日曆不同時，在面板日之間連乘）。
   - 兩邊日曆差幾天，記在 `calendar_days_only_bench` 與 `calendar_days_only_panel`。
   - r_B＝ln(B-VOL 淨值_t／B-VOL 淨值_{t−1})。
5. d＝r − r_B。s＝mean(d)／std(d, ddof＝1)×√245。
   - 格分數 s＝12 條判定路徑（200／300／500 萬 × 位移 0～3）s 的中位數。
   - 另報 s > 0 的條數。
6. Q4：同一個 σ* 與同一條 B-VOL，只取 PERIODS 的 Q4 兩段日期，各自算 s，再取 12 條判定路徑的中位數。
   - 第一段 2008-01-03～2012-12-28 的報酬；第二段 2013-01-02～2018-12-28。
7. 鄰格：只差一個維度一級。
   - A 維度另外兩級都算鄰格（2 格）；B 1 格；D 1 格；C 依 C1-C2-C3 次序取相鄰者（1 或 2 格）。
   - 合計每格 5～6 格。
   - s̃＝0.5×s＋0.5×median(鄰格 s)。
8. 合格條件：
   - Q1：s > 0，且 s > 0 的判定路徑 ≥ 9 條。
   - Q2：鄰格中 s > 0 的比例 ≥ 1/2。
   - Q3：主跑開發窗 MDD ≥ B-VOL 主跑開發窗 MDD − 0.05。兩者都以 DEV_START 當天淨值為起點。
   - Q4：兩段中位數都 > 0。
   - Q5：capflags 為 false。
9. 選格：合格格中 s̃ 最高者；同分依 s，再依格號小者。沒有合格格時寫「無」。
10. 標準誤（主跑）：
    - s 的 HAC 標準誤：√245 × NW_SE(mean d)／std(d, ddof＝1)。NW 用 Bartlett 權重，落後 5，分母 T。
    - Sharpe 差＝sharpe(r)－sharpe(r_B)，sharpe＝mean／std(ddof＝1)×√245。三種標準誤：
      - (a) Ledoit–Wolf（2008）HAC delta 法：動差用分母 T，Bartlett 落後 5；
      - (b) 循環區塊拔靴：成對重抽，區塊長 5，10,000 次，numpy default_rng(275)；
      - (c) Memmel 修正的 Jobson–Korkie。
    - `not_significant`：|差| < 2×max((a), (b))，照 MON 六 (3) 取較大者。
    - 凍結格對第二名、凍結格對 G01 也照同一套算。

### 輸出 json

- 每格欄位：sigma_star、paths（20 條：s、s_seg1、s_seg2）、s、n_pos_judge、q4_seg1、q4_seg2、neighbors、s_tilde、Q1～Q5、qualified、mdd_main、mdd_bvol_main、se_s_main_nw、sharpe_diff、se_diff_lw_hac、se_diff_boot、se_diff_jk_memmel、not_significant。
- 全題欄位：qualified（依選格順序排）、frozen、frozen_vs_second、frozen_vs_G01。

### 自測（selftest）

- 已知答案：
  - s 的公式；
  - NW 變異數與手算一致（< 1e-18）；
  - LW 與 JK 量級一致；
  - 鄰格表正確，例如 G01 的鄰格是 G02、G03、G07、G13、G25；每格 5～6 個。
- 亂數淨值：種子 20261224；開發窗 2,722 個報酬日，與 PERIODS 記的 2,723 個交易日相符；容量旗標約一成為 true。
  - 結果：凍結格 G10，合格 2 格（G10、G27）。
  - G01 的 s 標準誤 0.288，與 PREREG 粗估的 0.30 相符。
  - 自測時拔靴只做 200 次，正式比對用 10,000 次。

### 比對方式（D-330 ④）

- 把研究員 D8 乾跑的 36 × 20 條淨值轉成上述 navs.csv，連同同一份假容量旗標，用 `run` 跑一次。
- 布林值、條數、凍結格要完全相同；浮點數相對差 ≤ 1e-12；拔靴標準誤只比量級。
- **定義上可能和研究員不同的地方**（若不一致，先對這幾點，不得任一方自行改成相同）：
  1. s 的 NW 標準誤，用的是「平均數的 HAC 標準誤除以 std」這個近似；
  2. LW 的二階動差用分母 T；
  3. B-VOL 與面板日曆的對齊方式（第 4 點）；
  4. Q3 的 MDD 以 DEV_START 為起點、取路徑內最低點；
  5. Q4 第一段第一個報酬日是 2008-01-03。

## ② k8_lists.py

```
python3 -I -B k8_lists.py <research 目錄> <panel_cs.npz> <innov.npz> <除權息目錄> <輸出.csv> [--bridge B2|MASK] [--months 2008-01:2018-11] [--shifts 0,1,2,3]
```

### 輸入

- 面板：scratchpad/s75/cache_cont/panel_cs.npz（PX-N0；sha256 77a6aeee7c54…）與 innov.npz（940ce4b12680…）。截到 2026-10-22。
- 營收：raw/revenue_strategy/tw_revenue_ae3126d.csv.gz（REV-N0；解壓後與 02657e7c… 相同）。
- 除權息：
  - DIV-U1 用 agents/data_ops/dataver/DIV-U1/twse-exright；
  - DIV-N0 用 raw/twt49u/twse-exright；
  - 減資固定讀 raw/twse_reduce/twse_reduce_events.csv。

### 規則

- **面板衍生欄（規則文字 2.3～2.10、15.2、15.3）**：
  - EXRIGHT_FIX 兩條、REDUCE_FIX；
  - REF＝收盤－漲跌價差，不合理時用前一日的 CF；
  - R＝收盤／REF－1，|R| > 0.5 改用收盤對前一成交收盤，沒有值記 0；
  - G＝連乘；F_MA60＝G > 60 日均（要滿 60 筆）；RET20；V60（不在日 K 的日子為缺值，在日 K 但無成交的日子成交值當 0）。
- **股池**：上市、V60 ≥ 1,000 萬、當日有成交、收盤 ≥ 10、四碼且非 0 開頭、非 91 開頭、非創新板。
- **SURGE**：
  - D＝營收(m)－營收(m−12)，營收 ≤ 0 當缺值；μ、σ 用 D(m−1…m−24)，24 個都要有值，ddof＝1；σ 過小時為缺值。
  - A1＝(D－μ)／σ；A2＝D／σ；A3 的 D 改用近 3 個月合計的年增金額。
  - V_BRIDGE（B2）：
    - j_n(y)＝ln(y 年前 n 個月合計 ÷ y−1 年最後 n 個月合計)；
    - a_n＝j_n(2013)－中位數(j_n(2008…2012))，至少要有 3 年；k_n＝max(1, exp(a_n))；
    - 營收月 2013-01 用 n＝1、2013-02 用 n＝2、2013-03 起用 n＝3。
    - 跨斷點的營收月（A1、A2 為 2013-01～2015-12；A3 為 2013-01～2016-02）把 2012-12 以前的營收乘上 k_n 後重算；k 缺值的公司這幾個月缺值。
  - MASK：2013 年的單月 D、2013-01～2014-02 的 3 個月合計 D 設為缺值。
- **訊號日（A10）**：期限日＝次月 10 日（例外表 apply＝1 時取兩者較晚）。期限列＝期限日（含）起第一個交易日，訊號列＝期限列＋1，再加位移。
  - 有效月＝k0 ≥ 61，而且未位移的訊號列 k0 上，股池內該 A 分數有值的 ≥ 50 檔。
- **名單**：
  - 候選池：C3、C2 為「股池 ∩ 分數有值 ∩ 季線上」；C1 為「股池 ∩ 分數有值」（不看季線）。
  - 依分數由高到低排，同分依欄位順序（代號排序，stable），取前 N 名（B1：N＝10；B2：N＝20）。
  - 再篩 RET20 > 門檻（C3 為 0.10，C2、C1 為 0），最多 10 檔，依名次，不遞補。
  - E0 續抱集合 hold20＝季線上候選池的前 20 名，各 C 相同（MON 六 (6)）。
- **輸出欄**：`month,shift,k,sig_date,A,B,C,valid,n_pool,n_buy,buy,hold20`（buy、hold20 以空白分隔、依名次排）。

### 正向對照：與 S75 既有名單逐月相同

- 拿 G01（A1-B1-C3、位移 0）對 agents/s75_continuous_2008_2026/signals.csv（G01＝現行規則；用 DIV-N0）比訊號列、訊號日與入選名單：
  - V_BRIDGE：2008-01～2026-09 共 225 個月中 224 個月相同。開發窗（2008-01～2018-11）131 個月全部相同。
  - V_MASK：189 個月中 188 個月相同。
  - 唯一不同的是 2026-05（多出 2885）。原因是本程式沒有實作 2026-01 起的 15 日期限遮蔽（INS15_MASK），不在開發窗內。
- 這證明面板衍生欄、股池、SURGE（含 B2）、A10、排序與 C3 篩選，都和引擎一致。
- C1、C2、B2、A2、A3 沒有既有結果可對，只能靠與研究員的名單比對。

### 主口徑名單（lists_U1_B2.csv.gz）

- 營收月 2008-01～2018-11，位移 0～3，共 9,432 列。
- valid＝0 只有 A3 的 2008-01、2008-02，與 PREREG「SM3 2008-01、02 沒有訊號」一致。
- U1 對 N0：518 列、55 個月的買進名單不同。這是除權息修正改變了 G、季線與 RET20 所致，屬預期。

### 比對方式

- 研究員從 r2008lib 輸出同格式的名單後，逐列比 buy 與 hold20 是否完全相同。
- MON 建議至少任抽 12 個月；本檔已產出全部月份，可以全部比。
