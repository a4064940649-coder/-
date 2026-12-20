#!/usr/bin/env python3
"""GOV07c 確認題　資源實測用的大尺寸合成資料包（只量時間與記憶體；無情境、全部隨機；不讀任何真實資料）。
用法：python3 -I -B synth_scale.py --out <目錄> --days 2940 --codes 2200 [--seed 1]
產出與 synth_gen.py 同格式的包（只有 _init，沒有每日包；init_end＝最後一天），可直接交 fwd_inputs.py 組裝、forward_entry.py 執行。
交易日＝2015-01-05 起的平日（不排假日）；全部上市普通股＋0050；營收 2011-01 起每月一列；沒有除權息與減資事件。
PACK.json 的 suggest_start＝倒數第 150 個交易日（給 --start 用）。"""
import sys, json, hashlib, argparse, datetime as dt
from pathlib import Path
import numpy as np

HDR = 'key,date,stock_id,name,market,open,high,low,close,volume,amount,change,limit,shares,transactions,price_basis,last_price'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True); ap.add_argument('--days', type=int, required=True); ap.add_argument('--codes', type=int, required=True)
    ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    OUT = Path(a.out)
    if OUT.exists():
        sys.exit('輸出目錄已存在')
    rng = np.random.default_rng(a.seed)
    T, N = a.days, a.codes
    days = []; d = dt.date(2015, 1, 5)
    while len(days) < T + 300:
        if d.weekday() < 5:
            days.append(d.isoformat())
        d += dt.timedelta(days=1)
    cal, days = days, days[:T]
    codes = [str(c) for c in range(1101, 9100) if not str(c).startswith('91')][:N]
    init = OUT / '_init'; (init / 'daily').mkdir(parents=True)
    prev = np.exp(rng.uniform(np.log(15), np.log(300), N)).round(2); amt0 = np.exp(rng.normal(np.log(8e7), 0.8, N))
    e50 = 80.0; e50_rows = ['date,adj']
    for t, day in enumerate(days):
        r = np.clip(rng.normal(0.0003, 0.02, N), -0.09, 0.09)
        cl = np.maximum((prev * (1 + r)).round(2), 1.0); op = np.maximum((prev * (1 + 0.4 * r)).round(2), 1.0)
        hi, lo = np.maximum(op, cl), np.minimum(op, cl); chg = (cl - prev).round(2)
        amt = (amt0 * np.exp(rng.normal(0, 0.4, N))).astype(np.int64); vol = (amt / cl).astype(np.int64)
        e50n = round(e50 * (1 + float(rng.normal(0.0004, 0.01))), 2)
        lines = [HDR, f'{day}_0050,{day},0050,合成台灣50,twse,{e50:.2f},{max(e50, e50n):.2f},{min(e50, e50n):.2f},{e50n:.2f},9000000,{int(9e6 * e50n)},{e50n - e50:.2f},,1000000000,9000,,']
        lines += [f'{day}_{c},{day},{c},合成{c},twse,{o:.2f},{h:.2f},{l:.2f},{x:.2f},{v},{m},{g:.2f},,100000000,{v // 2000 + 1},,'
                  for c, o, h, l, x, v, m, g in zip(codes, op.tolist(), hi.tolist(), lo.tolist(), cl.tolist(), vol.tolist(), amt.tolist(), chg.tolist())]
        (init / 'daily' / f'{day}.csv').write_text('\n'.join(lines) + '\n', encoding='utf-8')
        e50 = e50n; e50_rows.append(f'{day},{e50!r}'); prev = cl
    months = []; y, m = 2011, 1
    while f'{y:04d}-{m:02d}' < days[-1][:7]:
        months.append(f'{y:04d}-{m:02d}-01'); y, m = (y, m + 1) if m < 12 else (y + 1, 1)
    lvl = np.exp(rng.normal(13, 1, N))
    with open(init / 'REV_BASE.csv', 'w', encoding='utf-8') as fh:
        fh.write('month,market,code,name,revenue_k_twd\n')
        for i, mm in enumerate(months):
            v = (lvl * 1.005 ** i * np.exp(rng.normal(0, 0.12, N))).round()
            fh.write(''.join(f'{mm},sii,{c},合成{c},{x:.1f}\n' for c, x in zip(codes, v.tolist())))
    w = lambda n, s: (init / n).write_text(s, encoding='utf-8')
    w('etf_0050_tr.csv', '\n'.join(e50_rows) + '\n'); w('twt49u.csv', 'date,code,prev_close,ref_price,value,type\n')
    w('reduce.csv', 'date,code,prev_close,ref_price,reason\n'); w('taiex_twii.csv', 'date,open,high,low,close\n' + ''.join(f'{x},1,1,1,1\n' for x in days[:10]))
    w('deadline_exceptions.csv', 'rev_month,statutory_deadline,actual_deadline,apply,scope,note,source\n')
    w('ins15_list.csv', 'code,name,category,start_month,end_month,deadline_day,source\n')
    fs = sorted(x for x in init.rglob('*') if x.is_file())
    w('MANIFEST.sha256', ''.join(f'{hashlib.sha256(x.read_bytes()).hexdigest()}  {x.relative_to(init).as_posix()}\n' for x in fs))
    (OUT / 'calendar.csv').write_text('date\n' + ''.join(x + '\n' for x in cal), encoding='utf-8')
    (OUT / 'PACK.json').write_text(json.dumps(dict(format='GOV07C-PACK-P1', synthetic=True, seed=a.seed, profile='scale', n_days=T, n_codes=N, first_day=days[0],
                                                   last_day=days[-1], init_end=days[-1], suggest_start=days[-150], generator='synth_scale.py'), indent=1, sort_keys=True) + '\n')
    print('ok', days[-1], days[-150])


if __name__ == '__main__':
    main()
