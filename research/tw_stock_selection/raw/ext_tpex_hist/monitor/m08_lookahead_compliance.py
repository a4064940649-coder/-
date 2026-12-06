#!/usr/bin/env python3
"""MON-D03 檢查 8：前視欄位清單＋抓取合規（程式參數、原檔寫入時間間隔、log 有無擋阻字樣）。
python3 -I -B monitor/m08_lookahead_compliance.py → monitor/out_m08.json"""
import glob, json, os, re
from pathlib import Path
import pandas as pd

H = Path(__file__).resolve().parent.parent
OUT = Path(__file__).resolve().parent
res = {}
cols = {}
for p in ['tables/daily/2010/2010-06.parquet', 'tables/daily_extra/2010.parquet', 'tables/daily_old_warrants/2010.parquet',
          'tables/exmark_from_daily.parquet', 'tables/otc_exright_official_2007_2014.parquet', 'tables/tpex_qfii_daily_early.parquet']:
    cols[p] = list(pd.read_parquet(H / p).columns)
res['columns'] = cols
# 名稱是否逐日（PIT）：同代號多名稱、且名稱變更日前後各自一致
P = pd.concat([pd.read_parquet(f, columns=['date', 'code', 'name']) for f in glob.glob(str(H / 'tables/daily/*/*.parquet'))])
P = P.sort_values(['code', 'date'])
chg = P[P.name != P.groupby('code').name.shift()].groupby('code').size() - 1
res['names'] = {'codes_with_name_changes': int((chg > 0).sum()), 'name_changes_total': int(chg.sum()),
                'example': P[P.code == '5213'].drop_duplicates('name')[['date', 'name']].astype(str).values.tolist()}
# 抓取程式參數
src = {f: (H / f).read_text() for f in ['fetch_tpex_hist.py', 'fetch_once.py', 'fetch_qfii_dates.py', 'chain2.sh']}
res['code_params'] = {'fetch_tpex_hist_gap_default': re.findall(r"--gap', type=float, default=([\d.]+)", src['fetch_tpex_hist.py']),
                      'assert_gap': 'assert a.gap >= 3.0' in src['fetch_tpex_hist.py'],
                      'fetch_once_sleep': re.findall(r'time\.sleep\(([\d.]+)\)', src['fetch_once.py']),
                      'fetch_qfii_dates_sleep': re.findall(r'time\.sleep\(([\d.]+)\)', src['fetch_qfii_dates.py']),
                      'qfii_GAP': re.findall(r'GAP = ([\d.]+)', (H.parent / 'ext_ownership/fetch_tpex_qfii.py').read_text()),
                      'cookie_or_session_used': any(k in s for s in src.values() for k in ('Cookie', 'cookie', 'Session(', 'proxies', 'captcha')),
                      'user_agents': sorted({m for s in src.values() for m in re.findall(r"UA = '([^']+)'", s)})}
# 原檔寫入時間（每個請求成功後寫檔；間隔含回應時間差，k 個連續寫入的平均間隔下限）
fs = sorted(glob.glob(str(H / 'raw_dl/daily/*/*.json.gz')), key=os.path.getmtime)
t = [os.path.getmtime(f) for f in fs]
empty = (H / 'raw_dl/daily/_empty.txt').read_text().split()
win = {k: round(min((t[i + k] - t[i]) / k for i in range(len(t) - k)), 3) for k in (1, 10, 50, 200)}
res['timing_daily'] = {'files': len(fs), 'empty_days_requested': len(empty), 'total_requests': len(fs) + len(empty),
                       'first': pd.Timestamp(t[0], unit='s').isoformat(), 'last': pd.Timestamp(t[-1], unit='s').isoformat(),
                       'avg_sec_per_request': round((t[-1] - t[0]) / (len(fs) + len(empty) - 1), 3),
                       'min_mean_gap_over_k_consecutive_writes': win}
ex = sorted(glob.glob(str(H / 'raw_dl/exright/*.json.gz')), key=os.path.getmtime)
te = [os.path.getmtime(f) for f in ex]
res['timing_exright'] = {'files': [Path(f).name for f in ex], 'gaps': [round(b - a, 2) for a, b in zip(te, te[1:])]}
q = sorted(glob.glob(str(H.parent / 'ext_ownership/tpex_qfii_daily/2017/*')), key=os.path.getmtime)
tq = [os.path.getmtime(f) for f in q]
res['timing_qfii_2017'] = {'files': len(q), 'min_gap': round(min(b - a for a, b in zip(tq, tq[1:])), 2)}
# log 擋阻字樣
lg = {}
for f in sorted(glob.glob(str(H / 'logs/*'))):
    s = Path(f).read_text(errors='replace')
    lg[Path(f).name] = {'bytes': len(s), 'block_words': re.findall(r'→ 停|網路錯誤兩次|HTTP (?!200)\d{3}|403|429|captcha|BLOCKED', s)}
res['logs'] = lg
(OUT / 'out_m08.json').write_text(json.dumps(res, ensure_ascii=False, indent=1, default=str))
print(json.dumps(res, ensure_ascii=False, default=str)[:6000])
