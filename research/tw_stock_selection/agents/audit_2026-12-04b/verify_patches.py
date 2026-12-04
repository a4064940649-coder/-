#!/usr/bin/env python3
"""驗證 patches/ 的修補（不套用到正式檔）：把正式檔複製到 scratchpad、在複本上套 patch、載入複本比對。
  1. cslib：postpone=False 與原版逐位相同；postpone=True 與 rerun.py 的 V2（包裝原函式的做法）改到的格子逐格相同。
  2. make_list：預設（兩個新參數都關）與原版 2026-11 名單逐項相同；--rev-override-months 27 的 SURGE 與 lists_check.py 的 R2 相同；
     exright_postpone=True 的順延格數與 X2 相同。
用法：python3 -I -B verify_patches.py"""
import sys, os, json, shutil, subprocess, importlib.util, gzip, hashlib
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
ROOT = Path('/home/user/-'); RS = ROOT / 'research/tw_stock_selection'
TMP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/aud1204b_verify')
shutil.rmtree(TMP, ignore_errors=True); TMP.mkdir(parents=True)
FILES = ['research/tw_stock_selection/agents/o_ext_canslim_xs/cslib.py', 'research/tw_stock_selection/agents/s18_live_list/live_surge/make_list.py', 'xq_scripts/site/build_site_data.py']
for f in FILES:
    (TMP / f).parent.mkdir(parents=True, exist_ok=True); shutil.copy(ROOT / f, TMP / f)
out = dict(patch_apply={})
for p in sorted((HERE / 'patches').glob('*.patch')):
    r = subprocess.run(['patch', '-p1', '-d', str(TMP), '-i', str(p)], capture_output=True, text=True)
    out['patch_apply'][p.name] = r.returncode == 0; assert r.returncode == 0, r.stdout + r.stderr
def load(name, path):
    sp = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(sp); sys.modules[name] = m; sp.loader.exec_module(m); return m
os.environ['GIT_NO_LAZY_FETCH'] = '1'
# ---- 1. cslib
c0 = load('cslib_orig', ROOT / FILES[0]); c1 = load('cslib_patched', TMP / FILES[0])
CACHE = Path('/tmp/claude-0/-home-user--/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/offfix/cache')
z = np.load(CACHE / 'panel_cs.npz', allow_pickle=False)
idx = pd.DatetimeIndex(z['IDX']); keep = idx <= c0.END; IDX = idx[keep]; COLS = np.array(z['COLS'])
C, CHG, MK = z['C'][keep], z['CHG'][keep], z['MK'][keep]
ev = c0.load_twt49u()
a, ia = c0.exright_fix_chg(IDX, COLS, C, CHG, MK, ev)
b, ib = c1.exright_fix_chg(IDX, COLS, C, CHG, MK, ev)                    # 預設（EXRIGHT_POSTPONE＝False）
d, id_ = c1.exright_fix_chg(IDX, COLS, C, CHG, MK, ev, postpone=True)
same_default = bool(np.array_equal(a, b, equal_nan=True)) and ia == ib
diff = np.argwhere(~((np.abs(a - d) <= 1e-9) | (np.isnan(a) & np.isnan(d))))        # 1e-9：收盤 − 參考價的浮點尾差不算
cells = sorted((str(IDX[t].date()), str(COLS[j]), round(float(d[t, j]), 6)) for t, j in diff)
v2 = json.load(open(HERE / 'rerun_results.json'))['V2']['postponed']
exp = sorted((x['date'], x['code'], round(x['chg_used'], 6)) for x in v2 if abs(x['chg_official'] - x['chg_used']) > 1e-9)
out['cslib'] = dict(default_bit_identical=same_default, postpone_cells_changed=len(cells), same_as_rerun_V2=cells == exp, info_postpone=id_)
print('cslib', out['cslib']); assert same_default and cells == exp
del a, b, d, C, CHG, MK, z
# ---- 2. make_list
sys.path.insert(0, str(RS / 'agents/o_ext_canslim_xs'))
m0 = load('ml_orig', ROOT / FILES[1]); m1 = load('ml_patched', TMP / FILES[1])
RR = RS / 'raw/tsd_extra/revenue_raw'; SHA = {}
for p in list(RR.glob('first/**/*.csv.gz')) + list(RR.glob('rev/**/*.gz')):
    if 'revenue_hist' in str(p) or 'revenue_seen' in str(p):
        bb = gzip.open(p).read(); SHA[hashlib.sha1(b'blob %d\0' % len(bb) + bb).hexdigest()] = bb
LOCAL = set(x.split()[0] for x in subprocess.run(['git', '-C', m0.RAW_DEFAULT, 'cat-file', '--batch-check', '--batch-all-objects'], capture_output=True, text=True).stdout.splitlines())
for M in (m0, m1):
    def mk(read0):
        def _read(self, shas):
            loc = [s for s in shas if s in LOCAL]; o = read0(self, loc) if loc else {}
            for s in shas:
                if s not in o: o[s] = SHA[s]
            return o
        return _read
    M.Repo.read = mk(M.Repo.read)
pick = lambda r: (r['status'], r['sig_date'], r['n_ma'], [(x['code'], x['surge'], x['dist_ma60'], x['ret20']) for x in r['top20']], [x['code'] for x in r['f1']])
kw = dict(exright=True, deadline=True, reduce=True)
D0 = m0.Data([m0.RAW_DEFAULT], rev_cutoff='2026-11-11T14:00:00Z'); r0 = m0.compute(D0, '2026-11', **kw)
D1 = m1.Data([m1.RAW_DEFAULT], rev_cutoff='2026-11-11T14:00:00Z'); r1 = m1.compute(D1, '2026-11', **kw)
same_list = pick(r0) == pick(r1) and D0.surge_table().equals(D1.surge_table()) and 'override' not in D1.rev_info
D2 = m1.Data([m1.RAW_DEFAULT], rev_cutoff='2026-11-11T14:00:00Z', rev_override_months=27); r2 = m1.compute(D2, '2026-11', exright_postpone=True, **kw)
ov = D2.rev_info.get('override', {})
n_ov = sum(len(v['changed']) for v in ov.values())
lc = json.load(open(HERE / 'lists_check.json'))
exp_s = {c: v[1] for c, v in lc['runs']['2026-11|R2|X0']['surge_old_new'].items()}
got_s = {c: (float(D2.surge_table().loc[pd.Period('2026-10', freq='M'), c])) for c in exp_s}
same_surge = all(abs(got_s[c] - exp_s[c]) < 1e-9 for c in exp_s if exp_s[c] is not None)
out['make_list'] = dict(default_same_as_original_2026_11=bool(same_list), override_months=sorted(ov), override_cells=n_ov, override_surge_same_as_lists_check_R2=bool(same_surge),
                        postponed_cells=r2['exright'].get('n_postponed'), top20_same_with_both_on=[x['code'] for x in r2['top20']] == [x['code'] for x in r0['top20']],
                        f1_same_with_both_on=[x['code'] for x in r2['f1']] == [x['code'] for x in r0['f1']])
print('make_list', out['make_list']); assert same_list and same_surge and n_ov == 24
# ---- 3. build_site_data：只改一個字串
s0 = (ROOT / FILES[2]).read_text(); s1 = (TMP / FILES[2]).read_text()
out['build_site_data'] = dict(old_text_count_before=s0.count('0050 與個股都沒有另外加股利'), old_text_count_after=s1.count('0050 與個股都沒有另外加股利'),
                              lines_changed=sum(1 for x, y in zip(s0.splitlines(), s1.splitlines()) if x != y), same_line_count=len(s0.splitlines()) == len(s1.splitlines()))
print('build_site_data', out['build_site_data'])
json.dump(out, open(HERE / 'verify_patches.json', 'w'), ensure_ascii=False, indent=1, default=str)
shutil.rmtree(TMP, ignore_errors=True)
