# test_gov03 修正提案：序 341 對帳備註格式（D-144 ⑨、D-177 ⑤ 待辦）

撰寫：治理組，2026-12-19（台北）。狀態：**提案，未套用**。

## 為何不直接改

`test/test_gov03.py` 在 `FREEZE.sha256` 鎖定清單內（`5c1c54a0…  test/test_gov03.py`，目前核對 OK）。
直接改會讓 FREEZE 核對失敗，測試自己的 G14-02（FREEZE 各檔 sha256 相符）也會不通過。
所以這裡只寫提案，由總監核准後套用，再用 `gov03_freeze.py` 重新凍結。

## 重現

```
cd research/tw_stock_selection
python3 -I -B governance/test/test_gov03.py          # 本檔是腳本，模組層級 sys.exit；用 pytest 跑也會在收集階段報同一錯
```

收集或執行到 G5-06 前就中止（第 139 行）：

```
ValueError: invalid literal for int() with base 10: '11745。計數依據'
```

## 原因（問題在測試的解析，不在資料數值）

G5-06 用下面這段取出每列 `對帳備註` 裡的 `N_upper：a→b`：

```python
s.split('N_upper：')[1].split('（')[0].split('；')[0].split('→')
```

這段假設數值後面接的是「（」「；」或行尾。逐列檢查序 275～382，只有**序 341（MIX-05-GOVADD，D-044）** 不符：

```
N +0；N_upper：11,745→11,745。計數依據（MT v1.3）：…
```

數值後面直接接「。」，所以 b 被取成 `11,745。計數依據`。這一列本身的數值（11,745→11,745）是對的，
和前一列序 340 的 11,745 銜接，後一列序 342 也是 11,745→11,745。
序 341 從 2026-12-07 寫入後就存在（PREFIX 行 1-342 `be0f86b3…`、CHAIN 342 `352fb4c7…`），
帳本只增不改，不能改這一列。

## 建議修法（只放寬到剛好容納序 341）

```diff
@@ -135,7 +135,13 @@
 for r in rows[274:]:
     s = r['對帳備註']
     if 'N_upper：' in s:
-        a_, b_ = s.split('N_upper：')[1].split('（')[0].split('；')[0].split('→')
+        seg = s.split('N_upper：')[1].split('（')[0].split('；')[0]
+        # 序 341（MIX-05-GOVADD，D-044）的對帳備註在 N_upper 數值後直接接「。計數依據…」，
+        # 該列已凍結（帳本只增不改、雜湊鏈與 FREEZE PREFIX 鎖定；D-144 ⑨、D-177 ⑤），
+        # 故僅對序 341 額外以「。」截斷；其餘列仍須以「（」「；」或行尾結束。
+        if r['序'] == '341':
+            seg = seg.split('。')[0]
+        a_, b_ = seg.split('→')
         a_, b_ = int(a_.replace(',', '')), int(b_.replace(',', ''))
         nu_ok &= (nu is None or a_ == nu) and b_ >= a_
         nu = b_
```

這個改法沒有放寬檢查：

- 例外只適用於序 341。其他列如果出現同樣的格式，`int()` 仍會失敗，所以之後新增的列還是要守原本的格式。
- 序 341 截斷後仍要能解析成兩個整數，也仍受連續性（a＝前一列 b）和只增不減（b ≥ a）檢查。
- G5-06 的快照（第 285 行＝10,741）、G5-10 的帳尾比對不變。

沒採用的做法：全面改用 `split('。')`，或改用寬鬆的 regex。這樣所有列都會被放寬，超過「剛好容納」的範圍。

## 模擬驗證

把修改後的副本放在暫存位置，用正式帳本與正式 governance 資料跑（沒有動正本測試檔和受凍結的輸出檔，
跑完已刪除副本）：

- 總結 **112/112 通過**（與 D-028 定版時的 112/112 一致），無 FAIL。
- `G5-06 … N_upper=12070`、`G5-10 … N=6483 N_upper=12070` 通過，與 D-177 帳尾一致。
- 正本 `python3 -I -B governance/gov03_registry.py verify`：`lines 383, prefix_ok True, chain_ok True, chain_len 383, head 42337dff…, N 6483, anchors 27`。
- 模擬前後 `grep -v '^#' FREEZE.sha256 | sha256sum -c` 都全數 OK。

## 套用步驟（需總監核准）

1. 依上面的 diff 修改 `governance/test/test_gov03.py`。
2. 執行 `python3 -I -B governance/test/test_gov03.py`（會重寫 `test/gov03_test_results.json`、`test/gov03_test_log.txt`，預期 112/112）。
3. 執行 `gov03_freeze.py`，更新 test_gov03.py 和兩個輸出檔的雜湊（錨點只增不刪），再跑 `gov03_registry.py verify` 與 FREEZE `-c`。
4. 在 DECISIONS 記錄：D-144 ⑨／D-177 ⑤ 的 test_gov03 部分結案。
