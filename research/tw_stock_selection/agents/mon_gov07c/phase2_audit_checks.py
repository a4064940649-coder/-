#!/usr/bin/env python3
"""MON　第二階段程式逐行稽核的小型實證（只用自造的假資料與假 git 倉庫；不讀真實資料、不執行引擎、不執行 benchlib 的任何計算）。
受檢版本：commit 64086ebc 的 fwd_revenue.py、fwd_events.py、fwd_archive.py、fwd_bench.py（由 git show 取出放在暫存目錄，路徑以參數給）。
  K1 fwd_revenue.ingest 遇到上游興櫃彙總表（<月>_esb.csv）是否當掉。
  K2 fwd_bench 載入 benchlib 的方式（spec_from_file_location＋exec_module）是否會讀旁邊 __pycache__ 的位元組碼。
  K3 fwd_events.e50_step：分割倍數小於 1（反分割）時的結果；事件日 0050 無成交時的行為。
  K4 fwd_events.e50_close 與 fwd_archive.count_rows 對「0050 列存在」的認定是否一致（key 欄格式不同時）。
用法：python3 -I -B phase2_audit_checks.py <提交版程式目錄> <全新暫存目錄>"""
import sys, os, io, json, gzip, shutil, subprocess, importlib.util, importlib._bootstrap_external as be
from pathlib import Path
SRC, T = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
if T.exists(): shutil.rmtree(T)
T.mkdir(parents=True); sys.path.insert(0, str(SRC)); sys.dont_write_bytecode = True
import fwd_revenue, fwd_events, fwd_archive
out = {}
ENV = dict(PATH=os.environ.get('PATH', '/usr/bin:/bin'), GIT_AUTHOR_NAME='x', GIT_AUTHOR_EMAIL='x@invalid', GIT_COMMITTER_NAME='x', GIT_COMMITTER_EMAIL='x@invalid',
           GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
def g(repo, *a): return subprocess.run(['git', '-C', str(repo), *a], capture_output=True, text=True, env=ENV)
def mkrepo(name, files):
    r = T / name; r.mkdir(); subprocess.run(['git', 'init', '-q', str(r)], env=ENV, capture_output=True)
    for p, txt in files.items():
        (r / p).parent.mkdir(parents=True, exist_ok=True); (r / p).write_text(txt, encoding='utf-8')
    g(r, 'add', '-A'); g(r, 'commit', '-q', '-m', 'x'); return r
# ---- K1
seen = 'stock_id,market,part,revenue\n1101,sii,0,100.0\n6001,otc,0,50.0\n'
hist_hdr = 'stock_id,name,period,market,產業別,當月營收,上月營收,去年當月營收\n'
for label, extra in (('without_esb', {}), ('with_esb', {'data/mops/revenue_hist/2027-01_esb.csv': hist_hdr + '7001,x,2027-01,esb,x,10,9,8\n'})):
    r = mkrepo('up_' + label, {'data/meta/revenue_seen/2027-01/2027-02-08T010000_first.csv': seen,
                               'data/mops/revenue_hist/2027-01_twse.csv': hist_hdr + '1101,x,2027-01,twse,x,100,90,80\n', **extra})
    try:
        res = fwd_revenue.ingest(r, None, T / ('led_' + label), '2026-12', '2027-02-08T02:00:00Z'); out['K1_' + label] = 'ok new_versions=%d' % res['new_versions']
    except Exception as e:
        out['K1_' + label] = 'EXCEPTION %s %s' % (type(e).__name__, str(e)[:60])
# ---- K2
lib = T / 'lib'; lib.mkdir(); src = lib / 'fakebench.py'; src.write_text('CAPITAL = 1e7\ndef b_0050():\n    return CAPITAL\n')
st = src.stat(); code = compile(src.read_text().replace('1e7', '12345.0'), str(src), 'exec')
pyc = Path(importlib.util.cache_from_source(str(src))); pyc.parent.mkdir(); pyc.write_bytes(be._code_to_timestamp_pyc(code, int(st.st_mtime), st.st_size))
spec = importlib.util.spec_from_file_location('benchlib_locked', str(src)); m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)   # 與 fwd_bench.py L99～102 相同的載入法
out['K2_value_loaded'] = m.CAPITAL; out['K2_poisoned_bytecode_was_used'] = (m.CAPITAL == 12345.0)
# ---- K3
s0 = dict(cum=1.0, prev_close=100.0, last='2027-03-01')
row, s1, ev = fwd_events.e50_step(s0, '2027-03-02', 200.0, [('分割', 100.0, 200.0, float('nan'))])       # 反分割 2 併 1：前收 100、參考價 200
out['K3_reverse_split_factor'] = ev['factor']; out['K3_reverse_split_row'] = row
row, s1, ev = fwd_events.e50_step(s0, '2027-03-02', 26.0, [('分割', 100.0, 25.0, float('nan'))]); out['K3_split_1to4_factor'] = ev['factor']
try:
    fwd_events.e50_step(s0, '2027-03-02', None, [('息', 100.0, 98.0, 2.0)]); out['K3_event_on_no_trade_day'] = 'no error'
except Exception as e:
    out['K3_event_on_no_trade_day'] = type(e).__name__
# ---- K4
hdr = fwd_archive.DAILY_COLS; day = '2027-03-02'
mk = lambda key: (hdr + '\n' + f'{key},{day},0050,x,twse,1,1,1,150.0,1,1,0,,1,1,,150.0\n' + f'{day}_1101,{day},1101,x,twse,1,1,1,10.0,1,1,0,,1,1,,10.0\n').encode()
for label, key in (('standard_key', f'{day}_0050'), ('other_key', f'0050_{day}')):
    b = mk(key); out['K4_' + label] = dict(count_rows_has0050=fwd_archive.count_rows(b, day)[2], e50_close=fwd_events.e50_close(b, day))
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
