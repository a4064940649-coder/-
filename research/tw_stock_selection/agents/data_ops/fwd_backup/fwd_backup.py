#!/usr/bin/env python3
"""確認題封存原檔的私人備份工具（D-449 ②；資料組）。只讀寫本機、不連網；上傳與取回由執行者用網站工具做。

  pack     --root 名=資料夾 [--root …] --store S --name 2027-01-29      把「上次備份以後新增或變長的檔」打成一包
  restore  --bundles 資料夾 --log BACKUP_LOG.csv --out 空資料夾          由各包還原，逐檔核 sha256
           [--from-dir 月包還原出的資料夾 --after 該月最後一個日包名]       先還原月包，再接月底之後的日包（少取很多檔）
  compare  --root 名=資料夾 [--root …] --restored 資料夾                 還原結果與原檔逐檔比對
  pushlist --forward F --path-ok 前綴 [--path-ok …]                      列出可推公開倉庫的檔；內容若有前綴以外的本機路徑、信箱或疑似金鑰就停
           [--hold 檔名 …]                                              只跳過指名的檔並印出它的 sha256（須先有總監決策列）

月包＝每月底緊接著當天日包，用同一組 --root、另一個 --store 再跑一次 pack。
S（本機工作資料夾，放在倉庫外）：bundles/<名>.pNN.json、BACKUP_LOG.csv（每片一列：可公開，只有名稱、大小、雜湊）。
包＝tar.xz 切片後轉 base64 的 JSON。每片 sha256 記在 BACKUP_LOG；每包記前一包的雜湊，缺一包就停。
與已備份的同類檔（前一日紀錄檔、版本帳、每日輸出、營收快照）多數行相同時，只存不同的行，還原後仍核全檔 sha256。
結束碼：0 成功；2 用法或資料不符；3 雜湊不符。"""
import argparse, base64, csv, hashlib, io, json, lzma, re, shutil, sys, tarfile
from pathlib import Path

FMT = 'GOV07C-BACKUP-1'
COLS = ['bundle', 'part', 'n_parts', 'file', 'bytes', 'sha256', 'tar_sha256', 'prev_tar_sha256', 'n_files', 'raw_bytes']
PART = 1_800_000                                             # 每片壓縮後位元組（base64 後約 2.4 MB）
NAME = re.compile(r'[A-Za-z0-9_.-]+\Z')
sha = lambda b: hashlib.sha256(b).hexdigest()
norm = lambda p: re.sub(r'\d{4}-\d{2}(-\d{2})?', '<D>', p)
REVB = 'forward/inputs/_init/REV_BASE.csv'
LOGS = ('INPUT_LOG SEALED_LOG OPS_LOG CLOSURE_LIST AMEND_LOG AMEND_PENDING_LOG AMEND_REPLAY_LOG COMPARE_LOG DEADLINE_LOG RULEUPD_LOG '
        'RULEUPD_REPLAY_LOG RULECHECK_LOG PREFIX_LOG JUDGE_LOG').split()
ALLOW = [re.compile(x) for x in (r'inputs/[^/]+/MANIFEST\.json\Z', r'receipts/[^/]+\.json\Z', r'(%s)\.csv\Z' % '|'.join(LOGS),
                                 r'revenue/(REV_INGEST_LOG|REV_BATCH_LOG)\.csv\Z', r'(held|amend_pending)/[^/]+\.json\Z')]


class Stop(Exception):
    def __init__(self, msg, code=2):
        super().__init__(msg); self.code = code


def roots(xs):
    out = {}
    for x in xs:
        n, _, d = x.partition('=')
        if not NAME.match(n) or not Path(d).is_dir() or n in out:
            raise Stop(f'--root 寫法或資料夾不對：{x}')
        out[n] = Path(d)
    return out


def scan(rs):
    for n, d in sorted(rs.items()):
        for p in sorted(d.rglob('*')):
            if p.is_symlink():
                raise Stop(f'不收連結檔：{p}')
            if p.is_file():
                yield f'{n}/{p.relative_to(d).as_posix()}', p


def delta(old, new):
    """new 用 old 的位元組區段＋新內容拼成：回傳 (ops, 新內容)。ops＝[起點, 長度]（取自 old）或 [-1, 長度]（依序取自新內容）。"""
    L = old.splitlines(keepends=True); off = [0]
    for x in L:
        off.append(off[-1] + len(x))
    pos = {}
    for i, x in enumerate(L):
        pos.setdefault(x, i)
    ops, lit, k = [], [], 0
    for x in new.splitlines(keepends=True):
        i = k if k < len(L) and L[k] == x else pos.get(x)
        if i is None:
            lit.append(x); o = [-1, len(x)]
        else:
            o = [off[i], len(x)]; k = i + 1
        if ops and (ops[-1][0] == o[0] == -1 or (o[0] >= 0 and ops[-1][0] >= 0 and sum(ops[-1]) == o[0])):
            ops[-1][1] += o[1]
        else:
            ops.append(o)
    return ops, b''.join(lit)


def apply(old, ops, lit):
    out, k = [], 0
    for s, n in ops:
        if s < 0:
            out.append(lit[k:k + n]); k += n
        else:
            out.append(old[s:s + n])
    return b''.join(out)


def read_log(f):
    if not f.is_file():
        return []
    with open(f, encoding='utf-8', newline='') as h:
        r = csv.DictReader(h)
        if r.fieldnames != COLS:
            raise Stop(f'{f} 欄名不對')
        return list(r)


def bundles(log):
    """依序回傳 [(名, [列…])]，核片數齊與前後相連。"""
    out = []
    for r in log:
        if not out or out[-1][0] != r['bundle']:
            out.append((r['bundle'], []))
        out[-1][1].append(r)
    prev = ''
    for n, rows in out:
        if [int(r['part']) for r in rows] != list(range(1, int(rows[0]['n_parts']) + 1)) or any(r['prev_tar_sha256'] != prev for r in rows):
            raise Stop(f'BACKUP_LOG 的 {n} 不連續', 3)
        prev = rows[0]['tar_sha256']
    if len({n for n, _ in out}) != len(out):
        raise Stop('BACKUP_LOG 有同名的包', 3)
    return out


def extract(text, want):
    """取回的檔可能外面包著工具加的說明；找出本工具的那一段 JSON，並核整片 sha256。"""
    i = text.find('{"format":"%s"' % FMT)
    if i < 0:
        raise Stop('檔內沒有備份片')
    obj, end = json.JSONDecoder().raw_decode(text[i:])
    if sha(text[i:i + end].encode()) != want:
        raise Stop('片的 sha256 不符', 3)
    return obj


def load(bdir, log, after=None):
    """逐包讀出：yield (名, index, {成員: bytes})。檔名不必相同，認雜湊。"""
    pool, want = {}, {r['sha256'] for r in log}              # 片的雜湊 → 檔（只記位置，不留內容）
    for p in sorted(Path(bdir).rglob('*')):
        if p.is_file():
            t = p.read_bytes().decode('utf-8', 'replace')
            for w in want - set(pool):
                try:
                    extract(t, w); pool[w] = p; break
                except (Stop, ValueError):
                    pass
    bs = bundles(log)
    if after:
        k = [n for n, _ in bs].index(after) if after in {n for n, _ in bs} else None
        if k is None:
            raise Stop(f'BACKUP_LOG 沒有 {after}')
        bs = bs[k + 1:]
    for n, rows in bs:
        raw = b''
        for r in rows:
            if r['sha256'] not in pool:
                raise Stop(f'缺 {r["file"]}（或內容不符）', 3)
            raw += base64.b64decode(extract(pool[r['sha256']].read_bytes().decode('utf-8', 'replace'), r['sha256'])['data'], validate=True)
        if sha(raw) != rows[0]['tar_sha256']:
            raise Stop(f'{n} 整包 sha256 不符', 3)
        with tarfile.open(fileobj=io.BytesIO(lzma.decompress(raw))) as t:
            mem = {m.name: t.extractfile(m).read() for m in t.getmembers()}
        yield n, json.loads(mem.pop('INDEX.json')), mem


def cmd_pack(a):
    S = Path(a.store); (S / 'bundles').mkdir(parents=True, exist_ok=True); lf = S / 'BACKUP_LOG.csv'
    log = read_log(lf); bs = bundles(log)
    if not NAME.match(a.name) or a.name in {n for n, _ in bs}:
        raise Stop(f'包名不可用或已存在：{a.name}')
    have, last = {}, {}                                       # path → 索引列；同類檔最近一份 → path
    stf = S / 'STATE.json'
    if stf.is_file():
        st = json.loads(stf.read_text(encoding='utf-8'))
        if st['head'] != (bs[-1][1][0]['tar_sha256'] if bs else ''):
            raise Stop('STATE.json 與 BACKUP_LOG 不是同一版', 3)
        have = st['files']; last = st['last']
    elif bs:
        raise Stop('沒有 STATE.json：先用 restore 還原，再把它產生的 STATE.json 放回 S')
    idx, blobs, seen, size = [], [], {}, 0; by_sha = {v['sha256']: k for k, v in have.items()}; files = dict(scan(roots(a.root)))
    for path, p in files.items():
        b = p.read_bytes(); h = sha(b); old = have.get(path)
        if old and old['sha256'] == h:
            continue
        if old and not (len(b) > old['bytes'] and sha(b[:old['bytes']]) == old['sha256']) and not a.allow_rewrite:
            raise Stop(f'已備份的檔被改寫（不是只加長）：{path}；停下報總監', 3)
        e = dict(path=path, sha256=h, bytes=len(b), base=None, base_sha256=None, ops=None, member=None); d = b
        if old:                                               # 只加長：前段就是舊版
            e.update(base=path, base_sha256=old['sha256'], ops=[[0, old['bytes']], [-1, len(b) - old['bytes']]]); d = b[old['bytes']:]
        else:
            same = by_sha.get(h) or last.get(norm(path)) or (last.get(REVB) if '/rev_snap_' in path else None)
            q = files.get(same)
            if q and b:
                ob = q.read_bytes()
                if sha(ob) == have[same]['sha256']:           # 本機的舊檔仍是備份過的那一版，才拿來比
                    ops, lit = delta(ob, b)
                    if len(lit) + 16 * len(ops) < len(b) // 2:
                        assert apply(ob, ops, lit) == b
                        e.update(base=same, base_sha256=have[same]['sha256'], ops=ops); d = lit
        k = sha(d); size += len(d)
        if k not in seen:
            seen[k] = f'd/{len(seen):05d}'; blobs.append((seen[k], d))
        e['member'] = seen[k]; idx.append(e)
    missing = sorted(set(have) - set(files))
    if missing and not a.allow_missing:
        raise Stop(f'{len(missing)} 個備份過的檔不在本機（例：{missing[0]}）；先還原')
    if not idx:
        return '沒有新檔，不打包'
    prev = bs[-1][1][0]['tar_sha256'] if bs else ''
    blobs.insert(0, ('INDEX.json', json.dumps(dict(format=FMT, bundle=a.name, prev_tar_sha256=prev, files=idx), ensure_ascii=False, sort_keys=True).encode()))
    bio = io.BytesIO()
    with tarfile.open(fileobj=bio, mode='w', format=tarfile.USTAR_FORMAT) as t:
        for n, d in blobs:
            m = tarfile.TarInfo(n); m.size = len(d); t.addfile(m, io.BytesIO(d))
    raw = lzma.compress(bio.getvalue(), preset=9); k = -(-len(raw) // -(-len(raw) // PART)); parts = [raw[i:i + k] for i in range(0, len(raw), k)]; rows = []
    for i, x in enumerate(parts, 1):
        t = json.dumps(dict(format=FMT, bundle=a.name, part=i, n_parts=len(parts), tar_sha256=sha(raw), data=base64.b64encode(x).decode()), separators=(',', ':')).encode()
        fn = f'{a.name}.p{i:02d}.json'; (S / 'bundles' / fn).write_bytes(t)
        rows.append([a.name, i, len(parts), fn, len(t), sha(t), sha(raw), prev, len(idx), size])
    new = not lf.is_file()
    with open(lf, 'a', encoding='utf-8', newline='') as h:
        w = csv.writer(h, lineterminator='\n')
        if new:
            w.writerow(COLS)
        w.writerows(rows)
    for e in idx:
        have[e['path']] = dict(sha256=e['sha256'], bytes=e['bytes']); last[norm(e['path'])] = e['path']
    stf.write_text(json.dumps(dict(head=sha(raw), files=have, last=last), ensure_ascii=False, sort_keys=True), encoding='utf-8')
    return f'{a.name}：{len(idx)} 檔、新增原始 {rows[0][-1]:,} 位元組 → {len(parts)} 片、共 {sum(r[4] for r in rows):,} 位元組'


def cmd_restore(a):
    O = Path(a.out); log = read_log(Path(a.log))
    if not log:
        raise Stop('BACKUP_LOG 是空的或不存在')
    if O.exists() and any(O.iterdir()):
        raise Stop('--out 必須是空資料夾')
    have, last, head = {}, {}, ''
    if bool(a.from_dir) != bool(a.after):
        raise Stop('--from-dir 與 --after 要一起給')
    W = O / 'files.partial'; N = O / 'stage'                  # 一檔寫一檔；全部核過才改名為 files，中途停下不會留下看似完成的結果

    def put(root, k, b):
        q = root / k; q.parent.mkdir(parents=True, exist_ok=True); q.write_bytes(b)
    W.mkdir(parents=True)
    if a.from_dir:
        st = json.loads((Path(a.from_dir) / 'STATE.json').read_text(encoding='utf-8')); have, last = st['files'], st['last']
        for k, v in have.items():
            b = (Path(a.from_dir) / 'files' / k).read_bytes()
            if sha(b) != v['sha256']:
                raise Stop('--from-dir 的檔與它的 STATE.json 不符', 3)
            put(W, k, b)
        head = next((r['tar_sha256'] for r in log if r['bundle'] == a.after), '')
    for n, ix, mem in load(a.bundles, log, a.after):
        if ix['prev_tar_sha256'] != head or ix['bundle'] != n:
            raise Stop(f'{n} 沒有接在前一包後面', 3)
        for e in ix['files']:                                 # 前段一律取自上一包為止的版本，所以本包先放 stage
            if '..' in Path(e['path']).parts or e['path'].startswith('/'):
                raise Stop(f'路徑不合法：{e["path"]}')
            b = mem[e['member']]
            if e['base']:
                q = W / e['base']; o = q.read_bytes() if e['base'] in have and q.is_file() else b''
                if sha(o) != e['base_sha256']:
                    raise Stop(f'{e["path"]} 的前段版本不對', 3)
                b = apply(o, e['ops'], b)
            if len(b) != e['bytes'] or sha(b) != e['sha256']:
                raise Stop(f'{e["path"]} 還原後 sha256 不符', 3)
            put(N, e['path'], b)
        for e in ix['files']:
            q = W / e['path']; q.parent.mkdir(parents=True, exist_ok=True); (N / e['path']).replace(q)
            have[e['path']] = dict(sha256=e['sha256'], bytes=e['bytes']); last[norm(e['path'])] = e['path']
        head = next(r['tar_sha256'] for r in log if r['bundle'] == n)
    shutil.rmtree(N, ignore_errors=True); W.rename(O / 'files')
    (O / 'STATE.json').write_text(json.dumps(dict(head=head, files=have, last=last), ensure_ascii=False, sort_keys=True), encoding='utf-8')
    return f'還原 {len(have)} 檔、{sum(v["bytes"] for v in have.values()):,} 位元組，sha256 全部相符'


def cmd_compare(a):
    A = {k: sha(p.read_bytes()) for k, p in scan(roots(a.root))}
    R = Path(a.restored) / 'files'; B = {p.relative_to(R).as_posix(): sha(p.read_bytes()) for p in R.rglob('*') if p.is_file()}
    bad = sorted(k for k in set(A) | set(B) if A.get(k) != B.get(k))
    if bad:
        raise Stop(f'{len(bad)} 檔不同，例：{bad[:3]}', 3)
    return f'{len(A)} 檔逐檔相同'


URL = re.compile(r'https?://[A-Za-z0-9._~:/?#@!$&()*+=%\[\]-]+')
ROOTS = r'/(?:home|root|tmp|Users|mnt|media|opt|srv|var|data|workspaces?)/|~/'
ABS = re.compile('(?:%s)[^\\s"\',;:，。；：、（）「」]*' % ROOTS)
SECRET = re.compile(r'[\w.+-]+@[\w-]+\.[A-Za-z]{2,}|(?:gh[pousr]_|github_pat_|sk-|AKIA|xox[bp]-)[\w-]{8,}|-----BEGIN ')


def leaks(text, ok):
    """回傳內容中不該公開的字樣：不在 ok 前綴內（或含 ..）的本機路徑、信箱、疑似金鑰。先去掉 http(s) 網址；路徑不看前一個字是什麼。"""
    bad = []
    for m in ABS.finditer(URL.sub(' ', text)):
        x = m.group(0); p = next((p for p in ok if re.match(re.escape(p) + r'(?![\w.-])', x)), None)
        if p is None or '/../' in x + '/' or re.search(r'/(?:home|root|Users)/|~/', x[len(p):]):
            bad.append(x)
    return bad + [m.group(0) for m in SECRET.finditer(text)]


def cmd_pushlist(a):
    pre = [p.rstrip('/') for p in a.path_ok]
    if any(not re.fullmatch(r'/(?:[A-Za-z0-9_.-]+/)+[A-Za-z0-9_.-]+', p) for p in pre):
        raise Stop('--path-ok 須是至少兩層的絕對路徑')
    F = Path(a.forward); fs = [p.relative_to(F).as_posix() for p in sorted(F.rglob('*')) if p.is_file()]
    ok = [f for f in fs if any(r.match(f) for r in ALLOW)]
    if set(a.hold) - set(ok):
        raise Stop(f'--hold 的檔不在可推名單內：{sorted(set(a.hold) - set(ok))}')
    for f in sorted(set(a.hold)):                             # 使用前要有總監決策列；雜湊交 MON 記進收件檔
        print(f'停推 {f} sha256 {sha((F / f).read_bytes())}', file=sys.stderr)
    ok = [f for f in ok if f not in a.hold]
    hit = [(f, x) for f in ok for x in leaks((F / f).read_text(encoding='utf-8'), pre)]
    if hit:                                                   # 只印檔名與筆數，不印內容（畫面紀錄也可能被轉貼）
        raise Stop(f'{len({f for f, _ in hit})} 個檔含不准公開的路徑或字樣，全部不推：{sorted({f for f, _ in hit})[:5]}', 3)
    print(f'可推 {len(ok)} 檔、不推 {len(fs) - len(ok)} 檔', file=sys.stderr)
    return '\n'.join(ok)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); s = ap.add_subparsers(dest='c', required=True)
    p = s.add_parser('pack'); p.add_argument('--root', action='append', required=True); p.add_argument('--store', required=True); p.add_argument('--name', required=True)
    p.add_argument('--allow-rewrite', action='store_true'); p.add_argument('--allow-missing', action='store_true')
    p = s.add_parser('restore'); p.add_argument('--bundles', required=True); p.add_argument('--log', required=True); p.add_argument('--out', required=True); p.add_argument('--from-dir'); p.add_argument('--after')
    p = s.add_parser('compare'); p.add_argument('--root', action='append', required=True); p.add_argument('--restored', required=True)
    p = s.add_parser('pushlist'); p.add_argument('--forward', required=True); p.add_argument('--path-ok', action='append', default=[]); p.add_argument('--hold', action='append', default=[])
    a = ap.parse_args(argv)
    try:
        print(globals()['cmd_' + a.c](a)); return 0
    except Stop as e:
        print(f'停：{e}', file=sys.stderr); return e.code


if __name__ == '__main__':
    sys.exit(main())
