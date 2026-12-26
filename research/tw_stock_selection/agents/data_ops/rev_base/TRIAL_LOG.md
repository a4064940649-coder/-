# 確認題登記前演練紀錄（用試建檔；目標 01-12 前全部走完，D-437 ②、D-438 ②）

資料組，2026-12-26 開始。試作資料放在 /home/user/gov07_trial/（倉庫外），基準包標明 synthetic＝true，不會被當成正式包。沒有連網、沒有跑引擎、沒有算報酬（試驗數 +0）。

**結論：建檔與組包已走通；引擎演練（T11）已准跑一次，由稽核部執行（D-441 ①），資料組不跑。每日封存等三步等稽核部定演練專用收件檔的格式（D-441 ③）。**

| 步驟 | 結果 | 時間 |
|---|---|---|
| 建檔程式測試 | 16 過 0 不過 | 數秒 |
| 1 試建營收基準檔（到 2026-11） | 過。10 月 1,865 家、11 月 1,874 家；更正未採用 10 月 5 家、11 月 0 家。雜湊 32dbc9bdbe4f | 數秒 |
| 2 建基準包（止日 2026-12-11） | 第一次做錯（見下），改路徑後過。除權息 12,689 筆 | 數秒 |
| 3 核對封存鏈（verify） | 過 | 數秒 |
| 4 組裝（fwd_inputs） | 過。包內營收檔雜湊＝第 1 步 | 38 秒，264 MB |
| 5 年度檔（只預覽，不封存） | 2026、2027 證交所與櫃買一致：243 天（307c67344254）、242 天（244337019bb9） | 數秒 |
| 6 上線前演練 T11（跑引擎） | **沒有做** | 上次同型執行約 46 秒、1.75 GB（D-214） |
| 7 每日封存、營收快照、利率封包 | **沒有做**：每一步都要稽核部的收件檔 | — |

止日取 12-11，是因為 0050 含息封存現在只到那天。

## 演練抓到的兩件事
1. **除權息資料夾指錯一層，程式不會停。** 給 raw/twt49u 時結束碼仍是 0，但包內除權息表是空的。正確是 `raw/twt49u/twse-exright`。正式建包後一定要看 twt49u.csv 的列數與最後一日。程式不改；改由資料組與稽核部各自核、各自簽，見 PRE_REG_CHECK.md（D-441 ②）。
2. **組裝要用有完整日 K 的倉庫。** 每日例行用的暫存 clone 沒有早年日 K 內容，組裝會停；改用 `raw/jb7k6295r7-bot_tw-stock-data` 就過。正式組裝前要先把它更新到基準包止日。

## 正式那次的指令（01-19～01-20）
```
cd /home/user/-/research/tw_stock_selection; R=<上游倉庫>; O=/home/user/gov07_final
python3 -I -B agents/data_ops/rev_base/build_rev_base.py --upstream $R --out $O/revbase          # 01-19 22:00 以後，先更新 R
python3 -I -B agents/gov07_confirm/fwd_archive.py init --forward <正式封存目錄> --upstream $R --commit <提交> --init-end <止日> --calendar <到止日的開市日檔> \
  --twt49u-dir raw/twt49u/twse-exright --reduce-csv raw/twse_reduce/twse_reduce_events.csv --deadline-dir raw/rev_deadline_exceptions \
  --e50-dir raw/e50_tr_official --twii /home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv --rev-base $O/revbase/REV_BASE.csv
wc -l <正式封存目錄>/inputs/_init/twt49u.csv; tail -1 <正式封存目錄>/inputs/_init/twt49u.csv      # 不能只有 1 行
```
開市日檔第一行是 date，其後每行一天，最後一天等於止日。0050 含息、除權息、減資三份封存要先更新到止日。

## T11 指令（D-441 ① 已准一次，稽核部執行；只跑這兩支）
```
O=/home/user/gov07_trial
python3 -I -B agents/gov07_confirm/fwd_inputs.py --pack $O/F --end 2026-12-11 --work $O/W2 --init-repo raw/jb7k6295r7-bot_tw-stock-data
python3 -I -B agents/gov07_confirm/forward_entry.py --end 2026-12-11 --start 2015-07-01 --rev-mode single --inputs $O/W2 --out $O/T11_out --cache $O/T11_cache
```
- 通過：2026-10-22 以前逐日和正式淨值相同，由稽核部比。之後那一段只記雜湊，沒有人讀內容（登記草稿 13.5）。
- 時段：台北 12-26 19:30～21:00，或 12-27 09:00 以後；開跑前 pgrep 兩次都是 0。
- 資料組 12-26 傍晚備妥：試作包雜湊 b2feaa4e1e7b，W2、T11_out、T11_cache 三個資料夾都還不存在（程式要求全新）。先前組裝過一次的 W 可拿來對：組裝雜湊 925d94ee289b。
