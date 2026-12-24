#!/usr/bin/env python3
"""R2008 共用程式庫（PREREG.txt 3.1：「另寫 r2008lib.py；不改 longlib、s10lib、s47lib 或任何共用檔」）。一律 python3 -I -B、nice 19。

只讀 import：longtool（agents/long_tool；S75 v3 連續引擎掛勾）、s17long（agents/long_s17；三種營收算法與 C3 選股器）、benchlib（benchmark；B-VOL 與檢定）。
本檔不寫任何檔（寫檔由各主程式決定）、不連網、不呼叫 git。

內容
  1. 門禁：PERIODS.txt／PERIODS.sha256／核對檔（K9）、PREREG、資料版本雜湊（REV-N0、DIV-U1、DIV-N0、兩份面板、延伸營收檔、0050、定存）。
  2. 除權息版本切換：set_div('U1'|'N0') 必須在載入面板之前呼叫（cslib.Panel 建立時讀 TWT49U_DIR；DIV-U1 DATAVER 第 3 條）。
  3. 36 格定義、鄰格（PREREG 第四節、5.2）。
  4. 選股器（A 營收算法 × B 名次 × C 進場確認；D 底倉用引擎參數 sat_w）。
  5. 執行：run_cell（可截斷面板到某日，K3：開發窗程式不讀開發窗之後的價格）。
  6. 指標：s（PREREG 5.1）、Sharpe 差與標準誤、B-VOL（benchlib）。
路徑資金（PREREG 3.3）：100／150／200／300／500 萬 × 位移 0～3；判定路徑＝200／300／500 萬（12 條）；主跑＝200 萬、位移 0。"""
import sys, math, hashlib, json, gc
from pathlib import Path
from types import SimpleNamespace
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent                 # agents/r2008_redo
AG = H.parent
RS = AG.parent                                      # research/tw_stock_selection
SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
WORK = SCR / 'r2008'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()

# ---------------------------------------------------------------- 1. 門禁
PREREG_SHA = 'efcd68e6081903222317eae00493e538d20e82bca97b3b37bb27a3d640ff4872'
PERIODS_SHA = '38e56b7985fb82183c243b94e08536d8e9aa355db6b22603fb322d7b5d724580'
PERIODS_CHECKS = {                                  # PERIODS.txt 第八節（K9：沒有 MON 核對檔與獨立複核比對紀錄一律拒跑）
    AG / 'mon_gov07c' / 'PERIODS_MON.txt': 'c19be72cd42b3268e25320dc9c3a340d51987fb8ba7c260612d1654b25099158',
    AG / 'indep_verify' / 'PERIODS_INDEP.txt': 'de2f41a2a90d78adb3cc27f31573073ad2d472632bbcb05b560418cca66a377a',
    AG / 'mon_gov07c' / 'PERIODS_COMPARE.txt': '0997da31482c64cff60ed7aa58d0f9dec9284816b36b62b1bdf0faecb03ac777',
}
DV = AG / 'data_ops' / 'dataver'
DIV_U1_DIR = DV / 'DIV-U1' / 'twse-exright'
DIV_N0_DIR = RS / 'raw' / 'twt49u' / 'twse-exright'
DATA_FILES = {                                      # PERIODS.txt 第四節（組成當天實測）
    'REV-N0 DATAVER.txt': (DV / 'REV-N0' / 'DATAVER.txt', '4b0a524f5223b09b458db87fafe4b7cd159126e746c48a00bf5eab32a322e41a'),
    'REV-N0 tw_revenue.csv': (Path('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv'), '02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898'),
    'DIV-U1 DATAVER.txt': (DV / 'DIV-U1' / 'DATAVER.txt', '86d33dc2a94416265129a81745dd388e06043a5092a311c2b99cedfa242d14e0'),
    'DIV-U1 SHA256SUMS': (DV / 'DIV-U1' / 'SHA256SUMS', '945b0d1df3320c0f3b3bc4e8099ced03c42c0a3e83fd57537ef27311b3076323'),
    'DIV-U1 ERRATA.txt': (DV / 'DIV-U1' / 'ERRATA.txt', 'f9bfe42ce717903eb53cb53d7199362ec04d6d93333567f1dcd4b71b8d05e6d5'),
    'DIV-U1 ERRATA2.txt': (DV / 'DIV-U1' / 'ERRATA2.txt', '3cc81a52bd2e93924a89d31ec0025baeedf4f338a4ad8e83bd22cc72984faf87'),
    'DIV-N0 DATAVER.txt': (DV / 'DIV-N0' / 'DATAVER.txt', 'f7567af8a87b403a4b6c15d6198b6cae109269257c23db32a82805dc58108e0e'),
    'DIV-N0 SHA256SUMS': (RS / 'raw' / 'twt49u' / 'SHA256SUMS', 'c767c566e892b64754a2f51dd775e64176222fb703a176df65d96fc0ff09392f'),
    'DIV-N0 ERRATA.txt': (DV / 'DIV-N0' / 'ERRATA.txt', '5f5235171509204e844becbf207b036494dad44b35e1938aba4fe88196bc9d28'),
    'DIV-N0 ERRATA2.txt': (DV / 'DIV-N0' / 'ERRATA2.txt', 'bbc7c9bfbb0d49e146a30c064986c12be96b3acaec6c057b5e6a94171f231df4'),
    'S75 panel_cs.npz': (SCR / 's75' / 'cache_cont' / 'panel_cs.npz', '77a6aeee7c54fcc5ea55667a51416be9a762d7b1336e3f35abdaf4dca0f37a5a'),
    'S154 panel_cs.npz': (SCR / 's154' / 'cache_ext' / 'panel_cs.npz', 'e631a6710c2b084089d0b40dce7bac6967e4002c5f42f0f3a0a41dcfa05e904e'),
    'S154 tw_revenue_ext.csv': (SCR / 's154' / 'cache_ext' / 'tw_revenue_ext.csv', '7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6'),
    'e50_spliced.csv': (AG / 's75_continuous_2008_2026' / 'v2_2026-11-21' / 'e50_spliced.csv', '54b94cda4e9aaf96b209b2e1568c20c0e56f57eb809222391b128f39f4c5e4e7'),
    'etf_0050_tr.csv': (RS / 'raw' / 'e50_tr_official' / 'etf_0050_tr.csv', 'ecfdd7538becb4c2cbcc80626dd4e9e8e7a8426e92c5c9c1a85ab3a942f21e7c'),
    'A13Rate.csv.gz': (RS / 'raw' / 'ext_macro' / 'cbc' / '10359_五大銀行存放款利率歷史月資料' / 'A13Rate.csv.gz', '9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba'),
    'long_base_v3 base_daily_v3.csv.gz': (AG / 'long_base_v3' / 'base_daily_v3.csv.gz', 'b35f48f5c823dad8f774e6a2d95f8260641e94f359d8eb1d47308f22ba18f4f8'),
}
DEP_DATA = {                                        # MON D4：引擎實際會讀、PERIODS 未列的檔（核可後鎖在 DEPS.sha256）
    'twse_reduce_events.csv': RS / 'raw' / 'twse_reduce' / 'twse_reduce_events.csv',
    'deadline_exceptions.csv': RS / 'raw' / 'rev_deadline_exceptions' / 'deadline_exceptions.csv',
    'ins15_list.csv': RS / 'raw' / 'rev_deadline_exceptions' / 'ins15_list.csv',
    'stock_list.csv': Path('/home/user/stevenhsiehsheng-ctrl/tw-stock-screener/data/stock_list.csv'),
    'taiex_twii.csv': Path('/home/user/jonatw/finlab-txd/data/raw/taiex_twii.csv'),
    'etf_0050.csv': Path('/home/user/jonatw/finlab-txd/data/raw/etf_0050.csv'),
    'S75 innov.npz': SCR / 's75' / 'cache_cont' / 'innov.npz',
    'S75 e50_ohlc.csv': SCR / 's75' / 'cache_cont' / 'e50_ohlc.csv',
    'S154 innov.npz': SCR / 's154' / 'cache_ext' / 'innov.npz',
    'S154 e50_ohlc.csv': SCR / 's154' / 'cache_ext' / 'e50_ohlc.csv',
    'trading_days.txt': RS / 'raw' / 'ext_ownership' / 'trading_days.txt',
    'DISP_OFFICIAL_v2.csv': AG / 'o_disposal_list_pit_audit_pkl18' / 'data' / 'DISP_OFFICIAL_v2.csv',
}
# MON D5：面板載入後除權息修正格數（cslib.exright_fix_chg 的 n_twt49u）。兩版事前各量一次寫在這裡（mkdeps.py --exright 量，不算報酬）；載入後必須相符。
EXRIGHT_EXPECT = {'U1': 14555, 'N0': 10505}           # 2026-12-24 台北 12 時 mkdeps.py --exright 實測（S75 連續面板）

FORBIDDEN = ('live_tracking', 'o_forward_infra_live', 'mix05/forward', 'c4a/forward', 'NEW-06', 'mix07/forward', 'xq_scripts/site/state',
             'n04_regime_base/results', 'main_navs', 'bvol_judge')


class Refuse(RuntimeError):
    """門禁不過：拒跑（PREREG 第九節：任何一項不符 → 停止、不報結果、回報總監）。"""


def read_periods(path=None, sha_path=None, checks=None):
    """K9：讀 PERIODS.txt 第一節 KEY=VALUE；核 PERIODS.sha256 與本檔常數、核對檔雜湊。任何不符 → Refuse。"""
    path = Path(path or H / 'PERIODS.txt'); sha_path = Path(sha_path or H / 'PERIODS.sha256')
    checks = PERIODS_CHECKS if checks is None else checks
    if not path.exists() or not sha_path.exists():
        raise Refuse('PERIODS.txt 或 PERIODS.sha256 不存在')
    h = sha(path)
    rec = sha_path.read_text().split()[0]
    if h != rec or (checks is PERIODS_CHECKS and h != PERIODS_SHA):
        raise Refuse(f'PERIODS.txt 雜湊不符：實測 {h[:12]}…，記錄 {rec[:12]}…')
    for p, want in checks.items():
        if not Path(p).exists() or sha(p) != want:
            raise Refuse(f'PERIODS 核對檔不存在或雜湊不符：{p}')
    kv = {}
    for ln in path.read_text(encoding='utf-8').splitlines():
        ln = ln.strip()
        if '=' in ln and ln.split('=')[0].isupper() and ' ' not in ln.split('=')[0]:
            k, v = ln.split('=', 1); kv[k] = v
    need = ('CASE', 'P_START', 'P_END', 'P_MONTHS', 'P_UNIVERSE', 'DEV_START', 'DEV_END', 'HOLDOUT_START', 'HOLDOUT_END',
            'Q4_SEG1_START', 'Q4_SEG1_END', 'Q4_SEG2_START', 'Q4_SEG2_END', 'MAIN_UNIVERSE')
    miss = [k for k in need if k not in kv]
    if miss:
        raise Refuse(f'PERIODS.txt 缺欄位：{miss}')
    return SimpleNamespace(**kv, sha256=h)


def check_prereg():
    if sha(H / 'PREREG.txt') != PREREG_SHA or (H / 'PREREG.sha256').read_text().split()[0] != PREREG_SHA:
        raise Refuse('PREREG.txt 與定版雜湊不符')


def check_data(keys=None):
    """資料版本雜湊（丙.5 (c)）；DIV-U1、DIV-N0 再逐檔核 SHA256SUMS。不符 → Refuse。回傳實測 dict。"""
    out = {}
    for k, (p, want) in DATA_FILES.items():
        if keys is not None and k not in keys:
            continue
        if not Path(p).exists():
            raise Refuse(f'資料檔不存在：{k} {p}')
        h = sha(p)
        if h != want:
            raise Refuse(f'資料檔雜湊不符：{k} 實測 {h[:12]}…，應為 {want[:12]}…')
        out[k] = h
    for tag, base, sums in (('DIV-U1', DV / 'DIV-U1', DV / 'DIV-U1' / 'SHA256SUMS'), ('DIV-N0', RS / 'raw' / 'twt49u', RS / 'raw' / 'twt49u' / 'SHA256SUMS')):
        if keys is not None and f'{tag} SHA256SUMS' not in keys:
            continue
        n = 0
        for ln in Path(sums).read_text().splitlines():
            if not ln.strip():
                continue
            h, f = ln.split()[:2]
            if not f.startswith('twse-exright/'):
                continue
            if sha(base / f) != h:
                raise Refuse(f'{tag} 檔案雜湊不符：{f}')
            n += 1
        got = len(list((base / 'twse-exright').glob('*/*.csv.gz')))
        if got != n:
            raise Refuse(f'{tag} 事件檔數 {got} 與 SHA256SUMS 列數 {n} 不同')
        out[f'{tag} files'] = n
    return out


def check_code(code_sha_file=None):
    """CODE.sha256（程式先 commit 記 CODE sha 再執行；PREREG 流程、四之二 MON S2）。"""
    f = Path(code_sha_file or H / 'CODE.sha256')
    if not f.exists():
        raise Refuse('CODE.sha256 不存在')
    for ln in f.read_text().splitlines():
        if ln.strip():
            h, p = ln.split()[:2]
            if sha(H / p) != h:
                raise Refuse(f'{p} 與 CODE.sha256 不符')


def grep_forbidden(files):
    """K6：程式不含禁讀路徑字串。回傳命中清單（應為空）。本檔的 FORBIDDEN 常數本身不算。"""
    hits = []
    for f in files:
        txt = Path(f).read_text(encoding='utf-8')
        if Path(f).name == 'r2008lib.py':
            txt = txt.replace(txt[txt.index('FORBIDDEN = ('):txt.index(')', txt.index('FORBIDDEN = ('))], '')
        for s in FORBIDDEN:
            if s in txt:
                hits.append((str(f), s))
    return hits


# ---------------------------------------------------------------- 2. 除權息版本與引擎載入
_LOADED = {}


def set_div(div):
    """'U1'＝R2008 主口徑（DIV-U1，D-314 ①）；'N0'＝敏感度（現行 raw/twt49u）。必須在第一次載入面板前呼叫。"""
    if 'T' in _LOADED:
        raise RuntimeError('面板已載入，不得再切換除權息版本（換版本請另開程序）')
    assert div in ('U1', 'N0')
    _LOADED['div'] = div


def engine():
    """載入 longtool（並依 set_div 設好 cslib.TWT49U_DIR）。回傳 longtool 模組。"""
    if 'T' in _LOADED:
        return _LOADED['T']
    div = _LOADED.get('div')
    if div is None:
        raise RuntimeError('先呼叫 set_div()')
    sys.path.insert(0, str(AG / 'long_tool')); sys.path.insert(0, str(AG / 'long_s17'))
    import longtool as T
    from longtool import cslib
    assert cslib.EXRIGHT_FIX in (False, True)
    cslib.TWT49U_DIR = DIV_U1_DIR if div == 'U1' else DIV_N0_DIR
    assert 'P' not in T._STATE, 'longtool 面板已先載入，除權息版本無法保證'
    P, U = T.panel()
    assert P.exright_fix, '面板沒有套除權息修正'
    assert Path(cslib.TWT49U_DIR) == (DIV_U1_DIR if div == 'U1' else DIV_N0_DIR)
    info = dict(P.exright_info or {})
    _LOADED['exright_info'] = info
    want = EXRIGHT_EXPECT.get(div)
    if want is None:
        raise Refuse(f'D5：EXRIGHT_EXPECT[{div!r}] 尚未事前記錄')
    if int(info.get('n_twt49u', -1)) != int(want):
        raise Refuse(f'D5：除權息版本 {div} 的修正格數 {info.get("n_twt49u")} ≠ 事前記錄 {want}（版本沒有生效）')
    T._set_version('v3')
    _LOADED['T'] = T
    return T


# ---------------------------------------------------------------- 3. 36 格與鄰格
A_LEVELS = ('A1', 'A2', 'A3'); B_LEVELS = ('B1', 'B2'); C_LEVELS = ('C3', 'C2', 'C1'); D_LEVELS = ('D1', 'D2')
A_DEF = {'A1': 'STD', 'A2': 'NOMU', 'A3': 'SM3'}
B_DEPTH = {'B1': 10, 'B2': 20}
C_RULE = {'C3': dict(ma=True, mom=0.10), 'C2': dict(ma=True, mom=0.0), 'C1': dict(ma=False, mom=0.0)}
D_SATW = {'D1': 0.7, 'D2': 1.0}
CELLS = []
for _a in A_LEVELS:
    for _b in B_LEVELS:
        for _c in C_LEVELS:
            for _d in D_LEVELS:
                CELLS.append(f'{_a}-{_b}-{_c}-{_d}')
GID = {c: f'G{i + 1:02d}' for i, c in enumerate(CELLS)}
assert GID['A1-B1-C3-D1'] == 'G01' and GID['A3-B2-C1-D2'] == 'G36' and len(CELLS) == 36
CURRENT = 'A1-B1-C3-D1'


def neighbors(cell):
    """PREREG 5.2：只差一個維度一級。A 三級彼此都是鄰格；B、D 各 1；C 依 C1-C2-C3 順序 1 或 2。"""
    a, b, c, d = cell.split('-')
    out = []
    for x in A_LEVELS:
        if x != a:
            out.append(f'{x}-{b}-{c}-{d}')
    out.append(f'{a}-{"B2" if b == "B1" else "B1"}-{c}-{d}')
    order = ['C1', 'C2', 'C3']; i = order.index(c)
    for jj in (i - 1, i + 1):
        if 0 <= jj < 3:
            out.append(f'{a}-{b}-{order[jj]}-{d}')
    out.append(f'{a}-{b}-{c}-{"D2" if d == "D1" else "D1"}')
    return out


CAPS = (1e6, 1.5e6, 2e6, 3e6, 5e6)
SHIFTS = (0, 1, 2, 3)
JUDGE_CAPS = (2e6, 3e6, 5e6)
MAIN = (2e6, 0)
K1_PATH = (1e6, 0)
pkey = lambda cap, s: f'{int(cap / 1e4)}萬|+{s}'
PATHS = [(c, s) for s in SHIFTS for c in CAPS]
JUDGE_PATHS = [(c, s) for (c, s) in PATHS if c in JUDGE_CAPS]
assert len(PATHS) == 20 and len(JUDGE_PATHS) == 12


# ---------------------------------------------------------------- 4. 分數與選股器
def scores(P, rule='B2'):
    """A1／A2／A3 的分數（s17long.family：STD、NOMU、SM3；IFRS 斷點 B2＝V_BRIDGE 主口徑、MASK＝敏感度）。"""
    import s17long as SL
    F = SL.family(P, rule, defs=['STD', 'NOMU', 'SM3'])
    return {a: F['S'][A_DEF[a]] for a in A_LEVELS}, F


def make_selector(Z, P, U, b, c, log=None):
    """工廠（每條路徑重建）。訊號列 k、營收月 m：
       s＝該算法分數經 cslib.ins15_mask_row；U[k0] 內 s 有值 < 50 檔 →「該月不換股」（targets＝[]、keep＝全部；同 s17long.make_selector）。
       L_MA＝U[k] & s 有值 & 還原收盤 > 60 日線，依 s 由高到低（stable）；keep＝L_MA 前 20 名（E0 出場照現行，C1 也一樣；PREREG 第四節「其他一律照現行不動」）。
       買進池：C3／C2＝L_MA 前 depth 名；C1＝（U[k] & s 有值，不看季線）依 s 由高到低前 depth 名。
       targets＝池中 RET20[k] > mom（float64 嚴格大於，同引擎）者，依名次最多 10 檔、不往下遞補（B2＝前 20 名內最多 10 檔）。
       C3-B1 直接用 s17long.make_selector（K2 對 LONG-S17 逐位）。"""
    import s17long as SL
    from longtool import cslib
    depth = B_DEPTH[b]; rule = C_RULE[c]
    if c == 'C3' and b == 'B1':
        return SL.make_selector(Z, P, U, depth=10, mom_lo=0.10, nsel=10, keep_n=20, log=log)
    Zv = Z.to_numpy(float); row = {p: i for i, p in enumerate(Z.index)}
    allcols = list(range(P.N))

    def sel(ctx):
        m = pd.Period(ctx.month, 'M')
        s = Zv[row[m]] if m in row else np.full(P.N, np.nan)
        k = ctx.k; k0 = k - ctx.shift
        if int((U[k0] & np.isfinite(s)).sum()) < 50:
            if log is not None:
                log.append(dict(month=str(m), n_valid=int((U[k0] & np.isfinite(s)).sum())))
            return dict(targets=[], keep=allcols)
        s = cslib.ins15_mask_row(P, m, k, s)
        fin = U[k] & np.isfinite(s)
        ok_ma = fin & P.F_MA60[k]
        o_ma = np.flatnonzero(ok_ma)[np.argsort(-s[ok_ma], kind='stable')]
        base = o_ma if rule['ma'] else np.flatnonzero(fin)[np.argsort(-s[fin], kind='stable')]
        pool = base[:depth]
        tgt = pool[P.RET20[k, pool] > rule['mom']][:10]
        return dict(targets=[int(j) for j in tgt], keep=[int(j) for j in o_ma[:20]])
    return sel


# ---------------------------------------------------------------- 5. 執行
def truncate(P, U, end_date):
    """回傳只含 ≤ end_date 列的面板淺複本與股池（K3：開發窗程式結構上不讀之後的價格）。所有第一維＝P.T 的陣列都截斷。"""
    n = int(np.searchsorted(P.IDX.values, np.datetime64(pd.Timestamp(end_date)), side='right'))
    assert P.IDX[n - 1] == pd.Timestamp(end_date), f'{end_date} 不是面板交易日'
    Q = SimpleNamespace()
    for k, v in vars(P).items():
        if isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] == P.T:
            setattr(Q, k, v[:n])
        elif isinstance(v, pd.DatetimeIndex) and len(v) == P.T:
            setattr(Q, k, v[:n])
        elif isinstance(v, (pd.Series, pd.DataFrame)) and len(v) == P.T:
            setattr(Q, k, v.iloc[:n])
        else:
            setattr(Q, k, v)
    Q.T = n
    return Q, U[:n]


def run_cell(T, P, U, Z, cell, cap, shift, hooks=None, block=None, cost='strict', log=None, RT=None, sim=None, selector=None, sat_w=None):
    """跑一格一條路徑（v3、嚴成本、E0、W10、空位買 0050）。P、U 可為截斷面板。回傳 SimpleNamespace(nav, lg, st, S2)。"""
    a, b, c, d = cell.split('-')
    sel = selector if selector is not None else make_selector(Z[a], P, U, b, c, log=log)
    RT = RT if RT is not None else T.surge_rt('B2')
    S2, score, sg = T._signal(P, U, RT, shift, sel)
    del sg
    Hk = None
    if hooks:
        Hk = T._Hooks(P, hooks.get('entry'), hooks.get('exit'), False, hooks.get('size'), hooks.get('account'), 'v3')
    kw = dict(cost=T.COSTS[T.COST_KEYS[cost]], capital=cap, cap_pct=0.05, sat_w=(D_SATW[d] if sat_w is None else sat_w), sizing='W10', lock=False, band=0.10, slots=10,
              ndiv=None, idle='e50', H=Hk)
    if block:
        kw['block'] = block
    nav, lg, st = (sim or T.simulate_lt)(P, S2, U, **kw)
    return SimpleNamespace(nav=nav, lg=lg, st=st, S2=S2, hooks=Hk)


# ---------------------------------------------------------------- 6. 指標
ANN_S = 245


def logret(nav):
    nav = pd.Series(nav, dtype=float)
    return np.log(nav / nav.shift(1)).iloc[1:]


def s_stat(r, rb):
    """PREREG 5.1：d＝r（格，對數）− r（B-VOL，對數）；s＝mean(d)÷std(d, ddof＝1)×√245。r、rb 為同一日期索引的對數報酬。"""
    d = (pd.Series(r) - pd.Series(rb)).to_numpy(float)
    if len(d) < 3 or not np.isfinite(d).all():
        raise ValueError('s_stat：資料不足或含缺值')
    return float(d.mean() / d.std(ddof=1) * math.sqrt(ANN_S))


def sharpe245(r):
    r = np.asarray(r, float)
    return float(r.mean() / r.std(ddof=1) * math.sqrt(ANN_S))


def mdd(nav):
    nav = pd.Series(nav, dtype=float)
    return float((nav / nav.cummax() - 1).min())


def cagr245(nav):
    nav = pd.Series(nav, dtype=float)
    return float((nav.iloc[-1] / nav.iloc[0]) ** (ANN_S / (len(nav) - 1)) - 1)


def benchlib():
    sys.path.insert(0, str(RS / 'benchmark'))
    import benchlib as B
    return B


def bvol_dev(B, nav_main, start, end):
    """主跑開發窗 B-VOL（PREREG 5.1、MON R1）：
       σ*＝B.sigma_star_from_returns(主跑簡單日報酬, start, end)（√252）；B-VOL＝B.b_vol(D, σ*)，D＝B.Data(start)，截斷到 end（B._truncate_data，結構上不讀 end 之後）。
       回傳 dict(sigma_star, ndays, nav_panel（B-VOL 淨值對齊到策略面板交易日，遇 B-VOL 日曆沒有的日子沿用前值）, lr（對數報酬，面板日）)。"""
    nav = pd.Series(nav_main, dtype=float).loc[pd.Timestamp(start):pd.Timestamp(end)]
    sr = nav.pct_change().dropna()
    sig, nd = B.sigma_star_from_returns(sr, start, end)
    D = B.Data(start=pd.Timestamp(start))
    D = B._truncate_data(D, pd.Timestamp(end))
    bv = B.b_vol(D, sig)
    bn = bv['nav'].reindex(bv.index.union(nav.index)).ffill().reindex(nav.index)
    if not np.isfinite(bn.to_numpy(float)).all():
        raise ValueError('B-VOL 對齊後有缺值')
    return dict(sigma_star=float(sig), ndays=int(nd), nav_panel=bn, lr=logret(bn), raw=bv)


def sharpe_diff(r1, r2, seed=275, nboot=10000, block=5):
    """PREREG 5.1 (2)：策略 Sharpe − B-VOL Sharpe（各自 mean÷std(ddof＝1)×√245，對數報酬）。
       標準誤：benchlib.sharpe_diff_lw（Ledoit–Wolf 2008 HAC、delta method，落後 5）；循環區塊拔靴（區塊 5、10,000 次、種子 275）；
       Memmel 修正 Jobson–Korkie（benchlib.sharpe_diff_jk_memmel）並列。全部換成 √245 年化。"""
    B = benchlib()
    a = np.asarray(r1, float); b = np.asarray(r2, float)
    lw = B.sharpe_diff_lw(a, b, q=5); jk = B.sharpe_diff_jk_memmel(a, b)
    k = math.sqrt(ANN_S)
    diff = sharpe245(a) - sharpe245(b)
    rng = np.random.default_rng(seed); T = len(a); nb = int(math.ceil(T / block))
    bs = np.empty(nboot)
    for i in range(nboot):
        st = rng.integers(0, T, nb)
        idx = ((st[:, None] + np.arange(block)[None, :]) % T).ravel()[:T]
        bs[i] = sharpe245(a[idx]) - sharpe245(b[idx])
    return dict(diff=diff, se_lw_hac=float(lw['se'] * k) if np.isfinite(lw['se']) else float('nan'),
                se_boot=float(bs.std(ddof=1)), jk_memmel_z=float(jk['z']),
                not_significant_lw=bool(abs(diff) < 2 * lw['se'] * k) if np.isfinite(lw['se']) else True,
                not_significant_boot=bool(abs(diff) < 2 * bs.std(ddof=1)),
                not_significant=bool((abs(diff) < 2 * lw['se'] * k if np.isfinite(lw['se']) else True) or abs(diff) < 2 * bs.std(ddof=1)))


def s_nw_se(r, rb):
    """PREREG 5.1 (1)：s 的 HAC（Newey–West，落後 5 日）標準誤（把 std(d) 當固定，SE(s)＝SE(mean d)÷std(d)×√245）。"""
    B = benchlib()
    d = (pd.Series(r) - pd.Series(rb)).to_numpy(float)
    m, se, t = B.hac_mean_t(d, q=5)
    return float(se / d.std(ddof=1) * math.sqrt(ANN_S))


# ---------------------------------------------------------------- 選格規則（PREREG 5.3、5.4；純函式，單元測試用）
def cell_summary(s_by_path):
    """s_by_path：{pkey: s}（判定路徑 12 條）。回傳 (中位數, >0 條數)。"""
    v = np.array([s_by_path[pkey(c, sh)] for (c, sh) in JUDGE_PATHS], float)
    return float(np.median(v)), int((v > 0).sum())


def select(S, Q3, Q4, Q5, cells=CELLS):
    """S：{cell: s（判定路徑中位數）}；另需 {cell: >0 條數} 放在 S['_n'][cell]。Q3、Q4、Q5：{cell: bool}。
       回傳 dict(frozen, table)。Q1＝s>0 且條數 ≥ 9；Q2＝鄰格 s>0 比例 ≥ 1/2；s̃＝0.5 s＋0.5 median(鄰格 s)。
       合格格中 s̃ 最高者；同分依 s，再依格表編號（小者優先）。沒有合格 → frozen＝None。"""
    n = S['_n']; tab = {}
    for c in cells:
        nb = neighbors(c)
        sn = [S[x] for x in nb]
        q1 = (S[c] > 0) and (n[c] >= 9)
        q2 = (np.mean([x > 0 for x in sn]) >= 0.5)
        st = 0.5 * S[c] + 0.5 * float(np.median(sn))
        tab[c] = dict(gid=GID[c], s=S[c], n_pos=n[c], s_tilde=st, Q1=bool(q1), Q2=bool(q2), Q3=bool(Q3[c]), Q4=bool(Q4[c]), Q5=bool(Q5[c]),
                      ok=bool(q1 and q2 and Q3[c] and Q4[c] and Q5[c]), neighbors=nb)
    ok = [c for c in cells if tab[c]['ok']]
    if not ok:
        return dict(frozen=None, table=tab)
    ok.sort(key=lambda c: (-tab[c]['s_tilde'], -tab[c]['s'], cells.index(c)))
    return dict(frozen=ok[0], table=tab, ranking=ok)


# ---------------------------------------------------------------- 7. 放行與帳本（holdout、p_seg、wf 用）
def committed(path):
    """檔案已在 git 版本庫內、且工作樹與 HEAD 相同（K5：前一步結果 commit 之後才准下一步）。只讀；不 fetch、不改索引。"""
    import subprocess, os
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
    p = str(Path(path).resolve())
    a = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(H), 'ls-files', '--error-unmatch', p], capture_output=True, env=env)
    b = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(H), 'diff', '--quiet', 'HEAD', '--', p], capture_output=True, env=env)
    return a.returncode == 0 and b.returncode == 0


def release_text_ok(row, name):
    """MON M3（D-336）：決策列須含固定句「放行執行：R2008 <程式名>」（全形冒號、一個半形空格），整句比對；
       句子前面不可是「不」（「不放行執行：…」判不符），後面須是字串結尾或非英數字元（holdout2 之類不算）。只看字串，不讀檔。"""
    import re
    return re.search(r'(?<!不)放行執行：R2008 ' + re.escape(name) + r'(?![A-Za-z0-9_])', row) is not None


def require_release(name, frozen_sha=None):
    """總監放行（D-327 ②；MON H1）：agents/r2008_redo/RELEASE_<name>.txt 由總監寫入並已 commit，KEY=VALUE 含
       DECISION=D-…、PROGRAM=<name>、FROZEN_SHA256=…、CODE_SHA256=…（CODE.sha256 檔的雜湊）、N_UPPER=…（holdout 用）；
       DECISION 須出現在 governance/DECISIONS.md。不接受命令列編號。"""
    f = H / f'RELEASE_{name}.txt'
    if not f.exists() or not committed(f):
        raise Refuse(f'{name}：放行檔 {f.name} 不存在或未 commit')
    kv = dict(ln.strip().split('=', 1) for ln in f.read_text(encoding='utf-8').splitlines() if '=' in ln)
    if kv.get('PROGRAM') != name or not kv.get('DECISION', '').startswith('D-'):
        raise Refuse(f'{name}：放行檔的 PROGRAM／DECISION 欄不符')
    decf = RS / 'governance' / 'DECISIONS.md'
    if not committed(decf):
        raise Refuse(f'{name}：governance/DECISIONS.md 有未 commit 的改動')
    rows = [ln for ln in decf.read_text(encoding='utf-8').splitlines() if f"| {kv['DECISION']} |" in ln]
    if len(rows) != 1:
        raise Refuse(f'{name}：DECISIONS.md 沒有唯一的 {kv["DECISION"]} 列')
    if not release_text_ok(rows[0], name):
        raise Refuse(f'{name}：{kv["DECISION"]} 的決策文字沒有固定句「放行執行：R2008 {name}」（MON R3、M3）')
    if name == 'holdout' and not str(kv.get('N_UPPER', '')).strip().isdigit():
        raise Refuse('holdout：放行檔缺 N_UPPER 或不是整數（MON R3）')
    if kv.get('CODE_SHA256') != sha(H / 'CODE.sha256'):
        raise Refuse(f'{name}：放行檔的 CODE_SHA256 與現行 CODE.sha256 不符')
    if frozen_sha is not None and kv.get('FROZEN_SHA256') != frozen_sha:
        raise Refuse(f'{name}：放行檔的 FROZEN_SHA256 與 FROZEN.txt 不符')
    return kv


def ledger_N(topic='R2008'):
    """MON H2：取執行當時帳本 governance/trial_registry.csv 最後一列的累計 N（全帳最新值；只讀）；另回傳本題列序號（確認本題已入帳）。"""
    import csv
    with open(RS / 'governance' / 'trial_registry.csv', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    mine = [r for r in rows if r['題目代號'] == topic]
    if len(mine) != 1:
        raise Refuse(f'帳本找不到唯一的 {topic} 列')
    return int(rows[-1]['累計N']), rows[-1]['序'], mine[0]['序']


def read_frozen():
    """FROZEN.txt＋FROZEN.sha256（K5）。回傳 dict（FROZEN 為 None 表示「無」）。"""
    f, s = H / 'FROZEN.txt', H / 'FROZEN.sha256'
    if not f.exists() or not s.exists() or s.read_text().split()[0] != sha(f):
        raise Refuse('K5：開發窗未凍結（FROZEN.txt 不存在或與 FROZEN.sha256 不符）')
    kv = dict(ln.split('=', 1) for ln in f.read_text(encoding='utf-8').splitlines() if '=' in ln and '\t' not in ln)
    fz = kv.get('FROZEN')
    return dict(frozen=(None if fz in (None, '無') else fz), sigma_star=(float(kv['SIGMA_STAR']) if kv.get('SIGMA_STAR') else None), sha256=sha(f), raw=kv)


def rescaled_holdout(T, P, U, Z, cell, cap, shift, h0, cost='strict', block=None, judge_path=True, run=None, version='v3'):
    """PREREG 3.2：保留窗重新起跑——起始資金縮放使 h0（2018-12-28）收盤淨值＝名目資金 cap；訊號與持股狀態沿用 h0 收盤後。
       事前寫死（MON R8、D-331）：最多縮放 6 次（c_{n+1}＝c_n×cap÷nav_n(h0)），取 |nav(h0)÷cap−1| 最小的一次；
       誤差 > ±1% 的路徑照用、回傳旗標供報告逐條列出；**判定路徑**誤差 > ±5% 才停下報總監（Refuse）。
       最後把淨值除以 nav(h0) 再乘 cap，h0 當天恰為 cap。run＝(cell, 起始資金, shift, cost, block, version) → 物件（.nav）；預設用 run_cell。
       回傳 (保留窗淨值 Series（h0 起）, 誤差, 該次 run, 縮放次數, 誤差是否 > 1%)。"""
    if run is None:
        def run(cell_, c0_, s_, cost='strict', block=None, version='v3'):
            if version != 'v3':
                T._set_version(version)
            try:
                return run_cell(T, P, U, Z, cell_, c0_, s_, cost=cost, block=block)
            finally:
                if version != 'v3':
                    T._set_version('v3')
    c0 = cap; best = None
    for n in range(1, 7):
        r = run(cell, c0, shift, cost=cost, block=block, version=version)
        v = float(r.nav.loc[h0]); err = v / cap - 1
        if best is None or abs(err) < abs(best[1]):
            best = (r, err, n)
        else:
            del r
        if abs(err) <= 1e-9:
            break
        c0 = c0 * cap / v
    r, err, n = best
    if judge_path and abs(err) > 0.05:
        raise Refuse(f'判定路徑保留窗縮放 6 次後最小誤差 {err:+.4f} 超過 ±5%（MON R8）：停下報總監')
    hn = r.nav.loc[h0:] / float(r.nav.loc[h0]) * cap
    return hn, float(err), r, int(n), bool(abs(err) > 0.01)


def bear_dd(nav, a, b):
    x = pd.Series(nav, dtype=float).loc[pd.Timestamp(a):pd.Timestamp(b)]
    return float((x / x.cummax() - 1).min()) if len(x) > 1 else float('nan')


BEARS = {'2008': ('2008-01-01', '2008-12-31'), '2011': ('2011-01-01', '2011-12-31'), '2015': ('2015-01-01', '2015-12-31'),
         '2018Q4': ('2018-10-01', '2018-12-31'), '2020-03': ('2020-01-01', '2020-06-30'), '2022': ('2022-01-01', '2022-12-31'),
         '2024-07～2025-04': ('2024-07-01', '2025-04-30')}
V4_BEARS = {'2022': ('2022-01-03', '2022-12-30'), '2024-07～2025-04': ('2024-07-01', '2025-04-30')}


# ---------------------------------------------------------------- 8. DEPS、RUN_LOG（MON D4、D6）
def dep_modules():
    """目前已載入、位於研究倉庫內的 Python 模組檔（agents、benchmark、governance）。"""
    out = set()
    for m in list(sys.modules.values()):
        f = getattr(m, '__file__', None)
        if f and str(Path(f).resolve()).startswith(str(RS)):
            out.add(str(Path(f).resolve().relative_to(RS)))
    return sorted(out)


def check_deps(strict_modules=True):
    """DEPS.sha256（mkdeps.py 產生、核可後鎖定）：每列 '<sha256>  <路徑>'；路徑相對 RS 或絕對路徑。全部相符才過；
       strict_modules：目前已載入的倉庫內模組都必須列在 DEPS 裡（agents/r2008_redo 本身另由 CODE.sha256 核）。"""
    f = H / 'DEPS.sha256'
    if not f.exists():
        raise Refuse('DEPS.sha256 不存在')
    listed = set()
    for ln in f.read_text(encoding='utf-8').splitlines():
        if not ln.strip():
            continue
        h, p = ln.split(None, 1)
        q = Path(p) if p.startswith('/') else RS / p
        if not q.exists() or sha(q) != h:
            raise Refuse(f'DEPS 不符：{p}')
        listed.add(p)
    if strict_modules:
        miss = [m for m in dep_modules() if m not in listed and not m.startswith('agents/r2008_redo/')]
        if miss:
            raise Refuse(f'DEPS.sha256 沒有列到已載入的模組：{miss}')
    return sha(f)


def provenance():
    """每份輸出都記：CODE.sha256、DEPS.sha256、除權息版本與修正格數、資料雜湊（MON D6）。"""
    return dict(CODE_sha256=sha(H / 'CODE.sha256') if (H / 'CODE.sha256').exists() else None,
                DEPS_sha256=sha(H / 'DEPS.sha256') if (H / 'DEPS.sha256').exists() else None,
                div=_LOADED.get('div'), exright_info=_LOADED.get('exright_info'),
                data={k: v[1] for k, v in DATA_FILES.items()})


RUN_LOG = H / 'RUN_LOG.jsonl'


def run_log_start(step):
    """MON D6：開始先寫一列；同一步驟已有「結束」→ 只跑一次，拒跑；有「開始」沒有「結束」→ 拒跑（要總監決定才可重跑）。"""
    import datetime
    rows = [json.loads(x) for x in RUN_LOG.read_text(encoding='utf-8').splitlines() if x.strip()] if RUN_LOG.exists() else []
    st = [r for r in rows if r['step'] == step]
    if any(r['event'] == 'end' for r in st):
        raise Refuse(f'{step} 已執行完成（RUN_LOG）：只跑一次')
    if any(r['event'] == 'start' for r in st):
        raise Refuse(f'{step} 有開始沒有結束（RUN_LOG）：要總監決定才可重跑')
    pv = provenance(); pv.pop('data')
    rec = dict(step=step, event='start', utc=datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', **pv)
    with open(RUN_LOG, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def run_log_end(step, out_files):
    import datetime
    rec = dict(step=step, event='end', utc=datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z',
               outputs={str(Path(p).name): sha(p) for p in out_files})
    with open(RUN_LOG, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False) + '\n')


def dry_seed(*parts):
    """MON D8：乾跑固定種子（不得用 Python 內建 hash）。parts 為整數。"""
    return np.random.default_rng([275] + [int(x) for x in parts])


def cap_category(P, t, j, free):
    """MON C1：size 掛勾被呼叫的候選是否進 #3（整張可建比例）。引擎先問目標金額、之後才檢查名額、開盤價、漲停，
       所以名額已滿、沒有開盤價、開盤漲停的候選要排除。回傳 None（進 #3）或 'noslot'／'noopen'／'limup'。"""
    if free <= 0:
        return 'noslot'
    o = P.O[t, j]
    if not (np.isfinite(o) and o > 0):
        return 'noopen'
    if o >= P.LIMUP[t, j] - 1e-9:
        return 'limup'
    return None


def kcheck_gate(modes=('k1k2', 'k3')):
    """MON D7、R5、建議 3：K 驗收結果檔已 commit、ok＝true、CODE 雜湊與現行相同。"""
    code = sha(H / 'CODE.sha256')
    for m in modes:
        f = H / f'K_CHECKS_{m}.json'
        if not f.exists() or not committed(f):
            raise Refuse(f'{f.name} 不存在或未 commit')
        x = json.loads(f.read_text())
        if x.get('ok') is not True or x.get('provenance', {}).get('CODE_sha256') != code:
            raise Refuse(f'{f.name} 未通過或程式雜湊與現行 CODE.sha256 不同（改過程式要重跑 K 驗收）')


def refuse_if_exists(*files):
    """MON R2（K5）：結果檔已存在就拒跑（與 RUN_LOG 兩道都要有）。"""
    for f in files:
        if Path(f).exists():
            raise Refuse(f'{Path(f).name} 已存在：只跑一次（K5）')


def run_log_end_of(step):
    """RUN_LOG 中某步驟「結束」列記錄的輸出雜湊（MON R4）；沒有則 Refuse。"""
    rows = [json.loads(x) for x in RUN_LOG.read_text(encoding='utf-8').splitlines() if x.strip()] if RUN_LOG.exists() else []
    e = [r for r in rows if r['step'] == step and r['event'] == 'end']
    if len(e) != 1:
        raise Refuse(f'RUN_LOG 沒有唯一的 {step} 結束列')
    return e[0]['outputs']


def log_event(step, **kw):
    """不設限的紀錄（k_checks 每次執行，含失敗；MON 建議 2）。"""
    import datetime
    rec = dict(step=step, event='record', utc=datetime.datetime.utcnow().isoformat(timespec='seconds') + 'Z', **kw)
    with open(RUN_LOG, 'a', encoding='utf-8') as f:
        f.write(json.dumps(rec, ensure_ascii=False, default=str) + '\n')


def dry_dir(prog):
    """MON 建議 1：每次乾跑用自己的子目錄（程式名＋程序號），結束時只刪自己的。"""
    import os
    d = WORK / 'dry' / f'{prog}_{os.getpid()}'
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---------------------------------------------------------------- 9. 滾動推進的純函式（wf.py、k_checks 用；可單元測試，MON R7 b）
def wf_dispatch(choice, year):
    """年 y 的訊號用哪一格：choice[y]；None（CUR 年）→ 名單清空、續抱集合空（＝全部賣出、錢進 0050）。"""
    c = choice.get(year)
    return ('CUR', dict(targets=[], keep=[])) if c is None else ('CELL', c)


def wf_satw_force(IDX, exec_ts, choice, first_year=2013, init=0.7):
    """時變衛星比例 SW[t] 與強制拉底倉日 FORCE：每年（≥ first_year）第一個換股執行日起換成該年格的衛星比例（CUR 年＝0.0），那一天不看 ±10% 帶寬。"""
    IDX = pd.DatetimeIndex(IDX)
    SW = np.full(len(IDX), init); firsts = {}
    for t in sorted(int(x) for x in exec_ts):
        firsts.setdefault(IDX[t].year, t)
    cur = init
    for t in range(len(IDX)):
        y = IDX[t].year
        if y >= first_year and y in firsts and t >= firsts[y]:
            c = choice.get(y)
            cur = 0.0 if c is None else D_SATW[c.split('-')[3]]
        SW[t] = cur
    return SW, frozenset(t for y, t in firsts.items() if y >= first_year)


def wf_level_check(IDX, SW, firsts, B, E50, E50O, navO, npos, ent_t, levels, flat_years, tol=0.01, settle=20):
    """MON M1（D-336）：滾動推進換格的引擎層檢查（k_checks --k3wf 與 test_r2008 共用；檢查函式，不是選股或統計）。
       levels 年（D1、D2 等有底倉的格）：該年第一個換股日 t＝firsts[y]，用開盤口徑
           B[t] × E50O[t] ÷ E50[t] ÷ navO[t] 與 1−SW[t] 的差 ≤ tol（0.01）。
           （引擎在開盤把底倉拉到新水位；B 是收盤簿記，乘 E50O÷E50 換回開盤；navO 在賣出成本之前、整張取整可能略少，故容許 0.01。）
       flat_years 年（CUR，空手）：該年第一個換股日 t 起到年底沒有新買進（ent_t 不落在 [t, 年底]），
           而且 t 起 settle（20）個交易日內（t～t＋20）持股檔數降到 0（跌停、無成交、5% 成交值上限會讓賣出順延）。
       B、navO、npos：與 IDX 對齊的 Series；E50、E50O：與 IDX 對齊的陣列；SW：逐日衛星比例；ent_t：交易紀錄的進場日索引。
       回傳 {年: dict(kind, ok, t, value)}。"""
    B = np.asarray(pd.Series(B).to_numpy(), dtype=float); navO = np.asarray(pd.Series(navO).to_numpy(), dtype=float)
    npos = np.asarray(pd.Series(npos).to_numpy(), dtype=float); E50 = np.asarray(E50, dtype=float); E50O = np.asarray(E50O, dtype=float)
    ent_t = np.asarray(ent_t, dtype=int); yrs = np.asarray(pd.DatetimeIndex(IDX).year)
    out = {}
    for y in levels:
        if y not in firsts:
            out[str(y)] = dict(kind='level', ok=False, t=None, value=None); continue
        t = int(firsts[y])
        v = float(B[t] * E50O[t] / E50[t] / navO[t]) if navO[t] > 0 and E50[t] > 0 else float('nan')
        out[str(y)] = dict(kind='level', ok=bool(np.isfinite(v) and abs(v - (1.0 - float(SW[t]))) <= tol + 1e-12), t=t, value=v, target=1.0 - float(SW[t]))
    for y in flat_years:
        if y not in firsts:
            out[str(y)] = dict(kind='flat', ok=False, t=None, value=None); continue
        t = int(firsts[y]); yend = int(np.flatnonzero(yrs == y)[-1])
        no_buy = not bool(((ent_t >= t) & (ent_t <= yend)).any())
        w = npos[t:min(t + settle, len(npos) - 1) + 1]
        hit = np.flatnonzero(w == 0)
        out[str(y)] = dict(kind='flat', ok=bool(no_buy and len(hit) > 0), t=t, value=(int(hit[0]) if len(hit) else None), no_new_buys=no_buy)
    return out


# ---------------------------------------------------------------- 9b. 容量 #4 兩口徑與 #9 利率＝0（D-338；MON_R2008_CAPCHECK_DEF.txt 一之 6 a、四 a；只加，不碰選股與統計函式）
def held_ratios(P, lg, info, n_fail):
    """#4 兩口徑（每個執行日 t＝訊號列 k＋1；名義 0 的月份不計）：
       (A) 現行口徑＝執行日收盤持股檔數 ÷ min(10, 當月名單檔數)（含名單外續抱股，可 > 1；與 npos_series 同一持有定義：e ≤ t < x，期末未平倉算到最後一天）。
       (B) 名單內口徑＝名單內持有檔數 ÷ min(10 − 名單外續抱檔數, 名單內持有檔數＋有名額、可成交卻沒買到的檔數 n_fail[t])；
           分母 ≤ 0（名單外續抱占滿名額）→ nan，不計。名額已滿、無開盤價、開盤漲停的候選不算買不到（同 cap_category，D-330 ②）。
       寫法照 MON 一之 6 a。回傳 {t: (A, B)}。"""
    e = lg['ent_t'].to_numpy(int); j = lg['j'].to_numpy(int)
    x = np.where(lg['why'].to_numpy() == 'open_end', P.T, lg['exit_t'].to_numpy(int))
    out = {}
    for v in info:
        t, n = int(v['k']) + 1, int(v['n_tgt'])
        if t > P.T - 1 or n <= 0:
            continue
        held = set(j[(e <= t) & (x > t)].tolist()); L = {int(P.ci[c]) for c in v['targets']}
        hin = len(held & L); nom = min(10 - len(held - L), hin + int(n_fail.get(t, 0)))
        out[t] = (len(held) / min(10, n), hin / nom if nom > 0 else float('nan'))
    return out


def hold_pass(hold_a, hold_b, th=0.8):
    """#4 過關（D-338）：(A)、(B) 都非空，且兩個中位數都 ≥ 80%（B 的 nan 月份先剔除）。回傳 dict(pass_A, pass_B, pass, median_A, median_B, n_A, n_B, n_B_nan)。"""
    a = np.asarray([v for v in hold_a], float); b0 = np.asarray([v for v in hold_b], float); b = b0[np.isfinite(b0)]
    pa = bool(len(a) and np.median(a) >= th); pb = bool(len(b) and np.median(b) >= th)
    return dict(pass_A=pa, pass_B=pb, **{'pass': bool(pa and pb)}, median_A=float(np.median(a)) if len(a) else None,
                median_B=float(np.median(b)) if len(b) else None, min_A=float(a.min()) if len(a) else None, min_B=float(b.min()) if len(b) else None,
                n_A=int(len(a)), n_B=int(len(b)), n_B_nan=int((~np.isfinite(b0)).sum()))


def bvol_rate0(B, sigma, nav_main, start, end):
    """#9 利率＝0 情境（只報告，不進 Q1～Q5、不改選格；MON 四 a 寫法）：同一 σ*，B-VOL 的現金端利率改為 0。回傳 B-VOL 對數報酬（策略面板日）。"""
    nav = pd.Series(nav_main, dtype=float).loc[pd.Timestamp(start):pd.Timestamp(end)]
    D = B._truncate_data(B.Data(start=pd.Timestamp(start)), pd.Timestamp(end)); D.rf = np.zeros_like(np.asarray(D.rf, float))
    bn = B.b_vol(D, sigma)['nav']; bn = bn.reindex(bn.index.union(nav.index)).ffill().reindex(nav.index)
    return logret(bn)


# ---------------------------------------------------------------- 10. N_upper 與 DSR 判定（MON R9、D-333 ④）
def ledger_N_upper(rows=None, start=276):
    """MON M2（D-336）：帳尾 N_upper。帳本沒有獨立欄位，各列在「對帳備註」寫「N_upper：a→b」（全形冒號）。
       自寫、不 import gov03_registry（免得 DEPS 重鎖）；規則與官方讀法相同：
         1. 由序 start（276）起逐列讀，每列取**第一個**「N_upper：a→b」；
         2. 任一列沒有 → 拒跑；a ≠ 上一列的 b → 拒跑；b ＜ a → 拒跑；
         3. 回傳最後一列的 b；若小於該列累計 N → 拒跑。
       rows 給 list[dict]（序、累計N、對帳備註）時只驗該清單（測試用）；預設讀 governance/trial_registry.csv。回傳 (b, 最後一列序)。"""
    import csv, re
    if rows is None:
        with open(RS / 'governance' / 'trial_registry.csv', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
    pat = re.compile(r'N_upper：\s*([\d,]+)\s*→\s*([\d,]+)')
    seg = [r for r in rows if str(r.get('序', '')).strip().isdigit() and int(r['序']) >= start]
    if not seg or int(seg[0]['序']) != start:
        raise Refuse(f'MON M2：帳本找不到序 {start}')
    prev = None
    for r in seg:
        m = pat.search(r.get('對帳備註', '') or '')
        if m is None:
            raise Refuse(f'MON M2：序 {r["序"]} 的對帳備註沒有「N_upper：a→b」')
        a, b = int(m.group(1).replace(',', '')), int(m.group(2).replace(',', ''))
        if prev is not None and a != prev:
            raise Refuse(f'MON M2：序 {r["序"]} 的 N_upper 起點 {a:,} ≠ 上一列終點 {prev:,}')
        if b < a:
            raise Refuse(f'MON M2：序 {r["序"]} 的 N_upper {a:,}→{b:,} 變小')
        prev = b
    last = seg[-1]
    nfull = int(str(last.get('累計N', '')).replace(',', ''))
    if prev < nfull:
        raise Refuse(f'MON M2：帳尾 N_upper {prev:,} ＜ 累計 N {nfull:,}')
    return prev, last['序']


def dsr_pass(dsr_full, dsr_upper, th=0.95):
    """PREREG 第 290 行、D-012、MT_SPEC 2.4：N 與 N_upper 兩種 DSR 都 ≥ 0.95 才算過。"""
    return bool(dsr_full >= th and dsr_upper >= th)


def verdict_status(*conds):
    """MON H6：任一 False → 不通過；有 None（暫定）且其餘 True → 暫定；全 True → 通過。"""
    if any(c is False for c in conds):
        return '不通過'
    if any(c is None for c in conds):
        return '暫定'
    return '通過'
