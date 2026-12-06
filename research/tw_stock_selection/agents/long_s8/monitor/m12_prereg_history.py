"""MON-12：從研究員 transcript 重建 PREREG 初版，套兩次修訂，與現行 PREREG.txt 比對（檢查修訂是否只動試驗數與 K3）。"""
import json, hashlib, sys
TX = '/root/.claude/projects/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/subagents/agent-a898e21168639ba88.jsonl'
PR = '/home/user/-/research/tw_stock_selection/agents/long_s8/PREREG.txt'
init = None; code_init = None
for line in open(TX):
    d = json.loads(line)
    for b in d.get('message', {}).get('content') or []:
        if isinstance(b, dict) and b.get('type') == 'tool_use' and b['name'] == 'Write':
            if b['input']['file_path'].endswith('long_s8/PREREG.txt') and init is None:
                init = b['input']['content']
            if b['input']['file_path'].endswith('long_s8/run_long_s8.py') and code_init is None:
                code_init = b['input']['content']
h = lambda s: hashlib.sha256(s.encode()).hexdigest()
print('初版 PREREG sha', h(init))
a1 = "試驗數 N＝4,258（trial_ledger.csv 最後一列 LONG-S54）＋LONG-S23、LONG-S57 各預留 10＋本題 5 格＝4,283（總監會依實際更正）。"
b1 = ("試驗數 N＝4,270（trial_ledger.csv 最後一列 LONG-S57；LONG-S23 7 格、LONG-S57 5 格都已登錄，不必再預留）＋本題 5 格＝4,275（總監會依實際更正）。\n"
      "  修訂紀錄（02:20，任何格的報酬計算之前）：初版寫「4,258＋LONG-S23、LONG-S57 各預留 10＋5＝4,283」（照任務說明）；\n"
      "  寫 run 程式時核對 trial_ledger，發現 LONG-S23（累計 4,265）與 LONG-S57（累計 4,270）已補登，改用實際累計。只改這一處；初版 sha256 6909731d…411c。")
assert init.count(a1) == 1
v2 = init.replace(a1, b1); print('第二版 sha', h(v2))
cur = open(PR, encoding='utf-8').read()
a2 = "K3  每個上限格（主跑）：每一筆買進的 cost（含費用）≤ 上限 × 前一天收盤淨值 ＋ 1 元，違反 0 筆。"
i = cur.index("K3  每個上限格（主跑與 20 條路徑）"); j = cur.index("K4  ")
v3 = v2.replace(a2, cur[i:j].rstrip('\n'))
print('v2 含舊 K3', v2.count(a2) == 1, '重建第三版 == 現行', v3 == cur, h(cur))
# 初版程式 vs 現行程式：差異行
import difflib
cc = open('/home/user/-/research/tw_stock_selection/agents/long_s8/run_long_s8.py', encoding='utf-8').read()
for l in difflib.unified_diff(code_init.splitlines(), cc.splitlines(), lineterm='', n=0):
    print(l[:200])
