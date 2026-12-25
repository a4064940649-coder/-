#!/usr/bin/env python3
"""C4-B 寫帳前的 0050 停牌日版本檔產生器（資料組，2026-12-26；D-421 ③、D-422 ②、D-423（不開新來源，固定加註「未查暫停交易公告」）、MON_C4B_HALT_AND_MIX05_WINDOW.txt 第一節）。
不連網、不查任何來源；只把人工查好的結果寫成規定格式，並做格式檢查。
用法（在 research/tw_stock_selection 下）：
  python3 -I -B agents/c4b/calendar/make_halt_days.py --date <寫帳日 YYYY-MM-DD> --source "<官方來源>" --queried "<查詢時間，台北>" \
         --result "<結果一句話>" [--halt YYYY-MM-DD ...]
輸出：agents/c4b/calendar/halt_days_0050_v<寫帳日 YYYYMMDD>.txt 與 .sha256（已存在就拒跑；不改舊檔）。
檢查：停牌日須在 2027-01-04 以後、須是 C4-B 日曆版本檔上的市場交易日（休市日不列）、由小到大不重複；沒有停牌時檔內只有 # 註解行。
結束碼：0 寫好；1 輸入錯（不寫檔）。"""
import argparse, datetime, hashlib, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
CAL = os.path.join(HERE, 'trading_days_2027_v20261226.txt')
START = '2027-01-04'


def load_days(path):
    out = []
    for ln in open(path, encoding='utf-8'):
        s = ln.split('#', 1)[0].strip()
        if s: out.append(s)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--date', required=True); ap.add_argument('--source', required=True)
    ap.add_argument('--queried', required=True); ap.add_argument('--result', required=True)
    ap.add_argument('--halt', action='append', default=[]); ap.add_argument('--outdir', default=HERE)
    a = ap.parse_args(argv)
    try:
        d = datetime.date.fromisoformat(a.date)
    except ValueError:
        print('輸入錯誤：--date 不是 YYYY-MM-DD'); return 1
    for t in (a.source, a.queried, a.result):
        if not t.strip() or '\n' in t: print('輸入錯誤：來源、查詢時間、結果都要填一行字'); return 1
    cal = set(load_days(CAL))
    halts = a.halt
    bad = [h for h in halts if h < START or h not in cal]
    if bad: print('輸入錯誤：停牌日不在 %s 以後的市場交易日：%s' % (START, ' '.join(bad))); return 1
    if halts != sorted(set(halts)): print('輸入錯誤：停牌日須由小到大、不重複'); return 1
    out = os.path.join(a.outdir, 'halt_days_0050_v%s.txt' % d.strftime('%Y%m%d'))
    if os.path.exists(out): print('拒跑：檔案已存在（不改舊檔）：' + out); return 1
    lines = ['# 0050 停牌日（C4-B R-12 揭露欄用；只列市場交易日的停牌日，自 %s 起累計）' % START,
             '# 寫帳日 %s；查詢 %s；來源 %s' % (a.date, a.queried, a.source),
             '# 結果：%s' % a.result,
             '# 未查暫停交易公告，不代表確認未停牌；若已從任何管道得知停牌，仍須列入（D-423；C4B_LEDGER_TIMING_NOTE r3 6.3）。執行日於次一交易日以日成交補記（M2b）'] + halts
    with open(out, 'w', encoding='utf-8', newline='\n') as fh: fh.write('\n'.join(lines) + '\n')
    h = hashlib.sha256(open(out, 'rb').read()).hexdigest()
    with open(out + '.sha256', 'w', encoding='utf-8', newline='\n') as fh: fh.write('%s  %s\n' % (h, os.path.basename(out)))
    print('寫出 %s（%d 個停牌日）sha256 %s' % (out, len(halts), h[:12])); return 0


if __name__ == '__main__':
    sys.exit(main())
