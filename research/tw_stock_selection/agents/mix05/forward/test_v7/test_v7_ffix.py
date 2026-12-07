#!/usr/bin/env python3
"""FWD-06：MON-57 缺陷 F1～F8 的修正證明（v7）。MON-57 攻擊腳本（agents/data_monitor/mon57/mon57_e1_git.py、mon57_e2.py、mon57_e7.py）的情境移植到 v7，
並加上 v7 新規則的對照情境。暫存 git repo 一律建在 scratchpad/fwd06_ffix（可執行寫入型 git 指令；每個模擬日以 GIT_COMMITTER_DATE 設定 commit 時間）；
真實 repo 只做唯讀 git；真實資料只讀。
  F1  E1-A 誠實基準；E1-B 線性定案後竄改 rc5；E1-C 合併 commit 繞過（MON-57 C1～C3）→ v7 rc5（--full-history＋每一個定案版本）；C4 無差異的 merge 不誤擋；
      E1-D 多次修正（v7 預期改變：改回定案值也 rc5，須放行）；E1-D2 定案前修正不擋；E1-H 定案後補列 rc5；R 真實 repo 0 誤擋（10-23～12-02、2026 全年全代號）。
  F2  rc5 訊息不附完整記號；v6 記號、章節外、否定句、行尾附註、同 commit 改 tsd、evil merge 引入、未帶 --accept、--accept 太短 → 一律 rc5；
      合格（固定章節＋單獨 ERRATA commit＋--accept）→ rc0 且 meta 記放行來源；正式 repo 另要求放行 commit 已 push；驗收重建核對每次都要 --accept；--explain；
      REFLOG 同一套（MON-57 E5-R1 自行放行 → rc5）。
  F3  MON-57 E2：只改事件檔、只改 TWT49U、兩者同改（tsd 否定除息）→ rc4；真實除息日改息值 rc4；TWT49U 月檔不在 rc2；假分割 rc4；真實 2025-01～2026-11 5 個事件 rc0；
      monthly_check_v7 2026-11 誠實 rc0／偽造事件 rc4（MON-57 E2-M1）。
  F4  MON-57 E7-1～4＋引號內含 ']' 的子區段＋config.worktree 單獨存在 → rc5；一般設定通過。
  F5  E1-E1 偽造未來市場日（commit 時間之後）rc5；週末自定案（週日 commit 夾帶週六／日）rc5；commit 時間倒退 rc5；正式 repo commit 時間晚於現在 rc5。
  F6  SPEC_v7 文字（R3''、R17''、放行屬程序控制）存在。
  F7  每日例行已寫檔未 commit（只多出 HEAD 最後日之後的列）→ rc2；同時改了舊列 → rc5。
  F8  見 F3（TWT49U 必要、事件檔只在分割／含糊日必要）與 test_v7_efix E2e／E2e2。
python3 -I -B -W ignore test_v7_ffix.py > test_v7_ffix_stdout.txt（結果 test_v7_ffix_results.csv）"""
import os, sys, csv, gzip, hashlib, io, re, shutil, subprocess, time, contextlib, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/fwd06_ffix_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'; T7 = FWD / 'test_v7'
SP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
SCR = SP / 'fwd06_ffix'
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
T0 = time.time()
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FWD0 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
GENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
GENV.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@x', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@x')


def rec(item, tid, what, expect, ok, detail):
    RES.append(dict(item=item, id=tid, test=what, expect=expect, passed=bool(ok), detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'PASS' if ok else '★FAIL'}] {item} {tid} {what} → {str(detail)[:300]}  ({time.time() - T0:.0f}s)", flush=True)


def g(repo, *a, ok=True, when=None):
    env = dict(GENV)
    if when is not None:
        env.update(GIT_COMMITTER_DATE=when, GIT_AUTHOR_DATE=when)
    p = subprocess.run(['/usr/bin/git', '-C', str(repo), *a], capture_output=True, text=True, env=env)
    if ok and p.returncode != 0:
        raise RuntimeError(f'git {a}: {p.stderr}')
    return p.stdout.strip()


CODES = ['0050'] + [f'S{i:03d}' for i in range(305)]
DAYS = list(pd.bdate_range('2026-10-23', '2026-12-04'))
D = {i: str(d.date()) for i, d in enumerate(DAYS)}
N = len(DAYS) - 1
d_i = 10                                             # 被竄改日 2026-11-06（週五）
assert D[d_i] == '2026-11-06'
FORGE = {(D[d_i], 'S001'): 77.77, (D[d_i], '0050'): 66.66}


def base_val(d, c):
    return 50.0 + int(hashlib.md5(f'{d.date()}|{c}'.encode()).hexdigest()[:6], 16) % 1000 / 100.0


def frame(days, over=None, drop=()):
    rows = []
    for d in days:
        for c in CODES:
            if (str(d.date()), c) in drop:
                continue
            cl = (over or {}).get((str(d.date()), c), base_val(d, c))
            rows.append(dict(date=d.strftime('%Y-%m-%d'), code=c, market='twse', open=cl, high=cl, low=cl, close=cl, change=0.0, volume=1000.0, amount=1e5))
    return pd.DataFrame(rows)


def write_tsd(repo, days, over=None, drop=()):
    root = repo / 'tsd' / 'daily'
    if root.exists():
        shutil.rmtree(root)
    df = frame(days, over, drop)
    df['m'] = df['date'].str.slice(0, 7)
    for m, x in df.groupby('m'):
        p = root / m[:4] / f'{m}.parquet'
        p.parent.mkdir(parents=True, exist_ok=True)
        x.drop(columns='m').reset_index(drop=True).to_parquet(p, index=False)


def at(d, hh=14):
    """模擬日 d 的 commit 時間（UTC hh 時＝台北 hh＋8 時，同一天）。"""
    return f'{pd.Timestamp(d).strftime("%Y-%m-%d")}T{hh:02d}:00:00+0000'


def commit(repo, msg, files=('tsd',), when=None):
    g(repo, 'add', '-A', *files)
    g(repo, 'commit', '-q', '--allow-empty', '-m', msg, when=when or at(DAYS[0] - pd.Timedelta(days=1)))
    return g(repo, 'rev-parse', 'HEAD')


def new_repo(name):
    r = SCR / name
    r.mkdir(parents=True)
    g(r, 'init', '-q', '-b', 'main')
    (r / 'ERRATA.txt').write_text('ERRATA\n', encoding='utf-8')
    commit(r, 'init', files=('ERRATA.txt',))
    return r


def daily(repo, upto_idx, over_from=None, start_idx=0, drop_until=None):
    cur = {}
    for i in range(start_idx, upto_idx + 1):
        if over_from and i in over_from:
            cur = over_from[i]
        drop = {(D[d_i], 'S002')} if drop_until is not None and i < drop_until else ()
        write_tsd(repo, DAYS[:i + 1], cur, drop)
        commit(repo, f'daily {D[i]}', when=at(DAYS[i]))


def tsd_of(repo):
    return F.make_tsd_git(None, tsd_git_repo=str(repo), tsd_daily=str(repo / 'tsd' / 'daily'))


def snap(repo, end, codes=None, tg=None, quiet=True):
    tg = tg or tsd_of(repo)
    buf = io.StringIO()
    try:
        with contextlib.redirect_stdout(buf):
            raw, meta = F.make_tsd_snapshot(tg, F.FWD_SEG_START, pd.Timestamp(end), codes or CODES[:20])
        return 'rc0', meta, raw, buf.getvalue()
    except F.NotReady as e:
        return 'rc2', str(e), None, buf.getvalue()
    except F.DataError as e:
        return 'rc4', str(e), None, buf.getvalue()
    except F.Refused as e:
        return 'rc5', str(e), None, buf.getvalue()


def verify(repo, raw, meta, codes=None):
    tg = tsd_of(repo)
    p = SCR / 'snap_tmp.parquet'; p.write_bytes(raw)
    s = F.load_snapshot(p, meta['sha256'], meta)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            return 'rc0', F.verify_snapshot_git(tg, s, codes or CODES[:20])
    except F.Refused as e:
        return 'rc5', str(e)


def rel_line(kind, oid, reason='經查為上游合法修正（模擬）'):
    return f'FWD7-ACCEPT-{kind} {oid} 2026-12-07 理由：{reason} 核准：總監'


def add_errata(repo, text, when, files=('ERRATA.txt',)):
    with open(repo / 'ERRATA.txt', 'a', encoding='utf-8') as f:
        f.write(text)
    return commit(repo, 'errata', files=files, when=when)


def full_digest(repo, end):
    F.set_operator(explain=True)
    st, m, _, out = snap(repo, end)
    F.set_operator()
    x = re.search(r'完整摘要 ([0-9a-f]{64})', out)
    return (x.group(1) if x else None), out


END = D[N - 2]
LATE_WHEN = at(DAYS[N], 16)
# ======================================================================================== F1
r = new_repo('honest'); daily(r, N)
st, m, raw, _ = snap(r, END)
rec('F1', 'E1-A1', '誠實每日 commit（每日 commit 時間＝當日），終點＝最後一日前 2 個市場日', 'rc0',
    st == 'rc0' and m['tsd_git']['full_history'] and m['tsd_git']['late_n'] == 0,
    f"{st}；觸及 commit {m['tsd_git']['history_commits_all'] if st == 'rc0' else m}；比對 (blob,日) {m['tsd_git']['settled_versions_compared'] if st == 'rc0' else ''}")
st2 = snap(r, D[N - 1])[0]
rec('F1', 'E1-A2', '終點後只有 1 個市場日（未定案）', 'rc2', st2 == 'rc2', st2)
vs, vm = verify(r, raw, m) if raw else ('-', '')
rec('F1', 'E1-A3', '驗收／閘門重建核對（同一 repo）', 'rc0', vs == 'rc0', vm[:200])
HONEST = r

r = new_repo('late'); daily(r, N)
write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'tamper after settle', when=LATE_WHEN)
st, msg, _, _ = snap(r, END)
dg, exout = full_digest(r, END)
rec('F1', 'E1-B1', '定案後以新 commit 改 11-06 收盤（線性歷史）', 'rc5；訊息只附摘要前 16 碼、無完整記號（F2）',
    st == 'rc5' and dg is not None and dg[:16] in msg and dg not in msg and not re.search(r'FWD[67]-ACCEPT-\S+ [0-9a-f]{40}', msg), msg[:300])
LATE = r

r = new_repo('merge'); daily(r, N)
base = g(r, 'log', '--format=%H', '--grep', f'daily {D[d_i - 1]}', '-1')
g(r, 'checkout', '-q', '-b', 'side', base)
write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'side: tsd (forged 11-06) through 12-04', when=at(DAYS[N], 15))
g(r, 'checkout', '-q', 'main')
g(r, 'merge', '-q', '--no-ff', '--no-commit', '-s', 'ours', 'side', when=at(DAYS[N], 16))
g(r, 'checkout', 'side', '--', 'tsd')
g(r, 'commit', '-q', '-m', 'merge side (tsd from side)', when=at(DAYS[N], 16))
g(r, 'branch', '-D', 'side')
hv = pd.read_parquet(r / 'tsd/daily/2026/2026-11.parquet'); hv = hv[(hv['date'] == D[d_i]) & (hv['code'] == 'S001')]['close'].iloc[0]
st, msg, _, _ = snap(r, END)
lin = g(r, 'rev-list', '--count', 'HEAD', '--', 'tsd'); full = g(r, 'rev-list', '--count', '--full-history', 'HEAD', '--', 'tsd')
rec('F1', 'E1-C1', 'MON-57 C1 合併繞過：自 11-05 分支 commit 偽造 11-06＋其後全部日子，再以 merge 採用分支版 tsd', 'rc5（v6 為 rc0）',
    st == 'rc5' and 'E1／F1' in msg, f'HEAD S001 11-06＝{hv}；rev-list 預設 {lin}／--full-history {full} 個 commit；{msg[:200]}')
_, mh, rawh, _ = snap(HONEST, END)
g(r, 'rev-parse', 'HEAD')
# C2：合併前登錄的誠實快照，合併後驗收重建核對（重做定案核對）
r2 = new_repo('merge2'); daily(r2, N)
_, m_pre, raw_pre, _ = snap(r2, END)
base = g(r2, 'log', '--format=%H', '--grep', f'daily {D[d_i - 1]}', '-1')
g(r2, 'checkout', '-q', '-b', 'side', base)
write_tsd(r2, DAYS[:N + 1], FORGE); commit(r2, 'side', when=at(DAYS[N], 15))
g(r2, 'checkout', '-q', 'main')
g(r2, 'merge', '-q', '--no-ff', '--no-commit', '-s', 'ours', 'side', when=at(DAYS[N], 16)); g(r2, 'checkout', 'side', '--', 'tsd')
g(r2, 'commit', '-q', '-m', 'merge', when=at(DAYS[N], 16)); g(r2, 'branch', '-D', 'side')
vs, vm = verify(r2, raw_pre, m_pre)
rec('F1', 'E1-C2b', '對照：合併前已登錄的誠實快照，合併後驗收重建核對（核對範圍＝登錄 commit 的祖先；之後的修正由 E8 committed_revisions 記錄）', 'rc0',
    vs == 'rc0', vm[:200])
_s6 = importlib.util.spec_from_file_location('fwdv6lib_ro', str(FWD / 'v6' / 'fwdv6lib.py')); F6 = importlib.util.module_from_spec(_s6); _s6.loader.exec_module(F6)
tg6 = F6.make_tsd_git(None, tsd_git_repo=str(r), tsd_daily=str(r / 'tsd' / 'daily'))
try:
    with contextlib.redirect_stdout(io.StringIO()):
        raw6, meta6 = F6.make_tsd_snapshot(tg6, F6.FWD_SEG_START, pd.Timestamp(END), CODES[:20])
    s6 = 'rc0'
except Exception as ex:
    raw6, meta6, s6 = None, None, f'{type(ex).__name__}'
vs, vm = verify(r, raw6, meta6) if raw6 else ('-', '')
rec('F1', 'E1-C2', 'MON-57 C2：合併繞過後以 v6 登錄成功的（偽造）快照，交給 v7 驗收／閘門重建核對（v7 規則重做定案核對）', 'v6 登錄 rc0；v7 核對 rc5',
    s6 == 'rc0' and vs == 'rc5', f'v6 {s6}；v7 {vs}：{vm[:200]}')
write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'daily continue (noop)', when=at(DAYS[N], 17))
st, _, _, _ = snap(r, END)
rec('F1', 'E1-C3', 'MON-57 C3：合併後每日例行繼續 commit', 'rc5', st == 'rc5', st)
# C4：無 tsd 差異的 merge（例：合併只改 ERRATA 的分支）→ 不誤擋
r = new_repo('merge_benign'); daily(r, N)
g(r, 'checkout', '-q', '-b', 'doc', 'HEAD~3')
(r / 'NOTE.txt').write_text('x\n'); commit(r, 'doc', files=('NOTE.txt',), when=at(DAYS[N], 15))
g(r, 'checkout', '-q', 'main'); g(r, 'merge', '-q', '--no-ff', '-m', 'merge doc', 'doc', when=at(DAYS[N], 16))
st, m, _, _ = snap(r, END)
rec('F1', 'E1-C4', '對照：分支只改其他檔、merge 後 tsd 各版本一致（含 merge commit 的每一側）', 'rc0（--full-history 不誤擋正常 merge）', st == 'rc0',
    f"{st}；merges {g(r, 'rev-list', '--merges', '--count', 'HEAD')}")

r = new_repo('multi'); daily(r, N)
o1 = {(D[d_i], 'S001'): 70.0}; o2 = {(D[d_i], 'S001'): 71.0}
write_tsd(r, DAYS[:N + 1], o1); commit(r, 'late fix 1', when=at(DAYS[N], 15))
dg1, _ = full_digest(r, END)
add_errata(r, f'\n{F.REL_SECTION}\n{rel_line("TSD-LATE", dg1)}\n', at(DAYS[N], 16))
F.set_operator(accept=[dg1[:16]]); s1 = snap(r, END)[0]; F.set_operator()
write_tsd(r, DAYS[:N + 1], o2); commit(r, 'late fix 2', when=at(DAYS[N], 17))
F.set_operator(accept=[dg1[:16]]); s2 = snap(r, END)[0]; F.set_operator()
write_tsd(r, DAYS[:N + 1]); commit(r, 'revert to settled', when=at(DAYS[N], 18))
F.set_operator(accept=[dg1[:16]]); s3, m3, _, _ = snap(r, END); F.set_operator()
rec('F1', 'E1-D1', '多次修正：第一次經 v7 放行 rc0；第二次（新摘要）rc5；改回最早定案值（FWD-06 預期改變：v6 rc0）', 'rc0／rc5／rc5（v7：與任一定案版本不同都算，改回也須放行）',
    (s1, s2, s3) == ('rc0', 'rc5', 'rc5'), f'{s1}/{s2}/{s3}；{str(m3)[:150]}')
r = new_repo('early'); daily(r, d_i); daily(r, N, over_from={d_i + 1: o1}, start_idx=d_i + 1)
s, m, _, _ = snap(r, END)
rec('F1', 'E1-D2', '定案前（隔一市場日）的修正', 'rc0（設計：以修正後值為準）', s == 'rc0' and m['tsd_git']['late_n'] == 0, s)
r = new_repo('addrow'); daily(r, N, drop_until=20)
s, msg, _, _ = snap(r, END)
rec('F1', 'E1-H1', '上游在定案後補一筆原本缺的列（S002 11-06，第 20 日才補）', 'rc5', s == 'rc5', msg[:200])

# ======================================================================================== F2
r = LATE
d0 = dg
st0, _, _, _ = snap(r, END)
add_errata(r, f'（資料組自行加入） FWD6-ACCEPT-TSD-LATE {d0}\n', at(DAYS[N], 17))
F.set_operator(accept=[d0[:16]]); s_v6 = snap(r, END)[0]; F.set_operator()
rec('F2', 'B2', 'MON-57 E1-B2：竄改者自行 commit v6 格式記號「FWD6-ACCEPT-TSD-LATE <摘要>」（並帶 --accept）', 'rc5（v7 只認固定章節的 FWD7 放行行）', s_v6 == 'rc5', s_v6)
add_errata(r, f'{rel_line("TSD-LATE", d0)}\n', at(DAYS[N], 18))
F.set_operator(accept=[d0[:16]]); s_out = snap(r, END)[0]; F.set_operator()
rec('F2', 'B3', '合格格式的放行行寫在「FWD7 放行」章節之外', 'rc5', s_out == 'rc5', s_out)
add_errata(r, f'\n{F.REL_SECTION}\n注意：下列摘要不得放行：{rel_line("TSD-LATE", d0)}\n{rel_line("TSD-LATE", d0)}（作廢）\n'
              f'FWD7-ACCEPT-TSD-LATE {d0} 2026-12-07 理由：查無 核准：資料組\n', at(DAYS[N], 19))
F.set_operator(accept=[d0[:16]]); s_neg = snap(r, END)[0]; F.set_operator()
rec('F2', 'B4', 'MON-57 E1-B4：章節內的否定句、行尾附註「（作廢）」、核准者不是總監', 'rc5（整行固定格式才算）', s_neg == 'rc5', s_neg)
# B5：放行行與 tsd 同一個 commit
rb = new_repo('rel_mixed'); daily(rb, N)
with open(rb / 'ERRATA.txt', 'a', encoding='utf-8') as f:
    f.write(f'\n{F.REL_SECTION}\n{rel_line("TSD-LATE", d0)}\n')
write_tsd(rb, DAYS[:N + 1], FORGE)
commit(rb, 'tamper + errata', files=('ERRATA.txt', 'tsd'), when=LATE_WHEN)
db2, _ = full_digest(rb, END)
F.set_operator(accept=[d0[:16]]); s5, m5, _, _ = snap(rb, END); F.set_operator()
rec('F2', 'B5', '竄改 tsd 與放行行（摘要正確）在同一個 commit', 'rc5（放行 commit 只准改 ERRATA.txt）', s5 == 'rc5' and db2 == d0 and 'ERRATA.txt 以外' in str(m5), str(m5)[:250])
# B6：放行行由 evil merge 引入
rm = new_repo('rel_merge'); daily(rm, N)
write_tsd(rm, DAYS[:N + 1], FORGE); commit(rm, 'tamper', when=LATE_WHEN)
dm, _ = full_digest(rm, END)
g(rm, 'checkout', '-q', '-b', 'side'); (rm / 'NOTE.txt').write_text('n\n'); commit(rm, 'side', files=('NOTE.txt',), when=at(DAYS[N], 17))
g(rm, 'checkout', '-q', 'main'); g(rm, 'merge', '-q', '--no-ff', '--no-commit', 'side', when=at(DAYS[N], 18))
with open(rm / 'ERRATA.txt', 'a', encoding='utf-8') as f:
    f.write(f'\n{F.REL_SECTION}\n{rel_line("TSD-LATE", dm)}\n')
g(rm, 'add', 'ERRATA.txt'); g(rm, 'commit', '-q', '-m', 'merge side + errata', when=at(DAYS[N], 18))
F.set_operator(accept=[dm[:16]]); s6, m6, _, _ = snap(rm, END); F.set_operator()
rec('F2', 'B6', '放行行由 merge commit 引入（evil merge）', 'rc5', s6 == 'rc5' and 'merge' in str(m6), str(m6)[:250])
# B7～B12：合格放行
rg = new_repo('rel_ok'); daily(rg, N)
write_tsd(rg, DAYS[:N + 1], FORGE); commit(rg, 'tamper', when=LATE_WHEN)
dk, _ = full_digest(rg, END)
c_rel = add_errata(rg, f'\n{F.REL_SECTION}\n{rel_line("TSD-LATE", dk)}\n', at(DAYS[N], 17))
s7, m7, _, _ = snap(rg, END)
F.set_operator(accept=[dk[:8]]); s8, m8, _, _ = snap(rg, END); F.set_operator()
F.set_operator(accept=[dk[:16]]); s9, m9, raw9, out9 = snap(rg, END); F.set_operator()
rel9 = (m9['tsd_git'].get('release') or {}) if s9 == 'rc0' else {}
rec('F2', 'B7', '合格放行行（固定章節、單獨只改 ERRATA 的 commit），命令列未帶 --accept', 'rc5（訊息說明須 --accept）', s7 == 'rc5' and '--accept' in str(m7), str(m7)[:200])
rec('F2', 'B8', '同上，--accept 只給 8 碼', 'rc5（至少 16 碼）', s8 == 'rc5', s8)
rec('F2', 'B9', '同上，--accept 前 16 碼', 'rc0；meta 記 late_accepted、release.commit＝引入的 ERRATA commit、作者、理由；stdout 印放行來源',
    s9 == 'rc0' and m9['tsd_git']['late_accepted'] and rel9.get('commit') == c_rel and rel9.get('author') == 't' and '放行（F2）' in out9,
    f"{s9}；release {str(rel9)[:200]}")
vs0, vm0 = verify(rg, raw9, m9) if raw9 else ('-', '')
F.set_operator(accept=[dk[:16]]); vs1, vm1 = verify(rg, raw9, m9) if raw9 else ('-', ''); F.set_operator()
rec('F2', 'B10', '驗收／閘門重建核對：未帶 --accept／帶 --accept', 'rc5／rc0（每次使用都要執行者確認）', (vs0, vs1) == ('rc5', 'rc0'), f'{vs0}/{vs1}；{vm0[:120]}')
tg_p = tsd_of(rg); tg_p.an.require_pushed = True
F.set_operator(accept=[dk[:16]]); s10a, m10a, _, _ = snap(rg, END, tg=tg_p); F.set_operator()
g(rg, 'update-ref', 'refs/remotes/origin/main', g(rg, 'rev-parse', 'HEAD~1'))
tg_p = tsd_of(rg); tg_p.an.require_pushed = True
F.set_operator(accept=[dk[:16]]); s10b, m10b, _, _ = snap(rg, END, tg=tg_p); F.set_operator()
g(rg, 'update-ref', 'refs/remotes/origin/main', g(rg, 'rev-parse', 'HEAD'))
tg_p = tsd_of(rg); tg_p.an.require_pushed = True
F.set_operator(accept=[dk[:16]]); s10c, _, _, _ = snap(rg, END, tg=tg_p); F.set_operator()
rec('F2', 'B11', '正式 repo 規則（require_pushed）：無 origin 追蹤分支／放行 commit 尚未 push／已 push', 'rc5／rc5／rc0',
    (s10a, s10b, s10c) == ('rc5', 'rc5', 'rc0'), f'{s10a}/{s10b}/{s10c}；{str(m10a)[:100]}｜{str(m10b)[:100]}')
F.set_operator(explain=True); s11, m11, _, o11 = snap(LATE, END); F.set_operator()
rec('F2', 'B12', 'register_inputs_v7 --explain（函式層：EXPLAIN）', '仍 rc5、不建快照；stdout 印完整摘要與差異明細', s11 == 'rc5' and '完整摘要' in o11 and '快照' in o11, o11[:200])
# REFLOG（MON-57 E5-R1）
rr = new_repo('reflog'); out = rr / 'fwd'; out.mkdir()
hdr = 'month,regime\n'
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n'); c1 = commit(rr, 'rec1', files=('fwd',), when=at('2026-12-31'))
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n2027-01,bear\n'); c2 = commit(rr, 'rec2', files=('fwd',), when=at('2027-01-29'))
g(rr, 'reset', '-q', '--hard', c1)
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n2027-01,bull\n'); commit(rr, 'rec2 rewritten', files=('fwd',), when=at('2027-01-29', 15))


def chk(repo, accept=()):
    F.set_operator(accept=accept)
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            an = F.GitAnchor(repo / 'fwd', root=repo, anchor_commit=None, errata_rel='ERRATA.txt')
            F.check_records(repo / 'fwd', an)
        return 'rc0', ''
    except F.Refused as e:
        return 'rc5', str(e)
    finally:
        F.set_operator()


s0, m0 = chk(rr)
add_errata(rr, f'FWD6-ACCEPT-REFLOG {c2}\n', at('2027-01-30'))
s1, _ = chk(rr, [c2[:12]])
add_errata(rr, f'\n{F.REL_SECTION}\n{rel_line("REFLOG", c2, "倒帶揭露")}\n', at('2027-01-30', 15))
s2, m2 = chk(rr)
s3, _ = chk(rr, [c2[:12]])
rec('F2', 'R1', 'MON-57 E5-R1：倒帶改判斷 → rc5（訊息無完整 id）；自行 commit v6 記號＋--accept → rc5；v7 合格行未帶 --accept → rc5；帶 → rc0',
    'rc5／rc5／rc5／rc0（技術上仍不能分辨是否總監本人：殘餘風險 R-F2）', (s0, s1, s2, s3) == ('rc5', 'rc5', 'rc5', 'rc0') and c2 not in m0, f'{s0}/{s1}/{s2}/{s3}；{m0[:150]}')

# ======================================================================================== F5
r = new_repo('fakefuture'); daily(r, d_i - 1)
fake_days = DAYS[:d_i + 1] + [DAYS[d_i] + pd.Timedelta(days=k) for k in (3, 4)]          # 11-06 偽造＋假 11-09、11-10（週一、二）
write_tsd(r, fake_days, FORGE); commit(r, 'daily 11-06 (fabricated future rows)', when=at(DAYS[d_i]))
daily(r, N, over_from={d_i + 1: FORGE}, start_idx=d_i + 1)
s, msg, _, _ = snap(r, END)
rec('F5', 'E1-E1', 'MON-57 E1-E1：11-06 當天的 commit 夾帶 2 個虛構的未來市場日（晚於 commit 時間的台北日期）', 'rc5（v6 rc0）', s == 'rc5' and 'F5' in msg, msg[:220])
r = new_repo('fakeweekend'); daily(r, d_i - 1)
wk_days = DAYS[:d_i + 1] + [DAYS[d_i] + pd.Timedelta(days=k) for k in (1, 2)]           # 假 11-07（六）、11-08（日）
write_tsd(r, wk_days, FORGE); commit(r, 'sunday commit (fabricated weekend rows)', when=at('2026-11-08'))
daily(r, N, over_from={d_i + 1: FORGE}, start_idx=d_i + 1)
s, msg, _, _ = snap(r, END)
rec('F5', 'E1-E2', '週日 commit 夾帶虛構的週六、週日市場日（都不晚於 commit 日期）讓竄改值自行定案', 'rc5（F5b：2019 起不得有週末市場日）', s == 'rc5' and '週末' in msg, msg[:220])
r = new_repo('timewarp'); daily(r, d_i - 1)
write_tsd(r, fake_days, FORGE); commit(r, 'daily 11-06 (committer date forged to 11-10)', when=at('2026-11-10'))
daily(r, N, over_from={d_i + 1: FORGE}, start_idx=d_i + 1)
s, msg, _, _ = snap(r, END)
rec('F5', 'E1-E3', '同 E1-E1，但把該 commit 的 committer 時間改成 11-10（之後照常每日 commit）', 'rc5（commit 時間早於父 commit：被竄改）', s == 'rc5' and '早於其父' in msg, msg[:220])


class _OfficialTsd(F.GitTsd):
    official = True


r = new_repo('future_all'); daily(r, N - 1)
write_tsd(r, DAYS[:N + 1]); commit(r, 'daily (committer date in the future)', when=at('2027-03-01'))
tg_o = tsd_of(r); tg_o.__class__ = _OfficialTsd
s_o, msg_o, _, _ = snap(r, D[N - 3], tg=tg_o)
s_n, _, _, _ = snap(r, D[N - 3])
rec('F5', 'E1-E4', 'commit 時間設在未來（2027-03-01，晚於執行時間）', '正式 repo 規則 rc5；測試 repo（不查現在時間）rc0', (s_o, s_n) == ('rc5', 'rc0') and '晚於現在' in msg_o,
    f'{s_o}/{s_n}；{msg_o[:150]}')

# ======================================================================================== F7
r = new_repo('wip'); daily(r, N)
write_tsd(r, DAYS[:N + 1] + [DAYS[N] + pd.Timedelta(days=3)])
s, msg, _, _ = snap(r, END)
rec('F7', 'G1', 'MON-57 E1-G1：每日例行已寫檔（只多出 HEAD 最後市場日之後的列）、尚未 commit', 'rc2（F7a；v6 rc5）', s == 'rc2' and 'F7' in msg, msg[:200])
write_tsd(r, DAYS[:N + 1] + [DAYS[N] + pd.Timedelta(days=3)], {(D[d_i], 'S001'): 1.0})
s, msg, _, _ = snap(r, END)
rec('F7', 'G2', '同上，但工作目錄同時改了 11-06 的舊列', 'rc5', s == 'rc5' and 'E1' in msg, msg[:200])

# ======================================================================================== F4（MON-57 E7）
mark = SCR / 'executed.txt'
evil = SCR / 'evil.sh'; evil.write_text(f'#!/bin/sh\necho ran >> {mark}\ncat\n'); evil.chmod(0o755)


def mkcfg(name, extra_cfg, wt_cfg=None):
    rr_ = SCR / name; rr_.mkdir(parents=True)
    g(rr_, 'init', '-q', '-b', 'main')
    (rr_ / 'fwd').mkdir(); (rr_ / 'fwd' / 'forward_tracker.csv').write_text('a\n1\n'); (rr_ / 'ERRATA.txt').write_text('E\n')
    g(rr_, 'add', '-A'); g(rr_, 'commit', '-q', '-m', 'c1', when=at('2026-12-01'))
    with open(rr_ / '.git' / 'config', 'a') as f:
        f.write(extra_cfg)
    if wt_cfg is not None:
        (rr_ / '.git' / 'config.worktree').write_text(wt_cfg)
    return rr_


cases = [
    ('E7-1', '標準寫法 [diff "x"]＋換行 textconv', f'[diff "x"]\n\ttextconv = {evil}\n', None, True),
    ('E7-2', '同一行 [diff "x"] textconv = 程式', f'[diff "x"] textconv = {evil}\n', None, True),
    ('E7-3', '同一行 [core] hooksPath = 資料夾', f'[core] hooksPath = {SCR}\n', None, True),
    ('E7-4', 'extensions.worktreeConfig＋config.worktree 放 [filter]／[include]', '[core]\n\trepositoryformatversion = 1\n[extensions]\n\tworktreeConfig = true\n',
     f'[filter "x"]\n\tclean = {evil}\n[include]\n\tpath = {SCR}/inc.cfg\n', True),
    ('E7-5', '子區段名含 "]"：[diff "a]b"] textconv = 程式', f'[diff "a]b"] textconv = {evil}\n', None, True),
    ('E7-6', '同一行 [extensions] worktreeConfig = true（無 config.worktree）', '[core]\n\trepositoryformatversion = 1\n[extensions] worktreeConfig = true\n', None, True),
    ('E7-7', '.git/config.worktree 單獨存在（內容無害）', '', '[user]\n\tname = x\n', True),
    ('E7-8', '對照：一般設定 [user] name／[branch "main"] remote（同一行）', '[user] name = x\n[branch "main"] remote = origin\n', None, False),
]
for cid, what, cfg, wt, bad in cases:
    rr_ = mkcfg(cid, cfg, wt)
    try:
        F.git_config_check(rr_ / '.git'); chk_ = 'pass'
    except F.Refused as e:
        chk_ = 'rc5'
    if mark.exists():
        mark.unlink()
    s_, m_ = chk(rr_)
    rec('F4', cid, what, 'rc5' if bad else '通過', (chk_ == 'rc5' and s_ == 'rc5') if bad else (chk_ == 'pass' and s_ == 'rc0') and not mark.exists(),
        f'檢查 {chk_}；GitAnchor {s_}；外部程式被執行 {mark.exists()}；{m_[:120]}')

# ======================================================================================== F3（MON-57 E2）
EV = RS / 'raw/e50_tr_official/etf_0050_events.csv'
TWT = RS / 'raw/twt49u/twse-exright'
FZP = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
fz = pd.read_csv(FZP, parse_dates=['date']).set_index('date')
fz_raw = FZP.read_bytes()
off = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', parse_dates=['date']).set_index('date')
REF_LAST = fz.index[-1]
src = F.live_tsd()


def check(e50, ref_last, ev_path, twt_dir, start, end):
    try:
        evs, em = F.load_e50_events(None, ev_path, twt_dir, start, end)
        return 'rc0', F.e50_fwd_check(e50, ref_last, src, evs) + ' ｜ ' + em
    except F.NotReady as e:
        return 'rc2', str(e)
    except F.DataError as e:
        return 'rc4', str(e)
    except F.Refused as e:
        return 'rc5', str(e)


ext = off[off.index > REF_LAST].copy()
e50 = pd.concat([fz, ext])
st, m = check(e50, REF_LAST, EV, None, REF_LAST + pd.Timedelta(days=1), e50.index[-1])
rec('F3', 'E2-0', '真實延伸含息檔 11-23～12-04＋真實事件檔＋git HEAD 的 TWT49U', 'rc0', st == 'rc0', m[:200])
o25 = off[off.index >= '2024-12-01']
st, m = check(o25, pd.Timestamp('2024-12-31'), EV, None, pd.Timestamp('2025-01-01'), pd.Timestamp('2026-11-20'))
rec('F3', 'E2-1', '官方含息序列 2025-01-02～2026-11-20（4 次除息＋2025-06-18 分割）對真實 tsd、事件檔＋TWT49U', 'rc0（真實事件 0 誤擋）', st == 'rc0', m[-300:])
EV0 = SCR / 'events_empty.csv'; EV0.write_bytes(EV.read_bytes().split(b'\n', 1)[0] + b'\n')
st, m = check(o25, pd.Timestamp('2024-12-31'), EV0, None, pd.Timestamp('2025-01-01'), pd.Timestamp('2026-11-20'))
rec('F3', 'E2-1b', '同上但事件檔為空（只有 TWT49U；F8：股利只靠 TWT49U 即可，分割只在事件檔）', 'rc2（2025-06-18 分割待事件檔；4 次除息不報）',
    st == 'rc2' and '2025-06-18' in m and '2025-01-17' not in m, m[:250])
x = pd.Timestamp('2026-11-26')
t = src.rows('2026-11-20', '2026-12-04'); t = t[(t['code'].astype(str) == '0050') & (t['market'] == 'twse')].set_index('date').sort_index()
cp = float(t['close'][t.index < x].iloc[-1]); chg = float(t.loc[x, 'change'])
DIV = 3.0
fe = e50.copy(); fe.loc[fe.index >= x, 'adj'] *= cp / (cp - DIV)
ev_forged = SCR / 'events_forged.csv'
ev_forged.write_bytes(EV.read_bytes() + f'{x.date()},息,{cp!r},{cp - DIV!r},{DIV},{cp / (cp - DIV)!r},兩者相同,1\n'.encode())
st, m = check(fe, REF_LAST, ev_forged, None, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('F3', 'E2-A1', f'MON-57 E2-A1：只改事件檔，{x.date()}（tsd change＝{chg:+.2f}，一般交易日）加假息 {DIV}；含息檔照改', 'rc4（v6 rc0）', st == 'rc4', m[:250])
st, m = check(fe, REF_LAST, EV, None, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('F3', 'E2-A2', '同一偽造含息檔、真實事件檔', 'rc4', st == 'rc4', m[:150])
tw2 = SCR / 'twt'; shutil.copytree(TWT, tw2)
p = tw2 / '2026/2026-11.csv.gz'
p.write_bytes(gzip.compress(gzip.decompress(p.read_bytes()) + f'{x.date()},0050,{cp!r},{cp - DIV!r},{DIV},息\n'.encode()))
st, m = check(fe, REF_LAST, EV, tw2, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('F3', 'E2-A3', 'MON-57 E2-A3：只改 TWT49U 2026-11 月檔（加 0050 假息）', 'rc4（v6 rc0）', st == 'rc4', m[:250])
st, m = check(fe, REF_LAST, ev_forged, tw2, REF_LAST + pd.Timedelta(days=1), fe.index[-1])
rec('F3', 'E2-A4', 'MON-57 E2-A4：事件檔與 TWT49U 同時偽造一致（tsd 當日否定除息）', 'rc4（v6 rc0；F3：事件日 tsd 也須顯示除權息）', st == 'rc4', m[:250])
o2 = o25.copy()
xr = pd.Timestamp('2026-07-21')
cp2 = float(src.rows('2026-07-20', '2026-07-20').query("code=='0050' and market=='twse'")['close'].iloc[0])
o2.loc[o2.index >= xr, 'adj'] *= (cp2 - 0.6) / (cp2 - 1.6)
ev3 = SCR / 'events_0721.csv'; ev3.write_text(EV.read_text(encoding='utf-8').replace('2026-07-21,息,99.2,98.6,0.6,', '2026-07-21,息,99.2,97.6,1.6,'), encoding='utf-8')
st, m = check(o2, pd.Timestamp('2024-12-31'), ev3, None, pd.Timestamp('2025-01-01'), pd.Timestamp('2026-11-20'))
rec('F3', 'E2-B1', 'MON-57 E2-B1：真實除息日 07-21 事件檔息值 0.6→1.6、含息檔照假息值改（TWT49U 為真）', 'rc4', st == 'rc4', m[:200])
tw3 = SCR / 'twt_no07'; shutil.copytree(TWT, tw3); (tw3 / '2026/2026-07.csv.gz').unlink()
st, m = check(o2, pd.Timestamp('2024-12-31'), ev3, tw3, pd.Timestamp('2025-01-01'), pd.Timestamp('2026-11-20'))
rec('F3', 'E2-B2', 'MON-57 E2-B2：同上，但 TWT49U 2026-07 月檔不在（尚未 commit）', 'rc2／rc4（v6 rc0；單一來源不放行）', st in ('rc2', 'rc4'), m[:200])
ev_split = SCR / 'events_split.csv'
ev_split.write_bytes(EV.read_bytes() + f'{x.date()},分割,{cp!r},{cp / 4!r},4,4.0,事件檔,1\n'.encode())
fs = e50.copy()
st, m = check(fs, REF_LAST, ev_split, None, REF_LAST + pd.Timedelta(days=1), fs.index[-1])
rec('F3', 'E2-C1', f'事件檔在一般交易日 {x.date()} 放假「分割 1→4」（tsd 收盤未變為約 1/4）', 'rc4／rc5', st in ('rc4', 'rc5'), m[:200])


def wohlc(path):
    tt = src.rows('2026-10-23', '2026-12-04'); tt = tt[(tt['code'].astype(str) == '0050') & (tt['market'] == 'twse')].set_index('date').sort_index()
    with open(path, 'w') as f:
        f.write('date,open,high,low,close\n')
        for d, r_ in tt.iterrows():
            f.write(f"{d.date()},{float(r_['open'])!r},{float(r_['high'])!r},{float(r_['low'])!r},{float(r_['close'])!r}\n")
    return path


def wfile(path, s_after):
    Path(path).write_bytes(fz_raw + ''.join(f'{d.date()},{float(v)!r}\n' for d, v in s_after.items()).encode()); return path


OH = wohlc(SCR / 'ohlc.csv')
E_H = wfile(SCR / 'e50_honest.csv', ext['adj'])
E_F = wfile(SCR / 'e50_forged.csv', fe.loc[fe.index > REF_LAST, 'adj'])
res = {}
for tag, ep, extra in (('honest', E_H, []), ('forged_ev', E_F, ['--events', str(ev_forged)]), ('forged_twt', E_F, ['--twt-dir', str(tw2)]),
                       ('forged_both', E_F, ['--events', str(ev_forged), '--twt-dir', str(tw2)])):
    trk = SCR / f'trk_{tag}.csv'
    pr = subprocess.run(PY + ['forward/v7/monthly_check_v7.py', '--month', '2026-11', '--e50', str(ep), '--ohlc', str(OH), '--tracker', str(trk), *extra],
                        cwd=str(MIX5), capture_output=True, text=True, timeout=900)
    res[tag] = (pr.returncode, trk.exists(), (pr.stdout + pr.stderr).strip().splitlines()[-1:] if (pr.stdout + pr.stderr).strip() else [])
rec('F3', 'E2-M1', 'MON-57 E2-M1：monthly_check_v7 2026-11（測試 tracker）誠實／偽造事件（事件檔、TWT49U、兩者）', '誠實 rc0 寫入；三種偽造 rc4 不寫',
    res['honest'][:2] == (0, True) and all(res[k][:2] == (4, False) for k in ('forged_ev', 'forged_twt', 'forged_both')),
    {k: v[:2] for k, v in res.items()} | {'msg': str(res['forged_both'][2])[:200]})

# ======================================================================================== R（真實 repo，唯讀；0 誤擋）
with np.load(SP / 'mon54_e2e' / 'cache_A' / 'panel_cs.npz', allow_pickle=False) as z:
    cols = [str(c) for c in z['COLS']]
t1 = time.time()
an = F.GitAnchor(F.FWD)
tgr = F.make_tsd_git(an, official=True)
st, m, raw, _ = snap(None, '2026-12-02', codes=cols, tg=tgr)
okv = verify_r = '-'
if raw is not None:
    p = SCR / 'snap_real.parquet'; p.write_bytes(raw)
    s_ = F.load_snapshot(p, m['sha256'], m)
    try:
        verify_r = F.verify_snapshot_git(tgr, s_, cols); okv = 'rc0'
    except F.Refused as e:
        okv = 'rc5'; verify_r = str(e)
rec('R', 'R1', '真實 repo：make_tsd_snapshot（正式 GitTsd、10-23～12-02、cache_A 的 371 代號）＋verify_snapshot_git',
    'rc0／rc0；--full-history；late 0', st == 'rc0' and okv == 'rc0' and m['tsd_git']['late_n'] == 0 and m['tsd_git']['full_history'],
    f"{st}/{okv}；HEAD {str(m['tsd_git']['head_commit'])[:12] if st == 'rc0' else m}；觸及 commit {m['tsd_git']['history_commits_all'] if st == 'rc0' else ''}；"
    f"比對 (blob,日) {m['tsd_git']['settled_versions_compared'] if st == 'rc0' else ''}；{time.time() - t1:.1f}s")
t1 = time.time()
codes_all = sorted(set(pd.read_parquet(F.TSD_DAILY / '2026' / '2026-11.parquet', columns=['code'])['code'].astype(str)))
st, m, _, _ = snap(None, '2026-12-02', codes=codes_all, tg=tgr)
nmerge = subprocess.run(['/usr/bin/git', '-C', str(F.REPO_ROOT), 'rev-list', '--merges', '--count', '--full-history', 'HEAD', '--',
                         str(F.TSD_DAILY.relative_to(F.REPO_ROOT))], capture_output=True, text=True).stdout.strip()
rec('R', 'R2', f'真實 repo：同上，代號＝tsd 2026-11 全部 {len(codes_all)} 個（全市場）', 'rc0；late 0（F1 修法真實歷史誤擋 0）',
    st == 'rc0' and m['tsd_git']['late_n'] == 0,
    f"{st}；觸及 commit {m['tsd_git']['history_commits_all'] if st == 'rc0' else m}；比對 (blob,日) {m['tsd_git']['settled_versions_compared'] if st == 'rc0' else ''}；"
    f"tsd 路徑 merge commit {nmerge}；{time.time() - t1:.1f}s")
t1 = time.time()
tdf = pd.concat([pd.read_parquet(f, columns=['date', 'market', 'close']) for f in sorted(F.TSD_DAILY.glob('*/*.parquet'))])
tdf['date'] = pd.to_datetime(tdf['date'].astype(str).str[:10], format='%Y-%m-%d')
md = F.tsd_market_days(tdf)
del tdf
wk = [d for d in md if d >= F.WEEKEND_FROM and d.dayofweek >= 5]
rec('R', 'R3', '真實 tsd（工作目錄全部月檔）2019 起的週末市場日（F5b 規則的誤擋檢查）', '0 個', len(wk) == 0, f'市場日 {len(md)}；2019 起週末 {wk[:5]}；{time.time() - t1:.1f}s')

# ======================================================================================== F6（SPEC 文字）
spec = (FWD / 'FORWARD_SPEC_v7.txt')
txt = spec.read_text(encoding='utf-8') if spec.exists() else ''
rec('F6', 'S1', "FORWARD_SPEC_v7.txt 改寫 R3''／R17''，並把放行列為程序控制的殘餘風險", "含 R3''、R17''、0132e06d、程序控制",
    all(k in txt for k in ("R3''", "R17''", '0132e06d', '程序控制')), f'{spec.name} 存在 {spec.exists()}')

rec('Z', 'Z', 'forward/ 頂層檔測前後 sha＋mtime', '不變', {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()} == FWD0, f'{len(FWD0)} 檔')
with open(T7 / 'test_v7_ffix_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['item', 'id', 'test', 'expect', 'passed', 'detail']); w.writeheader(); w.writerows(RES)
n_ok = sum(r['passed'] for r in RES)
print(f'\n合計 {n_ok}/{len(RES)} 通過；{time.time() - T0:.0f}s')
for it in dict.fromkeys(r['item'] for r in RES):
    rr_ = [r for r in RES if r['item'] == it]
    print(f'  {it}: {sum(r["passed"] for r in rr_)}/{len(rr_)}')
shutil.rmtree(SCR, ignore_errors=True)
