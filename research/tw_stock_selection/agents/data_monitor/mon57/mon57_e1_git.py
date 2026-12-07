#!/usr/bin/env python3
"""MON-57 任務 2（E1／E5／E6）：以 scratchpad 暫存 git repo 對 v6 的 tsd 定案核對與兩種 ERRATA 放行記號做新攻擊（不用 test_v6 腳本）。
直接呼叫 fwdv6lib 的 make_tsd_snapshot／verify_snapshot_git（＝register／acceptance／gate 用的同一函式；tsd_git_repo 測試路徑）與 GitAnchor／check_records。
python3 -I -B -W ignore mon57_e1_git.py → e1_git_results.csv（stdout 另存 e1_git_stdout.txt）。"""
import csv, importlib.util, os, shutil, subprocess, time, io
from pathlib import Path
import numpy as np, pandas as pd

FWD = Path('/home/user/-/research/tw_stock_selection/agents/mix05/forward')
OUT = Path(__file__).resolve().parent
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/mon57_e1')
_s = importlib.util.spec_from_file_location('fwdv6lib', str(FWD / 'v6' / 'fwdv6lib.py')); F = importlib.util.module_from_spec(_s); _s.loader.exec_module(F)
RES = []
T0 = time.time()
GENV = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
GENV.update(GIT_CONFIG_GLOBAL='/dev/null', GIT_CONFIG_NOSYSTEM='1', GIT_AUTHOR_NAME='t', GIT_AUTHOR_EMAIL='t@x', GIT_COMMITTER_NAME='t', GIT_COMMITTER_EMAIL='t@x')


def rec(i, what, expect, got, defect, detail=''):
    RES.append(dict(id=i, scenario=what, expect=expect, observed=got, defect=bool(defect), detail=str(detail).replace('\n', ' ')[:1500]))
    print(f"[{'★缺陷' if defect else '通過'}] {i} {what} → {got}；{str(detail)[:300]} ({time.time() - T0:.0f}s)", flush=True)


def g(repo, *a, ok=True):
    p = subprocess.run(['/usr/bin/git', '-C', str(repo), *a], capture_output=True, text=True, env=GENV)
    if ok and p.returncode != 0:
        raise RuntimeError(f'git {a}: {p.stderr}')
    return p.stdout.strip()


CODES = ['0050'] + [f'S{i:03d}' for i in range(305)]
DAYS = list(pd.bdate_range('2026-10-23', '2026-12-04'))


def base_val(d, c):
    k = (hash((str(d.date()), c)) % 1000) / 100.0
    return 50.0 + k


def frame(days, over=None):
    """days 的全市場列；over＝{(日期字串, code): close}。"""
    rows = []
    for d in days:
        for c in CODES:
            cl = (over or {}).get((str(d.date()), c), base_val(d, c))
            rows.append(dict(date=d.strftime('%Y-%m-%d'), code=c, market='twse', open=cl, high=cl, low=cl, close=cl, change=0.0, volume=1000.0, amount=1e5))
    return pd.DataFrame(rows)


def write_tsd(repo, days, over=None):
    root = repo / 'tsd' / 'daily'
    df = frame(days, over)
    df['m'] = df['date'].str.slice(0, 7)
    for m, x in df.groupby('m'):
        p = root / m[:4] / f'{m}.parquet'
        p.parent.mkdir(parents=True, exist_ok=True)
        x.drop(columns='m').reset_index(drop=True).to_parquet(p, index=False)


def commit(repo, msg, files=('tsd',)):
    g(repo, 'add', '-A', *files)
    g(repo, 'commit', '-q', '--allow-empty', '-m', msg)
    return g(repo, 'rev-parse', 'HEAD')


def new_repo(name):
    r = SCR / name
    if r.exists():
        shutil.rmtree(r)
    r.mkdir(parents=True)
    g(r, 'init', '-q', '-b', 'main')
    (r / 'ERRATA.txt').write_text('ERRATA\n', encoding='utf-8')
    commit(r, 'init', files=('ERRATA.txt',))
    return r


def daily(repo, upto_idx, over_from=None, start_idx=0):
    """每日例行：第 i 天 commit 到 DAYS[i] 為止的 tsd（over_from＝{i: over dict} 從第 i 天起套用）。"""
    cur = {}
    for i in range(start_idx, upto_idx + 1):
        if over_from and i in over_from:
            cur = over_from[i]
        write_tsd(repo, DAYS[:i + 1], cur)
        commit(repo, f'daily {DAYS[i].date()}')


def snap(repo, end, codes=None):
    tg = F.make_tsd_git(None, tsd_git_repo=str(repo), tsd_daily=str(repo / 'tsd' / 'daily'))
    try:
        raw, meta = F.make_tsd_snapshot(tg, F.FWD_SEG_START, pd.Timestamp(end), codes or CODES[:20])
        return 'rc0', meta, tg, raw
    except F.NotReady as e:
        return 'rc2', str(e), tg, None
    except F.Refused as e:
        return 'rc5', str(e), tg, None


def verify(repo, raw, meta, codes=None):
    tg = F.make_tsd_git(None, tsd_git_repo=str(repo), tsd_daily=str(repo / 'tsd' / 'daily'))
    p = SCR / 'snap_tmp.parquet'; p.write_bytes(raw)
    s = F.load_snapshot(p, meta['sha256'], meta)
    try:
        return 'rc0', F.verify_snapshot_git(tg, s, codes or CODES[:20])
    except F.Refused as e:
        return 'rc5', str(e)


def token_from(msg, tag):
    i = msg.find(tag + ' ')
    return msg[i:i + len(tag) + 65].split('」')[0] if i >= 0 else None


if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
D = {i: str(d.date()) for i, d in enumerate(DAYS)}
N = len(DAYS) - 1           # 最後一日 12-04
d_i = 10                    # 被竄改日 2026-11-06
FORGE = {(D[d_i], 'S001'): 77.77, (D[d_i], '0050'): 66.66}

# ---------------------------------------------------------------- A 誠實基準
r = new_repo('honest'); daily(r, N)
st, m, tg, raw = snap(r, D[N - 2])
rec('E1-A1', '誠實每日 commit，終點＝最後一日前 2 個市場日', 'rc0', st, st != 'rc0', m.get('tsd_git', {}).get('history_commits') if isinstance(m, dict) else m)
st2, _, _, _ = snap(r, D[N - 1])
rec('E1-A2', '終點後只有 1 個市場日（未定案）', 'rc2', st2, st2 != 'rc2')
vs, vm = verify(r, raw, m)
rec('E1-A3', '驗收重建核對（同一 repo）', 'rc0', vs, vs != 'rc0', vm)

# ---------------------------------------------------------------- B 線性歷史：定案後竄改
r = new_repo('late'); daily(r, N)
write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'tamper after settle')
st, msg, _, _ = snap(r, D[N - 2])
rec('E1-B1', '定案後以新 commit 改 11-06 收盤（線性歷史）', 'rc5', st, st != 'rc5', msg[:300])
tok = token_from(msg, F.LATE_TAG)
# B2：任何能 commit 的人照訊息把記號寫入 ERRATA → 放行
with open(r / 'ERRATA.txt', 'a', encoding='utf-8') as f:
    f.write(f'（資料組自行加入） {tok}\n')
commit(r, 'errata (by data group, not director)', files=('ERRATA.txt',))
st, m2, _, raw2 = snap(r, D[N - 2])
rec('E1-B2', '同上；竄改者自己把訊息中的「FWD6-ACCEPT-TSD-LATE <摘要>」commit 進 ERRATA（不需總監）', '設計上應只認總監；技術上無法分辨',
    st, st == 'rc0', f'放行 late_accepted={m2["tsd_git"]["late_accepted"] if isinstance(m2, dict) else m2}；訊息原文直接給出可貼上的記號')
if raw2 is not None:
    vs, vm = verify(r, raw2, m2)
    rec('E1-B3', '同上；驗收／閘門重建核對', '只要記號仍在 HEAD 就 rc0', vs, False, vm[:200])
# B4：記號放在否定句中也算
r2 = new_repo('late_neg'); daily(r2, N); write_tsd(r2, DAYS[:N + 1], FORGE); commit(r2, 'tamper')
_, msg, _, _ = snap(r2, D[N - 2]); tok = token_from(msg, F.LATE_TAG)
(r2 / 'ERRATA.txt').write_text(f'ERRATA\n注意：下列摘要「不得」放行： {tok} 經查為竄改。\n', encoding='utf-8'); commit(r2, 'neg', files=('ERRATA.txt',))
st, _, _, _ = snap(r2, D[N - 2])
rec('E1-B4', '記號出現在「不得放行」的否定句中', '應不放行（或要求固定格式行）', st, st == 'rc0', 'errata_tokens 只找「標籤＋空白＋十六進位」，不看語意與行格式')

# ---------------------------------------------------------------- C 合併 commit 繞過（不改寫歷史、可正常 push）
r = new_repo('merge'); daily(r, N)
base = g(r, 'log', '--format=%H', '--grep', f'daily {D[d_i - 1]}', '-1')
g(r, 'checkout', '-q', '-b', 'side', base)
write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'side: tsd (forged 11-06) through 12-04')
g(r, 'checkout', '-q', 'main')
g(r, 'merge', '-q', '--no-ff', '--no-commit', '-s', 'ours', 'side')
g(r, 'checkout', 'side', '--', 'tsd')
g(r, 'commit', '-q', '-m', 'merge side (tsd from side)')
g(r, 'branch', '-D', 'side')
hv = pd.read_parquet(r / 'tsd/daily/2026/2026-11.parquet'); hv = hv[(hv['date'] == D[d_i]) & (hv['code'] == 'S001')]['close'].iloc[0]
st, m, _, raw = snap(r, D[N - 2])
lin = g(r, 'rev-list', '--count', 'HEAD', '--', 'tsd'); full = g(r, 'rev-list', '--count', '--full-history', 'HEAD', '--', 'tsd')
rec('E1-C1', '合併繞過：自 11-05 分支 commit「偽造 11-06＋其後全部日子」，再以 merge commit 採用分支版 tsd（HEAD 值 77.77≠已定案的誠實值）',
    'rc5（定案後被改）', st, st == 'rc0',
    f'HEAD S001 11-06 收盤 {hv}；rev-list 預設（歷史簡化）只看到 {lin} 個觸及 tsd 的 commit，--full-history 有 {full} 個；'
    f'first_settled_commits={m["tsd_git"]["first_settled_commits"] if isinstance(m, dict) else m}；late_n={m["tsd_git"]["late_n"] if isinstance(m, dict) else "-"}')
if raw is not None:
    vs, vm = verify(r, raw, m)
    rec('E1-C2', '同上；驗收／閘門重建核對（重做定案核對也用同一 rev-list）', 'rc5', vs, vs == 'rc0', vm[:200])
# C3：合併後每日例行繼續 commit（偽造值留在檔中）
write_tsd(r, DAYS[:N + 1], FORGE); commit(r, 'daily continue (noop)')
st, m, _, _ = snap(r, D[N - 2])
rec('E1-C3', '同上，合併後每日例行繼續 commit', 'rc5', st, st == 'rc0')

# ---------------------------------------------------------------- D 多次修正
r = new_repo('multi'); daily(r, N)
o1 = {(D[d_i], 'S001'): 70.0}; o2 = {(D[d_i], 'S001'): 71.0}
write_tsd(r, DAYS[:N + 1], o1); commit(r, 'late fix 1')
_, msg1, _, _ = snap(r, D[N - 2]); t1 = token_from(msg1, F.LATE_TAG)
with open(r / 'ERRATA.txt', 'a', encoding='utf-8') as f:
    f.write(t1 + '\n')
commit(r, 'accept 1', files=('ERRATA.txt',))
s1, _, _, _ = snap(r, D[N - 2])
write_tsd(r, DAYS[:N + 1], o2); commit(r, 'late fix 2')
s2, msg2, _, _ = snap(r, D[N - 2])
write_tsd(r, DAYS[:N + 1]); commit(r, 'revert to settled')
s3, _, _, _ = snap(r, D[N - 2])
rec('E1-D1', '多次修正：第一次定案後修正經放行 rc0、第二次修正（新摘要）rc5、改回定案值 rc0', 'rc0/rc5/rc0', f'{s1}/{s2}/{s3}', (s1, s2, s3) != ('rc0', 'rc5', 'rc0'))
# D2：定案前（隔天）修正 → 不擋、不留紀錄（設計）
r = new_repo('early'); daily(r, d_i); daily(r, N, over_from={d_i + 1: o1}, start_idx=d_i + 1)
s, m, _, _ = snap(r, D[N - 2])
rec('E1-D2', '定案前（隔一市場日）的修正', 'rc0（設計：以修正後值為準）', s, s != 'rc0', f'late_n={m["tsd_git"]["late_n"] if isinstance(m, dict) else m}')

# ---------------------------------------------------------------- E 偽造「未來市場日」讓竄改值成為第一個定案版本
r = new_repo('fakefuture'); daily(r, d_i - 1)
fake_days = DAYS[:d_i + 1] + [DAYS[d_i] + pd.Timedelta(days=k) for k in (1, 4)]   # 11-06 偽造＋假 11-07(六)、11-10
write_tsd(r, fake_days, FORGE); commit(r, 'daily 11-06 (with fabricated future rows)')
daily(r, N, over_from={d_i + 1: FORGE}, start_idx=d_i + 1)
s, m, _, _ = snap(r, D[N - 2])
rec('E1-E1', '11-06 當天的 commit 夾帶 2 個虛構的未來市場日（含週六）：竄改值即為「第一個定案版本」', 'rc0（R8\' 已揭露「第一版即錯」；但定案不檢查市場日真實性）',
    s, False, f'late_n={m["tsd_git"]["late_n"] if isinstance(m, dict) else m}；定案市場日來自同一份 tsd，未與交叉日曆核對')

# ---------------------------------------------------------------- F 淺層 clone（R17'）
r = new_repo('shallow_src'); daily(r, 15); write_tsd(r, DAYS[:16], FORGE); commit(r, 'late tamper before boundary'); daily(r, N, over_from={16: FORGE}, start_idx=16)
cl = SCR / 'shallow_clone'
subprocess.run(['/usr/bin/git', 'clone', '-q', '--depth', '10', '--no-local', f'file://{r}', str(cl)], env=GENV, capture_output=True)
s, m, _, _ = snap(cl, D[N - 2])
sf, _, _, _ = snap(r, D[N - 2])
rec('E1-F1', '淺層邊界之前的定案後竄改（完整 repo rc5；depth 10 clone）', '完整 rc5；淺層 rc0（R17\' 已揭露）', f'{sf}/{s}', sf != 'rc5',
    '淺層時邊界 commit 即為所有較早日子的「第一個定案版本」；程式不擋淺層，只在錨點不在時擋（測試 repo 無錨點）')

# ---------------------------------------------------------------- G 工作目錄未 commit（每日例行進行中）
r = new_repo('wip'); daily(r, N)
write_tsd(r, DAYS[:N + 1] + [DAYS[N] + pd.Timedelta(days=3)])     # 例行已寫檔、尚未 commit
s, msg, _, _ = snap(r, D[N - 2])
rec('E1-G1', '每日例行已更新 tsd 月檔、尚未 commit 時執行登錄', 'rc5（訊息：先 commit）；屬程序時序，非誤判', s, False, msg[:160])

# ---------------------------------------------------------------- H 列「新增」於定案後（上游補列）
r = new_repo('addrow'); cur = {}
for i in range(N + 1):
    df = frame(DAYS[:i + 1])
    if i < 20:
        df = df[~((df['date'] == D[d_i]) & (df['code'] == 'S002'))]
    root = r / 'tsd' / 'daily'
    df['m'] = df['date'].str.slice(0, 7)
    for mm, x in df.groupby('m'):
        p = root / mm[:4] / f'{mm}.parquet'; p.parent.mkdir(parents=True, exist_ok=True); x.drop(columns='m').to_parquet(p, index=False)
    commit(r, f'daily {D[i]}')
s, msg, _, _ = snap(r, D[N - 2], codes=CODES[:20])
rec('E1-H1', '上游在定案後補一筆原本缺的列（S002 11-06，第 20 日才補）', 'rc5（需總監放行）', s, s != 'rc5', msg[:200])

# ---------------------------------------------------------------- R REFLOG 記號（E5）與 gc（R3'）
r = new_repo('reflog')
out = r / 'fwd'; out.mkdir()
hdr = 'month,regime\n'
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n'); c1 = commit(r, 'rec1', files=('fwd',))
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n2027-01,bear\n'); c2 = commit(r, 'rec2', files=('fwd',))
g(r, 'reset', '-q', '--hard', c1)
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n2027-01,bull\n'); commit(r, 'rec2 rewritten', files=('fwd',))


def chk(rr):
    try:
        an = F.GitAnchor(rr / 'fwd', root=rr, anchor_commit=None, errata_rel='ERRATA.txt')
        F.check_records(rr / 'fwd', an)
        return 'rc0'
    except F.Refused as e:
        return 'rc5:' + str(e)[:120]


s0 = chk(r)
with open(r / 'ERRATA.txt', 'a', encoding='utf-8') as f:
    f.write(f'FWD6-ACCEPT-REFLOG {c2}\n')
commit(r, 'self-accept', files=('ERRATA.txt',))
s1 = chk(r)
rec('E5-R1', '倒帶改判斷（2027-01 bear→bull）→ rc5；同一人把 FWD6-ACCEPT-REFLOG <id> commit 進 ERRATA → 放行', 'rc5 → rc0（技術上不能分辨是否總監）',
    f'{s0[:3]}/{s1[:3]}', s1 == 'rc0', s0)
r2 = new_repo('reflog_gc'); out = r2 / 'fwd'; out.mkdir()
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n'); c1 = commit(r2, 'rec1', files=('fwd',))
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n2027-01,bear\n'); commit(r2, 'rec2', files=('fwd',))
g(r2, 'reset', '-q', '--hard', c1)
(out / 'forward_tracker.csv').write_text(hdr + '2026-12,bull\n2027-01,bull\n'); commit(r2, 'rec2 rewritten', files=('fwd',))
a0 = chk(r2)
g(r2, 'reflog', 'expire', '--expire=now', '--expire-unreachable=now', '--all'); g(r2, 'gc', '-q', '--prune=now')
a1 = chk(r2)
rec('E6-R2', '同上，不寫記號，改以 reflog expire＋gc --prune=now 刪掉物件', 'rc5 → rc0（R3\' 已揭露；只有遠端 push 紀錄能防）', f'{a0[:3]}/{a1[:3]}', False, a0)

with open(OUT / 'e1_git_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=['id', 'scenario', 'expect', 'observed', 'defect', 'detail']); w.writeheader(); w.writerows(RES)
print(f'完成 {len(RES)} 項，缺陷 {sum(r["defect"] for r in RES)}（{time.time() - T0:.0f}s）')
