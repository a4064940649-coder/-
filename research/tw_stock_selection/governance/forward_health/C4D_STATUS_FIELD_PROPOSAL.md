# C4-D 執行紀錄「成功與否」欄名與取欄指令（資料組提案，2026-12-25 台北晚上；送稽核部看過後寫入規格第七節）

依據：FORWARD_LINES_HEALTH_SPEC.txt r3（9aa89bf652ae…，D-410）第五節 C4-D 列、第七節「C4-D：…表示成功與否的欄位（欄名由資料組在第一張表前寫入本節，經稽核部看過）」。

## 一、欄名怎麼查到的（沒有開 runs.jsonl）

- 資料組依規定不讀 runs.jsonl。欄名是從**寫它的程式**查的：agents/c4d/tools/c4d_disp_fetch.py。
- 程式第 37 行檔頭寫明：runs.jsonl 每次每市場一行（模式、時段、URL、HTTP 碼、原始回應 sha256、時間、間隔、結果）。
- 每一列都由第 676 行的 run_meta 帶出 `run_id`、`asof`，再加上 `market`、`slot`。
- **表示成功與否的欄是 `status`**，可能的值都寫在程式裡：

| status | 意思 | 程式行 | 健康表算 |
|---|---|---|---|
| `ok` | 取得名單並存了快照 | 553 | 成功 |
| `fail` | HTTP 不是 200、連線逾時、JSON 解析失敗或日期不符 | 523、530、538 | 失敗 |
| `blocked`／`hard_blocked` | 307 挑戰頁、403、429 等，照規則停該站 | 517 | 失敗 |
| `parse_error` | 內容解析錯誤 | 545 | 失敗 |
| `refused_duplicate` | 同一時段已跑過，拒絕重跑（沒有送請求） | 485 | 不計次 |
| `skip` | 重試時段發現前一次已成功，無需重試（沒有送請求） | 491 | 不計次 |

- 同一列另有中文的 `result` 欄（取得、未取得、拒絕、無需重試），和 `status` 一一對應。建議只取 `status`。
- 另一個開放資料工具 c4d_disp_openapi.py 寫到它自己的資料夾（檔頭範例是 agents/c4d/disp_openapi_pipeline），**不寫**這個 disp_pipeline/runs.jsonl，所以不在本指令範圍內。
- 如果開放資料工具依 OPENAPI_GOLIVE_STEPS 上線、取代舊工具，它的 runs.jsonl 欄名要另外查（從它的程式查），再送稽核部改本節指令。

## 二、建議寫入規格第七節的指令

在規格允許的 run_id、asof、成功欄之外，**多取 `market`、`slot` 兩欄**：

```
python3 -I -B -c "import json,csv,sys; w=csv.writer(sys.stdout); [w.writerow([j.get(k,'') for k in ('run_id','asof','market','slot','status')]) for j in map(json.loads, open('agents/c4d/disp_pipeline/runs.jsonl',encoding='utf-8'))]"
```

- 多取這兩欄的理由：每次執行上市、上櫃各寫一列，不分市場就數不出「本期該有幾次、實際幾次」。slot 則是排程時段（08:15、18:30、23:30、重試）。
- 這兩欄都只是排程資訊，不含淨值、報酬、部位或判定量。
- 如果稽核部認為只能取三欄，就改成 `('run_id','asof','status')`，健康表只記每天有沒有至少一次 `ok`。
- 指令不印 URL、HTTP 碼、原始回應 sha256、原因文字，也不印快照內容。

## 三、在稽核部看過以前

照規格第七節，C4-D 只看提交時間。第一張 W52 草稿就是這樣填的，見 FWD_HEALTH_2026-W52_DRAFT.md。
