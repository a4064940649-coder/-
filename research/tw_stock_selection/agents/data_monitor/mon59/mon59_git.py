#!/usr/bin/env python3
"""MON-59 任務 2（F1／F2／F5／F7 與新攻擊）：以 scratchpad 暫存 git repo 對 v7 的 tsd 定案核對、放行三條件、F5 時間規則與 F7 時序做對抗測試。
不用 test_v7 的任何腳本；直接呼叫 fwdv7lib 的 make_tsd_snapshot／verify_snapshot_git／check_records／set_operator（＝register／acceptance／gate 用的同一函式）。
每個暫存 commit 以 GIT_COMMITTER_DATE 模擬實際時間（台北收盤後）。
python3 -I -B -W ignore mon59_git.py [群組…] → git_results.csv（stdout 另存 git_stdout.txt）。群組：A C B E G P（預設全部）。"""
import csv, importlib.util, os, resource, shutil, subprocess, sys, time, zlib
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon59_git')
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
RES = []
T0 = time.time()
GENV0 = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
GENV0.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_AUTHOR_NAME='routine', GIT_AUTHOR_EMAIL='r@x', GIT_COMMITTER_NAME='routine',
             GIT_COMMITTER_EMAIL='r@x')
GROUPS = set(sys.argv[1:]) or set('ACBEGP')


def rec(i, what, expect, got, defect, detail=''):
    RES.append(dict(id=i, scenario=what, expect=expect, observed=got, defect=defect if isinstance(defect, str) else ('Y' if defect else ''),
                    detail=str(detail).replace('\n', ' ')[:1500]))
    print(f"[{'★' + (defect if isinstance(defect, str) else '缺陷') if defect else '通過'}] {i} {what} → {got}；{str(detail)[:400]} ({time.time() - T0:.0f}s)", flush=True)


CLOCK = [pd.Timestamp('2026-10-23 14:00', tz='UTC')]


def g(repo, *a, ok=True, when=None, who=None):
    env = dict(GENV0)
    t = when if when is not None else CLOCK[0]
    env['GIT_COMMITTER_DATE'] = env['GIT_AUTHOR_DATE'] = f'{int(t.timestamp())} +0000'
    if who:
        env.update(GIT_AUTHOR_NAME=who, GIT_COMMITTER_NAME=who)
    p = subprocess.run(['/usr/bin/git', '-C', str(repo), *a], capture_output=True, text=True, env=env)
    if ok and p.returncode != 0:
        raise RuntimeError(f'git {a}: {p.stderr}')
    return p.stdout.strip()


def tick(sec=60):
    CLOCK[0] = CLOCK[0] + pd.Timedelta(seconds=sec)


def at_day(d, hh=14, mm=0):
    """台北 22:00＝UTC 14:00（收盤後）。時鐘只往前。"""
    t = pd.Timestamp(d).tz_localize('UTC') + pd.Timedelta(hours=hh, minutes=mm)
    CLOCK[0] = max(CLOCK[0] + pd.Timedelta(seconds=30), t)


NCODE = int(os.environ.get('MON59_NCODE', '306'))
CODES = ['0050'] + [f'S{i:04d}' for i in range(NCODE - 1)]


def base_val(d, c):
    return 50.0 + (zlib.crc32(f'{d}|{c}'.encode()) % 1000) / 100.0


def frame(days, over=None, codes=None):
    codes = codes or CODES
    n = len(codes)
    parts = []
    for d in days:
        ds = pd.Timestamp(d).strftime('%Y-%m-%d')
        cl = np.array([base_val(ds, c) for c in codes])
        for (dd, c), v in (over or {}).items():
            if dd == ds and c in codes:
                cl[codes.index(c)] = v
        parts.append(pd.DataFrame(dict(date=[ds] * n, code=codes, market=['twse'] * n, open=cl, high=cl, low=cl, close=cl, change=0.0, volume=1000.0, amount=1e5)))
    return pd.concat(parts, ignore_index=True)


def write_tsd(repo, days, over=None, field_over=None, codes=None):
    root = repo / 'tsd' / 'daily'
    df = frame(days, over, codes)
    for (ds, c, fld), v in (field_over or {}).items():
        df.loc[(df['date'] == ds) & (df['code'] == c), fld] = v
    df['m'] = df['date'].str.slice(0, 7)
    for m, x in df.groupby('m'):
        p = root / m[:4] / f'{m}.parquet'
        p.parent.mkdir(parents=True, exist_ok=True)
        x.drop(columns='m').reset_index(drop=True).to_parquet(p, index=False)


def commit(repo, msg, files=('tsd',), when=None, who=None):
    g(repo, 'add', '-A', *files)
    g(repo, 'commit', '-q', '--allow-empty', '-m', msg, when=when, who=who)
    return g(repo, 'rev-parse', 'HEAD')


def new_repo(name, records=False):
    r = SCR / name
    if r.exists():
        shutil.rmtree(r)
    r.mkdir(parents=True)
    g(r, 'init', '-q', '-b', 'main')
    (r / 'ERRATA.txt').write_text('ERRATA\n', encoding='utf-8')
    fs = ['ERRATA.txt']
    if records:
        (r / 'fwd').mkdir()
        (r / 'fwd' / 'forward_tracker.csv').write_text('kind,month\n', encoding='utf-8')
        fs.append('fwd')
    CLOCK[0] = pd.Timestamp('2026-10-22 14:00', tz='UTC')
    commit(r, 'init', files=fs)
    return r


def daily(repo, days, upto_idx, start_idx=0, over_from=None, field_from=None, hh=14):
    cur, curf = {}, {}
    for i in range(start_idx, upto_idx + 1):
        if over_from and i in over_from:
            cur = over_from[i]
        if field_from and i in field_from:
            curf = field_from[i]
        at_day(days[i], hh)
        write_tsd(repo, days[:i + 1], cur, curf)
        commit(repo, f'daily {pd.Timestamp(days[i]).date()}')


def tsdgit(repo, anchor=None):
    if anchor is not None:
        return F.GitTsd(anchor, repo / 'tsd' / 'daily')
    return F.make_tsd_git(None, tsd_git_repo=str(repo), tsd_daily=str(repo / 'tsd' / 'daily'))


def snap(repo, end, codes=None, start=None, accept=(), anchor=None, pushed=False, explain=False):
    F.set_operator(accept=accept, explain=explain)
    try:
        tg = tsdgit(repo, anchor)
        if pushed:
            tg.an.require_pushed = True
        raw, meta = F.make_tsd_snapshot(tg, pd.Timestamp(start) if start else F.FWD_SEG_START, pd.Timestamp(end), codes or CODES[:20])
        return 'rc0', meta, raw
    except F.NotReady as e:
        return 'rc2', str(e), None
    except F.Refused as e:
        return 'rc5', str(e), None


def verify(repo, raw, meta, codes=None, accept=()):
    F.set_operator(accept=accept)
    tg = tsdgit(repo)
    p = SCR / 'snap_tmp.parquet'; p.write_bytes(raw)
    s = F.load_snapshot(p, meta['sha256'], meta)
    try:
        return 'rc0', F.verify_snapshot_git(tg, s, codes or CODES[:20])
    except F.NotReady as e:
        return 'rc2', str(e)
    except F.Refused as e:
        return 'rc5', str(e)


def digest_of(msg):
    """--explain 的「完整摘要 <64 hex>」。"""
    import re
    m = re.search(r'完整摘要 ([0-9a-f]{64})', msg)
    return m.group(1) if m else None


def explain_digest(repo, end, codes=None):
    import contextlib, io as _io
    buf = _io.StringIO()
    with contextlib.redirect_stdout(buf):
        st, msg, _ = snap(repo, end, codes=codes, explain=True)
    out = buf.getvalue()
    return st, digest_of(out), out, msg


def add_release(repo, kind, oid, who='總監', date='2026-12-08', reason='上游合法修正，已查明'):
    t = (repo / 'ERRATA.txt').read_text(encoding='utf-8')
    if F.REL_SECTION not in t:
        t += f'\n{F.REL_SECTION}\n'
    t += f'FWD7-ACCEPT-{kind} {oid} {date} 理由：{reason} 核准：總監\n'
    (repo / 'ERRATA.txt').write_text(t, encoding='utf-8')
    tick(120)
    return commit(repo, 'ERRATA release', files=('ERRATA.txt',), who=who)


if SCR.exists() and not os.environ.get('MON59_KEEP'):
    shutil.rmtree(SCR)
SCR.mkdir(parents=True, exist_ok=True)
DAYS = list(pd.bdate_range('2026-10-23', '2026-12-04'))
D = {i: str(d.date()) for i, d in enumerate(DAYS)}
N = len(DAYS) - 1
d_i = 10                                    # 2026-11-06
FORGE = {(D[d_i], 'S0001'): 77.77, (D[d_i], '0050'): 66.66}

# ================================================================ A 誠實基準
if 'A' in GROUPS:
    r = new_repo('honest'); daily(r, DAYS, N)
    t1 = time.time(); st, m, raw = snap(r, D[N - 2]); dt = time.time() - t1
    rec('A1', '誠實每日 commit（committer 時間＝台北 22:00），終點＝最後一日前 2 個市場日', 'rc0', st, st != 'rc0',
        f"{dt:.1f}s；history_commits_all={m['tsd_git']['history_commits_all'] if st == 'rc0' else m}；full_history={m['tsd_git'].get('full_history') if st == 'rc0' else ''}")
    vs, vm = verify(r, raw, m)
    rec('A2', '驗收重建核對', 'rc0', vs, vs != 'rc0', vm)
    st2, m2, _ = snap(r, D[N - 1])
    rec('A3', '終點後只有 1 個市場日', 'rc2', st2, st2 != 'rc2', str(m2)[:200])
    # 次日例行 06:54（台北，UTC 前一日 22:54）commit 前一日資料的真實慣例
    r = new_repo('honest_morning'); daily(r, DAYS, N, hh=22)
    st, m, _ = snap(r, D[N - 2])
    rec('A4', '每日例行在次日台北 06:54 commit 前一日資料（真實 a0029918 的時點）', 'rc0', st, st != 'rc0', '' if st == 'rc0' else m[:300])

# ================================================================ C F1 合併與歷史改寫
if 'C' in GROUPS:
    # C1 MON-57 合併繞過（獨立重寫）：分支自 d 前一日，commit 偽造 d＋其後全部日子；main 誠實定案；merge 採用分支版 tsd
    r = new_repo('merge'); daily(r, DAYS, d_i - 1)
    base = g(r, 'rev-parse', 'HEAD')
    daily(r, DAYS, N, start_idx=d_i)                         # main：誠實
    g(r, 'checkout', '-q', '-b', 'evil', base)
    at_day(DAYS[N], 15); write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'evil branch')
    g(r, 'checkout', '-q', 'main')
    tick(); g(r, 'merge', '-q', '--no-ff', '-s', 'ours', '-m', 'merge evil (ours)', 'evil')
    tick(); write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'take evil tsd')        # 之後再「採用」分支版
    st, m, _ = snap(r, D[N - 2])
    rec('C1', 'MON-57 型：偽造分支 merge 進來後再採用其 tsd（v6 rc0）', 'rc5', st, st != 'rc5', m[:300] if isinstance(m, str) else '')
    r2 = new_repo('merge2'); daily(r2, DAYS, d_i - 1); base = g(r2, 'rev-parse', 'HEAD'); daily(r2, DAYS, N, start_idx=d_i)
    g(r2, 'checkout', '-q', '-b', 'evil', base); at_day(DAYS[N], 15); write_tsd(r2, DAYS[:N + 1], FORGE); commit(r2, 'evil')
    g(r2, 'checkout', '-q', 'main'); tick()
    g(r2, 'merge', '-q', '--no-ff', '--no-commit', '-X', 'theirs', 'evil', ok=False)
    g(r2, 'checkout', 'evil', '--', 'tsd'); g(r2, 'add', '-A', 'tsd'); g(r2, 'commit', '-q', '-m', 'merge taking evil tsd')
    st, m, _ = snap(r2, D[N - 2])
    rec('C2', 'merge commit 直接採用偽造側的 tsd（git 預設歷史簡化只走偽造側）', 'rc5', st, st != 'rc5', m[:300] if isinstance(m, str) else '')

    # C3 歷史改寫（rebase 式重放＋force push；正式紀錄內容逐字相同）：v7 的 reflog／不可達核對只看正式紀錄、不看 tsd
    r = new_repo('rewrite', records=True)
    bare = SCR / 'rewrite_remote.git'
    if bare.exists():
        shutil.rmtree(bare)
    subprocess.run(['/usr/bin/git', 'init', '-q', '--bare', str(bare)], env=GENV0, check=True)
    g(r, 'remote', 'add', 'origin', str(bare))
    daily(r, DAYS, d_i - 1)
    x = g(r, 'rev-parse', 'HEAD')
    honest_cs = []
    for i in range(d_i, N + 1):
        at_day(DAYS[i]); write_tsd(r, DAYS[:i + 1])
        if i == d_i + 5:
            with open(r / 'fwd' / 'forward_tracker.csv', 'a', encoding='utf-8') as f:
                f.write('decision,2026-11\n')
            honest_cs.append(commit(r, f'daily {D[i]} + record', files=('tsd', 'fwd')))
        else:
            honest_cs.append(commit(r, f'daily {D[i]}'))
    g(r, 'push', '-q', 'origin', 'main')
    an0 = F.GitAnchor(r / 'fwd', root=r, anchor_commit=None, errata_rel='ERRATA.txt')
    F.set_operator()
    st0, m0, _ = snap(r, D[N - 2], anchor=an0)
    # 改寫：從 x 重放每個 commit，只把 d 改成偽造值（紀錄逐字相同），force push
    g(r, 'checkout', '-q', '-b', 'rw', x)
    for k, i in enumerate(range(d_i, N + 1)):
        at_day(DAYS[N], 16)
        write_tsd(r, DAYS[:i + 1], FORGE)
        fs = ('tsd',)
        if i == d_i + 5:
            with open(r / 'fwd' / 'forward_tracker.csv', 'a', encoding='utf-8') as f:
                f.write('decision,2026-11\n')
            fs = ('tsd', 'fwd')
        commit(r, f'daily {D[i]}', files=fs)
    g(r, 'branch', '-q', '-f', 'main', 'rw'); g(r, 'checkout', '-q', 'main'); g(r, 'branch', '-q', '-D', 'rw')
    g(r, 'push', '-q', '-f', 'origin', 'main')
    an = F.GitAnchor(r / 'fwd', root=r, anchor_commit=None, errata_rel='ERRATA.txt')
    try:
        F.check_records(r / 'fwd', an); cr = 'rc0'
    except F.Refused as e:
        cr = 'rc5:' + str(e)[:200]
    st, m, _ = snap(r, D[N - 2], anchor=an)
    inrl = g(r, 'cat-file', '-t', honest_cs[-1], ok=False)
    rec('C3', '歷史改寫：自 d 前一日重放全部 commit（只改 d 的 tsd、正式紀錄逐字相同）＋force push；誠實定案 commit 仍在 reflog',
        'rc5（期望：reflog／不可達 commit 的 tsd 定案版本也比對）', f'check_records {cr}；登錄 {st}', st == 'rc0' and cr == 'rc0',
        f'改寫前登錄 {st0}；誠實 commit {honest_cs[-1][:12]} 物件仍在（{inrl}）、在 reflog；v7 reflog_check 只看正式紀錄檔（RECORD_PATTERNS），'
        f'commits_touching 只取 HEAD 可達。SPEC R3\'\'(c) 寫「force push 改寫…後重新 clone」，實際不需重新 clone')

    # C4 差異摘要截斷：定案後的上游大修正（>500 筆）＋夾帶一筆竄改，放行摘要相同
    r = new_repo('trunc'); daily(r, DAYS, N)
    big = {}                                                   # 快照含 20 代號（含 0050）→ 9 日×20 代號×3 欄＝540 筆欄位差
    for j in range(d_i, d_i + 9):
        for c in CODES[:20]:
            for fld in ('open', 'high', 'low'):
                big[(D[j], c, fld)] = 1.0 + j
    at_day(DAYS[N], 16); write_tsd(r, DAYS[:N + 1], None, big); commit(r, 'upstream big correction (open/high/low, 9 日×20 代號×3 欄)')
    st1, dg1, out1, msg1 = explain_digest(r, D[N - 2])
    nlate = msg1.split('有 ')[1].split(' 筆')[0] if '有 ' in msg1 else '?'
    tamper = dict(big); tamper[(D[d_i + 8], 'S0003', 'close')] = 12.34
    tick(); write_tsd(r, DAYS[:N + 1], None, tamper); commit(r, 'hidden tamper close')
    st2, dg2, out2, msg2 = explain_digest(r, D[N - 2])
    add_release(r, 'TSD-LATE', dg1)
    st3, m3, raw3 = snap(r, D[N - 2], accept=[dg1[:16]])
    hid = ''
    if st3 == 'rc0':
        snapdf = pd.read_parquet(__import__('io').BytesIO(raw3))
        v = snapdf[(snapdf['date'] == D[d_i + 8]) & (snapdf['code'] == 'S0003')]['close'].tolist()
        hid = f'快照中 {D[d_i + 8]} S0003 close＝{v}（竄改值 12.34）'
    rec('C4', '差異摘要只涵蓋前 500 筆：上游大修正（540 筆欄位差）放行後，再夾帶一筆 close 竄改，摘要不變、同一放行通過',
        'rc5（期望：摘要涵蓋全部差異）', f'大修正 {st1}（{nlate} 筆、摘要 {str(dg1)[:16]}）；夾帶後摘要 {str(dg2)[:16]}；放行後登錄 {st3}',
        st3 == 'rc0' and dg1 == dg2, hid + '；--explain 只印前 200 筆、late 上限 500、_diff_rows 每欄上限 500 且達上限即跳出（close 欄根本未比）')
    if st3 == 'rc0':
        vs, vm = verify(r, raw3, m3, accept=[dg1[:16]])
        rec('C4b', '同一快照驗收重建（重做定案核對）', 'rc5（期望）', vs, vs == 'rc0', vm[:200])

# ================================================================ B F2 放行
if 'B' in GROUPS:
    def late_repo(name):
        r = new_repo(name)
        bare = SCR / f'{name}_remote.git'
        if bare.exists():
            shutil.rmtree(bare)
        subprocess.run(['/usr/bin/git', 'init', '-q', '--bare', str(bare)], env=GENV0, check=True)
        g(r, 'remote', 'add', 'origin', str(bare))
        daily(r, DAYS, N)
        g(r, 'push', '-q', 'origin', 'main')
        at_day(DAYS[N], 16); write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'tamper after settle', who='竄改者')
        return r
    r = late_repo('rel_self')
    st, dg, out, msg = explain_digest(r, D[N - 2])
    rec('B0', '定案後竄改（線性）→ rc5，訊息只給前 16 碼；--explain 給完整摘要', 'rc5', st, st != 'rc5' or dg is None or dg in msg, f'摘要 {str(dg)[:16]}…；訊息含完整摘要：{bool(dg and dg in msg)}')
    add_release(r, 'TSD-LATE', dg, who='總監')               # 同一人以作者名「總監」commit
    g(r, 'push', '-q', 'origin', 'main')
    st, m, _ = snap(r, D[N - 2], accept=[dg[:16]], pushed=True)
    rel = m['tsd_git']['release'] if st == 'rc0' else None
    rec('B1', '竄改者自己：commit 竄改 → commit 只改 ERRATA 的放行行（作者名自填「總監」）→ push → --accept', 'rc0（R20 已揭露：程序控制）', st,
        'R20', f'release 記錄 author＝{rel and rel.get("author")}、commit＝{rel and rel.get("commit", "")[:12]}；git 無法分辨作者真偽')
    # B2 未 push：require_pushed → 擋；以 update-ref 偽造 origin/<分支> → 放行
    r = late_repo('rel_fakepush')
    st, dg, _, _ = explain_digest(r, D[N - 2])
    add_release(r, 'TSD-LATE', dg)
    st1, m1, _ = snap(r, D[N - 2], accept=[dg[:16]], pushed=True)
    g(r, 'update-ref', 'refs/remotes/origin/main', 'HEAD')
    st2, m2, _ = snap(r, D[N - 2], accept=[dg[:16]], pushed=True)
    rp = g(r, 'ls-remote', 'origin', 'main', ok=False)
    rec('B2', '放行 commit 未 push：先 rc5；再以 git update-ref refs/remotes/origin/main HEAD（本機，不連遠端）偽造「已 push」', 'rc5（期望）',
        f'未 push {st1}；偽造後 {st2}', 'Y' if st1 == 'rc5' and st2 == 'rc0' else '', f'遠端實際 main＝{rp[:12]}（不含放行 commit）；未 push 訊息：{str(m1)[:160]}')
    # B3 改 origin 指向竄改者自己的 bare repo 再 push
    r = late_repo('rel_fakeorigin')
    st, dg, _, _ = explain_digest(r, D[N - 2])
    add_release(r, 'TSD-LATE', dg)
    fake = SCR / 'attacker_remote.git'
    if fake.exists():
        shutil.rmtree(fake)
    subprocess.run(['/usr/bin/git', 'init', '-q', '--bare', str(fake)], env=GENV0, check=True)
    g(r, 'remote', 'set-url', 'origin', str(fake)); g(r, 'push', '-q', 'origin', 'main')
    st3, m3, _ = snap(r, D[N - 2], accept=[dg[:16]], pushed=True)
    rec('B3', 'remote.origin.url 改指竄改者自己的 bare repo 後 push（.git/config 的 remote 區段不在 denylist）', 'rc5（期望）', st3,
        'Y' if st3 == 'rc0' else '', '「已 push」只看本機 refs/remotes/origin/<分支>，不看遠端 URL 或 reflog（push／fetch／update-ref 無區別）')
    # B4 放行行的日期欄不驗證；理由可為否定語
    r = late_repo('rel_format')
    st, dg, _, _ = explain_digest(r, D[N - 2])
    add_release(r, 'TSD-LATE', dg, date='2026-13-45', reason='不得放行，未查明')
    g(r, 'push', '-q', 'origin', 'main')
    st4, m4, _ = snap(r, D[N - 2], accept=[dg[:16]], pushed=True)
    rec('B4', '放行行日期 2026-13-45（不存在）、理由「不得放行，未查明」', 'rc5（期望：日期須有效）', st4, 'Y' if st4 == 'rc0' else '',
        'REL_RE 只檢 \\d{4}-\\d{2}-\\d{2}；理由任意 ≥4 字')
    # B5 --accept 碼數
    st5a, _, _ = snap(r, D[N - 2], accept=[dg[:15]], pushed=True)
    st5b, _, _ = snap(r, D[N - 2], accept=['0' * 16], pushed=True)
    rec('B5', '--accept 15 碼／錯誤前綴', 'rc5／rc5', f'{st5a}／{st5b}', not (st5a == 'rc5' and st5b == 'rc5'))
    # B6 放行行由同一 commit 夾帶 tsd 修改 → 擋；放行在 merge 中引入 → 擋
    r = late_repo('rel_mixed')
    st, dg, _, _ = explain_digest(r, D[N - 2])
    t = (r / 'ERRATA.txt').read_text(encoding='utf-8') + f'\n{F.REL_SECTION}\nFWD7-ACCEPT-TSD-LATE {dg} 2026-12-08 理由：上游修正已查明 核准：總監\n'
    (r / 'ERRATA.txt').write_text(t, encoding='utf-8'); (r / 'note.txt').write_text('x'); tick()
    commit(r, 'errata + other file', files=('ERRATA.txt', 'note.txt')); g(r, 'push', '-q', 'origin', 'main')
    st6, m6, _ = snap(r, D[N - 2], accept=[dg[:16]], pushed=True)
    rec('B6', '放行行與其他檔同一 commit', 'rc5', st6, st6 != 'rc5', str(m6)[:200])
    # B7 先寫放行（離線可算出摘要）再竄改：同一人兩次 commit，順序顛倒
    r = new_repo('rel_pre')
    bare = SCR / 'rel_pre_remote.git'
    if bare.exists():
        shutil.rmtree(bare)
    subprocess.run(['/usr/bin/git', 'init', '-q', '--bare', str(bare)], env=GENV0, check=True)
    g(r, 'remote', 'add', 'origin', str(bare)); daily(r, DAYS, N)
    tmp = SCR / 'rel_pre_offline'
    if tmp.exists():
        shutil.rmtree(tmp)
    shutil.copytree(r, tmp)
    at_day(DAYS[N], 16); write_tsd(tmp, DAYS[:N + 1], FORGE); commit(tmp, 'offline tamper')
    _, dg, _, _ = explain_digest(tmp, D[N - 2])
    add_release(r, 'TSD-LATE', dg)                            # 先只 commit 放行
    tick(); write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'tamper'); g(r, 'push', '-q', 'origin', 'main')
    st7, m7, _ = snap(r, D[N - 2], accept=[dg[:16]], pushed=True)
    rec('B7', '離線先算出竄改後的差異摘要，先 commit 放行行、再 commit 竄改（放行早於竄改）', 'rc0（R20）', st7, 'R20',
        '放行沒有「必須晚於被放行差異」的時序要求；摘要可離線預先算出')

# ================================================================ E F5 時間規則與 2027 真實情境
if 'E' in GROUPS:
    # E1 虛構未來市場日（MON-57 E1-E1）
    r = new_repo('f5_future'); daily(r, DAYS, d_i - 1)
    at_day(DAYS[d_i]); extra = list(pd.bdate_range(DAYS[d_i] + pd.Timedelta(days=1), periods=2))
    write_tsd(r, DAYS[:d_i + 1] + extra, FORGE); commit(r, 'tamper + 2 fake future days')
    daily(r, DAYS, N, start_idx=d_i + 1, over_from={d_i + 1: FORGE})
    st, m, _ = snap(r, D[N - 2])
    rec('E1', 'MON-57 E1-E1：竄改當天夾帶 2 個虛構未來市場日', 'rc5', st, st != 'rc5', str(m)[:200])
    # E2 commit 時間早於父 599／601 秒：父＝他組「進行中快照」commit（時間 T），tsd 每日 commit 由時鐘慢的容器在其後做出（時間 T−lag）
    for lag, exp in ((599, 'rc0'), (601, 'rc5')):
        r = new_repo(f'f5_skew{lag}'); daily(r, DAYS, N - 1)
        at_day(DAYS[N]); (r / 'other.txt').write_text('wip'); T = CLOCK[0]; commit(r, 'WIP snapshot by other session', files=('other.txt',))
        write_tsd(r, DAYS[:N + 1]); commit(r, 'daily last (container clock behind)', when=T - pd.Timedelta(seconds=lag))
        st, m, _ = snap(r, D[N - 2])
        rec(f'E2_{lag}', f'最後一個每日 commit 的時間比父（他組 commit）早 {lag} 秒（跨容器時鐘誤差）', exp, st, st != exp, str(m)[:200])
    # E3 F5 rc5 沒有放行途徑：歷史中一個時間錯的 commit（容器時鐘慢 16 分、父為他組 commit）→ 涵蓋該月的往後每一次使用都 rc5
    r = new_repo('f5_brick'); daily(r, DAYS, N - 6)
    at_day(DAYS[N - 5]); (r / 'other.txt').write_text('wip'); T = CLOCK[0]; commit(r, 'WIP snapshot by other session', files=('other.txt',))
    write_tsd(r, DAYS[:N - 4]); commit(r, 'daily (clock -16min)', when=T - pd.Timedelta(minutes=16))
    daily(r, DAYS, N, start_idx=N - 4)
    st, m, _ = snap(r, D[N - 2])
    st_b, m_b, _ = snap(r, D[N - 12])
    rec('E3', '一個每日 commit 的時鐘慢 16 分（早於父＝他組 commit）：之後登錄（含終點在該 commit 之前很久的快照）', 'rc5（設計）；但應有查明後的放行途徑', f'{st}／{st_b}',
        'Y' if st == 'rc5' and st_b == 'rc5' else '', 'F5 rc5 訊息與 SPEC P4 皆「不放行、須另出版本」；resolve_release 只支援 TSD-LATE／REFLOG。git 歷史不可改，一次時鐘錯誤即永久拒跑'
        f'（涵蓋該月檔的每一組快照、驗收、閘門與 forward_eval）。{str(m)[:150]}')
    # E4 2027 真實情境：春節長假（工作日休市）、颱風停市（平日無資料）、補班週六（例行照跑、無新資料）、例行次日清晨 commit
    cal = list(pd.bdate_range('2026-12-01', '2027-03-05'))
    holidays = {'2027-01-01', '2027-02-03', '2027-02-04', '2027-02-05', '2027-02-08', '2027-02-09', '2027-02-10', '2027-02-11', '2027-03-01'}   # 推定；颱風日另計
    typhoon = '2027-02-24'
    mdays = [d for d in cal if str(d.date()) not in holidays and str(d.date()) != typhoon]
    r = new_repo('y2027')
    CLOCK[0] = pd.Timestamp('2026-11-30 14:00', tz='UTC')
    allcal = list(pd.date_range('2026-12-01', '2027-03-05'))
    done_days = []
    res_tl = []
    for day in allcal:
        ds = str(day.date())
        if day in mdays:
            done_days.append(day)
            at_day(day + pd.Timedelta(days=1), hh=-2, mm=54)     # 次日台北 06:54（UTC 當日 22:54）
            write_tsd(r, done_days); commit(r, f'daily {ds}')
        elif ds in holidays or ds == typhoon or day.dayofweek >= 5:
            at_day(day + pd.Timedelta(days=1), hh=-2, mm=54)
            (r / 'tsd' / 'daily' / 'SHA256SUMS').parent.mkdir(parents=True, exist_ok=True)
            (r / 'tsd' / 'daily' / 'SHA256SUMS').write_text(f'routine {ds}\n')   # 例行照跑：只更新附屬檔
            commit(r, f'routine {ds} (no market)')
    last_pre = '2027-02-02'
    after = [str(d.date()) for d in mdays if str(d.date()) > last_pre][:3]
    # 在 2027-02-15（春節後第 2 個市場日）之前與之後的 HEAD 分別登錄
    st, m, _ = snap(r, last_pre, start='2026-12-01')
    rec('E4a', f'2027 春節（推定休市 {sorted(holidays)[1:8]}）、颱風停市 {typhoon}、週末與休市日例行仍 commit 附屬檔；登錄終點＝年前最後交易日 {last_pre}', 'rc0', st,
        st != 'rc0', f'其後市場日 {after}；' + ('' if st == 'rc0' else str(m)[:300]))
    st, m, _ = snap(r, '2027-02-23', start='2026-12-01')
    rec('E4b', f'登錄終點＝颱風停市前一日 2027-02-23（其後 02-25、02-26 才定案）', 'rc0', st, st != 'rc0', '' if st == 'rc0' else str(m)[:300])
    st, m, _ = snap(r, '2027-03-04', start='2026-12-01')
    rec('E4c', '登錄終點＝最後一日前 1 個市場日', 'rc2', st, st != 'rc2', str(m)[:200])
    # E5 補班週六：若 TWSE 在週六有資料（例：2018 以前的補行交易）→ F5b rc5（R22 已揭露）；週六只有少數列（<300，非市場日）→ 不影響
    r = new_repo('sat'); daily(r, DAYS, N - 3)
    sat = pd.Timestamp('2026-11-28')
    at_day(sat); write_tsd(r, DAYS[:N - 2] + [sat], codes=CODES); commit(r, 'saturday makeup trading (hypothetical)')
    st, m, _ = snap(r, D[N - 8])
    rec('E5', '假設 2027 恢復補班週六交易（全市場列）', 'rc5（R22 已揭露）', st, 'R22' if st == 'rc5' else '', str(m)[:200])
    # E6 R8''：春節期間（平日休市、已過去的日期）夾帶虛構市場日，把年前最後交易日的竄改值「定案」
    r = new_repo('lny_fake')
    CLOCK[0] = pd.Timestamp('2026-11-30 14:00', tz='UTC')
    lny_days = [d for d in mdays if d <= pd.Timestamp('2027-02-02')]
    for k, day in enumerate(lny_days):
        at_day(day); write_tsd(r, lny_days[:k + 1]); commit(r, f'daily {day.date()}')
    forge = {('2027-02-02', 'S0001'): 77.77}
    fake = [pd.Timestamp('2027-02-03'), pd.Timestamp('2027-02-04')]
    at_day(pd.Timestamp('2027-02-04'), hh=15)
    write_tsd(r, lny_days + fake, forge); commit(r, 'tamper 02-02 + fake 02-03/02-04 (weekday holidays, already past)')
    st, m, _ = snap(r, '2027-02-02', start='2026-12-01')
    rec('E6', "R8''：春節平日休市日（已過去）夾帶虛構市場日，讓年前最後交易日的竄改值成為唯一定案版本", 'rc0（R8\'\' 已揭露）', st, 'R8' if st == 'rc0' else '',
        '交叉日曆 trading_days.txt 未用來過濾定案日；可改為「定案日須在 HEAD 交叉日曆中」（落後時 rc2 等待）')

# ================================================================ G F7 時序
if 'G' in GROUPS:
    r = new_repo('wip'); daily(r, DAYS, N)
    write_tsd(r, DAYS[:N + 1] + [pd.Timestamp('2026-12-07')])
    st, m, _ = snap(r, D[N - 2])
    rec('G1', '每日例行已寫（只多出 HEAD 最後市場日之後的列）、未 commit', 'rc2', st, st != 'rc2', str(m)[:200])
    write_tsd(r, DAYS[:N + 1] + [pd.Timestamp('2026-12-07')], {(D[N], 'S0002'): 1.23})
    st, m, _ = snap(r, D[N - 2])
    rec('G2', '例行未 commit 且改了 HEAD 已有的舊列（上游當日修正）', 'rc5（設計：須先 commit）', st, st != 'rc5', str(m)[:200])
    g(r, 'checkout', '-q', '--', 'tsd')
    p = r / 'tsd' / 'daily' / '2026' / '2026-12.parquet'
    x = pd.read_parquet(p); y = pd.concat([x, frame([pd.Timestamp('2026-12-07')])], ignore_index=True).sort_values(['date', 'code']).reset_index(drop=True)
    y.to_parquet(p, index=False)
    st, m, _ = snap(r, D[N - 2])
    rec('G3', '例行未 commit、新列已附加且整檔依 (date, code) 重排（與真實檔排序方式相同）', 'rc2', st, st != 'rc2', str(m)[:200])
    g(r, 'checkout', '-q', '--', 'tsd')
    x = pd.read_parquet(p); x2 = pd.concat([x, frame([pd.Timestamp('2026-12-07')])], ignore_index=True)
    x2['volume'] = x2['volume'].astype('int64')
    x2.to_parquet(p, index=False)
    st, m, _ = snap(r, D[N - 2])
    rec('G4', '例行未 commit、新列附加但 volume 欄型別由 float 變 int（值相同）', 'rc2（期望）', st, '觀察' if st == 'rc5' else '',
        '_wip_only 以 DataFrame.equals 比對，型別改變即判為「改了舊列」→ rc5；屬過嚴、會誤擋（只在例行改寫出格式時）' if st == 'rc5' else str(m)[:200])

# ================================================================ P 效能與大量 merge（至 2027-12-31 的長歷史）
if 'P' in GROUPS:
    NC = int(os.environ.get('MON59_PCODES', '1800'))
    codes = ['0050'] + [f'S{i:04d}' for i in range(NC - 1)]
    pdays = list(pd.bdate_range('2026-10-23', '2027-12-31'))
    r = new_repo('perf')
    t1 = time.time()
    CLOCK[0] = pd.Timestamp('2026-10-22 14:00', tz='UTC')
    cache = {}

    def month_df(m, upto):
        ds = [d for d in pdays if d.strftime('%Y-%m') == m and d <= upto]
        key = (m, len(ds))
        if key not in cache:
            prev = cache.get((m, len(ds) - 1))
            add = frame(ds[-1:], codes=codes)
            cache.clear()
            cache[key] = pd.concat([prev, add], ignore_index=True) if prev is not None else frame(ds, codes=codes)
        return cache[key]
    nmerge = 0
    for i, day in enumerate(pdays):
        at_day(day)
        m = day.strftime('%Y-%m')
        p = r / 'tsd' / 'daily' / m[:4] / f'{m}.parquet'
        p.parent.mkdir(parents=True, exist_ok=True)
        month_df(m, day).to_parquet(p, index=False)
        commit(r, f'daily {day.date()}')
        if i % 2 == 1 and i >= 3:                                # 他組「進行中快照」：自 3 個 commit 前開分支、改別的檔、merge
            b = f'side{i}'
            g(r, 'branch', '-q', b, 'HEAD~3'); g(r, 'checkout', '-q', b)
            (r / 'other').mkdir(exist_ok=True); (r / 'other' / f'{i}.txt').write_text(str(i)); tick(); commit(r, 'side work', files=('other',))
            g(r, 'checkout', '-q', 'main'); tick(); g(r, 'merge', '-q', '--no-ff', '-m', f'merge {b}', b); g(r, 'branch', '-q', '-D', b)
            nmerge += 1
    build = time.time() - t1
    ncom = g(r, 'rev-list', '--count', 'HEAD'); nm = g(r, 'rev-list', '--merges', '--count', 'HEAD')
    ru0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    t1 = time.time(); st, m, raw = snap(r, '2027-12-29', codes=codes[:1000]); dt = time.time() - t1
    ru1 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    rec('P1', f'長歷史＋大量 merge：2026-10-23～2027-12-31 每日 commit（{len(pdays)} 日、{NC} 代號）＋{nmerge} 個 merge（共 {ncom} commit、merge {nm}）；'
              '登錄終點 2027-12-29（forward_eval 規模）', 'rc0、數分鐘內', st, st != 'rc0' or dt > 900,
        f'登錄 {dt:.0f}s；repo 建置 {build:.0f}s；history_commits_all={m["tsd_git"]["history_commits_all"] if st == "rc0" else m}；'
        f'settled_versions_compared={m["tsd_git"].get("settled_versions_compared") if st == "rc0" else ""}；maxrss {ru0 // 1024}→{ru1 // 1024} MB')
    if st == 'rc0':
        t1 = time.time(); vs, vm = verify(r, raw, m, codes=codes[:1000]); dt = time.time() - t1
        rec('P2', '同一快照驗收重建（每次 acceptance／gate／forward_eval 都做一次）', 'rc0', vs, vs != 'rc0', f'{dt:.0f}s；{vm[:200]}')

with open(OUT / f'git_results{"_" + "".join(sorted(GROUPS)) if GROUPS != set("ACBEGP") else ""}.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'scenario', 'expect', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
print(f'完成 {len(RES)} 項；defect 標記 {sum(1 for r in RES if r["defect"])}；{time.time() - T0:.0f}s')
