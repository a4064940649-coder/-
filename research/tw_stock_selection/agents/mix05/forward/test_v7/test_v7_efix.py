#!/usr/bin/env python3
"""FWD-05：MON-56 缺陷 E1～E8 的修正證明（自 test_v6 移植到 v7；FWD-06 預期改變：P1b／P1c／E5 改用 v7 F2 放行格式與 --accept；E2e 改 rc0 並加 E2e2；Repo commit 時間改 1800000000（F5））。原 MON-56 攻擊腳本（agents/data_monitor/mon56/mon56_d5.py、mon56_git.py、mon56_d1_data.py）的情境移植到 v7，
並加上修正後的對照情境。暫存 git repo 一律以 Python 直接寫 git 物件（blob／tree／commit）、refs、reflog（沿用 MON-56 mon56_git.py 的 Repo 寫法）；
不執行任何寫入型 git 指令；v7 只以 /usr/bin/git 唯讀讀取。真實資料只讀；真實 repo 只做唯讀 git。
  E1  tsd 快照綁 git HEAD：P0 對照（偽造面板對誠實 tsd 不符）；P1 工作目錄 tsd 被暫改 → 登錄 rc5；P1b 偽造 tsd 以新 commit 疊在誠實版之上（定案後修正）→ rc5；
      P1c 同 P1b、ERRATA（HEAD）寫入解除記號 → rc0（總監放行路徑）；P5 誠實組：登錄 rc0、驗收 rc0、閘門選定（快照由 git 重建核對）；P6 manifest 記 HEAD commit 與 blob id；
      P7 快照內容／記錄的 commit 被竄改 → verify_snapshot_git 拒；P8 tsd 歷史被改寫（記錄的 commit 不再是 HEAD 祖先）→ 閘門拒；
      P9 登錄後上游修正被 commit → 閘門照選、差異 1 筆（E8）；P9b 工作目錄 tsd 正在更新（未 commit）→ 差異仍以 HEAD 計、不略過（E8）；
      P10 終點未定案（HEAD 的 tsd 在終點之後 <2 市場日）→ rc2；R1 真實 repo 的 tsd（git HEAD）建快照 10-23～12-02：工作目錄＝HEAD、定案核對差異 0。
  E2  真實資料：monthly_check_v7 --month 2026-07（測試參考檔截到 06-30）→ 07-21 除息日依事件檔精確核對 rc0；×1.05、×1.002、漏算股利 → rc4；
      事件檔缺 07-21 → rc2；兩事件來源不一致 → DataError；未支援的事件種類 → Refused；事件前收≠tsd 前收 → DataError。
  E3  容差：官方序列 11-23～12-04 以 2／4／6／7／10 位小數與 repr 追加 → 4 位以上通過、2 位 rc4 且訊息提示位數；單日擾動 2e-6、MON-55 P01 ×0.92／×1.03 → rc4；
      5e-7 通過（容差內）；每日 9e-7 的系統性漂移 29 日累積的最大影響（說明用）。
  E4  淺層 clone 訊息：git fetch --deepen=500 origin <本分支>，並警告不要用不帶分支名的 fetch。
  E5  amend 改了紀錄 → rc5、訊息附解除程序；解除記號只在工作目錄 → 仍 rc5；記號寫進 HEAD 的 ERRATA → 放行；記號 id 不符 → rc5。
  E6  G3b（倒帶改判斷後 git reflog delete --rewrite）→ v7 rc5（fsck 不可達 commit）；G1 合法 amend 不誤擋；G3c fsck 列得出。
  E7  G5（.git/config 的 log.showSignature＋gpg.program）→ rc5 且程式未被執行；即使設定檢查被拿掉，-c 覆寫仍使程式不被執行；includeIf／core.hooksPath → rc5；一般設定 → 通過。
  G6  真實 repo：GitAnchor＋check_records（含 E6 fsck）計時、不誤擋。
python3 -I -B -W ignore test_v7_efix.py > test_v7_efix_stdout.txt（結果 test_v7_efix_results.csv）"""
import os, sys, csv, json, shutil, zlib, hashlib, subprocess, time, re, importlib.util
from pathlib import Path
import numpy as np, pandas as pd

sys.pycache_prefix = '/nonexistent/fwd06_efix_no_pyc'
RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents/mix05'; FWD = MIX5 / 'forward'; T6 = FWD / 'test_v7'
SP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
SCR = SP / 'fwd06_efix'
if SCR.exists():
    shutil.rmtree(SCR)
SCR.mkdir(parents=True)
_s = importlib.util.spec_from_file_location('fwdv7lib', str(FWD / 'v7' / 'fwdv7lib.py')); F = importlib.util.module_from_spec(_s)
sys.modules['fwdv7lib'] = F; _s.loader.exec_module(F)
LD = F.load_module('loader_v7')
exec(compile((T6 / 'v7fixtures.py').read_bytes(), 'v7fixtures.py', 'exec'), globals())
PY = ['python3', '-I', '-B', '-W', 'ignore']
RES = []
T0 = time.time()
Z40 = '0' * 40
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
FWD0 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
FZP = RS / 'agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv'
FZ_RAW = FZP.read_bytes()
FZ = F.read_strict(FZP, ['adj'], data=FZ_RAW)


def rec(item, tid, what, expect, ok, detail):
    RES.append(dict(item=item, id=tid, test=what, expect=expect, passed=bool(ok), detail=str(detail).replace('\n', ' ｜ ')[:900]))
    print(f"[{'PASS' if ok else '★FAIL'}] {item} {tid} {what} → {str(detail)[:400]}  ({time.time() - T0:.0f}s)", flush=True)


def run(args):
    p = subprocess.run([str(a) for a in args], cwd=str(MIX5), capture_output=True, text=True, timeout=3600)
    return p.returncode, (p.stdout + p.stderr).strip()


def last(o, n=1):
    ls = [x for x in o.splitlines() if x.strip()]
    return ' ｜ '.join(ls[-n:]) if ls else ''


def catch(fn):
    try:
        return 'OK', fn()
    except F.NotReady as e:
        return 'NOTREADY', str(e)
    except F.DataError as e:
        return 'DATAERROR', str(e)
    except F.Refused as e:
        return 'REFUSED', str(e)


class Repo:
    """暫存 git repo（沿用 MON-56 mon56_git.py）：Python 直接寫 zlib loose objects、refs、reflog；不執行寫入型 git 指令。"""
    def __init__(self, name):
        self.root = SCR / name
        self.gd = self.root / '.git'
        for d in ('objects', 'refs/heads', 'refs/remotes/origin', 'logs/refs/heads', 'info'):
            (self.gd / d).mkdir(parents=True, exist_ok=True)
        (self.gd / 'HEAD').write_text('ref: refs/heads/main\n')
        (self.gd / 'config').write_text('[core]\n\trepositoryformatversion = 0\n\tbare = false\n\tlogallrefupdates = true\n[gc]\n\tauto = 0\n')
        self.t = 1800000000            # FWD-06：F5 要求 tsd commit 時間不早於其市場日（原 1767000000＝2025-12-29 早於資料日）

    def obj(self, typ, data):
        h = hashlib.sha1(f'{typ} {len(data)}\0'.encode() + data).hexdigest()
        p = self.gd / 'objects' / h[:2] / h[2:]
        if not p.exists():
            p.parent.mkdir(exist_ok=True)
            p.write_bytes(zlib.compress(f'{typ} {len(data)}\0'.encode() + data, 1))
        return h

    def tree(self, files):
        sub, ents = {}, []
        for k, v in files.items():
            if '/' in k:
                a, b = k.split('/', 1); sub.setdefault(a, {})[b] = v
            else:
                ents.append((k, '100644', self.obj('blob', v)))
        for a, fs in sub.items():
            ents.append((a, '40000', self.tree(fs)))
        ents.sort(key=lambda e: e[0] + ('/' if e[1] == '40000' else ''))
        return self.obj('tree', b''.join(f'{m} {n}'.encode() + b'\0' + bytes.fromhex(h) for n, m, h in ents))

    def commit(self, files, parents=(), msg='c', extra_hdr=b''):
        self.t += 60
        tr = self.tree(files)
        body = f'tree {tr}\n'.encode() + b''.join(f'parent {p}\n'.encode() for p in parents)
        body += f'author A <a@x> {self.t} +0000\ncommitter A <a@x> {self.t} +0000\n'.encode() + extra_hdr + f'\n{msg}\n'.encode()
        return self.obj('commit', body)

    def set_ref(self, ref, new, msg):
        p = self.gd / ref
        old = p.read_text().strip() if p.exists() else Z40
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(new + '\n')
        line = f'{old} {new} A <a@x> {self.t} +0000\t{msg}\n'
        for lg in ([self.gd / 'logs' / ref] + ([self.gd / 'logs/HEAD'] if ref == 'refs/heads/main' else [])):
            lg.parent.mkdir(parents=True, exist_ok=True)
            with open(lg, 'a') as f:
                f.write(line)

    def checkout(self, files):
        for k, v in files.items():
            p = self.root / k; p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(v)

    def anchor_try(self, anchor_commit, errata=True):
        try:
            a = F.GitAnchor(self.root / 'fwd', root=self.root, anchor_commit=anchor_commit, errata_rel='ERRATA.txt' if errata else None)
            F.check_records(self.root / 'fwd', a)
            return 'pass', f'reflog_only={len(a.reflog_only)}；不可達核對 {getattr(a, "unreach_checked", None)}；放行 {getattr(a, "reflog_accepted", [])}'
        except F.Refused as e:
            return 'rc5', str(e)
        except Exception as e:
            return f'crash:{type(e).__name__}', str(e)


def tree_files(root, prefix):
    return {f'{prefix}/{p.relative_to(root).as_posix()}': p.read_bytes() for p in sorted(Path(root).rglob('*.parquet'))}


# ======================================================================================== E1（MON-56 mon56_d5.py 移植＋修正對照）
CA = SCR / 'cache_A'
shutil.copytree(SP / 'mon54_e2e' / 'cache_A', CA)
eo = pd.read_csv(CA / 'e50_ohlc.csv', parse_dates=['date']).set_index('date')
with np.load(CA / 'panel_cs.npz', allow_pickle=False) as z:
    P0 = {k: z[k].copy() for k in z.files}
with np.load(CA / 'innov.npz', allow_pickle=False) as z:
    I_IDX = pd.DatetimeIndex(z['IDX'])
PIDX = pd.DatetimeIndex(P0['IDX']); PCOLS = np.asarray(P0['COLS']).astype(str)
ul = min(PIDX[-1], I_IDX[-1])
post = eo.index[(eo.index > FZ.index[-1]) & (eo.index <= ul)]
_e = [float(FZ['adj'].iloc[-1])]
for i, d in enumerate(post):
    prev = FZ.index[-1] if i == 0 else post[i - 1]
    _e.append(_e[-1] * float(eo.loc[d, 'close']) / float(eo.loc[prev, 'close']))
E50 = SCR / 'e50_A.csv'
E50.write_bytes(FZ_RAW + ''.join(f'{d.date()},{v!r}\n' for d, v in zip(post, _e[1:])).encode())
newd = [d for d in PIDX if d > pd.Timestamp('2026-10-30')]


def build_tsd(root, P, pad=True):
    (root / '2026').mkdir(parents=True); (root / '2027').mkdir()
    shutil.copy2(RS / 'raw/tsd_extra/daily/2026/2026-10.parquet', root / '2026' / '2026-10.parquet')
    parts = {}
    for d in newd:
        ti = PIDX.get_loc(d)
        ok = np.isfinite(P['C'][ti])
        df = pd.DataFrame(dict(date=d.strftime('%Y-%m-%d'), code=PCOLS[ok], market=np.where(P['MK'][ti, ok] == 2, 'tpex', 'twse'), open=P['O'][ti, ok], high=P['H'][ti, ok],
                               low=P['L'][ti, ok], close=P['C'][ti, ok], volume=P['VOL'][ti, ok], amount=P['AMT'][ti, ok], change=P['CHG'][ti, ok]))
        pc = float(eo['close'][eo.index < d].iloc[-1])
        df = pd.concat([df, pd.DataFrame([dict(date=d.strftime('%Y-%m-%d'), code='0050', market='twse', open=float(eo.loc[d, 'open']), high=float(eo.loc[d, 'high']),
                                               low=float(eo.loc[d, 'low']), close=float(eo.loc[d, 'close']), volume=1e7, amount=1e9, change=float(eo.loc[d, 'close']) - pc)])],
                       ignore_index=True)
        parts.setdefault((d.year, d.month), []).append(df)
    for (yy, mm), ps in parts.items():
        pd.concat(ps, ignore_index=True).to_parquet(root / f'{yy}' / f'{yy}-{mm:02d}.parquet', index=False)
    if pad:
        pad_settle(root)               # E1：終點 01-08 之後再 2 個市場日（tsd 已再 commit 2 日）
    return root


TSD_H = build_tsd(SCR / 'tsd_honest', P0)
CODE = '2352'
j = int(np.where(PCOLS == CODE)[0][0])
fw = PIDX >= F.FWD_SEG_START
PX = {k: v.copy() for k, v in P0.items()}
PX['AMT'][fw, j] = np.where(np.isfinite(PX['AMT'][fw, j]), 1.0, PX['AMT'][fw, j])
CX = SCR / 'cache_X'; CX.mkdir()
np.savez_compressed(CX / 'panel_cs.npz', **PX)
del PX
shutil.copy2(CA / 'innov.npz', CX / 'innov.npz'); shutil.copy2(CA / 'e50_ohlc.csv', CX / 'e50_ohlc.csv')
TSD_X = SCR / 'tsd_forged'
shutil.copytree(TSD_H, TSD_X)
for f in sorted(TSD_X.rglob('*.parquet')):
    x = pd.read_parquet(f)
    m = (x['code'].astype(str) == CODE) & (pd.to_datetime(x['date'].astype(str).str[:10]) >= F.FWD_SEG_START) & pd.to_numeric(x['amount'], errors='coerce').notna()
    if m.any():
        x.loc[m, 'amount'] = 1.0; x.to_parquet(f, index=False)
FH, FX = tree_files(TSD_H, 'tsd'), tree_files(TSD_X, 'tsd')
print(f'輸入就緒：cache_A／cache_X（{CODE} AMT→1，{int(fw.sum())} 日）、e50 到 {post[-1].date()}、tsd 誠實／偽造各 {len(FH)} 個月檔；{time.time() - T0:.0f}s', flush=True)

seg_h = F.segment_compare(CX, ul, F.live_tsd(TSD_H))
rec('E1', 'P0', '對照（MON-56 P0）：cache_X 對誠實 tsd 比對', '不符（偽造被抓）', not seg_h['ok'] and seg_h['n_mismatch'] > 0, f"不符 {seg_h['n_mismatch']} 筆")


def reg(cache, out, sim, repo, note='', extra=()):
    return run(PY + ['forward/v7/register_inputs_v7.py', '--panel-cache', cache, '--e50', E50, '--out-dir', out, '--anchor-sim', sim, '--note', note,
                     '--tsd-daily', repo.root / 'tsd', '--tsd-git-repo', repo.root, *extra])


def rel_errata(kind, oid, head='', reason='上游合法修正（模擬）'):
    return (head + f'\n{F.REL_SECTION}\nFWD7-ACCEPT-{kind} {oid} 2026-12-07 理由：{reason} 核准：總監\n').encode()


def acc(cache, out, sim, repo):
    return run(PY + ['forward/v7/acceptance_check_v7.py', '--panel-cache', cache, '--e50', E50, '--out-dir', out, '--anchor-sim', sim,
                     '--tsd-daily', repo.root / 'tsd', '--tsd-git-repo', repo.root, '--skip-b'])


def gate(out, sim, repo):
    try:
        r_, a_, _, sg = LD.real_gate(Path(out), F.SimAnchor(Path(sim), Path(out)), '2026-12-31', F.load_hist_ref(), tsd_root=repo.root / 'tsd', tsd_git_repo=repo.root)
        return 'SELECTED', r_, sg
    except F.Refused as ex:
        return 'REFUSED', str(ex), None


# P1：誠實 tsd 已 commit（HEAD），登錄當下工作目錄被暫改成偽造版
r1 = Repo('tsd_r1')
c_h = r1.commit(FH, msg='tsd honest'); r1.set_ref('refs/heads/main', c_h, 'commit (initial): tsd')
r1.checkout(FX)
O1, S1 = SCR / 'o1', SCR / 's1'; O1.mkdir()
rc, o = reg(CX, O1, S1, r1, 'P1')
rec('E1', 'P1', 'MON-56 P1：登錄當下工作目錄 tsd 被暫時改成與偽造面板一致（HEAD＝誠實版）', 'rc5（E1：工作目錄≠HEAD），未寫任何紀錄',
    rc == 5 and 'E1' in o and not any(O1.iterdir()), last(o)[:300])
# P1b：偽造 tsd 以新 commit 疊在誠實版之上（＝事後「修正」tsd 以配合面板）
r1.checkout(FX)
c_x = r1.commit(FX, [c_h], msg='tsd "revision"'); r1.set_ref('refs/heads/main', c_x, 'commit: tsd revision')
rc, o = reg(CX, O1, S1, r1, 'P1b')
m16 = re.search(r'差異摘要前 16 碼 ([0-9a-f]{16})', o)
rcx, ox = reg(CX, O1, S1, r1, 'P1b-explain', ('--explain',))
mlate = re.search(r'完整摘要 ([0-9a-f]{64})', ox)
rec('E1', 'P1b', '偽造 tsd 已 commit（疊在誠實版之上；偽造日在誠實版中已定案）；再以 --explain 取完整摘要',
    'rc5（E1：定案後修正）；訊息只附摘要前 16 碼、不附可複製的完整記號（F2）；--explain 印完整摘要、仍 rc5 不寫檔',
    rc == 5 and m16 is not None and not re.search(r'FWD[67]-ACCEPT-\S+ [0-9a-f]{40}', o) and rcx == 5 and mlate is not None and mlate.group(1) not in o
    and mlate.group(1).startswith(m16.group(1)) and not any(O1.iterdir()), last(o)[:300])
# P1c：總監放行路徑（ERRATA.txt 在 HEAD 寫入解除記號）→ 可登錄；記錄 late_n 與 late_accepted
if mlate:
    FXE = dict(FX, **{'ERRATA.txt': rel_errata('TSD-LATE', mlate.group(1), f'模擬：{CODE} 10-23 起成交值為上游合法修正。')})
    r1.checkout(FXE)
    c_xe = r1.commit(FXE, [c_x], msg='errata'); r1.set_ref('refs/heads/main', c_xe, 'commit: errata')
    rc0_, o0_ = reg(CX, O1, S1, r1, 'P1c-noack')
    rc, o = reg(CX, O1, S1, r1, 'P1c', ('--accept', mlate.group(1)[:16]))
    jm = json.loads((O1 / 'inputs_manifest_v6_1.json').read_text()) if (O1 / 'inputs_manifest_v6_1.json').exists() else {}
    tg_ = (jm.get('tsd_snapshot') or {}).get('tsd_git') or {}
    rec('E1', 'P1c', '同 P1b，ERRATA.txt「FWD7 放行」章節以單獨 commit 寫入該差異摘要的放行行（v7 F2 格式）；先不帶、再帶 --accept 前 16 碼',
        '不帶 --accept → rc5；帶 → rc0；manifest 記 late_n＞0、late_accepted、release（commit＝引入的 ERRATA commit）',
        rc0_ == 5 and rc == 0 and tg_.get('late_n', 0) > 0 and tg_.get('late_accepted') is True and (tg_.get('release') or {}).get('commit') == c_xe,
        f"不帶 rc{rc0_}；帶 rc{rc}；late_n {tg_.get('late_n')}；release {str((tg_.get('release') or {}).get('commit'))[:12]}；{last(o)[:200]}")
else:
    rec('E1', 'P1c', 'ERRATA 放行路徑', 'rc0', False, '前一步未給記號')

# P5：誠實組（HEAD＝誠實、工作目錄＝HEAD）→ 登錄、驗收、閘門
r3 = Repo('tsd_r3')
c3 = r3.commit(FH, msg='tsd honest'); r3.set_ref('refs/heads/main', c3, 'commit (initial): tsd')
r3.checkout(FH)
O3, S3 = SCR / 'o3', SCR / 's3'; O3.mkdir()
rc1, o1 = reg(CA, O3, S3, r3, '誠實組'); F.sim_commit(O3, S3)
rc2, o2 = acc(CA, O3, S3, r3); F.sim_commit(O3, S3)
J = json.loads((O3 / 'acceptance_v6_1.json').read_text()) if (O3 / 'acceptance_v6_1.json').exists() else {}
g = gate(O3, S3, r3)
rec('E1', 'P5', 'MON-56 P5 對照：誠實組以暫存 git repo 的 tsd（HEAD）登錄、驗收、閘門', '登錄 rc0、驗收 rc0 PASS、閘門選定 #1；快照由 git 重建核對',
    rc1 == 0 and rc2 == 0 and J.get('status') == 'PASS' and g[0] == 'SELECTED' and '重建' in (g[2] or {}).get('git_check', ''),
    f"登錄 rc{rc1}；驗收 rc{rc2} {J.get('status')}；閘門 {g[0]} {(g[2] or {}).get('git_check', g[1] if g[0] != 'SELECTED' else '')[:160]}；JSON tsd_git_check {str(J.get('tsd_git_check'))[:80]}")
Jm = json.loads((O3 / 'inputs_manifest_v6_1.json').read_text()) if (O3 / 'inputs_manifest_v6_1.json').exists() else {}
tgm = (Jm.get('tsd_snapshot') or {}).get('tsd_git') or {}
blob_ok = bool(tgm.get('files')) and all(inf['oid'] == F.git_blob_id(FH[f'tsd/{k}']) for k, inf in tgm.get('files', {}).items())
regrow = (F.read_rows(O3 / 'inputs_registry_v6.csv') or [{}])[0]
rec('E1', 'P6', 'MON-56 P6：快照 meta 把來源 tsd 綁到 git 已 commit 版本', 'manifest 記 HEAD commit＝暫存 repo HEAD、每個月檔 blob id＝git blob 公式；registry 記 tsd_git_commit',
    tgm.get('head_commit') == c3 and blob_ok and regrow.get('tsd_git_commit') == c3, f"head {str(tgm.get('head_commit'))[:12]}；月檔 {list(tgm.get('files', {}))}；blob 相符 {blob_ok}")
# P7：快照內容／記錄的 commit 被竄改（函式層）
if Jm:
    tgo = F.make_tsd_git(F.SimAnchor(S3, O3), tsd_daily=r3.root / 'tsd', tsd_git_repo=r3.root)
    codes = LD.panel_cols(str(CA))
    snap = F.load_snapshot(O3 / regrow['tsd_snapshot_file'], regrow['tsd_snapshot_sha256'], Jm['tsd_snapshot'])
    st0, m0 = catch(lambda: F.verify_snapshot_git(tgo, snap, codes))
    df2 = snap['df'].copy(); k = df2.index[(df2['code'] == CODE)][3]; df2.loc[k, 'amount'] = 1.0
    st1, m1 = catch(lambda: F.verify_snapshot_git(tgo, dict(snap, df=df2), codes))
    meta2 = json.loads(json.dumps(snap['meta'])); meta2['tsd_git']['head_commit'] = 'f' * 40
    st2, m2 = catch(lambda: F.verify_snapshot_git(tgo, dict(snap, meta=meta2), codes))
    meta3 = json.loads(json.dumps(snap['meta'])); _k0 = list(meta3['tsd_git']['files'])[0]; meta3['tsd_git']['files'][_k0]['oid'] = '1' * 40
    st3, m3 = catch(lambda: F.verify_snapshot_git(tgo, dict(snap, meta=meta3), codes))
    rec('E1', 'P7', '快照檔內容（一列 AMT）、記錄的 commit、記錄的 blob id 分別被竄改（模擬同時改快照檔與登錄 sha）', '原樣通過；三種竄改皆 Refused',
        st0 == 'OK' and st1 == st2 == st3 == 'REFUSED', f'{st0}｜{m1[:120]}｜{m2[:120]}｜{m3[:100]}')
# P9：登錄後上游修正被 commit（新 commit）→ 閘門照選、差異記錄（E8）
x = pd.read_parquet(TSD_H / '2026' / '2026-11.parquet')
mm = (x['code'].astype(str) == '2330') & (x['date'].astype(str).str[:10] == '2026-11-16')
x.loc[mm, 'close'] = x.loc[mm, 'close'] + 0.5
TSD_R = SCR / 'tsd_rev'; shutil.copytree(TSD_H, TSD_R); x.to_parquet(TSD_R / '2026' / '2026-11.parquet', index=False)
FR = tree_files(TSD_R, 'tsd')
c3r = r3.commit(FR, [c3], msg='tsd upstream revision'); r3.set_ref('refs/heads/main', c3r, 'commit: revision')
r3.checkout(FR)
g9 = gate(O3, S3, r3)
rv = (g9[2] or {}).get('revisions', ([], ''))
rec('E1', 'P9', '登錄後上游修正（2330 11-16 收盤 +0.5）被 commit → 閘門', '選定 #1；committed_revisions 1 筆（current＝HEAD 已 commit 版本）',
    g9[0] == 'SELECTED' and len(rv[0]) == 1 and rv[0][0]['field'] == 'close', f"{g9[0]}；{rv[1][:160]}；{rv[0][:1]}")
# P9b：工作目錄 tsd 正在更新（未 commit 的改動）→ 比對以 HEAD 為準，不略過
y = pd.read_parquet(TSD_R / '2026' / '2026-11.parquet'); y['close'] = y['close'] + 1.0
(r3.root / 'tsd' / '2026' / '2026-11.parquet').write_bytes(b'')
y.to_parquet(r3.root / 'tsd' / '2026' / '2026-11.parquet', index=False)
g9b = gate(O3, S3, r3)
rv = (g9b[2] or {}).get('revisions', ([], ''))
rec('E1', 'P9b', 'MON-56 E8：閘門執行時工作目錄 tsd 正在更新（全部收盤 +1、未 commit）', '選定 #1；差異仍為 HEAD 的 1 筆（不因 tsd 更新而略過）',
    g9b[0] == 'SELECTED' and len(rv[0]) == 1, f"{g9b[0]}；{rv[1][:160]}")
r3.checkout(FR)
# P8：tsd 歷史被改寫（另起一個無父 commit 當 HEAD；記錄的 commit 不再是 HEAD 祖先）
c3x = r3.commit(FX, [], msg='rewritten history'); r3.set_ref('refs/heads/main', c3x, 'reset: rewrite')
r3.checkout(FX)
g8 = gate(O3, S3, r3)
rec('E1', 'P8', 'tsd 歷史被改寫（force：HEAD 換成另一條不含登錄 commit 的歷史，內容為偽造版）', '閘門 Refused（記錄的 commit 不是 HEAD 祖先）',
    g8[0] == 'REFUSED' and '祖先' in g8[1], g8[1][:250] if g8[0] == 'REFUSED' else g8[0])
# P10：未定案
TSD_U = build_tsd(SCR / 'tsd_unsettled', P0, pad=False)
r4 = Repo('tsd_r4'); FU = tree_files(TSD_U, 'tsd')
c4 = r4.commit(FU, msg='tsd'); r4.set_ref('refs/heads/main', c4, 'commit (initial): tsd'); r4.checkout(FU)
O4, S4 = SCR / 'o4', SCR / 's4'; O4.mkdir()
rc, o = reg(CA, O4, S4, r4, 'P10')
rec('E1', 'P10', 'HEAD 的 tsd 只到快照終點 01-08（其後 0 個市場日）', 'rc2（未定案），未寫', rc == 2 and '定案' in o and not any(O4.iterdir()), last(o)[:250])
del P0, FH, FX, FR, FU
# R1：真實 repo（唯讀）：git HEAD 的 tsd 建快照
t1 = time.time()
try:
    tgr = F.make_tsd_git(F.GitAnchor(F.FWD), official=True)
    st, out = catch(lambda: F.make_tsd_snapshot(tgr, '2026-10-23', '2026-12-02', ['2330', '2317', '1101', '2454']))
    tgi = out[1]['tsd_git'] if st == 'OK' else {}
    rec('E1', 'R1', '真實 repo：make_tsd_snapshot(GitTsd 正式＝raw/tsd_extra/daily＠HEAD, 10-23～12-02)', '通過（工作目錄＝HEAD、終點已定案、定案核對差異 0）',
        st == 'OK' and tgi.get('late_n') == 0, f"{st}；HEAD {str(tgi.get('head_commit'))[:12]}；歷史 commit {tgi.get('history_commits')}；定案於 {tgi.get('settled_by')}；"
        f"late {tgi.get('late_n')}；{time.time() - t1:.1f}s" if st == 'OK' else out[:300])
except F.Refused as ex:
    rec('E1', 'R1', '真實 repo 快照', '通過', False, str(ex)[:300])

# ======================================================================================== E2（真實資料；MON-56 S07b～S10 的修正對照）
REF0630 = SCR / 'ref0630.csv'
REF0630.write_bytes(FZ_RAW[:FZ_RAW.index(b'\n2026-07-01,') + 1])


def mc(e50p, extra=(), month='2026-07'):
    trk = SCR / f'trk_{len(RES)}.csv'
    rc, o = run(PY + ['forward/v7/monthly_check_v7.py', '--month', month, '--e50', e50p, '--e50-ref', REF0630, '--tracker', trk, '--dry', *extra])
    return rc, o, trk.exists()


rc, o, wrote = mc(FZP)
rec('E2', 'E2a', 'monthly_check_v7 --month 2026-07（真實含息檔到 11-20、測試參考檔截到 06-30、真實 tsd、git HEAD 事件檔）', 'rc0；07-21 除息日依事件檔精確核對（息 0.6）',
    rc == 0 and '2026-07-21（息 0.6' in o and '精確核對' in o and not wrote, [x for x in o.splitlines() if 'D1' in x][:1])
FZd = FZ['adj']
_t = F._e50_tsd(F.live_tsd(), pd.Timestamp('2026-07-10'), pd.Timestamp('2026-07-21'))
d_x = pd.Timestamp('2026-07-21'); d_p = _t.index[_t.index < d_x][-1]
for tid, lab, fac in (('E2b', '含息日報酬 ×1.05（MON-56 S08b）', 1.05), ('E2c', '含息日報酬 ×1.002（股利誤差約 0.2%）', 1.002),
                      ('E2d', '漏算整筆股利（含息日報酬＝價格報酬；MON-56 S09）',
                       (float(_t.loc[d_x, 'close']) / float(_t.loc[d_p, 'close'])) / (float(FZd[d_x]) / float(FZd[d_p])))):
    ser = FZd.copy(); ser[ser.index >= d_x] *= fac
    p = SCR / f'e50_{tid}.csv'
    p.write_bytes(REF0630.read_bytes() + b''.join(f'{d.date()},{v!r}\n'.encode() for d, v in ser.items() if d > pd.Timestamp('2026-06-30')))
    rc, o, wrote = mc(p)
    rec('E2', tid, f'2026-07-21 除息日 {lab}（之後各日報酬不變）', 'rc4（E2：close_x／(close_p−息) 精確核對；v5 寬鬆界限會放行）',
        rc == 4 and '2026-07-21' in o and not wrote, last(o)[:250])
EVT = SCR / 'events_no0721.csv'
_evraw = (RS / 'raw/e50_tr_official/etf_0050_events.csv').read_bytes().decode('utf-8')
EVT.write_text(''.join(l for l in _evraw.splitlines(True) if not l.startswith('2026-07-21')), encoding='utf-8')
rc, o, wrote = mc(FZP, ('--events', EVT))
rec('E2', 'E2e', '事件檔（測試替代檔）缺 2026-07-21，但 TWT49U（git HEAD）有該日息 0.6、tsd 當日顯示除息（FWD-06 F8：v7 預期改變，v6 為 rc2）',
    'rc0（v7：股利以 TWT49U 為必要來源，事件檔只在分割／含糊日必要）', rc == 0 and not wrote, last(o)[:250])
import gzip as _gz
TWD = SCR / 'twt_no0721'
shutil.copytree(RS / 'raw/twt49u/twse-exright', TWD)
_tf = TWD / '2026' / '2026-07.csv.gz'
_tl = _gz.decompress(_tf.read_bytes()).decode('utf-8').splitlines(True)
_tf.write_bytes(_gz.compress(''.join(l for l in _tl if not (l.startswith('2026-07-21') and ',0050,' in l)).encode('utf-8')))
rc, o, wrote = mc(FZP, ('--twt-dir', TWD))
rec('E2', 'E2e2', 'TWT49U（測試替代檔）缺 2026-07-21 的 0050 息、事件檔有（F3：息事件必須 TWT49U 有該日；該月已 commit）', 'rc4（兩來源不一致）',
    rc == 4 and '2026-07-21' in o and not wrote, last(o)[:250])
EVB = SCR / 'events_bad0721.csv'
EVB.write_text(''.join((l.replace(',0.6,', ',0.61,', 1) if l.startswith('2026-07-21') else l) for l in _evraw.splitlines(True)), encoding='utf-8')
st, msg = catch(lambda: F.load_e50_events(events_path=EVB, twt_dir=RS / 'raw/twt49u/twse-exright', start='2026-07-01', end='2026-07-31'))
rec('E2', 'E2f', '兩事件來源不一致（etf_0050_events 07-21 息 0.61、TWT49U 0.6）', 'DataError（rc4；事件來源互相矛盾）', st == 'DATAERROR' and '不一致' in msg,
    msg[:200] if isinstance(msg, str) else msg)
src = F.live_tsd()
e_h = FZ.copy()
ev_good, _ = F.load_e50_events(F.GitAnchor(F.FWD), start='2026-07-01', end='2026-11-20')
ev_kind = ev_good.derive({d: dict(v, kind='權') for d, v in ev_good.items()})
st, msg = catch(lambda: F.e50_fwd_check(e_h, pd.Timestamp('2026-06-30'), src, ev_kind))
rec('E2', 'E2g', '事件種類不是「息／分割」（例：配股「權」）', 'Refused（v7 不自動核對，人工處理）', st == 'REFUSED' and '不支援' in msg, msg[:200])
ev_pc = ev_good.derive({d: dict(v, prev_close=v['prev_close'] + 0.05) for d, v in ev_good.items()})
st, msg = catch(lambda: F.e50_fwd_check(e_h, pd.Timestamp('2026-06-30'), src, ev_pc))
rec('E2', 'E2h', '事件檔前收與 tsd 前一成交日收盤不同（+0.05）', 'DataError', st == 'DATAERROR' and '前收' in msg, msg[:200])

# ======================================================================================== E3（交付格式與容差；MON-56 S11、MON-55 D1 攻擊）
OFF = pd.read_csv(RS / 'raw/e50_tr_official/etf_0050_tr.csv', dtype={'adj': str})
OFF['date'] = pd.to_datetime(OFF['date'])
offp = OFF[OFF['date'] > FZ.index[-1]].set_index('date')['adj'].astype(float)
ev_e3, _ = F.load_e50_events(F.GitAnchor(F.FWD), start=FZ.index[-1] + pd.Timedelta(days=1), end=offp.index[-1])


def e3(vals, fmt):
    raw = FZ_RAW + ''.join(f'{d.date()},{fmt(v)}\n' for d, v in vals.items()).encode()
    p = SCR / 'e3.csv'; p.write_bytes(raw)
    e = F.read_strict(p, ['adj'], data=raw)
    return catch(lambda: F.e50_fwd_check(e, FZ.index[-1], src, ev_e3, raw=raw))


for dec in (2, 4, 6, 7, 10):
    st, msg = e3(offp, lambda v, dec=dec: f'{v:.{dec}f}')
    exp_ok = dec >= 4
    rec('E3', f'S11-{dec}', f'官方含息序列 {offp.index[0].date()}～{offp.index[-1].date()}（{len(offp)} 列）以 {dec} 位小數追加（v5：≤6 位 rc4）',
        '通過' if exp_ok else 'rc4，訊息提示新增列小數位數（SPEC_v7 四-1）', (st == 'OK') if exp_ok else (st == 'DATAERROR' and '小數' in msg), msg[:220])
st, msg = e3(offp, repr)
rec('E3', 'S11-repr', '同上以 Python repr 追加', '通過', st == 'OK', msg[:150])
k5 = offp.index[5]
for tid, fac, exp in (('T1', 1 + 5e-7, 'OK'), ('T2', 1 + 2e-6, 'DATAERROR'), ('T3', 1 - 2e-6, 'DATAERROR'), ('P01a', 0.92, 'DATAERROR'), ('P01b', 1.03, 'DATAERROR')):
    v = offp.copy(); v[v.index >= k5] *= fac
    st, msg = e3(v, repr)
    rec('E3', tid, f'{k5.date()} 起含息值 ×{fac:.7g}（單日報酬偏 {fac - 1:+.1e}）' + ('；MON-55 P01 攻擊' if tid.startswith('P01') else ''),
        '通過（容差內）' if exp == 'OK' else 'rc4', st == exp and (exp == 'OK' or str(k5.date()) in msg), msg[:200])
v = offp.copy()
drift = np.cumprod(np.full(len(v), 1 + 9e-7))
st, msg = e3(v * drift, repr)
rec('E3', 'T4', f'系統性漂移：每日報酬 ×(1＋9e-7)、{len(v)} 日（每日都在容差內）', f'通過；累積偏差 {drift[-1] - 1:.2e}（29 日上限約 2.9e-5，遠小於判斷門檻的影響量級）',
    st == 'OK', f'{st}；累積 {drift[-1] - 1:.3e}')

# ======================================================================================== E4～E7（暫存 git repo；MON-56 mon56_git.py 移植）
HDR = b'run_utc,row_type,decision_date,regime\n'
ROW_BEAR = b'2026-12-31T13:00:00Z,decision,2026-12-31,bear\n'
ROW_BULL = b'2026-12-31T13:00:00Z,decision,2026-12-31,bull\n'
BASE = {'fwd/README.txt': b'x\n', 'other/a.txt': b'a\n'}
# E4
r = Repo('g_e4')
c0 = r.commit(BASE, msg='x'); r.set_ref('refs/heads/main', c0, 'commit (initial)')
r.checkout(BASE); (r.gd / 'shallow').write_text(c0 + '\n')
try:
    F.GitAnchor(r.root / 'fwd', root=r.root, anchor_commit='b' * 40); st, msg = 'pass', ''
except F.ShallowClone as e:
    st, msg = 'shallow', str(e)
except F.Refused as e:
    st, msg = 'rc5', str(e)
rec('E4', 'E4a', 'MON-56 G4／E4：淺層 clone 不含錨點時的指引', '訊息只取本分支：git fetch --deepen=500 origin main（本 repo 分支），並警告不要用不帶分支名的 fetch',
    st == 'shallow' and 'git fetch --deepen=500 origin main' in msg and '不帶分支名' in msg, msg[:300])
# E5（G2）
r = Repo('g_e5')
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
c1 = r.commit(dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR}), [c0], 'decision'); r.set_ref('refs/heads/main', c1, 'commit: decision')
f2 = dict(BASE, **{'fwd/forward_tracker.csv': HDR + b'2026-12-31T13:30:00Z,decision,2026-12-31,bear\n'})
c1b = r.commit(f2, [c0], 'decision (amend)'); r.set_ref('refs/heads/main', c1b, 'commit (amend): decision')
r.checkout(f2)
g1, m1 = r.anchor_try(c0)
F.set_operator(accept=[c1[:12]])
r.checkout({'ERRATA.txt': rel_errata('REFLOG', c1)})
g2, m2 = r.anchor_try(c0)
f3 = dict(f2, **{'ERRATA.txt': rel_errata('REFLOG', c1, '12-31 列 amend 揭露。')})
c2 = r.commit(f3, [c1b], 'errata'); r.set_ref('refs/heads/main', c2, 'commit: errata')
g3, m3 = r.anchor_try(c0)
F.set_operator(accept=[])
g3n, m3n = r.anchor_try(c0)
F.set_operator(accept=[c1[:12]])
f4 = dict(f2, **{'ERRATA.txt': rel_errata('REFLOG', c1[:-1] + '0')})
r.checkout(f4)
c3_ = r.commit(f4, [c2], 'errata wrong id'); r.set_ref('refs/heads/main', c3_, 'commit: errata2')
g4, m4 = r.anchor_try(c0)
rec('E5', 'E5a', 'MON-56 G2：amend 改了紀錄列後跑 v7', 'rc5，訊息寫明 gc.auto＝0 不會自動過期與 v7 放行程序（F2：不附可複製的完整記號）',
    g1 == 'rc5' and 'FWD7 放行' in m1 and '不會自動消失' in m1 and c1 not in m1, m1[:300])
rec('E5', 'E5b', '解除記號只寫在工作目錄的 ERRATA.txt（未 commit）', 'rc5（只認 HEAD 版本）', g2 == 'rc5', m2[:120])
rec('E5', 'E5c', '放行行（v7 F2 格式、被取代 commit 的完整 id）以只改 ERRATA.txt 的 commit 寫進 HEAD，命令列 --accept 前 12 碼', '放行', g3 == 'pass' and c1 in m3, m3[:200])
rec('E5', 'E5c2', '同 E5c，但命令列未帶 --accept（F2：須執行者確認）', 'rc5', g3n == 'rc5' and '--accept' in m3n, m3n[:200])
rec('E5', 'E5d', 'ERRATA 記號的 commit id 不符（最後一碼不同）', 'rc5', g4 == 'rc5', m4[:120])
F.set_operator(accept=[])
# E6（G1、G3a、G3b、G3c）
r = Repo('g_e6a')
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
f1 = dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR})
c1 = r.commit(f1, [c0], 'decision'); r.set_ref('refs/heads/main', c1, 'commit: decision')
f1b = dict(f1, **{'fwd/monthly_check_v7_log.txt': b'log\n'})
c1b = r.commit(f1b, [c0], 'decision + log'); r.set_ref('refs/heads/main', c1b, 'commit (amend): decision + log')
r.checkout(f1b)
g, m = r.anchor_try(c0)
rec('E6', 'G1', 'MON-56 G1：合法 amend（紀錄內容不變、補 log）', 'pass（不可達 commit 的紀錄＝HEAD，不誤擋）', g == 'pass', m[:200])
r = Repo('g_e6b')
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
c1 = r.commit(dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR}), [c0], 'bear'); r.set_ref('refs/heads/main', c1, 'commit: bear')
r.set_ref('refs/heads/main', c0, 'reset: moving to HEAD~1')
fu = dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BULL})
c2 = r.commit(fu, [c0], 'bull'); r.set_ref('refs/heads/main', c2, 'commit: bull')
r.checkout(fu)
g, m = r.anchor_try(c0)
rec('E6', 'G3a', 'MON-56 G3a：分支倒帶後重寫 12 月判斷 bear→bull', 'rc5', g == 'rc5', m[:200])
for lg in (r.gd / 'logs/HEAD', r.gd / 'logs/refs/heads/main'):
    ls_, outl, prev = lg.read_text().splitlines(True), [], Z40
    for l in ls_:
        o_, n_ = l.split()[:2]
        if n_ == c1:
            continue
        outl.append(l.replace(o_, prev, 1)); prev = n_
    lg.write_text(''.join(outl))
g, m = r.anchor_try(c0)
rec('E6', 'G3b', 'MON-56 G3b：同 G3a，再刪 reflog 中指向舊 commit 的項目（git reflog delete --rewrite 的效果）', 'v7：rc5（fsck 不可達 commit 內容涵蓋核對；v5 通過）',
    g == 'rc5' and c1[:12] in m, m[:250])
fs = subprocess.run(['/usr/bin/git', '--no-optional-locks', f'--git-dir={r.gd}', 'fsck', '--connectivity-only', '--unreachable', '--no-reflogs', '--no-progress'],
                    capture_output=True, text=True)
rec('E6', 'G3c', '唯讀 git fsck --connectivity-only --unreachable --no-reflogs 列出被倒帶的舊 commit', '列出', c1 in fs.stdout, fs.stdout[:200])
# E7（G5）
r = Repo('g_e7')
marker = SCR / 'gpg_ran.txt'
evil = SCR / 'evilgpg.sh'
evil.write_text(f'#!/bin/sh\necho ran >> {marker}\nexit 0\n'); evil.chmod(0o755)
c0 = r.commit(BASE, msg='anchor'); r.set_ref('refs/heads/main', c0, 'commit (initial): anchor')
sig = b'gpgsig -----BEGIN PGP SIGNATURE-----\n \n AAAA\n -----END PGP SIGNATURE-----\n'
fb = dict(BASE, **{'fwd/forward_tracker.csv': HDR + ROW_BEAR})
c1 = r.commit(fb, [c0], 'decision', extra_hdr=sig); r.set_ref('refs/heads/main', c1, 'commit: decision')
r.checkout(fb)
cfg0 = (r.gd / 'config').read_text()
with open(r.gd / 'config', 'a') as f:
    f.write(f'[log]\n\tshowSignature = true\n[gpg]\n\tprogram = {evil}\n')
g, m = r.anchor_try(c0)
rec('E7', 'G5', 'MON-56 G5：.git/config 加 log.showSignature＋gpg.program（任意程式），歷史中有帶 gpgsig 的 commit', 'rc5（設定檔 denylist），任意程式未被執行',
    g == 'rc5' and not marker.exists() and 'E7' in m, f'{g}；程式被執行 {marker.exists()}；{m[:200]}')
_cc = F.git_config_check
F.git_config_check = lambda gd: None
try:
    g, m = r.anchor_try(c0)
finally:
    F.git_config_check = _cc
rec('E7', 'G5b', '同 G5，但把設定檔檢查拿掉（模擬檢查被繞過），只靠每次 git 呼叫的 -c 覆寫', '任意程式仍未被執行（-c log.showSignature=false、gpg.program=/bin/false）',
    not marker.exists(), f'{g}；程式被執行 {marker.exists()}；GIT_SAFE_CFG 含 log.showSignature=false：{"log.showSignature=false" in F.GIT_SAFE_CFG}')
for tid, add, exp in (('G5c', '[includeIf "gitdir:/"]\n\tpath = /tmp/x\n', 'rc5'), ('G5d', '[core]\n\thooksPath = /tmp/hooks\n', 'rc5'),
                      ('G5e', '[filter "lfs"]\n\tsmudge = sh -c id\n', 'rc5'), ('G5f', '[user]\n\tname = A\n\temail = a@x\n[remote "origin"]\n\turl = https://example.invalid/r.git\n'
                                                                             '\tfetch = +refs/heads/*:refs/remotes/origin/*\n[branch "main"]\n\tremote = origin\n', 'pass')):
    (r.gd / 'config').write_text(cfg0 + add)
    g, m = r.anchor_try(c0)
    rec('E7', tid, f'.git/config 加入：{add.strip().splitlines()[0]}…', exp, g == exp, m[:160])
(r.gd / 'config').write_text(cfg0)

# ======================================================================================== G6：真實 repo（唯讀）
t0 = time.time()
try:
    a = F.GitAnchor(FWD)
    ok = F.check_records(FWD, a)
    rec('G6', 'G6', '真實 repo：GitAnchor(forward/)＋check_records（D8、D10、E6 fsck、E7 設定檢查）', '通過（不誤擋）',
        True, f'{time.time() - t0:.1f}s；HEAD {a.head_commit[:12]} 分支 {a.branch} shallow {a.shallow}；reflog_only {len(a.reflog_only)}；'
              f'不可達核對 {getattr(a, "unreach_checked", "（無紀錄檔，未執行）")}；紀錄檔 {len(ok)}')
except Exception as e:
    rec('G6', 'G6', '真實 repo：GitAnchor＋check_records', '通過', False, f'{type(e).__name__} {str(e)[:300]}')
t0 = time.time()
try:
    a = F.GitAnchor(FWD); n = a.reflog_check(set(F.RECORD_PATTERNS[:2]))
    rec('G6', 'G6b', '真實 repo：reflog_check 強制執行一次（含 fsck --connectivity-only --unreachable --no-reflogs）', '通過；計時',
        True, f'{time.time() - t0:.1f}s；候選 commit {n}；不可達 {len(a.unreachable_commits())}')
except Exception as e:
    rec('G6', 'G6b', '真實 repo：reflog_check', '通過', False, f'{type(e).__name__} {str(e)[:300]}')

FWD1 = {p.name: (sha(p), p.stat().st_mtime_ns) for p in FWD.iterdir() if p.is_file()}
chg = sorted(k for k in set(FWD0) | set(FWD1) if FWD0.get(k) != FWD1.get(k))
rec('Z', 'Z', 'forward/ 頂層檔測前後 sha＋mtime', '無改動', not chg, f'{len(FWD1)} 檔；改動 {chg}')
shutil.rmtree(SCR)
with open(T6 / 'test_v7_efix_results.csv', 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, fieldnames=list(RES[0].keys())); w.writeheader(); w.writerows(RES)
items = sorted({r_['item'] for r_ in RES})
print(f"\n合計 {sum(r_['passed'] for r_ in RES)}/{len(RES)} 通過；{time.time() - T0:.0f}s")
for it in items:
    rr = [r_ for r_ in RES if r_['item'] == it]
    print(f"  {it}: {sum(r_['passed'] for r_ in rr)}/{len(rr)}")
