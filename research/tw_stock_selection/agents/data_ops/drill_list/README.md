# 出名單演練的沙盒與比對（資料組，2026-12-28；D-503 ②；待稽核部核）

**一句話**：先建沙盒，照它產生的 `RUNBOOK_DRILL.md` 從頭貼，貼完跑比對。全程不連網，寫入都在沙盒裡。

## 1. 建沙盒（約 10 秒，每個約 330 MB）
```bash
cd /home/user/-/research/tw_stock_selection
D=/home/user/ops_drill/run_$(date +%m%d_%H%M%S)
python3 -I -B agents/data_ops/drill_list/drill_box.py make $D
```
- 1/7 由資料組 13:15 前建好，把 `$D/RUNBOOK_DRILL.md` 的路徑交給策略研究員。
- 演練版由**當時**的 1/12 指令表自動產生，只換日期與路徑，所以指令表再改也不必另外改它；開頭會寫指令表的雜湊。
- 印「找不到（或不只一處）」就停：表示指令表或名單程式改過，叫資料組改這支，不要手改。

## 2. 照貼
策略研究員貼第 0～10 段（第 8b 段除外），再依分工貼 10b～12。第 8b 段由獨立複核貼**同一份**演練版。第 13 段 `step=13-disp` 不用貼，短表另有自己的演練。

**和真的那一晚不同，但在演練裡是正常的**

| 段 | 演練會看到 |
|---|---|
| 1、2 | 對沙盒自己更新，快照永遠是 12-11 19:01；「抓之前缺 0」 |
| 5 | 一開始就不連官方；會提醒官方快照不是今天抓的 |
| 6 | 列出 1 家：2886 兆豐金，補進去名單相同 |
| 8b | 有分數的檔數 567 對 566，差的就是 2886；結論要是「全部相符」 |
| 8e | 結束碼 10，列出第 4 名 5203 訊連（沒有入選）；不擋交表 |
| 10 | 處置股比的是現在的公告，不是 12 月的，結束碼 0、3、10 都可能 |
| 10b | 照貼，填 `--delivered 是`，**紀錄檔位置不要改**（沙盒裡本來就是複本） |
| 11a | perf 那一行正常；漲跌欄全是空的（當晚還沒有下單日） |
| 11b | 印【可以上傳】、結束碼 0（2026-12-30 起 top20 多了漲跌欄，會和開工前不同） |
| 12 | 推到沙盒裡的假倉庫 |

其他任何一段不過，就照真的處理：停下、報總監。

## 3. 比對
```bash
python3 -I -B agents/data_ops/drill_list/drill_box.py check $D; echo "比對結束碼 $?"
```
**算通過**：印【通過】、結束碼 0。比的是（稽核部 MON_D503_DOCS_CHECK.txt 第四節）：
1. 兩個 csv 和正式名單逐位元組相同。
2. 兩個 json 每一欄相同，只准路徑（含快照編號）與檔案編號不同；不同的每一欄都會印出來。
3. 下單表用假帳戶（空手、300 萬），和 `FAKE_OWNER_ORDERS_2026-12.csv` 比動作、代號、股數、價格。
4. 另外多比策略模擬帳戶的兩張單：只准「沒成交處理」「備註」兩個說明文字欄不同（12 月以後改過寫法）。
5. 正式的名單、封存、網站資料、紀錄檔 206 個，和建沙盒前雜湊相同。有變就查是誰改的；別人同時在做事也會變。

**假帳戶的金額是自編的，不得取自或近似真實數字；進倉庫的檔案與提交訊息不寫它和正式下單表比起來如何（D-505）。**

正式的產品擁有者帳戶檔、guide.json、guide_orders.json 完全不讀，所以第 5 項沒有核它們；沙盒的指令也沒有任何一條指到它們。

## 4. 第 10b 段試三種（資料組，貼完 10b 之後）
```bash
source $D/w/env.sh; N=$A/strategy_monthly_check/no_list; LOG=$W/nl.csv; cp $N/NO_LIST_LOG.csv $LOG
python3 -I -B $N/no_list_log.py status --log $LOG --month 2026-12; echo "有交，要是 0：$?"
python3 -I -B $N/no_list_log.py add --log $LOG --month 2027-01 --sig 2027-01-12 --delivered 否 --reason 獨立重算不符; python3 -I -B $N/no_list_log.py status --log $LOG --month 2027-01; echo "第 1 個月沒交，要是 0：$?"
python3 -I -B $N/no_list_log.py add --log $LOG --month 2027-02 --sig 2027-02-12 --delivered 否 --reason 獨立重算不符; python3 -I -B $N/no_list_log.py status --log $LOG --month 2027-02; echo "第 2 個月沒交，要是 20：$?"
```

## 5. 沒交表，隔天不結算（D-509；資料組，貼完 10b 之後）
沙盒裡的 12 月名單當成「下單日已經收盤」。日 K 要用含 12-14 的那一份，不然結算本來就跑不了，試不出是不是擋住的。
```bash
source $D/w/env.sh; N=$A/strategy_monthly_check/no_list; T2=/home/user/ops_drill/tsd_20261228; H=$(sha256sum $X/state/segments.csv); LS=$(ls $X/state)
for K in 否 延後 沒有這一列; do L2=$W/nl_$K.csv; head -1 $N/NO_LIST_LOG.csv > $L2
[ $K = 否 ] && python3 -I -B $N/no_list_log.py add --log $L2 --month $M --sig $SIG --delivered 否 --reason 獨立重算不符 > /dev/null
[ $K = 延後 ] && python3 -I -B $N/no_list_log.py add --log $L2 --month $M --sig $SIG --delivered 延後 > /dev/null
python3 -I -B $A/data_ops/settle_gate.py --month $M --exec-date $EXE --log $L2 && python3 -I -B $X/monthly_rebalance.py settle --month $M --tsd $T2; echo "$K：結束碼 $?"; done
[ "$H" = "$(sha256sum $X/state/segments.csv)" ] && [ "$LS" = "$(ls $X/state)" ] && echo "段落表沒變、沒有多出檔案：過" || echo 不過
```
**算通過**：三種都印「不結算」，結束碼依序 10、10、11，最後印「過」。`$D` 是第 1 節建的沙盒。

**12-28 已試過的結果**（全用假資料或沙盒，正式檔沒有動）
- 三種情形都擋住，段落表與持股檔沒有變。
- 對照：名單檔拿掉後直接跑 settle，不會停，照樣換股。所以一定要先跑 settle_gate.py。
- 對照：名單檔在的時候跑 settle，持股檔、現金檔和正式 12 月的逐位元組相同（表示沙盒裡的結算是準的）。
- **跳過一個月，下個月接得上**：假帳戶上一段是 10 月，11 月沒有結算，再跑 12 月的名單與結算。換股前持股就是 10 月那份；跳過的那段期間領到的現金股利（1,000 股 × 2 元）有留在現金；和把上一段標成 11 月的結果相同；網站資料也產得出來。
- 還沒試：1 月、2 月的真資料（還沒有）；跳過期間遇到配股、分割。

## 6. 換了機器
來源倉庫凍結在 /home/user/ops_drill/tsd_20261228（78 MB，不進版控）。沒有了就用每日例行那一份；若印「缺 N 個檔案內容」，由資料組抓齊再建，不要硬跑。
沙盒用完由資料組自己清。

## 做法
和 12-26 那次相同：倉庫退回 12-11 19:01（日 K 到 12-11，2026-11 彙總表 1,076 家、沒有 2886），三份封存退到較舊的日期再補。這次多改一點：名單程式寫死的三個正式路徑改指沙盒，所以第 3 段補的封存真的會被第 7 段用到；KY 示警認得的雜湊跟著換（換之前先核正式的相符）。
