#!/usr/bin/env python3
"""MON 核對（D-225）：以官方開休市公告存檔（raw/official/twse_holiday、tpex_holiday）跑 fwd_archive 的寫死規則，
與實際交易日檔（raw/ext_ownership/trading_days.txt）比。只讀；不經引擎；不算任何績效。
用法：python3 -I -B merged_calendar_check.py <輸出 json>"""
import sys, json, hashlib
from pathlib import Path
R = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(R / 'agents' / 'gov07_confirm'))
import fwd_archive as A

TW = R / 'raw/official/twse_holiday/20261207'; TP = R / 'raw/official/tpex_holiday/20261207'
td = [x.strip() for x in (R / 'raw/ext_ownership/trading_days.txt').read_text().split('\n') if x.strip()]
out = dict(fwd_archive_sha256=hashlib.sha256((R / 'agents/gov07_confirm/fwd_archive.py').read_bytes()).hexdigest(), trading_days_last=td[-1], years={})
for y in range(2008, 2028):
    r = {}
    for nm, f, fn in (('twse', TW / f'twse_holidaySchedule_{y}.json', A.twse_scheduled), ('tpex', TP / f'tpex_tradingDate_{y}.json', A.tpex_scheduled)):
        if not f.is_file():
            r[nm] = 'no_file'; continue
        try:
            r[nm] = fn(f.read_bytes(), y)
        except A.ArchiveError as e:
            r[nm] = f'error {e.code}: {e}'
    res = {k: (v if isinstance(v, str) else len(v)) for k, v in r.items()}
    if isinstance(r['twse'], list) and isinstance(r['tpex'], list):
        res['twse_eq_tpex'] = r['twse'] == r['tpex']
        res['only_twse'] = sorted(set(r['twse']) - set(r['tpex'])); res['only_tpex'] = sorted(set(r['tpex']) - set(r['twse']))
    for nm in ('twse', 'tpex'):
        if isinstance(r[nm], list):
            act = [d for d in td if d[:4] == str(y)]
            hi = td[-1] if y == int(td[-1][:4]) else f'{y}-12-31'
            sch = [d for d in r[nm] if d <= hi]
            if act:
                res[f'{nm}_scheduled_not_traded'] = sorted(set(sch) - set(act)); res[f'{nm}_traded_not_scheduled'] = sorted(set(act) - set(sch))
    out['years'][y] = res
Path(sys.argv[1]).write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
print(json.dumps(out, ensure_ascii=False, indent=1))
