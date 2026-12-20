#!/usr/bin/env python3
"""MON-GOV07-DESIGN 小型檢查（數據稽核部）。只 import 引擎鏈 12 個模組並檢查模組屬性與個別函式；
不呼叫 load()、make_signal_s10、simulate_s10，不讀任何日 K、淨值或前推資料，不算績效；試驗數 +0。
C5 只用亂數產生的假營收檔呼叫 s19lib.rev_std（個別函式行為）。用法：python3 -I -B design_checks.py <暫存目錄>"""
import sys, json, types, inspect
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent; AG = HERE.parent
TMPD = Path(sys.argv[1]); TMPD.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib
from s19lib import s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib
MODS = dict(s19lib=s19lib, s10lib=s10lib, s9lib=s9lib, s8lib=s8lib, s7lib=s7lib, s6lib=s6lib, s5lib=s5lib, s4lib=s4lib, s3lib=s3lib, s2lib=s2lib, stlib=stlib, cslib=cslib)
out = {}
# C1 讀取時點：各常數是否只以「函式內的全域名稱／模組屬性」被讀（co_names），有無被函式預設參數或其他模組層名稱在 import 時複製
TARGET = {('cslib', 'END'), ('stlib', 'START'), ('cslib', 'RAW'), ('cslib', 'TWT49U_DIR'), ('cslib', 'REDUCE_CSV'), ('cslib', 'REV_DEADLINE_DIR'),
          ('cslib', 'E50_OFFICIAL_CSV'), ('cslib', 'E50_SOURCE'), ('cslib', 'E50_CSV'), ('cslib', 'TWII_CSV'), ('stlib', 'REV_CSV'), ('cslib', 'ODD_DATE'),
          ('cslib', 'PEAD'), ('cslib', 'DISP_CSV'), ('s4lib', 'STOCK_LIST')}
def codes(fn):
    st = [fn.__code__]
    while st:
        c = st.pop(); yield c
        st += [k for k in c.co_consts if isinstance(k, types.CodeType)]
readers = {}
for mn, m in MODS.items():
    for name, obj in vars(m).items():
        fns = []
        if inspect.isfunction(obj) and obj.__module__ == mn: fns = [(name, obj)]
        elif inspect.isclass(obj) and obj.__module__ == mn: fns = [(f'{name}.{k}', v) for k, v in vars(obj).items() if inspect.isfunction(v)]
        for fname, fn in fns:
            names = set()
            for c in codes(fn): names |= set(c.co_names)
            for tm, tn in TARGET:
                if (tm == mn and tn in names) or (tm != mn and tn in names and tm in names):
                    readers.setdefault(f'{tm}.{tn}', []).append(f'{mn}.{fname}')
out['C1_readers'] = {k: sorted(v) for k, v in sorted(readers.items())}
alias = []; defaults = []
vals = {f'{tm}.{tn}': getattr(MODS[tm], tn) for tm, tn in TARGET}
for mn, m in MODS.items():
    for name, obj in vars(m).items():
        for k, v in vals.items():
            if v is not None and obj is v and k != f'{mn}.{name}': alias.append((f'{mn}.{name}', k))
        if inspect.isfunction(obj) and obj.__module__ == mn:
            for d in (obj.__defaults__ or ()) + tuple((obj.__kwdefaults__ or {}).values()):
                if isinstance(d, (Path, pd.Timestamp)) or (isinstance(d, str) and '/' in d): defaults.append((f'{mn}.{name}', str(d)))
out['C1_import_time_aliases'] = alias; out['C1_path_or_date_in_defaults'] = defaults
# C2 import 後的狀態
out['C2_rev_dl_cache_empty'] = cslib._REV_DL_CACHE == {}
caches = {f'{mn}.{a}': str(getattr(m, a)) for mn, m, a in [('s19lib', s19lib, 'S19'), ('s10lib', s10lib, 'S10'), ('s9lib', s9lib, 'S9'), ('s8lib', s8lib, 'S8'), ('s7lib', s7lib, 'S7'),
          ('s6lib', s6lib, 'S6'), ('s5lib', s5lib, 'S5'), ('s4lib', s4lib, 'S4'), ('s3lib', s3lib, 'S3'), ('s2lib', s2lib, 'S2'), ('stlib', stlib, 'S1'), ('cslib', cslib, 'TMP')]}
out['C2_cache_dirs_all_equal_after_import'] = len(set(caches.values())) == 1; out['C2_cache_dir'] = sorted('<暫存根目錄>/' + v.rsplit('/', 1)[-1] for v in set(caches.values()))
out['C2_switch_defaults'] = dict(EXRIGHT_FIX=cslib.EXRIGHT_FIX, DEADLINE_FIX=cslib.DEADLINE_FIX, INS15_MASK=cslib.INS15_MASK, REDUCE_FIX=cslib.REDUCE_FIX, E50_SOURCE=cslib.E50_SOURCE)
# C3 設計書 1.2 的次序：先開五個開關（E50_SOURCE＝E50_OFFICIAL_CSV）再覆寫 E50_OFFICIAL_CSV → E50_SOURCE 仍指舊路徑
old = cslib.E50_OFFICIAL_CSV; cslib.E50_SOURCE = cslib.E50_OFFICIAL_CSV; cslib.E50_OFFICIAL_CSV = Path('/nonexistent/new.csv')
out['C3_E50_SOURCE_still_old_path_if_switch_set_before_override'] = (cslib.E50_SOURCE == old) and (str(cslib.E50_SOURCE or cslib.E50_CSV) != str(cslib.E50_OFFICIAL_CSV))
cslib.E50_OFFICIAL_CSV = old; cslib.E50_SOURCE = None
# C4 引擎鏈模組內的統計函式（隔離用）
STAT = ('tstat', 'sharpe', 'excess', 'window', 'cagr', 'maxdd', 'beta', 'alpha', 'vol', 'yearly', 'psr', 'dsr', 'hac', 'stats', 'monthly', 'dd')
out['C4_stat_like_functions_in_chain'] = {mn: sorted(n for n, o in vars(m).items() if inspect.isfunction(o) and o.__module__ == mn and any(s in n.lower() for s in STAT)) for mn, m in MODS.items()}
out['C4_sys_modules_stat_libs'] = sorted(k for k in sys.modules if k.split('.')[0] in ('scipy', 'statsmodels', 'mtlib', 'benchlib'))
# C5 rev_std：第 m 列是否只依賴月份 ≤ m 的列、是否不受欄數（新上市代號插入）影響；逐月快照取列與單一檔一次呼叫在輸入相同時是否逐位元相同
rng = np.random.default_rng(20261220)
months = pd.period_range('2011-01', '2027-06', freq='M'); codes_all = [f'{c:04d}' for c in range(1101, 1101 + 930)]
rows = []
for c in codes_all:
    base = rng.uniform(1e4, 1e6); v = base * np.exp(np.cumsum(rng.normal(0, 0.08, len(months))))
    start = rng.integers(0, 60) if rng.random() < 0.3 else 0
    for i, mth in enumerate(months):
        if i < start or rng.random() < 0.01: continue
        val = 0.0 if rng.random() < 0.002 else round(float(v[i]))
        if c.endswith('7'): val = 5000.0                      # 常數營收 → σ＝0 分支
        rows.append((str(mth.to_timestamp().date()), 'sii' if rng.random() < 0.6 else 'otc', c, 'x', val))
R = pd.DataFrame(rows, columns=['month', 'market', 'code', 'name', 'revenue_k_twd'])
class FP: pass
def run(df, cols):
    f = TMPD / 'rev_tmp.csv'; df.to_csv(f, index=False); stlib.REV_CSV = str(f)
    P = FP(); P.COLS = np.array(cols); Z, nz = s19lib.rev_std(P); return Z
orig = stlib.REV_CSV
Zfull = run(R, codes_all)
res = {}
bad_prefix = 0; checked = 0
for m in ('2016-01', '2019-06', '2024-12', '2027-01', '2027-05'):
    Zm = run(R[R['month'] <= m + '-01'], codes_all)
    a = Zfull.loc[pd.Period(m, 'M')].to_numpy(); b = Zm.loc[pd.Period(m, 'M')].to_numpy()
    assert Zm.index.max() == pd.Period(m, 'M')
    checked += 1; bad_prefix += int(not np.array_equal(a.view(np.int64), b.view(np.int64)))
res['prefix_rows_checked'] = checked; res['prefix_rows_not_bitwise_equal'] = bad_prefix
sub = [c for i, c in enumerate(codes_all) if i % 7 != 3]                     # 少一些欄（模擬新代號尚未出現）→ 400 欄分塊邊界位移
Zs = run(R, sub)
res['column_insertion_bitwise_equal'] = bool(np.array_equal(Zfull[sub].to_numpy().view(np.int64), Zs.to_numpy().view(np.int64)))
# 遲報：m＝2027-03 某公司當月值在快照裡沒有、在單一檔裡有 → 第 m 列該格應不同（快照＝缺值），m+1 列相同
late_code = codes_all[10]; mm = '2027-03-01'
snap = R[(R['month'] <= mm) & ~((R['code'] == late_code) & (R['month'] == mm))]
Zsnap = run(snap, codes_all)
res['late_filer_row_m_snapshot_isnan'] = bool(np.isnan(Zsnap.loc[pd.Period('2027-03', 'M'), late_code])); res['late_filer_row_m_singlefile_isfinite'] = bool(np.isfinite(Zfull.loc[pd.Period('2027-03', 'M'), late_code]))
others = [c for c in codes_all if c != late_code]
res['late_filer_other_cols_row_m_bitwise_equal'] = bool(np.array_equal(Zsnap.loc[pd.Period('2027-03', 'M'), others].to_numpy().view(np.int64), Zfull.loc[pd.Period('2027-03', 'M'), others].to_numpy().view(np.int64)))
res['n_finite_cells_full'] = int(np.isfinite(Zfull.to_numpy()).sum())
stlib.REV_CSV = orig; out['C5_rev_std_synthetic'] = res
out['env'] = dict(python=sys.version.split()[0], numpy=np.__version__, pandas=pd.__version__)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
