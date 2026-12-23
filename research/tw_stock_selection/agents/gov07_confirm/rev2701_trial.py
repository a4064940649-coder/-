"""GOV07c 2027-01 營收兩種接法（甲、乙）的合成資料試驗（資料組，D-287 ③）。只 import 鎖定的 fwd_revenue（不改它），不連網、不碰真實資料。
用法：python3 -I -B rev2701_trial.py <gov07_confirm 目錄> <暫存輸出目錄>  （結果印到標準輸出）"""
import sys, json, datetime as dt, shutil
from pathlib import Path
GOV = Path(sys.argv[1]); OUT = Path(sys.argv[2])
sys.path.insert(0, str(GOV)); import fwd_revenue as R
# 2027-01～03 官方日曆（證交所 holidaySchedule 116 年、櫃買 116 年表：1/1、2/2～2/10、3/1 休市）
hol = {'2027-01-01'} | {f'2027-02-{d:02d}' for d in range(2, 11)} | {'2027-03-01'}
cal = []; d = dt.date(2026, 12, 1)
while d <= dt.date(2027, 3, 31):
    if d.weekday() < 5 and d.isoformat() not in hol and d.isoformat() not in {'2026-12-25'}: cal.append(d.isoformat())
    d += dt.timedelta(1)
res = {}
res['T1_signal_day'] = {k: R.signal_day(cal, m, e) for k, m, e in [
    ('2027-01 無例外', '2027-01', None), ('2027-01 A表延到02-15', '2027-01', {'2027-01': '2027-02-15'}),
    ('2027-01 A表延到02-19（若保險業亦延）', '2027-01', {'2027-01': '2027-02-19'}), ('2027-02 無例外', '2027-02', None)]}
base_rows_2612 = ['month,market,code,name,revenue_k_twd'] + [f'2026-12-01,sii,{1000+i},,{100+i}' for i in range(100)]
# 合成上游批次：2027-01 營收 100 家中 70 家 02-11 前、20 家 02-12～02-15、7 家（保險業）02-16～02-19、3 家 02-20 以後
def batch_time(i):
    if i < 70: return '2027-02-11T09:00:00Z'
    if i < 90: return '2027-02-15T09:00:00Z'
    if i < 97: return '2027-02-19T09:00:00Z'
    return '2027-02-22T09:00:00Z'
def ledger(dirp, months):
    dirp.mkdir(parents=True, exist_ok=True)
    rows = []
    for m, tf in months:
        for i in range(100):
            t = tf(i); rows.append(dict(month=m, market='sii', code=str(1000+i), part='0', revenue_k_twd=str(200+i), kind='seen', upstream_utc=t, received_utc=t,
                                        source_path=f'data/meta/revenue_seen/{m}/{t[:10]}.csv', source_blob='x'))
    R.append_rows(dirp / 'REV_VERSIONS.csv', R.LEDGER_COLS, [tuple(r[c] for c in R.LEDGER_COLS.split(',')) for r in rows])
    (dirp / 'REV_INGEST_LOG.csv').write_text(R.INGEST_COLS + '\n')
def snap(tag, base_rows, month, sig, months):
    d = OUT / tag; shutil.rmtree(d, ignore_errors=True); led = d / 'revenue'; ledger(led, months)
    (d / 'REV_BASE.csv').write_text('\n'.join(base_rows) + '\n')
    try:
        m = R.snapshot(led, d / 'REV_BASE.csv', month, sig, d / 'pending', now='2027-02-20T00:00:00Z')
        return dict(result='寫出快照', batch_status=m['batch_status'], n_current_month=m['n_current_month'], n_after_cutoff=m['n_current_after_cutoff'],
                    arrival_ratio=m['arrival_ratio'], prev_ref=m['n_prev_month_reference_definition'], cutoff=m['cutoff_utc'])
    except R.RevError as e:
        return dict(result='拒收', error=str(e), code=e.code)
sd0, sd15 = res['T1_signal_day']['2027-01 無例外'], res['T1_signal_day']['2027-01 A表延到02-15']
M01 = [('2027-01', batch_time)]
res['T2_乙_無例外_訊號日'] = snap('yi_noext', base_rows_2612, '2027-01', sd0, M01)
res['T3_乙_A表02-15_訊號日'] = snap('yi_ext15', base_rows_2612, '2027-01', sd15, M01)
# 甲：基準檔在 02-17 建包，含 02-17 以前已公布的 2027-01（截止前 90 家；保險業 7 家、其後 3 家缺）
base_rows_2701 = base_rows_2612 + [f'2027-01-01,sii,{1000+i},,{200+i}' for i in range(100) if batch_time(i) <= '2027-02-17T14:00:00Z']
res['T4_甲_基準檔含2027-01的家數'] = sum(1 for x in base_rows_2701 if x.startswith('2027-01'))
res['T5_甲_再出2027-01快照'] = snap('jia_jan', base_rows_2701, '2027-01', sd15, M01)
M02 = M01 + [('2027-02', lambda i: '2027-03-10T09:00:00Z')]
res['T6_甲_2027-02快照'] = snap('jia_feb', base_rows_2701, '2027-02', res['T1_signal_day']['2027-02 無例外'], M02)
res['T7_乙_2027-02快照（接在1月快照之後）'] = snap('yi_feb', base_rows_2612, '2027-02', res['T1_signal_day']['2027-02 無例外'], M02)
print(json.dumps(res, ensure_ascii=False, indent=1))
