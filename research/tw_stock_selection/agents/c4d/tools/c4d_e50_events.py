#!/usr/bin/env python3
"""C4-D 用 0050 除息／分割事件檔（D-087 ①：取代 build_raw_archives.py --install；只產這一個檔，輸出只到 agents/c4d/forward/derived/）。

輸入（全部只讀）：
  - TWT49U 封存 raw/twt49u/twse-exright/<年>/<年-月>.csv.gz（欄 date,code,prev_close,ref_price,value,type；只取 code＝0050、date ≥ 2015-01-01）
  - 上游 tw-stock-data clone（HEAD）的 data/universe/exright/<日>.csv（stock_id＝0050；欄 date,pre_close,ref_price,value）
    與 data/universe/etfsplit/<日>.csv（stock_id＝0050；欄 date,pre_close,ref_price）；git 以 GIT_NO_LAZY_FETCH=1 讀，不連網
    （內容由 c4d_list_snap.py 事先補抓；本機缺 → 結束碼 2，不寫檔）。
  - 歷史核對基準：前一版 derived 檔；第一次則為 raw/e50_tr_official/etf_0050_events.csv（D-085 ③ 指名檔，只讀）。
算法與 agents/eng_v2_candidate_and_site/build_raw_archives.py 相同（除息＝TWT49U 與上游 exright 聯集，同日以上游為準，source 記「兩者相同」或「tsd事件檔」；
  分割＝上游 etfsplit；factor：除息＝前收 ÷（前收 − 息值），分割＝round(前收 ÷ 參考價)；數值以 Python repr 輸出，與原檔同格式）。
  與原檔差異：不讀日 K，所以沒有 prev_close_matches_daily 欄，也不排除 0050 無成交的事件日（引擎只用 date、kind、value、factor）。
輸出：agents/c4d/forward/derived/etf_0050_events.csv（date,kind,prev_close,ref_price,value,factor,source）＋ etf_0050_events.build.json；
  暫存檔寫在同資料夾再原子改名。基準中已有的事件（date、kind、value、factor）必須完全相同、不得減少，新事件只能在最後日期之後；
  違反 → 結束碼 4，不寫檔。終端只印事件數與 sha，不印任何數值。
用法：python3 -I -B agents/c4d/tools/c4d_e50_events.py --tsd "$TSD"
結束碼：0 已寫入或無變化；1 程式錯誤；2 輸入缺（未寫）；4 歷史不符（未寫）。
"""
from __future__ import annotations
import argparse, csv, datetime as dt, glob, gzip, hashlib, io, json, os, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
C4D = os.path.dirname(HERE)
ROOT = os.path.abspath(os.path.join(C4D, '..', '..'))
DIRS = dict(twt49u=os.path.join(ROOT, 'raw', 'twt49u', 'twse-exright'),
            baseline=os.path.join(ROOT, 'raw', 'e50_tr_official', 'etf_0050_events.csv'),
            out=os.path.join(C4D, 'forward', 'derived'))
OUT_NAME = 'etf_0050_events.csv'
COLS = ['date', 'kind', 'prev_close', 'ref_price', 'value', 'factor', 'source']
KEY = ('date', 'kind', 'value', 'factor')
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1')


class Stop(Exception):
    def __init__(self, code, msg):
        super().__init__(msg); self.code = code


def git(repo, *a, inp=None):
    r = subprocess.run(['git', '-C', repo, '-c', 'gc.auto=0', '-c', 'maintenance.auto=false', '-c', 'core.quotePath=false', *a],
                       input=inp, capture_output=True, env=ENV)   # D-089 C-1
    if r.returncode != 0:
        raise Stop(2, f'git {" ".join(a[:2])} 失敗：{r.stderr.decode(errors="replace")[-200:]}')
    return r.stdout


def tsd_files(repo, sub):
    out = []
    for ln in git(repo, 'ls-tree', 'HEAD', sub + '/').decode().splitlines():
        meta, p = ln.split('\t', 1)
        f = p.rsplit('/', 1)[1]
        if f.endswith('.csv') and not f.startswith('_'):
            out.append((f, meta.split()[2]))
    local = set(git(repo, 'cat-file', '--batch-all-objects', '--unordered', '--batch-check=%(objectname)').decode().split())
    miss = [f for f, s in out if s not in local]
    if miss:
        raise Stop(2, f'上游 {sub} 本機缺 {len(miss)} 檔內容（先跑 c4d_list_snap.py 補抓）：{" ".join(miss[:10])}')
    return [(f, git(repo, 'cat-file', 'blob', s)) for f, s in sorted(out)]


def build(tsd, twt49u_dir):
    ev = {}
    for f in sorted(glob.glob(os.path.join(twt49u_dir, '*', '*.csv.gz'))):
        with gzip.open(f, 'rt', encoding='utf-8-sig') as fh:
            for r in csv.DictReader(fh):
                if r['code'] == '0050' and r['date'] >= '2015-01-01':
                    ev[r['date']] = ('息', float(r['prev_close']), float(r['ref_price']), float(r['value']), 'TWT49U封存')
    for _, b in tsd_files(tsd, 'data/universe/exright'):
        for r in csv.DictReader(io.StringIO(b.decode('utf-8-sig'))):
            if r.get('stock_id') == '0050':
                old = ev.get(r['date'])
                t = (float(r['pre_close']), float(r['ref_price']), float(r['value']))
                ev[r['date']] = ('息',) + t + ('兩者相同' if old and old[1:4] == t else 'tsd事件檔',)
    for _, b in tsd_files(tsd, 'data/universe/etfsplit'):
        for r in csv.DictReader(io.StringIO(b.decode('utf-8-sig'))):
            if r.get('stock_id') == '0050':
                if r['date'] in ev:
                    raise Stop(4, '同一天有除息又有分割：' + r['date'])
                ev[r['date']] = ('分割', float(r['pre_close']), float(r['ref_price']), float('nan'), 'tsd事件檔')
    rows = []
    for d in sorted(ev):
        k, pc, ref, val, src = ev[d]
        f = float(round(pc / ref)) if k == '分割' else pc / (pc - val)
        rows.append(dict(date=d, kind=k, prev_close=pc, ref_price=ref, value='' if val != val else val, factor=repr(f), source=src))
    return rows


def as_text(rows):
    s = io.StringIO()
    w = csv.DictWriter(s, fieldnames=COLS, lineterminator='\n'); w.writeheader(); w.writerows(rows)
    return s.getvalue()


def keyrows(text):
    return [tuple(r[k] for k in KEY) for r in csv.DictReader(io.StringIO(text))]


def run(tsd, dirs=None):
    d = dict(DIRS, **(dirs or {}))
    out_dir = os.path.realpath(d['out'])
    raw_root = os.path.realpath(os.path.join(ROOT, 'raw'))
    if out_dir == raw_root or out_dir.startswith(raw_root + os.sep):
        raise Stop(2, '輸出不得在共用 raw/ 底下（D-087 ①）')
    tr = os.path.realpath(tsd)
    if tr == raw_root or tr.startswith(raw_root + os.sep):
        raise Stop(2, '上游 clone 不得在共用 raw/ 底下（D-089 C-1；用 agents/c4d/forward/upstream）')
    rows = build(tsd, d['twt49u'])
    if not rows:
        raise Stop(2, '沒有任何 0050 事件')
    text = as_text(rows)
    out = os.path.join(out_dir, OUT_NAME)
    base_path = out if os.path.exists(out) else d['baseline']
    with open(base_path, encoding='utf-8', newline='') as fh:
        base = keyrows(fh.read())
    new = keyrows(text)
    if new[:len(base)] != base:
        raise Stop(4, f'與基準（{os.path.relpath(base_path, ROOT) if base_path.startswith(ROOT) else base_path}）的既有事件不同或減少，不寫檔')
    if base and any(r[0] <= base[-1][0] for r in new[len(base):]):
        raise Stop(4, '新事件不在基準最後日期之後，不寫檔')
    data = text.encode('utf-8')
    sha = hashlib.sha256(data).hexdigest()
    if os.path.exists(out):
        with open(out, 'rb') as fh:
            if fh.read() == data:
                return 'unchanged', len(rows), sha
    os.makedirs(out_dir, exist_ok=True)
    tmp = out + '.tmp'
    with open(tmp, 'wb') as fh:
        fh.write(data)
    os.replace(tmp, out)
    info = dict(written_utc=dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'), sha256=sha, n_events=len(rows),
                n_dividend=sum(r['kind'] == '息' for r in rows), n_split=sum(r['kind'] == '分割' for r in rows),
                last_date=rows[-1]['date'], tsd_head=git(tsd, 'rev-parse', 'HEAD').decode().strip(),
                baseline=os.path.basename(base_path), baseline_events=len(base))
    with open(os.path.join(out_dir, 'etf_0050_events.build.json.tmp'), 'w', encoding='utf-8') as fh:
        json.dump(info, fh, ensure_ascii=False, sort_keys=True, indent=1); fh.write('\n')
    os.replace(os.path.join(out_dir, 'etf_0050_events.build.json.tmp'), os.path.join(out_dir, 'etf_0050_events.build.json'))
    return 'written', len(rows), sha


def main(argv=None, _dirs=None):
    ap = argparse.ArgumentParser(description='0050 除息／分割事件檔（只輸出到 agents/c4d/forward/derived/）')
    ap.add_argument('--tsd', required=True)
    a = ap.parse_args(argv)
    try:
        st, n, sha = run(a.tsd, _dirs)
        print(f'{st} {OUT_NAME} events {n} sha256 {sha}'); return 0
    except Stop as e:
        print(f'停止（{e.code}）：{e}'); return e.code
    except (OSError, KeyError, ValueError, ZeroDivisionError) as e:
        print('錯誤：', type(e).__name__, str(e)[:200]); return 1


if __name__ == '__main__':
    sys.exit(main())
