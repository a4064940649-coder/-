#!/usr/bin/env python3
"""策略模擬帳戶結算以前先跑這支（D-509）：那個月的下單表有交出才可以結算。只讀，不寫任何檔，不讀帳戶檔，不連網。

  python3 -I -B settle_gate.py --month 2027-01 --exec-date 2027-01-13 [--log <每月名單紀錄>] [--lists <名單資料夾>]

用法固定寫成：settle_gate.py … && monthly_rebalance.py settle …（結束碼不是 0，後面就不會跑）
為什麼一定要在跑之前擋：settle 找不到當晚的名單時不會停，會自己重算一份照樣換股。

結束碼
  0  可以結算：該月最後一列是「是」，而且當晚的名單檔還在、和紀錄裡的雜湊相同。
  10 不結算：「否」＝永遠不補；「延後」＝原日期不結算，新的下單日有交表才照新日期結算。
  11 先不結算，要查：沒有這個月的紀錄；或「是」記得太晚；或名單檔不在、內容和紀錄不同、日期對不起來。
     「記得太晚」只看紀錄裡的「原定出名單日」，任一成立就算：(a) 記在出名單日隔天 00:00 以後；(b) 同一個出名單日前面有「否」，而「是」記在 23:30 以後。
     沒有紀錄時先查前一晚的交表訊息：查到 23:30 前有交，補記並經稽核部核過才結算；查不到就當沒有交出。
  1  用法或紀錄檔不對。
三種都不得改用 settle 的 --force。
"""
import argparse, csv, datetime as dt, hashlib, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); A = os.path.dirname(HERE)
COLS = {'月份', '原定出名單日', '記錄時間', '下單表交出', '原因', '名單檔雜湊'}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--month', required=True); ap.add_argument('--exec-date', required=True)
    ap.add_argument('--log', default=A + '/strategy_monthly_check/no_list/NO_LIST_LOG.csv'); ap.add_argument('--lists', default=A + '/s18_live_list/lists')
    ap.add_argument('--audited-late', action='store_true', help='稽核部已核過這一列的補記或更正（只略過「記得太晚」這一項）')
    a = ap.parse_args(); m = a.month
    try:
        dt.date.fromisoformat(a.exec_date)
        with open(a.log, encoding='utf-8-sig', newline='') as f: rd = csv.DictReader(f); rows = list(rd)
        assert COLS <= set(rd.fieldnames or []) and all(r['下單表交出'] in ('是', '否', '延後') for r in rows)
    except (OSError, ValueError, AssertionError) as e:
        print(f'停：日期或紀錄檔不對（{a.log}）{e}，不結算'); return 1
    mine = [r for r in rows if r['月份'] == m]; r = mine[-1] if mine else None
    if r is None:
        print(f'先不結算：{m} 沒有「有沒有交出下單表」的紀錄。查前一晚的交表訊息：23:30 前有交 → 補記、稽核部核過才結算；查不到 → 當成沒有交出。報總監'); return 11
    if r['下單表交出'] == '否': print(f"不結算：{m} 沒有交出下單表（原因：{r['原因']}）。模擬帳戶續抱，永遠不補，不用 --force"); return 10
    if r['下單表交出'] == '延後': print(f'不結算：{m} 名單延後，原日期不結算。新的下單日有交表，才照新日期結算；不用 --force'); return 10
    bad = []
    try:
        t, sig = dt.datetime.fromisoformat(r['記錄時間']), dt.datetime.fromisoformat(r['原定出名單日'])
        was_no = any(x['下單表交出'] == '否' and x['原定出名單日'] == r['原定出名單日'] for x in mine[:-1])
        late = t >= sig + dt.timedelta(days=1) or was_no and t >= sig + dt.timedelta(hours=23, minutes=30)
    except ValueError: late = True
    if late and not a.audited_late: bad.append(f"「是」記得太晚（{r['記錄時間'] or '沒寫時間'}；出名單日隔天才記，或先記「否」、23:30 以後才改），要稽核部核過")
    if r['原定出名單日'] >= a.exec_date: bad.append(f"出名單日 {r['原定出名單日']} 不在下單日 {a.exec_date} 之前")
    p, q = f'{a.lists}/{m}.json', f'{a.lists}/{m}_strategy.json'
    if not os.path.exists(p) or not os.path.exists(q): bad.append('當晚的名單檔不在（結算程式會自己重算一份，不可以這樣跑）')
    else:
        raw = open(p, 'rb').read()
        if hashlib.sha256(raw).hexdigest()[:12] != r['名單檔雜湊']: bad.append('名單檔和交表當晚記的雜湊不同')
        for n, j in (('空倉版', json.loads(raw)), ('策略版', json.load(open(q, encoding='utf-8')))):
            if j.get('sig_date') != r['原定出名單日'] or j.get('status') != '有訊號': bad.append(f'{n}名單的出名單日或狀態和紀錄不同')
    if bad: print(f'先不結算，要查：{m} ' + '；'.join(bad) + '。報總監'); return 11
    print(f"可以結算：{m} 下單表有交出（{r['記錄時間']} 記），名單檔相同"); return 0


if __name__ == '__main__': sys.exit(main())
