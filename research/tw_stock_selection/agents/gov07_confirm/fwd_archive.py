#!/usr/bin/env python3
"""GOV07c 確認題　每日封存與同步工具（第三層每日封存的實作；登記文件 3.9(a)、9.2(c)、13.5、13.6；格式 GOV07C-ARCHIVE-1）。
不 import 引擎、不用 numpy／pandas、不算任何績效數字。事件與 0050 當日列用 fwd_events.py；營收版本帳與快照用 fwd_revenue.py。

目錄（<forward>/；全部只追加——已寫入的檔與資料夾不得修改或刪除，本工具遇到已存在的目標一律拒絕）：
  inputs/_init/        基準輸入包（登記前建立一次）
  inputs/<D>/          每個交易日 D 一包（D＝資料所屬交易日；於其後第一個日曆日台北 09:30 起建立）
  revenue/             營收版本帳 REV_VERSIONS.csv、REV_INGEST_LOG.csv、REV_BATCH_LOG.csv；pending/ 放已產生、尚未隨每日包封存的快照
  INPUT_LOG.csv        每個封存檔一列（含 MANIFEST.json 本身）：date,path,sha256,bytes,acquired_utc,source,source_commit,manifest_sha256
  SEALED_LOG.csv       進入點每次成功執行後追加一列（seal 指令）
  OPS_LOG.csv          本工具每次執行（含被拒絕的）追加一列：utc,cmd,arg,exit_code,note
  receipts/            數據稽核部的收件檔（格式 GOV07C-RECEIPT-1；本工具不寫，只有 verify 指令印出收件檔需要的各雜湊）
MANIFEST.json（UTF-8、鍵排序、indent 1、結尾換行）：
  {"format":"GOV07C-ARCHIVE-1","date":"<D>"|"_init","prev_manifest_sha256":前一個存在的包的 MANIFEST sha256（_init 為 null）,
   "files":[{"path","sha256","bytes","acquired_utc","source","source_commit"}],"upstream_commit","upstream_commit_utc","created_utc",
   "generator_sha256":{本檔與 fwd_events.py、fwd_revenue.py 的 sha256},"completeness":{…},"notes":[…]；_init 另有 "init_end","synthetic","daily_days"}
指令（一律 python3 -I -B；--now 只供測試與重建，正式排程不給）：
  sync     --upstream <專用 clone>                         git fetch（唯一會連網的指令；固定參數；失敗不重試、記 OPS_LOG）
  init     --forward F --upstream R --commit C --init-end D --calendar … --twt49u-dir … --reduce-csv … --deadline-dir … --e50-dir … --twii … --rev-base …
  day      --forward F --upstream R --date D [--commit C] [--allow-no-0050 <官方停牌公告出處>]   （同時做營收版本帳的每日收件）
  revsnap  --forward F --upstream R --month M --signal-day D   訊號日台北 22:10：營收收件＋出該月快照（放 revenue/pending/，隔天隨訊號日的每日包封存）
  seal     --forward F --date D --outputs <進入點輸出目錄> --assembly <ASSEMBLY.json>
  verify   --forward F [--upto D]                           走訪雜湊鏈、核對每個檔；印出鏈頭與 INPUT_LOG 前段雜湊（供 MON 寫收件檔）
日 K 收件條件（任一不符＝當日記缺、不寫每日包、結束碼 4；缺日照 9.2(c) 以官方原始來源補齊，本工具不自動補）：
  (1) 上游該 commit 有 data/universe/daily/<D>.csv 且內容在本機；(2) 欄名相同、每列日期＝D、欄數 17；
  (3) 完整度：四碼普通股列數 ÷ 前 20 個已封存交易日列數的中位數，上市、上櫃分計，兩邊都 ≥ 門檻（COMPLETENESS_MIN；依據見 DAILYK_COMPLETENESS.json）；
  (4) 有 0050 一列（有列無成交＝停牌，照收）。沒有 0050 列時預設記缺；只有給了 --allow-no-0050（官方停牌公告出處，寫入 MANIFEST notes）才收。
首見定版：D 檔第一次被本工具封存的 blob 即為定版；上游之後改寫同一檔不採用（day 指令對已封存的日子一律拒絕）。
git：對上游 clone 只用 ls-tree／cat-file／rev-parse／show（--no-optional-locks、GIT_NO_LAZY_FETCH=1、-c gc.auto=0）；sync 才 fetch。"""
import sys, os, io, csv, gzip, json, hashlib, argparse, subprocess, statistics, shutil, datetime as dt
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fwd_events, fwd_revenue                              # noqa: E402

FORMAT = 'GOV07C-ARCHIVE-1'
COMPLETENESS_MIN = 0.985                                    # 提案值（待 MON 判定；不得低於 0.98）
DAILY_COLS = 'key,date,stock_id,name,market,open,high,low,close,volume,amount,change,limit,shares,transactions,price_basis,last_price'
INPUT_COLS = 'date,path,sha256,bytes,acquired_utc,source,source_commit,manifest_sha256'
SEALED_COLS = 'end_date,nav_sha256,trades_sha256,signals_sha256,l1_sha256,entry_sha256,inputs_head_manifest_sha256,assembly_sha256,python,written_utc,status'


class ArchiveError(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg); self.code = code


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def sha_f(p):
    return sha_b(Path(p).read_bytes())


def utcnow(now=None):
    return fwd_revenue.iso(now) if now else dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')


def git(repo, *a, inp=None, check=True):
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    r = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(repo), *a], input=inp, capture_output=True, env=env)
    if check and r.returncode != 0:
        raise ArchiveError(f'git {a[0]} 失敗：{r.stderr.decode("utf-8", "replace")[:200]}')
    return r


def blob(repo, commit, path):
    """回傳 (bytes 或 None, blob sha 或 None)；None＝上游該 commit 沒有這個檔。本機沒有內容＝丟錯（不把讀不到當成沒有）。"""
    ls = git(repo, 'ls-tree', commit, path).stdout.decode().strip()
    if not ls:
        return None, None
    s = ls.split()[2]
    r = git(repo, 'cat-file', 'blob', s, check=False)
    if r.returncode != 0:
        raise ArchiveError(f'上游有 {path} 但內容不在本機（需先 sync 抓齊）', 4)
    return r.stdout, s


def append(path, header, row):
    new = not Path(path).is_file()
    with open(path, 'a', encoding='utf-8', newline='') as fh:
        if new:
            fh.write(header + '\n')
        csv.writer(fh, lineterminator='\n').writerow(row)


def ops(F, cmd, arg, code, note, now=None):
    Path(F).mkdir(parents=True, exist_ok=True)
    append(Path(F) / 'OPS_LOG.csv', 'utc,cmd,arg,exit_code,note', [utcnow(now), cmd, arg, code, note])


def count_rows(b, day):
    """日 K 格式檢查並回傳 (上市四碼普通股列數, 上櫃, 是否有 0050 列)。"""
    try:
        lines = b.decode('utf-8-sig').split('\n')
    except UnicodeDecodeError:
        raise ArchiveError('日 K 不是 UTF-8', 4)
    if lines[0].strip() != DAILY_COLS:
        raise ArchiveError('日 K 欄名不符', 4)
    n = dict(twse=0, tpex=0); has50 = False; body = 0
    for ln in lines[1:]:
        if not ln:
            continue
        f = ln.split(','); body += 1
        if len(f) != 17 or f[1] != day:
            raise ArchiveError(f'日 K 欄數不是 17 或檔內日期不是 {day}', 4)
        c = f[2]
        has50 = has50 or c == '0050'
        if len(c) == 4 and c.isdigit() and c[0] != '0' and f[4] in n:
            n[f[4]] += 1
    if not body:
        raise ArchiveError('日 K 沒有資料列', 4)
    return n['twse'], n['tpex'], has50


def write_pack(d, name, files, extra, prev, now, upstream, commit):
    """files＝[(相對路徑, bytes, source)]。寫檔＋MANIFEST.json，回傳 MANIFEST 的 sha256。目錄必須不存在。"""
    if d.exists():
        raise ArchiveError(f'已封存，不得重寫：{d}')
    tmp = d.with_name(d.name + '.tmp')
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir(parents=True)
    c_utc = fwd_revenue.iso(git(upstream, 'show', '-s', '--format=%cI', commit).stdout.decode().strip()) if upstream else None
    ent = []
    for rel, b, src in sorted(files):
        (tmp / rel).write_bytes(b)
        ent.append(dict(path=rel, sha256=sha_b(b), bytes=len(b), acquired_utc=now, source=src, source_commit=commit))
    man = dict(format=FORMAT, date=name, prev_manifest_sha256=prev, files=ent, upstream_commit=commit, upstream_commit_utc=c_utc, created_utc=now,
               generator_sha256={f: sha_f(HERE / f) for f in ('fwd_archive.py', 'fwd_events.py', 'fwd_revenue.py')}, **extra)
    mb = (json.dumps(man, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')
    (tmp / 'MANIFEST.json').write_bytes(mb)
    tmp.rename(d)
    return sha_b(mb), ent


def log_inputs(F, name, ent, msha, now):
    for e in ent:
        append(F / 'INPUT_LOG.csv', INPUT_COLS, [name, e['path'], e['sha256'], e['bytes'], e['acquired_utc'], e['source'], e['source_commit'] or '', msha])
    append(F / 'INPUT_LOG.csv', INPUT_COLS, [name, 'MANIFEST.json', msha, (F / 'inputs' / name / 'MANIFEST.json').stat().st_size, now, 'fwd_archive.py', '', msha])


def packs(F):
    """已封存的每日包名稱（遞增）。"""
    d = F / 'inputs'
    return sorted(p.name for p in d.iterdir() if p.is_dir() and p.name != '_init' and not p.name.endswith('.tmp')) if d.is_dir() else []


def cmd_init(a):
    F = Path(a.forward); now = utcnow(a.now)
    commit = git(a.upstream, 'rev-parse', a.commit).stdout.decode().strip()
    cal = [x for x in Path(a.calendar).read_text(encoding='utf-8').split('\n')[1:] if x]
    ls = git(a.upstream, 'ls-tree', commit, 'data/universe/daily/').stdout.decode().strip().split('\n')
    ent = sorted((l.split('\t')[1].rsplit('/', 1)[1], l.split()[2]) for l in ls if l.endswith('.csv') and l.split('\t')[1].rsplit('/', 1)[1][:4].isdigit())
    ent = [(n, s) for n, s in ent if n[:10] <= a.init_end]
    days = [n[:10] for n, _ in ent]
    if not days or days != [d for d in cal if days[0] <= d <= a.init_end]:
        raise ArchiveError('基準日 K 的日期與交易日曆不逐日相符')
    counts = ['date,twse,tpex']; last_close = None; last_day = None
    for n, s in ent[-20:]:
        b = git(a.upstream, 'cat-file', 'blob', s).stdout
        tw, tp, _ = count_rows(b, n[:10]); counts.append(f'{n[:10]},{tw},{tp}')
    for n, s in reversed(ent):                               # 0050 最後一個成交日的收盤（狀態用）
        c = fwd_events.e50_close(git(a.upstream, 'cat-file', 'blob', s).stdout, n[:10])
        if c is not None and c == c and c > 0:
            last_close, last_day = c, n[:10]; break
    e50 = [x for x in (Path(a.e50_dir) / 'etf_0050_tr.csv').read_text(encoding='utf-8').split('\n') if x]
    e50 = [e50[0]] + [x for x in e50[1:] if x[:10] <= a.init_end]
    cum = 1.0
    for r in csv.DictReader(io.StringIO((Path(a.e50_dir) / 'etf_0050_events.csv').read_text(encoding='utf-8'))):
        if r['date'] <= a.init_end:
            cum *= float(r['factor'])
    if e50[-1] != f'{last_day},{last_close * cum!r}':
        raise ArchiveError(f'0050 含息基準檔最後一列 {e50[-1]} 與「日 K 收盤 × 事件累乘倍數」{last_day},{last_close * cum!r} 不逐位元相同；不建基準包')
    state = dict(cum=cum, prev_close=last_close, last=last_day)
    tw = ['date,code,prev_close,ref_price,value,type']
    for f in sorted(Path(a.twt49u_dir).glob('*/*.csv.gz')):
        rows = [x for x in gzip.open(f, 'rb').read().decode('utf-8').split('\n') if x]
        if rows[0] != tw[0]:
            raise ArchiveError(f'TWT49U 月檔欄名不符：{f.name}')
        tw += [x for x in rows[1:] if x[:10] <= a.init_end]
    rd = [x for x in Path(a.reduce_csv).read_text(encoding='utf-8').split('\n') if x]
    rd = [rd[0]] + [x for x in rd[1:] if x[:10] <= a.init_end]
    txt = lambda rows: ('\n'.join(rows) + '\n').encode('utf-8')
    files = [('daily_blobs.csv', txt(['name,blob_sha'] + [f'{n},{s}' for n, s in ent]), 'upstream data/universe/daily'),
             ('daily_counts.csv', txt(counts), 'fwd_archive.py'), ('twt49u.csv', txt(tw), str(a.twt49u_dir)), ('reduce.csv', txt(rd), str(a.reduce_csv)),
             ('etf_0050_tr.csv', txt(e50), str(a.e50_dir)), ('e50_state.json', fwd_events.state_json(state).encode(), 'fwd_events.py'),
             ('deadline_exceptions.csv', (Path(a.deadline_dir) / 'deadline_exceptions.csv').read_bytes(), str(a.deadline_dir)),
             ('ins15_list.csv', (Path(a.deadline_dir) / 'ins15_list.csv').read_bytes(), str(a.deadline_dir)),
             ('taiex_twii.csv', Path(a.twii).read_bytes(), str(a.twii)), ('REV_BASE.csv', Path(a.rev_base).read_bytes(), str(a.rev_base)),
             ('calendar.csv', Path(a.calendar).read_bytes(), str(a.calendar))]
    msha, e = write_pack(F / 'inputs' / '_init', '_init', files, dict(init_end=a.init_end, synthetic=bool(a.synthetic), daily_days=len(ent), notes=[]), None, now, a.upstream, commit)
    log_inputs(F, '_init', e, msha, now)
    return f'init {a.init_end} {msha}'


def cmd_day(a):
    F = Path(a.forward); now = utcnow(a.now); D = a.date
    init = json.loads((F / 'inputs' / '_init' / 'MANIFEST.json').read_text(encoding='utf-8'))
    cal = [x for x in (F / 'inputs' / '_init' / 'calendar.csv').read_text(encoding='utf-8').split('\n')[1:] if x]
    have = packs(F)
    if D not in cal or D <= init['init_end']:
        raise ArchiveError(f'{D} 不是基準包之後的交易日')
    if (F / 'inputs' / D).exists() or (have and D <= have[-1]):
        raise ArchiveError(f'{D} 已封存或早於最後一個已封存日（只追加；首見定版不重收）')
    commit = git(a.upstream, 'rev-parse', a.commit or 'HEAD').stdout.decode().strip()
    notes = []
    cmin = COMPLETENESS_MIN
    if a.test_completeness_min is not None:                  # 只准合成資料（代號只有一百多檔，少兩檔就低於正式門檻）
        if init.get('synthetic') is not True:
            raise ArchiveError('完整度門檻只能在合成資料上改')
        cmin = float(a.test_completeness_min); notes.append(f'synthetic_completeness_min: {cmin}')
    b, s = blob(a.upstream, commit, f'data/universe/daily/{D}.csv')
    if b is None:
        raise ArchiveError(f'上游沒有 {D} 的日 K', 4)
    tw, tp, has50 = count_rows(b, D)
    hist = [x.split(',') for x in (F / 'inputs' / '_init' / 'daily_counts.csv').read_text().split('\n')[1:] if x]
    for d in have:
        c = json.loads((F / 'inputs' / d / 'MANIFEST.json').read_text(encoding='utf-8'))['completeness']
        hist.append([d, c['twse'], c['tpex']])
    hist = hist[-20:]
    if len(hist) < 20:
        raise ArchiveError('前 20 個已封存交易日的列數不足，無法算完整度')
    med = (statistics.median(int(x[1]) for x in hist), statistics.median(int(x[2]) for x in hist))
    comp = dict(twse=tw, tpex=tp, median20_twse=med[0], median20_tpex=med[1], ratio_twse=tw / med[0], ratio_tpex=tp / med[1], threshold=cmin,
                window_first=hist[0][0], window_last=hist[-1][0])
    if comp['ratio_twse'] < cmin or comp['ratio_tpex'] < cmin:
        raise ArchiveError(f'日 K 完整度不足（上市 {comp["ratio_twse"]:.4f}、上櫃 {comp["ratio_tpex"]:.4f}，門檻 {cmin}）：記缺', 4)
    if not has50:
        if not a.allow_no_0050:
            raise ArchiveError('日 K 沒有 0050 一列：記缺（確為官方公告停牌者，附公告出處以 --allow-no-0050 收件）', 4)
        notes.append(f'no_0050_row_allowed: {a.allow_no_0050}')
    files = [(f'daily_{D}.csv', b, f'upstream data/universe/daily/{D}.csv@{s}')]
    bx, sx = blob(a.upstream, commit, f'data/universe/exright/{D}.csv')
    bs, ss = blob(a.upstream, commit, f'data/universe/etfsplit/{D}.csv')
    br, sr = blob(a.upstream, commit, f'data/universe/reduce/{D}.csv')
    bp, sp = blob(a.upstream, commit, f'data/universe/parvalue/{D}.csv')
    twr = fwd_events.exright_rows(bx, D)
    if twr:
        files.append((f'twt49u_{D}.csv', (fwd_events.TW_HEADER + '\n' + ''.join(x + '\n' for x in twr)).encode(), f'upstream data/universe/exright/{D}.csv@{sx}'))
    rdr = fwd_events.reduce_rows(br, bp, D)
    if rdr:
        files.append((f'reduce_{D}.csv', (fwd_events.RD_HEADER + '\n' + ''.join(x + '\n' for x in rdr)).encode(), f'upstream reduce@{sr} parvalue@{sp}'))
    prev_dir = F / 'inputs' / (have[-1] if have else '_init')
    st = fwd_events.state_load((prev_dir / (f'e50_state_{have[-1]}.json' if have else 'e50_state.json')).read_text(encoding='utf-8'))
    ev = fwd_events.e50_events(bx, bs, D)
    row, st2, evrow = fwd_events.e50_step(st, D, fwd_events.e50_close(b, D), ev)
    if row:
        files.append((f'e50_row_{D}.csv', f'date,adj\n{row}\n'.encode(), 'fwd_events.e50_step'))
    else:
        notes.append('e50_no_trade')
    if evrow:
        files.append((f'e50_events_{D}.csv', (','.join(evrow) + '\n' + ','.join(str(v) for v in evrow.values()) + '\n').encode(), f'upstream exright@{sx} etfsplit@{ss}'))
    files.append((f'e50_state_{D}.json', fwd_events.state_json(st2).encode(), 'fwd_events.e50_step'))
    base_last = max(x[:7] for x in (F / 'inputs' / '_init' / 'REV_BASE.csv').read_text(encoding='utf-8').split('\n')[1:] if x)
    fwd_revenue.ingest(a.upstream, commit, F / 'revenue', base_last, now)     # 版本帳每日收件（更正值出現的當天就記下，不等到訊號日）
    pend = F / 'revenue' / 'pending'
    for m in sorted(pend.glob('rev_snap_*.meta.json')) if pend.is_dir() else []:
        meta = json.loads(m.read_text(encoding='utf-8'))
        if meta.get('signal_day') == D:
            snap = pend / f'rev_snap_{meta["month"]}.csv'
            files += [(snap.name, snap.read_bytes(), 'fwd_revenue.snapshot'), (m.name, m.read_bytes(), 'fwd_revenue.snapshot')]
        elif meta.get('signal_day', '') < D and not (F / 'inputs' / meta.get('signal_day', '') / f'rev_snap_{meta["month"]}.csv').is_file():
            raise ArchiveError(f'有訊號日 {meta.get("signal_day")} 的營收快照尚未隨該日封存')
    prev = sha_f(prev_dir / 'MANIFEST.json')
    msha, e = write_pack(F / 'inputs' / D, D, files, dict(completeness=comp, notes=notes), prev, now, a.upstream, commit)
    log_inputs(F, D, e, msha, now)
    return f'archived {D} {msha}'


def cmd_revsnap(a):
    """訊號日 22:10 的營收收件：ingest 後出快照，放 revenue/pending/，隔天隨訊號日的每日包封存。"""
    F = Path(a.forward); now = utcnow(a.now); led = F / 'revenue'
    base = F / 'inputs' / '_init' / 'REV_BASE.csv'
    base_last = max(x[:7] for x in base.read_text(encoding='utf-8').split('\n')[1:] if x)
    fwd_revenue.ingest(a.upstream, a.commit, led, base_last, now)
    cutoff = a.cutoff or f'{a.signal_day}T14:00:00Z'         # 訊號日台北 22:00
    meta = fwd_revenue.snapshot(led, base, a.month, cutoff, led / 'pending', a.receipt_deadline, 'A', now)
    mp = led / 'pending' / f'rev_snap_{a.month}.meta.json'
    meta['signal_day'] = a.signal_day
    mp.write_text(json.dumps(meta, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return f'rev_snapshot {a.month} {meta["batch_status"]}', (3 if meta['batch_status'] == 'short' else 0)


def walk(F, upto=None):
    """走訪雜湊鏈並核對每個檔。回傳 [(名稱, MANIFEST sha256)]。"""
    names = ['_init'] + [d for d in packs(F) if upto is None or d <= upto]
    chain = []; prev = None
    for n in names:
        d = F / 'inputs' / n; mb = (d / 'MANIFEST.json').read_bytes(); man = json.loads(mb)
        if man['format'] != FORMAT or man['date'] != n or man['prev_manifest_sha256'] != prev:
            raise ArchiveError(f'雜湊鏈斷在 {n}', 3)
        listed = {e['path']: e for e in man['files']}
        actual = {x.relative_to(d).as_posix() for x in d.rglob('*') if x.is_file()} - {'MANIFEST.json'}
        if set(listed) != actual:
            raise ArchiveError(f'{n} 目錄內容與 MANIFEST 不符', 3)
        for rel, e in listed.items():
            b = (d / rel).read_bytes()
            if sha_b(b) != e['sha256'] or len(b) != e['bytes']:
                raise ArchiveError(f'{n}/{rel} 的 sha256 與 MANIFEST 不符', 3)
        prev = sha_b(mb); chain.append((n, prev))
    return chain


def cmd_verify(a):
    F = Path(a.forward); chain = walk(F, a.upto)
    log = (F / 'INPUT_LOG.csv').read_text(encoding='utf-8').split('\n')
    keep = [log[0]] + [x for x in log[1:] if x and (x.split(',')[0] == '_init' or a.upto is None or x.split(',')[0] <= a.upto)]
    logged = {(x.split(',')[0], x.split(',')[1]): x.split(',')[2] for x in keep[1:]}
    for n, msha in chain:
        if logged.get((n, 'MANIFEST.json')) != msha:
            raise ArchiveError(f'INPUT_LOG 與 {n} 的 MANIFEST 不符', 3)
    out = dict(format='GOV07C-VERIFY-1', upto=chain[-1][0], n_packs=len(chain), head_manifest_sha256=chain[-1][1],
               chain_sha256=sha_b(''.join(f'{n} {s}\n' for n, s in chain).encode()), input_log_prefix_rows=len(keep) - 1,
               input_log_prefix_sha256=sha_b(('\n'.join(keep) + '\n').encode('utf-8')))
    return json.dumps(out, ensure_ascii=False, indent=1, sort_keys=True)


def cmd_seal(a):
    F = Path(a.forward); O = Path(a.outputs); now = utcnow(a.now)
    asm = json.loads(Path(a.assembly).read_text(encoding='utf-8')); env = json.loads((O / 'ENV.json').read_text(encoding='utf-8'))
    if asm['end'] != a.date or env['panel_last'] != a.date:
        raise ArchiveError('輸出或組裝紀錄的止日與 --date 不符')
    rows = (F / 'SEALED_LOG.csv').read_text(encoding='utf-8').split('\n')[1:] if (F / 'SEALED_LOG.csv').is_file() else []
    if any(x.split(',')[0] == a.date and x.split(',')[-1] == 'ok' for x in rows if x):
        raise ArchiveError(f'{a.date} 已有成功封存的輸出紀錄（同一止日不得擇一；重跑結果不同屬故障，另依程序處理）')
    append(F / 'SEALED_LOG.csv', SEALED_COLS, [a.date, sha_f(O / 'nav.csv'), sha_f(O / 'trades.csv'), sha_f(O / 'signals.json'), sha_f(O / 'l1.csv'),
                                               env['entry_sha256'], asm['manifest_chain_head'], sha_f(a.assembly), env['python'], now, 'ok'])
    return f'sealed {a.date}'


def cmd_sync(a):
    r = git(a.upstream, 'fetch', '--no-tags', '--prune', 'origin', check=False)
    if r.returncode != 0:
        raise ArchiveError('上游同步失敗（不重試）：' + r.stderr.decode('utf-8', 'replace')[:160], 5)
    return 'synced ' + git(a.upstream, 'rev-parse', 'FETCH_HEAD').stdout.decode().strip()


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('sync'); p.add_argument('--upstream', required=True); p.add_argument('--forward')
    p = sub.add_parser('init')
    for k in ('--forward', '--upstream', '--commit', '--init-end', '--calendar', '--twt49u-dir', '--reduce-csv', '--deadline-dir', '--e50-dir', '--twii', '--rev-base'):
        p.add_argument(k, required=True)
    p.add_argument('--synthetic', action='store_true'); p.add_argument('--now')
    p = sub.add_parser('day')
    for k in ('--forward', '--upstream', '--date'):
        p.add_argument(k, required=True)
    p.add_argument('--commit'); p.add_argument('--allow-no-0050'); p.add_argument('--now'); p.add_argument('--test-completeness-min')
    p = sub.add_parser('revsnap')
    for k in ('--forward', '--upstream', '--month', '--signal-day'):
        p.add_argument(k, required=True)
    p.add_argument('--commit'); p.add_argument('--cutoff'); p.add_argument('--receipt-deadline'); p.add_argument('--now')
    p = sub.add_parser('seal')
    for k in ('--forward', '--date', '--outputs', '--assembly'):
        p.add_argument(k, required=True)
    p.add_argument('--now')
    p = sub.add_parser('verify'); p.add_argument('--forward', required=True); p.add_argument('--upto')
    a = ap.parse_args()
    d = dict(a._get_kwargs())
    arg = d.get('date') or d.get('month') or d.get('init_end') or ''
    code = 0
    try:
        out = dict(sync=cmd_sync, init=cmd_init, day=cmd_day, revsnap=cmd_revsnap, seal=cmd_seal, verify=cmd_verify)[a.cmd](a)
        if isinstance(out, tuple):
            out, code = out
        print(out)
    except (ArchiveError, fwd_events.EventError, fwd_revenue.RevError) as e:
        code = e.code if isinstance(e, ArchiveError) else 2; out = f'error {a.cmd} {e}'
        print(out)
    if d.get('forward') and a.cmd != 'verify':
        ops(d['forward'], a.cmd, arg, code, out.split('\n')[0][:200], d.get('now'))
    sys.exit(code)


if __name__ == '__main__':
    main()
