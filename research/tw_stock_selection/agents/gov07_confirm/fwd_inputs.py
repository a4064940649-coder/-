#!/usr/bin/env python3
"""GOV07c 確認題　每日前推　輸入組裝工具。
把封存輸入組成回測引擎原本讀的格式，放在一個全新的工作目錄。接受兩種封存格式：
  GOV07C-ARCHIVE-1（正式；fwd_archive.py 產生）：<forward>/inputs/_init/ 與 inputs/<D>/，每包一個 MANIFEST.json，以 prev_manifest_sha256 串成雜湊鏈；
  GOV07C-PACK-P1（第一階段合成資料包；synth_gen.py 產生）：_init/ 與 days/<D>/，每包一個 MANIFEST.sha256，沒有鏈。
兩種格式包內的資料檔名與內容格式相同；差別只在清單與鏈。補列包（inputs/<D>.amend<n>/）本版尚不支援，遇到即拒絕。
組出的目錄：
  daily_repo/                         本地 git 倉庫（bare）；HEAD 樹 data/universe/daily/<D>.csv（引擎只會用 git ls-tree HEAD／cat-file 讀日 K）
  twt49u/twse-exright/<年>/<年-月>.csv.gz   除權息參考價事件（gzip mtime＝0，重產逐位元相同）
  twse_reduce_events.csv              減資／面額變更事件
  rev_deadline/deadline_exceptions.csv、ins15_list.csv
  etf_0050_tr.csv                     0050 含息序列（基準＋每日列，只在尾端加列）
  taiex_twii.csv                      加權指數（凍結檔，不延伸；D-193 ③）
  tw_revenue.csv                      月營收基準檔（或 --rev-single 指定的單一檔）
  rev_snap/rev_snap_<YYYY-MM>.csv     逐訊號月快照（每日包內有才有）
  calendar.csv、ASSEMBLY.json（各檔 sha256、git tree／commit sha、所用各包 MANIFEST 的 sha256）
用法：python3 -I -B fwd_inputs.py --pack <包> --end YYYY-MM-DD --work <全新目錄> [--rev-single <檔>] [--init-repo <git 倉庫>]
  只用日期 ≤ --end 的每日包；(init_end, end] 之間日曆上的每個交易日都必須有包，缺一天即停。
  --init-repo：基準包若以 _init/daily_blobs.csv（name,blob_sha）表示日 K，從這個倉庫以 git cat-file 讀出（只讀；--no-optional-locks）。
本程式不 import 引擎、不算任何數字；只搬檔、核對 sha256、建 git 物件。git 一律 GIT_NO_LAZY_FETCH=1、-c gc.auto=0、作者與時間寫固定值，
所以同一包輸入組出的 tree sha 與 commit sha 相同。"""
import sys, os, io, csv, gzip, json, hashlib, argparse, subprocess, shutil
from pathlib import Path

GIT_ENV = dict(GIT_NO_LAZY_FETCH='1', GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0',
               GIT_AUTHOR_NAME='gov07c', GIT_AUTHOR_EMAIL='gov07c@invalid', GIT_AUTHOR_DATE='2000-01-01T00:00:00 +0000',
               GIT_COMMITTER_NAME='gov07c', GIT_COMMITTER_EMAIL='gov07c@invalid', GIT_COMMITTER_DATE='2000-01-01T00:00:00 +0000',
               PATH=os.environ.get('PATH', '/usr/bin:/bin'), LC_ALL='C')
DAILY_COLS = 'key,date,stock_id,name,market,open,high,low,close,volume,amount,change,limit,shares,transactions,price_basis,last_price'


class AssemblyError(Exception):
    pass


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def sha256_file(p):
    return sha256_bytes(Path(p).read_bytes())


def git(repo, *args, stdin=None, lockfree=False):
    pre = ['--no-optional-locks'] if lockfree else []
    r = subprocess.run(['git', *pre, '-c', 'gc.auto=0', '-C', str(repo), *args], input=stdin, capture_output=True, env=GIT_ENV)
    if r.returncode != 0:
        raise AssemblyError(f'git {args[0]} 失敗：{r.stderr.decode("utf-8", "replace")[:300]}')
    return r.stdout


def check_manifest(d):
    """核對 d/MANIFEST.sha256（sha256sum 格式）：列出的檔都在且 sha 相符、目錄內沒有清單以外的檔。回傳 MANIFEST 本身的 sha256。"""
    mf = d / 'MANIFEST.sha256'
    if not mf.is_file():
        raise AssemblyError(f'缺 MANIFEST：{d}')
    listed = {}
    for line in mf.read_text(encoding='utf-8').splitlines():
        h, name = line.split('  ', 1); listed[name] = h
    actual = {x.relative_to(d).as_posix() for x in d.rglob('*') if x.is_file() and x.name != 'MANIFEST.sha256'}
    if set(listed) != actual:
        raise AssemblyError(f'MANIFEST 與目錄內容不符：{d}（多 {sorted(actual - set(listed))[:3]}、少 {sorted(set(listed) - actual)[:3]}）')
    for name, h in listed.items():
        if sha256_file(d / name) != h:
            raise AssemblyError(f'sha256 不符：{d / name}')
    return sha256_file(mf)


def check_manifest_json(d, name, prev):
    """核對 GOV07C-ARCHIVE-1 的 MANIFEST.json：格式、日期、鏈（prev_manifest_sha256）、列出的檔都在且 sha256 與位元組數相符、沒有清單以外的檔。
    回傳 (MANIFEST 的 sha256, MANIFEST 內容)。"""
    mf = d / 'MANIFEST.json'
    if not mf.is_file():
        raise AssemblyError(f'缺 MANIFEST：{d}')
    mb = mf.read_bytes(); man = json.loads(mb)
    if man.get('format') != 'GOV07C-ARCHIVE-1' or man.get('date') != name or man.get('prev_manifest_sha256') != prev:
        raise AssemblyError(f'雜湊鏈或格式不符：{d}')
    listed = {e['path']: e for e in man['files']}
    actual = {x.relative_to(d).as_posix() for x in d.rglob('*') if x.is_file() and x.name != 'MANIFEST.json'}
    if set(listed) != actual:
        raise AssemblyError(f'MANIFEST 與目錄內容不符：{d}（多 {sorted(actual - set(listed))[:3]}、少 {sorted(set(listed) - actual)[:3]}）')
    for rel, e in listed.items():
        b = (d / rel).read_bytes()
        if sha256_bytes(b) != e['sha256'] or len(b) != e['bytes']:
            raise AssemblyError(f'sha256 不符：{d / rel}')
    return sha256_bytes(mb), man


def check_daily(b, day, where, need_0050=False):
    """日 K 收件條件（第一階段只做格式面）：欄名相同、至少一列、每列日期都是檔名那一天（面板用檔內日期、創新板旗標用檔名，兩者必須一致）。
    need_0050（每日包）：必須有 0050 一列；「有列但無成交」是停牌、照收，「沒有這一列」是收件不符（MON 5.8）。"""
    try:
        lines = b.decode('utf-8').split('\n')
    except UnicodeDecodeError:
        raise AssemblyError(f'日 K 不是 UTF-8：{where}')
    if lines[0] != DAILY_COLS:
        raise AssemblyError(f'日 K 欄名不符：{where}')
    body = [ln for ln in lines[1:] if ln]
    if not body:
        raise AssemblyError(f'日 K 沒有資料列：{where}')
    for ln in body:
        f = ln.split(',')
        if len(f) != 17 or f[1] != day:
            raise AssemblyError(f'日 K 欄數不是 17 或檔內日期不是 {day}：{where}')
    if need_0050 and not any(ln.split(',', 3)[2] == '0050' for ln in body):
        raise AssemblyError(f'日 K 沒有 0050 一列：{where}')


def gz_bytes(b):
    buf = io.BytesIO()
    with gzip.GzipFile(filename='', mode='wb', fileobj=buf, compresslevel=9, mtime=0) as g:
        g.write(b)
    return buf.getvalue()


def concat_csv(parts, where):
    """多個同欄名 CSV（bytes）接成一個：第一個的欄名列＋各檔資料列，依給定順序（只在尾端加列）。"""
    hdr = None; out = []
    for name, b in parts:
        lines = [x for x in b.decode('utf-8').split('\n') if x]
        if hdr is None:
            hdr = lines[0]
        elif lines[0] != hdr:
            raise AssemblyError(f'{where}：欄名不一致（{name}）')
        out += lines[1:]
    return hdr, out


def assemble(pack, end, work, rev_single=None, init_repo=None):
    pack, work = Path(pack), Path(work)
    if work.exists():
        raise AssemblyError(f'工作目錄已存在：{work}')
    archive = (pack / 'inputs' / '_init' / 'MANIFEST.json').is_file()
    if archive:
        init = pack / 'inputs' / '_init'; droot = pack / 'inputs'
        h0, man0 = check_manifest_json(init, '_init', None)
        meta = dict(format='GOV07C-ARCHIVE-1', init_end=man0['init_end'], synthetic=man0.get('synthetic'))
        cal_file = init / 'calendar.csv'
        have = sorted(p.name for p in droot.iterdir() if p.is_dir() and p.name != '_init')
        odd = [n for n in have if len(n) != 10]
        if odd:
            raise AssemblyError(f'本版不支援補列包或未完成的暫存目錄：{odd[:3]}')
    else:
        meta = json.loads((pack / 'PACK.json').read_text(encoding='utf-8'))
        if meta.get('format') != 'GOV07C-PACK-P1':
            raise AssemblyError('未知的包格式')
        init = pack / '_init'; droot = pack / 'days'; cal_file = pack / 'calendar.csv'
        have = sorted(p.name for p in droot.iterdir() if p.is_dir()) if droot.is_dir() else []
    cal = [x for x in cal_file.read_text(encoding='utf-8').split('\n')[1:] if x]
    init_end = meta['init_end']
    if end not in cal:
        raise AssemblyError(f'止日 {end} 不在交易日曆內')
    need = [d for d in cal if init_end < d <= end]
    miss = [d for d in need if d not in have]
    if miss:
        raise AssemblyError(f'缺每日包：{miss[:5]}（共 {len(miss)} 日）')
    if archive:
        chain = [('_init', h0)]
        for d in [x for x in have if x <= end]:              # 鏈上每一包都核對（含日曆以外者會在此被拒：鏈不得跳過已存在的包）
            if d not in need:
                raise AssemblyError(f'每日包 {d} 不是基準包之後的交易日')
            chain.append((d, check_manifest_json(droot / d, d, chain[-1][1])[0]))
    else:
        chain = [('_init', check_manifest(init))] + [(d, check_manifest(droot / d)) for d in need]
    work.mkdir(parents=True)

    # ---- 日 K：本地 git 倉庫
    blobs = work / '_blobs'; blobs.mkdir()
    names = []
    if (init / 'daily_blobs.csv').is_file():
        if init_repo is None:
            raise AssemblyError('基準包以 blob 清單表示日 K，須給 --init-repo')
        for r in csv.DictReader(io.StringIO((init / 'daily_blobs.csv').read_text(encoding='utf-8'))):
            if r['name'][:10] > end:
                continue
            b = git(init_repo, 'cat-file', 'blob', r['blob_sha'], lockfree=True)
            if hashlib.sha1(b'blob %d\0' % len(b) + b).hexdigest() != r['blob_sha']:
                raise AssemblyError(f'blob sha 不符：{r["name"]}')
            check_daily(b, r['name'][:10], r['name'])
            (blobs / r['name']).write_bytes(b); names.append(r['name'])
    else:
        for f in sorted((init / 'daily').glob('*.csv')):
            if f.name[:10] > end:
                continue
            b = f.read_bytes(); check_daily(b, f.name[:10], f)
            (blobs / f.name).write_bytes(b); names.append(f.name)
    for d in need:
        f = droot / d / f'daily_{d}.csv'
        if not f.is_file():
            raise AssemblyError(f'每日包缺日 K：{d}')
        b = f.read_bytes(); check_daily(b, d, f, need_0050=True)
        (blobs / f'{d}.csv').write_bytes(b); names.append(f'{d}.csv')
    names = sorted(names)
    if [n[:10] for n in names] != [d for d in cal if names and names[0][:10] <= d <= end]:
        raise AssemblyError('日 K 檔的日期與交易日曆不符（中間缺日或多出非交易日）')
    if len(set(names)) != len(names):
        raise AssemblyError('日 K 檔名重複')
    repo = work / 'daily_repo'
    subprocess.run(['git', '-c', 'gc.auto=0', 'init', '-q', '--bare', '--initial-branch=main', str(repo)], check=True, env=GIT_ENV, capture_output=True)
    shas = git(repo, 'hash-object', '-w', '--stdin-paths', stdin=''.join(f'{blobs / n}\n' for n in names).encode()).decode().split()
    if len(shas) != len(names):
        raise AssemblyError('hash-object 回傳筆數不符')
    t = git(repo, 'mktree', stdin=''.join(f'100644 blob {s}\t{n}\n' for s, n in zip(shas, names)).encode()).decode().strip()
    for sub in ('daily', 'universe', 'data'):
        t = git(repo, 'mktree', stdin=f'040000 tree {t}\t{sub}\n'.encode()).decode().strip()
    commit = git(repo, 'commit-tree', t, '-m', 'gov07c assembled daily').decode().strip()
    git(repo, 'update-ref', 'refs/heads/main', commit)
    shutil.rmtree(blobs)
    daily_ls = sha256_bytes(git(repo, 'ls-tree', 'HEAD', 'data/universe/daily/'))   # 進入點以同一指令的輸出核對（組裝後倉庫不得被改）

    # ---- 事件、0050、加權指數、名單、營收
    out = {}

    def put(rel, b):
        p = work / rel; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b); out[rel] = sha256_bytes(b)

    def day_parts(prefix):
        return [(f'{d}/{prefix}_{d}.csv', (droot / d / f'{prefix}_{d}.csv').read_bytes()) for d in need
                if (droot / d / f'{prefix}_{d}.csv').is_file()]

    def events(base_name, prefix):
        """基準包的列：事件日晚於止日者略過（止日可以早於基準包止日；引擎本來就只用面板內的日期）。
        每日包的列：事件日必須等於該包的日期，否則報錯。回傳 (欄名, 列)。"""
        hdr, rows = concat_csv([(f'_init/{base_name}', (init / base_name).read_bytes())], prefix)
        rows = [r for r in rows if r[:10] <= end]
        for name, b in day_parts(prefix):
            h2, r2 = concat_csv([(name, b)], prefix)
            if h2 != hdr or any(r[:10] != name[:10] for r in r2):
                raise AssemblyError(f'{prefix}：每日包的欄名不符或事件日不是該包日期（{name}）')
            rows += r2
        return hdr, rows

    hdr, rows = events('twt49u.csv', 'twt49u')
    bym = {}
    for r in rows:
        bym.setdefault(r[:7], []).append(r)
    for ym in sorted(bym):
        put(f'twt49u/twse-exright/{ym[:4]}/{ym}.csv.gz', gz_bytes((hdr + '\n' + '\n'.join(bym[ym]) + '\n').encode()))
    if not bym:                                                  # 引擎對空目錄會報錯；放一個只有欄名的檔
        put(f'twt49u/twse-exright/{end[:4]}/{end[:7]}.csv.gz', gz_bytes((hdr + '\n').encode()))
    hdr, rows = events('reduce.csv', 'reduce')
    put('twse_reduce_events.csv', (hdr + '\n' + ''.join(r + '\n' for r in rows)).encode())
    hdr, rows = events('etf_0050_tr.csv', 'e50_row')
    dates = [r.split(',')[0] for r in rows]
    if dates != sorted(set(dates)):
        raise AssemblyError('0050 含息序列日期未遞增或重複')
    put('etf_0050_tr.csv', (hdr + '\n' + ''.join(r + '\n' for r in rows)).encode())
    put('taiex_twii.csv', (init / 'taiex_twii.csv').read_bytes())
    put('rev_deadline/deadline_exceptions.csv', (init / 'deadline_exceptions.csv').read_bytes())
    put('rev_deadline/ins15_list.csv', (init / 'ins15_list.csv').read_bytes())
    put('tw_revenue.csv', Path(rev_single).read_bytes() if rev_single else (init / 'REV_BASE.csv').read_bytes())
    snaps = []
    for d in need:
        for f in sorted((droot / d).glob('rev_snap_*.csv')):
            if any(x['month'] == f.name[9:16] for x in snaps):
                raise AssemblyError(f'同一營收月的快照出現在兩個每日包：{f.name[9:16]}')
            put(f'rev_snap/{f.name}', f.read_bytes()); snaps.append(dict(month=f.name[9:16], pack_day=d))
    put('calendar.csv', cal_file.read_bytes())
    info = dict(format='GOV07C-ASSEMBLY-P1', pack_format=meta['format'], synthetic=bool(meta.get('synthetic')), end=end, init_end=init_end,
                n_daily_files=len(names), daily_first=names[0][:10], daily_last=names[-1][:10], git_tree=t, git_commit=commit, daily_ls_sha256=daily_ls,
                manifest_chain_head=chain[-1][1], manifest_chain_sha256=sha256_bytes(''.join(f'{a} {b}\n' for a, b in chain).encode()),
                n_packs=len(chain), chain=[list(x) for x in chain], rev_single=bool(rev_single), rev_single_source=(dict(path=str(Path(rev_single).resolve()), sha256=sha256_file(rev_single)) if rev_single else None), rev_snapshots=snaps, files=dict(sorted(out.items())),
                assembler_sha256=sha256_file(__file__))
    (work / 'ASSEMBLY.json').write_text(json.dumps(info, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return info


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--pack', required=True); ap.add_argument('--end', required=True); ap.add_argument('--work', required=True)
    ap.add_argument('--rev-single'); ap.add_argument('--init-repo')
    a = ap.parse_args()
    try:
        info = assemble(a.pack, a.end, a.work, a.rev_single, a.init_repo)
    except AssemblyError as e:
        print('error assemble', e); sys.exit(2)
    print('assembled', info['end'], info['git_tree'])


if __name__ == '__main__':
    main()
