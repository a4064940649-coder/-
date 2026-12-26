#!/usr/bin/env python3
"""MIX-05 帳本程序核對（D-461）：只印「列種類、判斷日、寫入時間、工具版本」四欄，其他欄一律不印。
只准在新版第一次使用前、後各執行一次：python3 -I -B ledger_four_cols.py <帳本.csv>
標記：判斷月為 2026-12 或 2027-01、寫入時間晚於判斷日 7 天以上者，標「疑似事後補寫」，由人查明。"""
import csv, datetime as dt, sys
COLS = ('row_type', 'decision_date', 'run_utc', 'tool_version')
def main(p):
    try:
        with open(p, newline='', encoding='utf-8') as f:
            r = csv.DictReader(f)
            if any(c not in (r.fieldnames or []) for c in COLS):
                print('停：帳本缺少四欄之一，未顯示內容'); return 2
            rows = [tuple(x[c] for c in COLS) for x in r]
        bad = 0
        for t, d, w, v in rows:
            late = d[:7] in ('2026-12', '2027-01') and (dt.date.fromisoformat(w[:10]) - dt.date.fromisoformat(d)).days > 7
            bad += late; print(t, d, w, v, '← 疑似事後補寫' if late else '')
    except FileNotFoundError:
        print('帳本不存在'); return 0
    except Exception as e:
        print('停：', type(e).__name__, '（未顯示內容）'); return 2
    print(f'共 {len(rows)} 列；疑似事後補寫 {bad} 列'); return 1 if bad else 0
if __name__ == '__main__':
    sys.exit(main(sys.argv[1]) if len(sys.argv) == 2 else 2)
