# N07b F-CAP 正式掃描執行清單（只跑一次）

策略研究部，2026-12-25 台北 01:55。

- **執行時間**：台北 09:00 以後，**等總監通知才開跑**（D-350）。
- **程式**：fcaplib.py、fcap.py、test_fcap.py。CODE.sha256 檔本身的 sha256 為 bfad3736d7a7…，三支程式不得改動。
- **帳本**：N07b 在序 405。
- **本清單只列程序**，不含任何比例或報酬。

## 一、開跑前（逐項打勾；任一不符即停，報總監）

1. **時段**
   - 台北時間 ≥ 09:00，且不在 18:15～19:10、21:25～21:45、06:25～06:55。
   - 已收到總監通知。
   - 程式本身只擋 08:00～08:50、18:15～19:10（fcap.blocked_time）；其餘時段由人工確認。
2. **沒有其他重程式**
   - `pgrep -af python` 沒有其他 python 重程式（R2008、S-SURV 等）。
   - 可用記憶體 ≥ 3GB（`free -m`）。
3. **同步**
   - `git fetch` 後，以 `git merge --ff-only` 同步到最新。不 merge、不 rebase、不 autostash。
4. **核對雜湊**（`sha256sum`，結果貼進執行紀錄）

   | 檔 | 應為 |
   |---|---|
   | CODE.sha256 本身 | bfad3736d7a7…（全碼以 `sha256sum CODE.sha256` 實測） |
   | fcaplib.py | aba155f366bb153f3c37e61c78cd7abd7efd56a4a1eb035ff5f06906137b0519 |
   | fcap.py | 3719a44936d3185bc48358a572368b26b60ab004490914b219ef4d4e97c2c72d |
   | test_fcap.py | 613080a73cb459a025f2e34f2b2f0d937206326f86cfdaf2a1229d9bef3945eb |
   | PREREG.txt | 1550f2195ff195846401d2e0d365e16163d9e7bb9c8c124afac6f8a6e357e3d4（＝PREREG.sha256） |

   資料檔雜湊由程式自己核（fcap.gates_real）：DATA_SHA 共 10 個檔，含營收 REV-N0、除權息 DIV-N0 的總表與 156 個月檔、處置名單、0050 含息、減資、加權指數兩份、期限例外、INS15、股票清單；另核 12 個全額交割／變更交易年檔與封存 clone HEAD 3223a615…。**任何一檔不符，程式就拒跑；不得改雜湊重跑**（D-346）。
5. **程式已 commit**
   - `git status --short -- agents/n07b_bear_contra_cap/` 中，三支程式、CODE.sha256、PREREG 都沒有改動（fcap.py 也會自己檢查）。
6. **帳尾：開跑前讀當時的帳尾並記錄，不得照抄舊值**
   - 治理組今晚補入了備註列，帳尾序號與 N_upper 會變。
   - 執行 `python3 -I -B -c "import sys; sys.path.insert(0,'.'); import fcap; print(fcap.ledger_meta())"`（在題目目錄），把帳尾序號、N、N_upper 記進執行紀錄。
   - 程式用嚴格讀法：自序 276 起逐列相接，讀不到就拒跑。
   - 結果 meta 會再記一次，兩者須相同。
7. **舊結果與暫存**
   - FCAP_RESULT.json、CSTAR.txt 都不存在（程式也會擋）。
   - RUN_LOG.txt 沒有「正式開始」而無「正式完成」的紀錄（程式也會擋）。
   - scratchpad/n07b/fcap 底下沒有舊的面板快取。若有，先列出檔名再刪，以免混用。

## 二、執行

```
cd research/tw_stock_selection/agents/n07b_bear_contra_cap
export GIT_NO_LAZY_FETCH=1
nice -n 19 python3 -I -B fcap.py
```

- 程式內含實體記憶體看門狗：超過 3GB，或跨入 08:00～08:50、18:15～19:10，就中止。中止後須由總監決定是否重跑，不得自行重跑。
- 面板會從封存 clone 重建在 scratchpad/n07b/fcap/cache。meta 記錄的 panel_cs_npz_sha256 預期等於 fe45bc80efdbc054d9f1f51367679d6d7a5907805aeb16411b089a05e21b6050。依據是 agents/indep_verify/N07B_PANEL_EQUIV.md 第三節：同一 HEAD、同一建置程式；面板窗內 8 個陣列，在共同的 2,142 個代號上逐格相同。若不同，**先停下報總監**，不得逕行解讀結果。
- 預計耗時：面板重建數分鐘，加上 184 次 E0 模擬（每次約 1 秒）。峰值記憶體約 1.4GB。

## 三、跑完：先提交，再打開

1. **不看內容先提交**：`git add` 只加 FCAP_RESULT.json、CSTAR.txt、RUN_LOG.txt，然後
   `git commit --only -m "N07b F-CAP 正式結果（未開啟）…" -- 這三個檔`，fast-forward 推上，`git show --stat` 核對只含這三個檔。
2. 提交之後才打開 CSTAR.txt 與 FCAP_RESULT.json 的 summary。
3. 刪除 scratchpad/n07b/fcap 底下的中間檔（面板快取）。
4. 判讀：
   - **找不到 C\***：整題停在 0 格（PREREG 第十節）。先報總監，不延伸掃描範圍、不放寬 60%、不改連續格數、不改 K、不改零股、不補格。
   - **找到 C\***：對外一律寫「約 X 萬元以上，以 2016～2021 股價計」。另報嚴格口徑的 C* 與敏感度加註，以及累積淨值口徑（只供對照，不進 CSTAR.txt）。
   - **C\* 高於產品擁有者實際帳戶資金**：先報總監，告知產品擁有者後再決定是否跑訓練（PREREG 第十節，MON S5）。
5. 寫 FCAP_RESULT.md：比例、次數與 C*，不含任何報酬。寫明 C* 是 2016～2021 股價水位下的門檻，有效樣本是 off 段數，不是建籃次數。送稽核部抽核。

## 四、之後（不在本清單）

- 有 C* 時，下一步依序為：稽核部核訓練程式第四輪 → 真實 k_checks → commit K_CHECKS.json → 總監排定訓練時段。
