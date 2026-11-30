#!/usr/bin/env python3
"""產生兩份候選用資料封存（2026-11-21，工程；2026-11-30 ENG-ARCH-SAFE 改成安全版）。
用法：python3 -I -B build_raw_archives.py [--out-dir 輸出根目錄] [--tsd tsd 路徑] [--official-dir 正式封存根目錄] [--install] [--check]
      舊式位置參數仍可用：build_raw_archives.py [輸出根目錄] [tsd 路徑]（等同 --out-dir、--tsd）。
  --official-dir：正式封存根目錄（預設 research/tw_stock_selection/raw）；只拿來比對，通過且允許安裝時才覆蓋。
  --out-dir：輸出根目錄（預設＝正式封存根目錄，保持舊用法相容）。
      ・指到正式封存以外的資料夾（建議）：新封存寫在這裡＋compare_vs_official.json；不碰正式檔。加 --install 才在比對通過後覆蓋正式檔。
      ・等於正式封存根目錄（舊用法）：先寫到系統暫存資料夾，比對通過才覆蓋正式檔（等同 --install）。
      ・不能指到正式封存根目錄底下的其他資料夾。
  --check：只比對、絕不寫正式檔。另外和 agents/r_fix_e50_reduce/data/ 的稽核對照檔（2026-11-21 凍結）比「重疊期間」，
      稽核檔之後的新日子／新事件只列為資訊；結果寫 <out-dir>/archives_check_vs_audit.json。--check 必須給正式封存以外的 --out-dir，不能和 --install 同時用。
  結束碼：0＝通過（有 --install／舊用法時已覆蓋）；2＝參數錯或本機缺事件檔／日 K 內容（什麼都沒寫）；
          3＝--check 重疊期間和稽核檔不同；4＝新舊比對不通過（少列或歷史列被改；正式檔未覆蓋）。

(1) <輸出>/e50_tr_official/etf_0050_tr.csv（date,adj）＋ etf_0050_events.csv ＋ build_info.json ＋ SHA256SUMS
    0050 含息序列＝官方日 K 原始收盤 × 事件日累乘倍數（只列有成交的日子；停牌日不列，引擎讀檔時會沿用前一天）。
    日 K：既有封存 raw/jb7k6295r7-bot_tw-stock-data（git HEAD）為主，它沒有的日子用官方日 K 倉庫 tsd（git HEAD）。
    事件：除息＝TWT49U 封存（raw/twt49u）與 tsd 的 data/universe/exright 聯集（同一天以 tsd 為準），倍數＝前收 ÷（前收 − 息值）；
          分割＝tsd 的 data/universe/etfsplit，倍數＝前收 ÷ 參考價 取最接近的整數。
    算法與稽核 agents/r_fix_e50_reduce/build_e50.py 相同（稽核已和工程 eng_audit_fixes_2026-11/build_e50_tr.py 互相核對）。
(2) <輸出>/twse_reduce/twse_reduce_events.csv（date,code,prev_close,ref_price,reason）＋ build_info.json ＋ SHA256SUMS
    上市減資恢復買賣（tsd data/universe/reduce）＋面額變更恢復買賣（data/universe/parvalue；原檔 reason 空白，這裡填「面額變更」）。
    同一天同一代號只留一列（去重複列；順序＝先減資後面額變更，留最後一筆，同稽核 rfix.events）。
不連網：git 一律 GIT_NO_LAZY_FETCH=1。
安全檢查（2026-11-30 起，issues I01／I02）：
  a. 寫任何檔之前先確認 tsd 的 exright／etfsplit／reduce／parvalue 每個事件檔 blob 都在本機，日 K 每一天至少一個倉庫讀得到；
     缺任何一個就結束碼 2 並列出缺哪些（不再「記在 build_info.json 照樣寫檔」）。缺檔先照 checklist S3-1 用 git fetch --stdin 補抓。
  b. 新舊比對：減資封存列數、0050 序列天數、0050 事件數都不得少於正式封存；正式封存既有的列必須逐欄（字串）相同；
     新列只允許在尾端（日期晚於正式封存最後一天）。違反就結束碼 4，不覆蓋，印差異摘要。
  c. 覆蓋正式檔：每個檔先寫到同資料夾的暫存檔再 os.replace（原子 rename）；資料檔先、build_info.json／SHA256SUMS 最後。
  --tail-only：減資封存／0050 序列中「正式封存沒有、日期早於回測起點 2015-07-01」的列（例：2015 年 4 個先前讀不到的減資事件檔補抓後多出的 4 列）
     不寫入，歷史維持和正式封存逐列相同；丟掉的列記在 build_info.json 的 tail_only_dropped。不加時這種列會讓比對不通過（結束碼 4）。
     2015-07-01 以後插在歷史中間的新列（例：晚進倉庫的近期減資）不會被丟，照樣不通過，要人看；0050 事件插在歷史中間也照樣不通過。
  測試用環境變數 BUILD_RAW_SIMULATE_MISSING＝逗號分隔的 tsd 路徑（檔案或以 / 結尾的資料夾），讓程式把那些 blob 當成本機沒有。"""
import sys, os, io, csv, json, subprocess, hashlib, glob, gzip, shutil, tempfile, argparse
from pathlib import Path
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]                                   # research/tw_stock_selection
RAW = str(ROOT / 'raw' / 'jb7k6295r7-bot_tw-stock-data')
TWT49U = ROOT / 'raw' / 'twt49u' / 'twse-exright'
AUD = ROOT / 'agents' / 'r_fix_e50_reduce' / 'data'
ENV = dict(os.environ, GIT_NO_LAZY_FETCH='1')
EVENT_DIRS = ('exright', 'etfsplit', 'reduce', 'parvalue')
SIM_MISSING = [s.strip() for s in os.environ.get('BUILD_RAW_SIMULATE_MISSING', '').split(',') if s.strip()]

ap = argparse.ArgumentParser(description='產生 0050 含息序列與減資事件封存（安全版）')
ap.add_argument('pos', nargs='*', help='舊式位置參數：[輸出根目錄] [tsd 路徑]')
ap.add_argument('--out-dir')
ap.add_argument('--tsd')
ap.add_argument('--official-dir', default=str(ROOT / 'raw'))
ap.add_argument('--install', action='store_true', help='比對通過後覆蓋正式封存')
ap.add_argument('--check', action='store_true', help='只比對（含和稽核檔比重疊期間），絕不寫正式檔')
ap.add_argument('--tail-only', action='store_true', help='正式封存沒有、日期早於回測起點 2015-07-01 的新列不寫入（記在 build_info.json）；其餘插在歷史中間的列照樣不通過')
A = ap.parse_args()
if len(A.pos) > 2:
    sys.exit('參數太多：' + ' '.join(A.pos))
OFFICIAL = Path(A.official_dir).resolve()
OUT = Path(A.out_dir or (A.pos[0] if A.pos else OFFICIAL)).resolve()
TSD = A.tsd or (A.pos[1] if len(A.pos) > 1 else '/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/tsd')
LEGACY = OUT == OFFICIAL
if not LEGACY and OFFICIAL in OUT.parents:
    print(f'錯誤：--out-dir {OUT} 在正式封存根目錄 {OFFICIAL} 底下；請指到正式封存以外的資料夾。', file=sys.stderr); sys.exit(2)
if A.check and (LEGACY or A.install):
    print('錯誤：--check 只比對、不寫正式檔，必須給正式封存以外的 --out-dir，且不能加 --install。', file=sys.stderr); sys.exit(2)
INSTALL = (LEGACY or A.install) and not A.check
TAIL_ONLY_BEFORE = '2015-07-01'                              # 回測起點；--tail-only 只丟這天以前插進歷史的新列


def official_keys(rel, key):
    """--tail-only 用：正式封存的鍵集合與最後日期；沒有正式檔回傳 (None, '')。"""
    p = OFFICIAL / rel
    if not p.exists():
        return None, ''
    with open(p, newline='', encoding='utf-8') as fh:
        ks = {key(r) for r in csv.DictReader(fh)}
    return ks, max((k if isinstance(k, str) else k[0] for k in ks), default='')
STAGE = Path(tempfile.mkdtemp(prefix='build_raw_stage_')) if LEGACY else OUT


def git(repo, *a):
    return subprocess.run(['git', '-C', repo, *a], capture_output=True, text=True, check=True, env=ENV).stdout


def simulated_missing(path):
    return any(path == s or (s.endswith('/') and path.startswith(s)) for s in SIM_MISSING)


_have = {}


def have_set(repo):
    if repo not in _have:
        _have[repo] = set(git(repo, 'cat-file', '--batch-all-objects', '--batch-check=%(objectname)', '--unordered').split())
    return _have[repo]


_listing = {}


def listing(repo, sub):
    """回傳 [(sha, 檔名, 本機有沒有)]；本機有沒有＝在 --batch-all-objects 裡；事件檔目錄不在的再用 git cat-file -e 逐個確認
    （日 K 目錄檔數多、tsd 大多不在本機，只看 --batch-all-objects，避免數千次子程序）。"""
    if (repo, sub) in _listing:
        return _listing[(repo, sub)]
    items = []
    out = git(repo, 'ls-tree', 'HEAD', sub + '/').strip()
    for l in (out.split('\n') if out else []):
        meta, path = l.split('\t'); f = path.rsplit('/', 1)[1]
        if f.endswith('.csv') and not f.startswith('_'):
            sha = meta.split()[2]
            ok = sha in have_set(repo) or (not sub.endswith('/daily') and
                                           subprocess.run(['git', '-C', repo, 'cat-file', '-e', sha], capture_output=True, env=ENV).returncode == 0)
            if repo == TSD and simulated_missing(path):
                ok = False
            items.append((sha, f, ok))
    _listing[(repo, sub)] = items
    return items


def blobs(repo, sub):
    """逐檔回傳 (檔名, 內容 bytes 或 None＝本機沒有這個 blob)。"""
    items = listing(repo, sub)
    p = subprocess.Popen(['git', '-C', repo, 'cat-file', '--batch'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=ENV)
    for sha, f, ok in items:
        if not ok:
            yield f, None; continue
        p.stdin.write((sha + '\n').encode()); p.stdin.flush()
        hdr = p.stdout.readline().decode().split()
        assert len(hdr) == 3 and hdr[1] == 'blob', (repo, f, hdr)
        n = int(hdr[2]); data = p.stdout.read(n); p.stdout.read(1)
        yield f, data
    p.stdin.close(); p.wait()


def sha_dir(d, names):
    with open(d / 'SHA256SUMS', 'w') as fh:
        for n in sorted(names):
            fh.write(f'{hashlib.sha256((d / n).read_bytes()).hexdigest()}  {n}\n')


def num(x):
    try:
        return float(x)
    except Exception:
        return float('nan')


def fail(code, msg, extra=None):
    print(msg, file=sys.stderr)
    if extra is not None:
        print(json.dumps(extra, ensure_ascii=False, indent=1)[:6000], file=sys.stderr)
    if LEGACY:
        print(f'（暫存輸出留在 {STAGE} 供檢查；正式封存未改動）', file=sys.stderr)
    else:
        print('（正式封存未改動）', file=sys.stderr)
    sys.exit(code)


heads = dict(tsd=git(TSD, 'rev-parse', 'HEAD').strip(), raw=git(RAW, 'rev-parse', 'HEAD').strip())

# ================================================================ (0) 完整性檢查：寫任何檔之前
missing = {}
for sub in EVENT_DIRS:
    m = [f for sha, f, ok in listing(TSD, 'data/universe/' + sub) if not ok]
    if m:
        missing['tsd data/universe/' + sub] = m
day_ok = {}
for name, repo in (('raw', RAW), ('tsd', TSD)):
    for sha, f, ok in listing(repo, 'data/universe/daily'):
        day_ok[f] = day_ok.get(f, False) or ok
miss_days = sorted(f for f, ok in day_ok.items() if not ok)
if miss_days:
    missing['日K（raw 與 tsd 都讀不到）'] = miss_days
if missing:
    if LEGACY:
        shutil.rmtree(STAGE, ignore_errors=True)
    print('錯誤：本機缺下列檔案內容（blob 不在本機；GIT_NO_LAZY_FETCH 不會自動抓），不寫任何檔：', file=sys.stderr)
    for k, v in missing.items():
        print(f'  {k}：{len(v)} 個：{" ".join(v[:30])}{" …" if len(v) > 30 else ""}', file=sys.stderr)
    print('處理：照 checklist_1211_1214.txt S3-1 用 git fetch --stdin 把這些目錄的 blob 抓齊後再跑。正式封存未改動。', file=sys.stderr)
    sys.exit(2)
print('完整性檢查通過：', {sub: len(listing(TSD, 'data/universe/' + sub)) for sub in EVENT_DIRS}, '日K', len(day_ok), '天', flush=True)
STAGE.mkdir(parents=True, exist_ok=True)

# ================================================================ (1) 0050 含息序列
px = {}; info1 = dict(heads=heads, daily={})
for name, repo in (('raw', RAW), ('tsd', TSD)):
    n = 0; miss = []; got = 0; diff = 0
    for f, b in blobs(repo, 'data/universe/daily'):
        n += 1
        if b is None:
            miss.append(f); continue
        d = f[:10]
        i = b.find(('\n' + d + '_0050,').encode())
        if i < 0:
            continue
        j = b.find(b'\n', i + 1); line = b[i + 1:j if j > 0 else None].decode('utf-8-sig')
        hdr = b[:b.find(b'\n')].decode('utf-8-sig').strip().split(',')
        r = dict(zip(hdr, next(csv.reader([line]))))
        assert r['stock_id'] == '0050' and r['date'] == d, (f, r)
        got += 1
        if d in px:                                       # 兩個倉庫都有：以既有封存為主，記錄收盤是否不同
            diff += int(num(r['close']) != px[d][1]); continue
        px[d] = (num(r['open']), num(r['close']))
    info1['daily'][name] = dict(files=n, unreadable=len(miss), rows_0050=got, close_diff_vs_raw=diff)
    print('日K', name, info1['daily'][name], flush=True)
days = sorted(d for d, (o, c) in px.items() if c == c and c > 0)
ev = {}                                                    # date → (種類, 前收, 參考價, 息值, 來源)
tw_n = 0
for f in sorted(glob.glob(str(TWT49U / '*' / '*.csv.gz'))):
    with gzip.open(f, 'rt', encoding='utf-8-sig') as fh:
        for r in csv.DictReader(fh):
            if r['code'] == '0050' and r['date'] >= '2015-01-01':
                ev[r['date']] = ('息', float(r['prev_close']), float(r['ref_price']), float(r['value']), 'TWT49U封存'); tw_n += 1
unread = {}
ex_n = 0
for f, b in blobs(TSD, 'data/universe/exright'):
    if b is None:
        unread.setdefault('exright', []).append(f); continue
    for r in csv.DictReader(io.StringIO(b.decode('utf-8-sig'))):
        if r.get('stock_id') == '0050':
            old = ev.get(r['date'])
            new = ('息', float(r['pre_close']), float(r['ref_price']), float(r['value']), '兩者相同' if old and old[1:4] == (float(r['pre_close']), float(r['ref_price']), float(r['value'])) else 'tsd事件檔')
            ev[r['date']] = new; ex_n += 1
for f, b in blobs(TSD, 'data/universe/etfsplit'):
    if b is None:
        unread.setdefault('etfsplit', []).append(f); continue
    for r in csv.DictReader(io.StringIO(b.decode('utf-8-sig'))):
        if r.get('stock_id') == '0050':
            assert r['date'] not in ev, '同一天有除息又有分割：' + r['date']
            ev[r['date']] = ('分割', float(r['pre_close']), float(r['ref_price']), float('nan'), 'tsd事件檔')
assert not unread, f'完整性檢查後仍有事件檔讀不到：{unread}'
dayset = set(days); cum = 1.0; rows = []; evrows = []; prev_close = None
for d in days:
    f = 1.0
    if d in ev:
        k, pc, ref, val, src = ev[d]
        f = float(round(pc / ref)) if k == '分割' else pc / (pc - val)
        evrows.append(dict(date=d, kind=k, prev_close=pc, ref_price=ref, value='' if val != val else val, factor=repr(f), source=src,
                           prev_close_matches_daily=int(prev_close is not None and abs(pc - prev_close) < 1e-9)))
    cum *= f
    rows.append((d, px[d][0], px[d][1], f, px[d][1] * cum))
    prev_close = px[d][1]
drop1 = []
if A.tail_only:
    ok1, last1 = official_keys('e50_tr_official/etf_0050_tr.csv', lambda r: r['date'])
    if ok1 is not None:
        drop1 = [r[0] for r in rows if r[0] <= last1 and r[0] < TAIL_ONLY_BEFORE and r[0] not in ok1 and r[0] not in ev]
        rows = [r for r in rows if r[0] not in set(drop1)]
skipped = sorted(d for d in ev if d not in dayset)
assert not skipped, f'事件日 0050 沒有成交，倍數會漏掉：{skipped}'
assert all(e['prev_close_matches_daily'] for e in evrows), '事件前收和日 K 前一成交日收盤不符'
D1 = STAGE / 'e50_tr_official'; D1.mkdir(parents=True, exist_ok=True)
with open(D1 / 'etf_0050_tr.csv', 'w', newline='') as fh:
    w = csv.writer(fh, lineterminator='\n'); w.writerow(['date', 'adj'])
    for r in rows:
        w.writerow([r[0], repr(r[4])])
with open(D1 / 'etf_0050_events.csv', 'w', newline='') as fh:
    w = csv.DictWriter(fh, fieldnames=list(evrows[0]), lineterminator='\n'); w.writeheader(); w.writerows(evrows)
info1.update(first=days[0], last=days[-1], n_days=len(days), n_events=len(evrows), n_dividend=sum(e['kind'] == '息' for e in evrows), n_split=sum(e['kind'] == '分割' for e in evrows),
             twt49u_rows_0050=tw_n, tsd_exright_rows_0050=ex_n, event_files_unreadable={k: len(v) for k, v in unread.items()}, event_files_unreadable_list=unread,
             tail_only_dropped=drop1, no_trade_days_between=[d for d, (o, c) in sorted(px.items()) if not (c == c and c > 0)], cum_factor_end=cum,
             program='research/tw_stock_selection/agents/eng_v2_candidate_and_site/build_raw_archives.py')
(D1 / 'build_info.json').write_text(json.dumps(info1, ensure_ascii=False, indent=1))
sha_dir(D1, ['etf_0050_tr.csv', 'etf_0050_events.csv'])
print('0050', {k: v for k, v in info1.items() if k not in ('event_files_unreadable_list',)}, flush=True)

# ================================================================ (2) 減資／面額變更事件
ev2 = {}; info2 = dict(heads=heads); nraw = {}
for kind, label in (('reduce', None), ('parvalue', '面額變更')):
    un = []; n = 0; k = 0
    for f, b in blobs(TSD, 'data/universe/' + kind):
        n += 1
        if b is None:
            un.append(f); continue
        for r in csv.DictReader(io.StringIO(b.decode('utf-8-sig'))):
            k += 1
            ev2[(r['date'], r['stock_id'].strip())] = (r['pre_close'], r['ref_price'], label or (r.get('reason') or '').strip())   # 同鍵留最後一筆
    assert not un, f'完整性檢查後仍有 {kind} 事件檔讀不到：{un}'
    nraw[kind] = dict(files=n, unreadable=un, rows=k)
keys = sorted(ev2)
drop2 = []
if A.tail_only:
    ok2, last2 = official_keys('twse_reduce/twse_reduce_events.csv', lambda r: (r['date'], r['code']))
    if ok2 is not None:
        drop2 = [k for k in keys if k[0] <= last2 and k[0] < TAIL_ONLY_BEFORE and k not in ok2]
        keys = [k for k in keys if k not in set(drop2)]
D2 = STAGE / 'twse_reduce'; D2.mkdir(parents=True, exist_ok=True)
with open(D2 / 'twse_reduce_events.csv', 'w', newline='', encoding='utf-8') as fh:
    w = csv.writer(fh, lineterminator='\n'); w.writerow(['date', 'code', 'prev_close', 'ref_price', 'reason'])
    for d, c in keys:
        w.writerow([d, c, *ev2[(d, c)]])
info2.update(tail_only_dropped=[[d, c, *ev2[(d, c)]] for d, c in drop2], source=nraw, n_rows_raw=sum(v['rows'] for v in nraw.values()), n_rows=len(keys), n_dropped_duplicates=sum(v['rows'] for v in nraw.values()) - len(keys) - len(drop2),
             first=keys[0][0], last=keys[-1][0], by_reason={}, program='research/tw_stock_selection/agents/eng_v2_candidate_and_site/build_raw_archives.py')
for kk in keys:
    info2['by_reason'][ev2[kk][2]] = info2['by_reason'].get(ev2[kk][2], 0) + 1
(D2 / 'build_info.json').write_text(json.dumps(info2, ensure_ascii=False, indent=1))
sha_dir(D2, ['twse_reduce_events.csv'])
print('減資', info2, flush=True)


# ================================================================ (3) 和正式封存比對：只允許尾端新增
def read_rows(p, key):
    if not p.exists():
        return None
    with open(p, newline='', encoding='utf-8') as fh:
        return {key(r): r for r in csv.DictReader(fh)}


def compare(name, rel, key, datekey):
    old = read_rows(OFFICIAL / rel, key); new = read_rows(STAGE / rel, key)
    if old is None:
        return dict(file=rel, official_exists=False, ok=True, n_new=len(new))
    last_old = max((datekey(k) for k in old), default='')
    removed = sorted(set(old) - set(new))
    changed = sorted(k for k in old if k in new and old[k] != new[k])
    added = sorted(set(new) - set(old))
    added_mid = [k for k in added if datekey(k) <= last_old]
    res = dict(file=rel, n_official=len(old), n_new=len(new), official_last=last_old, n_added_tail=len(added) - len(added_mid),
               added_tail=[list(k) if isinstance(k, tuple) else k for k in added if datekey(k) > last_old][:50],
               n_removed=len(removed), removed=[list(k) if isinstance(k, tuple) else k for k in removed][:50],
               n_changed=len(changed), changed=[dict(key=list(k) if isinstance(k, tuple) else k, official=old[k], new=new[k]) for k in changed[:20]],
               n_added_in_history=len(added_mid), added_in_history=[list(k) if isinstance(k, tuple) else k for k in added_mid][:50])
    res['ok'] = len(new) >= len(old) and not removed and not changed and not added_mid
    print(f'比對 {name}：正式 {len(old)} → 新 {len(new)}；尾端新增 {res["n_added_tail"]}、少了 {len(removed)}、歷史列改變 {len(changed)}、'
          f'插在歷史中間 {len(added_mid)} → {"通過" if res["ok"] else "不通過"}', flush=True)
    return res


cmp = dict(official_dir=str(OFFICIAL), staged_dir=str(STAGE), heads=heads,
           reduce=compare('減資封存', 'twse_reduce/twse_reduce_events.csv', lambda r: (r['date'], r['code']), lambda k: k[0]),
           e50_tr=compare('0050 含息序列', 'e50_tr_official/etf_0050_tr.csv', lambda r: r['date'], lambda k: k),
           e50_events=compare('0050 事件', 'e50_tr_official/etf_0050_events.csv', lambda r: r['date'], lambda k: k))
cmp['pass'] = all(cmp[k]['ok'] for k in ('reduce', 'e50_tr', 'e50_events'))
(STAGE / 'compare_vs_official.json').write_text(json.dumps(cmp, ensure_ascii=False, indent=1))

# ================================================================ (4) --check：和稽核對照檔比重疊期間（只讀；結果寫 out-dir）
rc = 0
if A.check:
    chk = {}
    a = {r['date']: float(r['adj']) for r in csv.DictReader(open(AUD / 'e50_tr_mine.csv'))}
    m = {r[0]: r[4] for r in rows}
    a_last = max(a); ov = [d for d in m if d in a]
    chk['e50'] = dict(n_mine=len(m), n_audit=len(a), audit_last=a_last, n_overlap=len(ov),
                      info_new_after_audit=sorted(d for d in set(m) - set(a) if d > a_last),
                      only_mine_within_audit=sorted(d for d in set(m) - set(a) if d <= a_last), only_audit=sorted(set(a) - set(m)),
                      n_value_diff=sum(1 for d in ov if m[d] != a[d]), max_abs_diff=max((abs(m[d] - a[d]) for d in ov), default=None))
    back = {r['date']: float(r['adj']) for r in csv.DictReader(open(D1 / 'etf_0050_tr.csv'))}
    chk['e50']['file_roundtrip_same'] = back == m
    au = {}
    for fn in ('ev_reduce_tsd.csv', 'ev_parvalue_tsd.csv'):
        for r in csv.DictReader(open(AUD / fn, encoding='utf-8')):
            au[(r['date'], r['stock_id'])] = (r['pre_close'], r['ref_price'], '面額變更' if 'parvalue' in fn else (r.get('reason') or '').strip())
    au_last = max(k[0] for k in au)
    mine2 = {k: ev2[k] for k in keys}                      # 實際寫出的列（--tail-only 丟掉的不算）
    chk['reduce'] = dict(n_mine=len(mine2), n_audit=len(au), audit_last=au_last,
                         info_new_after_audit=sorted(list(k) for k in set(mine2) - set(au) if k[0] > au_last),
                         only_mine_within_audit=sorted(list(k) for k in set(mine2) - set(au) if k[0] <= au_last), only_audit=sorted(list(k) for k in set(au) - set(mine2)),
                         n_field_diff=sum(1 for k in mine2 if k in au and mine2[k] != au[k]))
    chk['pass'] = bool(chk['e50']['n_value_diff'] == 0 and not chk['e50']['only_mine_within_audit'] and not chk['e50']['only_audit'] and chk['e50']['file_roundtrip_same']
                       and chk['reduce']['n_field_diff'] == 0 and not chk['reduce']['only_mine_within_audit'] and not chk['reduce']['only_audit'])
    (OUT / 'archives_check_vs_audit.json').write_text(json.dumps(chk, ensure_ascii=False, indent=1))
    print('稽核比對（重疊期間）', {k: (v if not isinstance(v, dict) else {kk: vv for kk, vv in v.items() if not isinstance(vv, list) or len(vv) < 10}) for k, v in chk.items()})
    rc = 0 if chk['pass'] else 3

if not cmp['pass']:
    fail(4, '錯誤：新產出和正式封存比對不通過（列數變少、歷史列被改或新列插在歷史中間），不覆蓋正式檔。差異摘要：',
         {k: {kk: vv for kk, vv in cmp[k].items() if kk not in ('added_tail',)} for k in ('reduce', 'e50_tr', 'e50_events') if not cmp[k]['ok']})

# ================================================================ (5) 覆蓋正式檔（原子 rename）
if INSTALL:
    order = ['twse_reduce/twse_reduce_events.csv', 'twse_reduce/build_info.json', 'twse_reduce/SHA256SUMS',
             'e50_tr_official/etf_0050_tr.csv', 'e50_tr_official/etf_0050_events.csv', 'e50_tr_official/build_info.json', 'e50_tr_official/SHA256SUMS']
    for rel in order:
        src = STAGE / rel; dst = OFFICIAL / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(prefix='.' + dst.name + '.', suffix='.tmp', dir=dst.parent)
        try:
            with os.fdopen(fd, 'wb') as fh:
                fh.write(src.read_bytes()); fh.flush(); os.fsync(fh.fileno())
            os.replace(tmp, dst)
        except BaseException:
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise
    for sub in ('twse_reduce', 'e50_tr_official'):                    # 覆蓋後再驗一次 SHA256SUMS
        for l in (OFFICIAL / sub / 'SHA256SUMS').read_text().split('\n'):
            if l:
                h, n = l.split('  ', 1)
                assert hashlib.sha256((OFFICIAL / sub / n).read_bytes()).hexdigest() == h, ('覆蓋後 SHA256 不符', sub, n)
    print(f'已覆蓋正式封存 {OFFICIAL}（twse_reduce、e50_tr_official；尾端新增 減資 {cmp["reduce"].get("n_added_tail", 0)} 列、'
          f'0050 {cmp["e50_tr"].get("n_added_tail", 0)} 天、事件 {cmp["e50_events"].get("n_added_tail", 0)} 筆）', flush=True)
    if LEGACY:
        shutil.rmtree(STAGE, ignore_errors=True)
else:
    print(f'比對通過；新封存在 {STAGE}（差異見 compare_vs_official.json）。正式封存未改動{"（--check）" if A.check else "；要覆蓋請加 --install 再跑一次"}。', flush=True)
sys.exit(rc)
