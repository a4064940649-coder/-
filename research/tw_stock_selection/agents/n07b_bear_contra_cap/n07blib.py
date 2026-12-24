#!/usr/bin/env python3
"""N07b 訓練段與驗證段共用程式庫（PREREG.txt 1550f2195ff1…；第三～十二節）。

不改 n04、n07、s10lib 或任何共用檔；可 import n04lib（PREREG 3.2）。快取一律 scratchpad/n07b/cache。
有解讀空間處照 TRAIN_QUESTIONS.md 與稽核部裁定（MON_N07B_TRAIN_CODE、_R2；D-358）。

0050 部位的混合指數（PREREG 4.1～4.4；n04lib 寫法的「0050＋輸家籃」版）：
  M＝0050 部位的指數；籃內各股以指數單位記，元＝指數單位×S（S＝本格 0050 部位金額÷指數值，每次建籃更新）。
  建籃：目標張數＝floor(該路徑 E0 的 0050 部位×0.5÷5÷(收盤×1,000))；合計超過本格 0050 部位×0.5 時依代號由大到小每檔輪流減一張；
    重建日先把現有持股取整到整張（零頭 ≤ 0.5 張與 0050 對轉，記「換算調整」），再以整張下單到目標（MON R3 P1）；
    收盤漲停不買、跌停不賣、無成交不動；5% 成交值上限取整到張、不足一張不成交（買單留 0050、賣單順延）。
  本格 0050 部位金額要模擬後才知道 → 固定迭代 4 輪；最後一輪差距 > 1e-4 即拒跑回報（MON T5）。
  成本：籃子逐筆＝max(COST_RULES 4.2 分級, 0.3%)＋半跳動、手續費 0.1425%×0.28（最低 20 元）、賣出證交稅 0.3%；0050 側照 n04lib。
  引擎內部 0050 停泊流量：自寫 swapped_basket，滑價＝f×0050 半跳動率＋(1−f)×籃子加權個股滑價，稅＝f×0.1%＋(1−f)×0.3%（MON T1）。
  下市：最後上市日之後以最後收盤扣賣出成本出場；壓力情境「下市 ×0」歸零。"""
import sys, os, re, json, time, math, hashlib, subprocess, csv, gc, contextlib, threading, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
RS = AG.parent
sys.path.insert(0, str(H))
import fcaplib as FL                                          # noqa: E402  （K＝5、合格條件、分數、pick、ledger_tail、k8_scan、leaks_in_obj）

SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/n07b')
PREREG_SHA = '1550f2195ff195846401d2e0d365e16163d9e7bb9c8c124afac6f8a6e357e3d4'
TOPIC = 'N07b'
LEDGER_SEQ = '405'
CELLS = ('CT12_HALF', 'CT1_HALF')                             # 登記順序（第五節）
MAIN_CANDIDATE = 'CT12_HALF'
W_OFF = 0.5
K = FL.K
SHIFTS = (0, 1, 2, 3)
CAP_STEPS = (0, 100_000, 200_000, 300_000)                     # 路徑資金＝C*＋0／10／20／30 萬（第六節）
N_RND = 50
N_PASS = 4                                                    # T5：本格與 RND5、訓練與驗證一律固定 4 輪
GAP_STOP = 1e-4
GAP_NOTE = 1e-6
RND_SEED = lambda path_idx, grp: 268 * 1000 + path_idx * 50 + grp   # 第五節（MON M6）
FEE = 0.001425 * 0.28
MIN_FEE = 20.0
TAX_STOCK = 0.003
STRESS_XSLIP = 0.002                                          # 壓力情境：單邊再 +0.2%（COST_RULES 4.3）
LOT = 1000.0
SEGV = {'2022': ('2022-01-03', '2022-12-30'), '2024-07~2025-04': ('2024-07-01', '2025-04-30')}
TRAIN_A, TRAIN_B = '2016-02-01', '2022-01-01'                 # 訓練窗＝(2016-01-29, 2021-12-30]（取「之前最後一個交易日」）
GATE_N = 12                                                   # 12/16
CODE_FILES = ('n07blib.py', 'train.py', 'validate.py', 'k_checks.py', 'test_n07b.py')
CODE_LOCK = 'CODE_TRAIN.sha256'                               # F-CAP 的 CODE.sha256 已鎖定，訓練／驗證另用一個（TRAIN_QUESTIONS Q1）
DEPS_LOCK = 'DEPS_TRAIN.sha256'
RUN_LOG = 'RUN_LOG_TRAIN.txt'
A13 = RS / 'raw/ext_macro/cbc/10359_五大銀行存放款利率歷史月資料/A13Rate.csv.gz'
A13_SHA = '9b5fbc55ac21b950b44912ee553326ba94f9175e382a36cad5173829ff82baba'
TPE = dt.timezone(dt.timedelta(hours=8))


class Refuse(RuntimeError):
    """門禁不過：拒跑（不寫任何結果檔）。"""


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def now_tpe():
    return dt.datetime.now(TPE)


# ================================================================== 一、門禁
def blocked_time(t=None):
    """不跑重程式的時段（台北）：06:25～06:55、08:00～08:50、18:15～19:10、21:25～21:45（PREREG 第十二節、D-346）。
    PREREG「09:30 之後只做輕量」：正式執行時段由總監排定（TRAIN_QUESTIONS Q12）。"""
    t = t or now_tpe(); m = t.hour * 60 + t.minute
    return (385 <= m < 415) or (480 <= m < 530) or (1095 <= m < 1150) or (1285 <= m < 1305)


def committed(path):
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
    p = Path(path).resolve(); d = str(p.parent)
    a = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', d, 'ls-files', '--error-unmatch', str(p)], capture_output=True, env=env)
    b = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', d, 'diff', '--quiet', 'HEAD', '--', str(p)], capture_output=True, env=env)
    return a.returncode == 0 and b.returncode == 0


def head_commit():
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
    return subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', str(H), 'rev-parse', 'HEAD'], capture_output=True, text=True, env=env).stdout.strip()


def check_prereg(here=H):
    if sha(here / 'PREREG.txt') != PREREG_SHA or (here / 'PREREG.sha256').read_text().split()[0] != PREREG_SHA:
        raise Refuse('PREREG sha256 不符')


def check_code(here=H, lock=CODE_LOCK, files=CODE_FILES):
    want = {}
    for l in (here / lock).read_text().split('\n'):
        if l.strip():
            h_, n = l.split(None, 1); want[n.strip()] = h_
    got = {n: sha(here / n) for n in files}
    if want != got:
        raise Refuse(f'{lock} 不符')
    return got


def check_committed(names, here=H):
    for n in names:
        if not committed(here / n):
            raise Refuse(f'未 commit 或工作樹有改動：{n}')


def refuse_if_exists(*paths):
    for p in paths:
        if Path(p).exists():
            raise Refuse(f'{Path(p).name} 已存在：只跑一次，拒絕重跑')


def run_log(msg, here=H):
    with open(here / RUN_LOG, 'a', encoding='utf-8') as f:
        f.write(f'{now_tpe().strftime("%Y-%m-%d %H:%M:%S")} 台北｜{msg}\n')


def unfinished(prog, here=H):
    """RUN_LOG_TRAIN.txt 中 prog 最後一個「開始」之後沒有「完成」→ True（下次拒跑，由總監決定）。"""
    f = here / RUN_LOG
    if not f.exists():
        return False
    st = None
    for l in f.read_text(encoding='utf-8').split('\n'):
        if f'｜{prog} 正式開始' in l:
            st = 'start'
        elif f'｜{prog} 正式完成' in l:
            st = 'done'
    return st == 'start'


def read_cstar(here=H):
    """C*：讀 CSTAR.txt（F-CAP 結果）；檔不存在、未 commit、或其中記的 FCAP_RESULT.json sha256 與實檔不符即拒跑；找不到 C* 即拒跑。"""
    f, j = here / 'CSTAR.txt', here / 'FCAP_RESULT.json'
    if not f.exists():
        raise Refuse('CSTAR.txt 不存在（F-CAP 未完成）')
    for p in (f, j):
        if not committed(p):
            raise Refuse(f'{p.name} 未 commit')
    t = f.read_text(encoding='utf-8')
    m = re.search(r'C\*＝(\d+)', t)
    if not m:
        raise Refuse('CSTAR.txt 沒有 C*（F-CAP 找不到 C* → 整題停在 0 格）')
    m2 = re.search(r'FCAP_RESULT\.json sha256 ([0-9a-f]{64})', t)
    if not m2 or m2.group(1) != sha(j):
        raise Refuse('CSTAR.txt 記錄的 FCAP_RESULT.json sha256 與實檔不符')
    cs = int(m.group(1))
    jj = json.loads(j.read_text(encoding='utf-8'))
    if jj['result']['summary']['cstar'] != cs:
        raise Refuse('CSTAR.txt 與 FCAP_RESULT.json 的 C* 不一致')
    return cs, sha(f)


def caps_of(cstar):
    return tuple(float(cstar + d) for d in CAP_STEPS)


def paths_of(cstar):
    """路徑序號 0～15＝位移外層、資金內層（第五節 MON M6）。回傳 [(idx, shift, cap)]。"""
    out, i = [], 0
    for s in SHIFTS:
        for c in caps_of(cstar):
            out.append((i, s, c)); i += 1
    return out


def path_key(s, cap):
    return f'{int(cap) // 10000}萬|+{s}'


def ledger(here=RS):
    with open(here / 'governance' / 'trial_registry.csv', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    mine = [r for r in rows if r['題目代號'] == TOPIC]
    if len(mine) != 1 or mine[0]['序'] != LEDGER_SEQ:
        raise Refuse(f'帳本找不到唯一的 {TOPIC} 列（應為序 {LEDGER_SEQ}）')
    try:
        seq, n, nu = FL.ledger_tail(rows)
    except ValueError as e:
        raise Refuse(f'N_upper 嚴格讀法：{e}')
    return dict(ledger_tail_seq=seq, N=n, N_upper=nu, ledger_sha256=sha(here / 'governance' / 'trial_registry.csv'))


RELEASE_SENTENCE = '放行執行：N07b validate'


def release_text_ok(row):
    """決策列須含固定句「放行執行：N07b validate」：句子前面只能是列首、句號、分號、直線或圈號（可有空白），
    後面須是字串結尾或非英數字元；「不得放行…」「尚未放行…」等寫法一律不通過（MON 建議 1、D-358）。"""
    return re.search(r'(?:^|[。；|①-⑳])\s*' + re.escape(RELEASE_SENTENCE) + r'(?![A-Za-z0-9_])', row) is not None


def require_release(frozen_sha, here=H, rs=RS):
    """驗證段放行檔 RELEASE_validate.txt（總監寫入並 commit；KEY=VALUE：DECISION、PROGRAM=validate、FROZEN_SHA256、CODE_SHA256、N_UPPER）。
    DECISION 須是 DECISIONS.md 唯一一列，且該列含固定句。"""
    f = here / 'RELEASE_validate.txt'
    if not f.exists() or not committed(f):
        raise Refuse('放行檔 RELEASE_validate.txt 不存在或未 commit')
    kv = dict(ln.strip().split('=', 1) for ln in f.read_text(encoding='utf-8').splitlines() if '=' in ln)
    if kv.get('PROGRAM') != 'validate' or not kv.get('DECISION', '').startswith('D-'):
        raise Refuse('放行檔 PROGRAM／DECISION 欄不符')
    decf = rs / 'governance' / 'DECISIONS.md'
    if not committed(decf):
        raise Refuse('DECISIONS.md 有未 commit 的改動')
    rows = [ln for ln in decf.read_text(encoding='utf-8').splitlines() if f"| {kv['DECISION']} |" in ln]
    if len(rows) != 1 or not release_text_ok(rows[0]):
        raise Refuse(f'{kv["DECISION"]} 沒有唯一的決策列或缺固定句「{RELEASE_SENTENCE}」')
    if kv.get('CODE_SHA256') != sha(here / CODE_LOCK):
        raise Refuse('放行檔 CODE_SHA256 與現行 CODE_TRAIN.sha256 不符')
    if kv.get('FROZEN_SHA256') != frozen_sha:
        raise Refuse('放行檔 FROZEN_SHA256 與 FROZEN.txt 不符')
    if not str(kv.get('N_UPPER', '')).strip().isdigit():
        raise Refuse('放行檔缺 N_UPPER')
    return kv


def check_data():
    """資料雜湊：沿用 fcap.py 的 DATA_SHA、DIV-N0 逐檔、FD_SHA、clone HEAD（fcap.gates_real 已含三支 F-CAP 程式與 PREREG 的 commit 檢查），另加 A13Rate（RB_HALF 用）。"""
    import fcap as FC
    g = FC.gates_real()
    if sha(A13) != A13_SHA:
        raise Refuse('A13Rate 雜湊不符')
    g['A13Rate'] = A13_SHA
    return g


def dep_modules():
    out = set()
    for m in list(sys.modules.values()):
        f = getattr(m, '__file__', None)
        if f and str(Path(f).resolve()).startswith(str(RS)) and '/n07b_bear_contra_cap/' not in str(Path(f).resolve()):
            out.add(str(Path(f).resolve().relative_to(RS)))
    return sorted(out)


def write_deps():
    lines = [f'{sha(RS / m)}  {m}' for m in dep_modules()]
    (H / DEPS_LOCK).write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return len(lines)


def check_deps():
    f = H / DEPS_LOCK
    if not f.exists():
        raise Refuse(f'{DEPS_LOCK} 不存在')
    want = {}
    for l in f.read_text().split('\n'):
        if l.strip():
            h_, p = l.split(None, 1); want[p.strip()] = h_
    for p, h_ in want.items():
        if sha(RS / p) != h_:
            raise Refuse(f'依賴模組變動：{p}')
    miss = [m for m in dep_modules() if m not in want]
    if miss:
        raise Refuse(f'已載入但不在 {DEPS_LOCK} 的模組：{miss}')
    return len(want)


def k8(names=CODE_FILES, here=H, extra=()):
    """K8：n07b 全部程式（含 import 的 n04lib、n07b F-CAP 檔）不含 N04 結果檔路徑字串。"""
    texts = {n: (here / n).read_text(encoding='utf-8') for n in names}
    for p in extra:
        texts[str(p)] = Path(p).read_text(encoding='utf-8')
    hit = FL.k8_scan(texts)
    if hit:
        raise Refuse(f'K8 不過：{hit}')
    return True


# ================================================================== 二、訊號與建籃日
def exec_schedule(ON, month_end, t_from, t_to):
    """(t_from, t_to] 內每個交易日的籃子動作：'build'（轉弱或 off 期間月底後一日）、'exit'（off→on）。回傳 {e: (動作, off 段序號)}。"""
    sch, seg = {}, -1
    for e in range(t_from + 1, t_to + 1):
        if not ON[e] and (ON[e - 1] or e == t_from + 1):
            seg += 1
        if not ON[e] and (ON[e - 1] or month_end[e - 1]):
            sch[e] = ('build', seg)
        elif ON[e] and not ON[e - 1]:
            sch[e] = ('exit', seg)
    return sch


def off_segments(ON, a, b):
    """(a, b] 內的 off 段：[(起, 迄)] 列號；只給內部使用，不輸出日期。"""
    out, i = [], a + 1
    while i <= b:
        if not ON[i]:
            j = i
            while j + 1 <= b and not ON[j + 1]:
                j += 1
            out.append((i, j)); i = j + 1
        else:
            i += 1
    return out


def slip_rate(v60, price):
    """COST_RULES 4.2 分級與 0.3% 取大，再加半個跳動單位÷價格（PREREG 4.4）。V60 < 3,000 萬以 0.5% 計（已在形成日合格條件排除，賣出時才可能遇到）。"""
    tier = 0.0015 if v60 >= 5e8 else (0.003 if v60 >= 1e8 else 0.005)
    p = float(price)
    t = 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0
    return max(tier, 0.003) + 0.5 * t / p


# ================================================================== 三、混合指數（0050＋輸家籃）
def _tradable(HS, C, t, j):
    c = C[t, j]
    return bool(HS[t, j] and np.isfinite(c) and c > 0)


def build_basket_mix(A, sched, picker, ref_amt, cell_amt, *, cm=1.0, xslip=0.0, delist_zero=False, drop_seg=None, ban=None, t_end=None):
    """A：dict（E50、E50O、E50C_raw、R、AOR、C、LIMUP、LIMDN、HAS、V60、AMT、last_listed、t0、IDX、etf_tick）。
    sched：exec_schedule 輸出；picker(e)：依分數排序、已扣 E0 持股的合格清單（欄序；合格 <20 回傳 None）；
    ref_amt[e]：該路徑 E0 的 0050 部位金額；cell_amt[e]：本格 0050 部位金額估計；ban：{(j, 'YYYY-MM')}（V3；被禁者跳過、往後遞補）；
    drop_seg：K7 反事實（該 off 段不建籃）。
    記帳：籃內各股以指數單位記；元＝指數單位×S，S＝本格 0050 部位金額÷0050 部位指數值；建籃日、off→on 日、合格不足 20 檔的建籃日都更新 S（MON R3 P1(e)）。
    下單一律整張（PREREG 4.4；MON R3 P1）：q＝現值÷(收盤×1,000)，n＝目標張數（floor(每檔目標÷(收盤×1,000))，超過 50% 時依代號由大到小每檔輪流減一張）。
      (a) 建籃日先取整：h＝round(q)，零頭 r＝q−h（|r| ≤ 0.5 張）與 0050 對轉，記為「換算調整」（adjust_out／adjust_in），
          照滑價、手續費率與稅計成本、不計最低 20 元、不受 5% 上限；漲停不得補（r＜0）、跌停不得轉出（r＞0）。
      (b) 再下單 n−h 張（整數）；每日張數 ≤ floor(當日成交值×5%÷(收盤×1,000))，不到一張不成交；買單超過部分留 0050、不順延；賣單超過部分順延。
      (c) 當日無成交：全部不動。收盤漲停不買、跌停不賣。
      (d) 順延賣單與 off→on 全部賣出：每日賣整數張；目標為 0 且賣到剩不足一張時，零頭一併結清。
    每段損益＝逐日累加「前一日持有金額×當日報酬」再扣成本。
    回傳 dict(E50, E50O, f_open, sb_open, builds, trades, spells, bret, n_pending_days, identity)。"""
    E, EO, EC = A['E50'], A['E50O'], A['E50C_raw']
    R, AOR, C, LU, LD, HS, V6, AM = A['R'], A['AOR'], A['C'], A['LIMUP'], A['LIMDN'], A['HAS'], A['V60'], A['AMT']
    T, t0 = len(E), int(A['t0'])
    t_end = T - 1 if t_end is None else t_end
    etf_tick = A['etf_tick']
    M = np.array(E, float).copy(); MO = np.array(EO, float).copy()
    f_open = np.ones(T); sb_open = np.zeros(T); bret = np.full(T, np.nan)
    val, tl = {}, {}                                           # val：持有（指數單位）；tl：目標張數（整數）
    S = 0.0
    spells, open_sp, builds, trades = [], {}, [], []
    pend, dev = 0, False
    pend_set = set()                                           # 建籃日賣不完、要順延減碼的檔
    for t in range(t0 + 1, T):
        Mp = M[t - 1]
        hb = sum(val.values())
        f0 = (Mp - hb) / Mp if Mp > 0 else 1.0
        f_open[t] = f0
        if hb > 0:                                             # 引擎停泊流量的籃子滑價（前一日 V60 與收盤；含壓力加碼）
            sb_open[t] = sum(v * (slip_rate(float(V6[t - 1, j]) if np.isfinite(V6[t - 1, j]) else 0.0, float(C[t - 1, j]) if np.isfinite(C[t - 1, j]) and C[t - 1, j] > 0 else 1.0) + xslip)
                             for j, v in val.items()) / hb
        MO[t] = (Mp - hb) * EO[t] / E[t - 1] + sum(v * AOR[t, j] for j, v in val.items())
        g0 = E[t] / E[t - 1]
        v0 = (Mp - hb) * g0
        if hb > 0:
            nb = {j: v * (1.0 + R[t, j]) for j, v in val.items()}
            bret[t] = sum(nb.values()) / hb - 1.0
            for j, v in val.items():
                if j in open_sp:
                    open_sp[j]['pnl_ntd'] += v * S * R[t, j]
            val = nb
        V = v0 + sum(val.values())
        cost = 0.0
        # ---- 下市
        for j in [j for j in val if t > A['last_listed'][j]]:
            x = val.pop(j); tl.pop(j, None)
            cdl = 0.0 if delist_zero else x * (FEE + TAX_STOCK) * cm
            v0 += 0.0 if delist_zero else x - cdl
            sp = open_sp.pop(j, None)
            if sp:
                sp['pnl_ntd'] -= (x if delist_zero else cdl) * S
                sp.update(exit_t=t, why='delist'); spells.append(sp)
            trades.append(dict(j=int(j), t=t, side='delist', lots=float('nan'), price=float('nan'), ntd=x * S, cost_ntd=cdl * S, idx_amt=x))
        # ---- 當日動作
        act = sched.get(t) if t <= t_end else None
        if act is not None and drop_seg is not None and act[1] == drop_seg:
            act = ('exit', act[1]) if val else None
        is_build = act is not None and act[0] == 'build'
        if act is not None and V > 0 and cell_amt.get(t, 0) > 0:
            S = cell_amt[t] / V                                # P1(e)：建籃、off→on、合格不足 20 檔的日子都更新
        listed, info = [], None
        if is_build:
            cand = picker(t)
            info = dict(t=t, seg=act[1], skipped=cand is None)
            if cand is not None and S > 0:
                ym = str(A['IDX'][t])[:7]
                listed = [int(j) for j in cand if not (ban and (int(j), ym) in ban)][:K]
                per = 0.5 * ref_amt[t] / K
                px = lambda j: float(C[t, j]) if np.isfinite(C[t, j]) and C[t, j] > 0 else (float(C[t - 1, j]) if np.isfinite(C[t - 1, j]) else 0.0)
                want = {j: (int(np.floor(per / (px(j) * LOT) + 1e-12)) if px(j) > 0 else 0) for j in listed}
                cap_amt = 0.5 * cell_amt[t]
                tot = lambda: sum(n * px(j) * LOT for j, n in want.items())
                while tot() > cap_amt + 1e-6 and any(n > 0 for n in want.values()):   # T4：依代號由大到小，每檔輪流減一張
                    for j in sorted(want, reverse=True):
                        if want[j] > 0 and tot() > cap_amt + 1e-6:
                            want[j] -= 1
                tl = dict(want)
                info.update(list=listed, want=dict(want), target=0.5 * ref_amt[t], cap_amt=cap_amt, S=S)
            else:
                tl = {}
            builds.append(info)
        elif act is not None and act[0] == 'exit':
            tl = {}
        # ---- 執行（整張）
        v0_pre = v0
        for j in sorted(set(val) | set(tl)):
            if act is None and not ((j in val and tl.get(j, 0) == 0) or j in pend_set):
                continue                                       # 平日只處理順延的賣單
            trad = _tradable(HS, C, t, j)
            if not trad or S <= 0:
                if j in val and (tl.get(j, 0) == 0 or j in pend_set or is_build):
                    pend += 1                                  # (c) 無成交：當日不動；
                    if is_build:
                        pend_set.add(j)                        # MON R4 R3：持有多於目標者順延到下一個可成交日賣整張（買單不順延）
                continue
            c = float(C[t, j]); unit = c * LOT
            up, dn = c >= LU[t, j] - 1e-9, c <= LD[t, j] + 1e-9
            capn = int(np.floor(0.05 * (float(AM[t, j]) if np.isfinite(AM[t, j]) else 0.0) / unit + 1e-12))
            s = slip_rate(float(V6[t - 1, j]) if np.isfinite(V6[t - 1, j]) else 0.0, c) + xslip
            q = val.get(j, 0.0) * S / unit
            sp = open_sp.get(j)

            def book(kind, amt_ntd, cost_ntd, lots):
                nonlocal v0, cost, sp
                x = amt_ntd / S
                if kind in ('buy', 'adjust_in'):
                    v0 -= x; val[j] = val.get(j, 0.0) + x
                    if sp is None:
                        sp = open_sp[j] = dict(j=int(j), ent_t=t, pnl_ntd=0.0)
                else:
                    x = min(x, val.get(j, 0.0)); v0 += x; val[j] = val.get(j, 0.0) - x
                cost += cost_ntd / S
                if sp is not None:
                    sp['pnl_ntd'] -= cost_ntd
                trades.append(dict(j=int(j), t=t, side=kind, lots=lots, price=c, ntd=amt_ntd, cost_ntd=cost_ntd, idx_amt=x))
            # (a) 建籃日先取整（換算調整）
            if is_build and q > 0 and tl.get(j, 0) > 0:        # 要全數賣出的檔不做取整，直接整張賣、最後一張連零頭結清
                h = int(np.floor(q + 0.5)); r = q - h
                if abs(r) * unit >= 0.01 and not ((r > 0 and dn) or (r < 0 and up)):
                    amt = abs(r) * unit
                    book('adjust_out' if r > 0 else 'adjust_in', amt, amt * (s + FEE + (TAX_STOCK if r > 0 else 0.0)) * cm, float(r))
                    q = float(h)
                else:
                    q = q if abs(r) * unit >= 0.01 else float(h)
            tgt = tl.get(j, 0)
            hq = int(np.floor(q + 0.5)) if (is_build and tgt > 0) else q   # MON R4 R2：目標 0 的檔用未取整張數判斷要不要賣
            if is_build and tgt > hq:                          # (b) 買：整張、5% 上限、漲停不買；超過部分留 0050
                n = 0 if up else min(tgt - hq, capn)
                tl[j] = hq + n
                if n > 0:
                    amt = n * unit
                    book('buy', amt, (amt * s + max(FEE * amt, MIN_FEE)) * cm, n)
            elif tgt < hq - 1e-9:                              # (b)(d) 賣：整張、5% 上限、跌停不賣；超過部分順延
                if dn or capn < 1:
                    pend += 1; pend_set.add(j)
                else:
                    have = q
                    need = int(np.floor(have - tgt + 1e-9)) if tgt > 0 else int(np.ceil(have - 1e-9))   # 減碼不得賣到低於目標
                    n = min(max(need, 0), capn)
                    if n > 0:
                        clear = tgt == 0 and n >= int(np.ceil(have - 1e-9))     # 剩最後一張時零頭一併結清
                        whole = int(np.floor(have + 1e-9)) if clear else n
                        if whole > 0:
                            amt = whole * unit
                            book('sell', amt, (amt * s + max(FEE * amt, MIN_FEE) + amt * TAX_STOCK) * cm, whole)
                        if clear:
                            rr = max(have - whole, 0.0)
                            if rr * unit >= 0.01:                  # 零頭結清（不算整張下單）
                                a_ = rr * unit
                                fee_ = FEE * a_ if whole > 0 else max(FEE * a_, MIN_FEE)   # MON R4 R1：單獨結清是一筆獨立賣單，收最低 20 元
                                book('adjust_clear', a_, (a_ * s + fee_ + a_ * TAX_STOCK) * cm, float(rr))
                    if need > capn:
                        pend += 1; pend_set.add(j)
                    else:
                        pend_set.discard(j)
            if val.get(j, 0.0) * S < 0.5:
                if j in val:
                    v0 += val.pop(j)
                if j in open_sp and tl.get(j, 0) == 0:
                    sp_ = open_sp.pop(j); sp_.update(exit_t=t, why='sell'); spells.append(sp_)
                if tl.get(j, 0) == 0:
                    tl.pop(j, None)
                pend_set.discard(j)
        if is_build and info is not None and not info['skipped']:
            pxb = lambda j: float(C[t, j]) if np.isfinite(C[t, j]) and C[t, j] > 0 else (float(C[t - 1, j]) if np.isfinite(C[t - 1, j]) else 0.0)
            hold = {j: val.get(j, 0.0) * S for j in listed if val.get(j, 0.0) > 0}
            q_ = {j: hold[j] / (pxb(j) * LOT) for j in hold if pxb(j) > 0}
            lots_act = {j: int(round(v)) for j, v in q_.items() if abs(v - round(v)) < 1e-6}
            info.update(holding_ntd=hold, bought=sum(hold.values()), n_bought=len(hold), px={j: pxb(j) for j in listed},
                        lots=lots_act, whole=sorted(lots_act), filled={j: (lots_act.get(j, -1) == info['want'][j]) if j in hold else info['want'][j] == 0 for j in listed},
                        weight=sum(hold.values()) / cell_amt[t] if cell_amt.get(t, 0) > 0 else 0.0,
                        other_held_ntd=float(sum(v * S for j, v in val.items() if j not in listed)),
                        pending_list_ntd=float(sum(val.get(j, 0.0) * S for j in listed if j in pend_set)),
                        n_other_held=int(sum(1 for j in val if j not in listed)))
        # ---- 0050 這一側的移轉成本（n04lib 寫法）
        x50 = abs(v0 - v0_pre)
        if x50 > 0:
            pc = EC[t] if np.isfinite(EC[t]) and EC[t] > 0 else 100.0
            cost += x50 * (FEE + 0.5 * etf_tick(pc) / pc + (0.001 if v0 < v0_pre else 0.0)) * cm
        if is_build and info is not None and not info['skipped']:
            tv = v0 + sum(val.values())
            info['index_weight_precost'] = sum(val.values()) / tv if tv > 0 else 0.0
        if not dev and not val and cost == 0.0 and abs(v0 - V) <= 0.0:
            M[t] = E[t]; MO[t] = EO[t]
            continue
        dev = True
        v0 -= cost
        M[t] = v0 + sum(val.values())
    for j, sp in open_sp.items():
        sp.update(exit_t=T - 1, why='open_end'); spells.append(sp)
    if not dev:
        return dict(identity=True, E50=A['E50'], E50O=A['E50O'], f_open=np.ones(T), sb_open=np.zeros(T), builds=builds, trades=[], spells=[], bret=bret, n_pending_days=0)
    return dict(identity=False, E50=M, E50O=MO, f_open=f_open, sb_open=sb_open, builds=builds, trades=trades, spells=spells, bret=bret, n_pending_days=pend)


class _BCur:
    w = 1.0
    n_enc = 0


class _BTax:
    """TAX_ETF 的替身：0050 流量的賣出稅＝0.1%×(f＋3×(1−f))＝f×0.1%＋(1−f)×0.3%（T1）；f＝1（未編碼）時與原值逐位相同。"""
    def __mul__(self, o):
        return (TAX0 * _BCur.w) * o
    __rmul__ = __mul__


TAX0 = 0.001
ENC = 1e6


@contextlib.contextmanager
def swapped_basket(P, mix, stlib, s10lib, orig_tick, scale_costs=True):
    """MON T1：run 期間把 0050 陣列換成混合指數；f＜1 的日子，0050 原始開收盤換成編碼值 ENC＋t，etf_tick 依 t 解出
    單邊滑價率＝f×0050 半跳動率＋(1−f)×籃子加權個股滑價（sb_open[t]），稅率＝f×0.1%＋(1−f)×0.3%。結束（含例外）一律還原。
    scale_costs=False 只換陣列（K2 驗收）。不改 n04lib。"""
    keep = (P.E50, P.E50O, P.E50O_raw, P.E50C_raw, stlib.etf_tick, s10lib.TAX_ETF)
    raw_o, raw_c = np.asarray(keep[2], float), np.asarray(keep[3], float)
    fo, sb = np.asarray(mix['f_open'], float), np.asarray(mix.get('sb_open', np.zeros(len(mix['f_open']))), float)

    def tick(p):
        if p >= ENC:
            t = int(round(p - ENC)); f = fo[t]
            r = raw_o[t] if np.isfinite(raw_o[t]) and raw_o[t] > 0 else (raw_c[t] if np.isfinite(raw_c[t]) and raw_c[t] > 0 else 100.0)
            rate = f * 0.5 * orig_tick(r) / r + (1.0 - f) * sb[t]
            _BCur.w = f + 3.0 * (1.0 - f); _BCur.n_enc += 1
            return 2.0 * rate * p
        _BCur.w = 1.0
        return orig_tick(p)
    try:
        P.E50 = mix['E50']; P.E50O = mix['E50O']
        if scale_costs:
            idx = np.arange(len(fo), dtype=float)
            enc = np.where(fo < 1.0, ENC + idx, np.nan)
            P.E50O_raw = np.where(np.isfinite(enc), enc, raw_o); P.E50C_raw = np.where(np.isfinite(enc), enc, raw_c)
            stlib.etf_tick = tick; s10lib.TAX_ETF = _BTax()
        yield
    finally:
        P.E50, P.E50O, P.E50O_raw, P.E50C_raw = keep[:4]
        stlib.etf_tick = keep[4]; s10lib.TAX_ETF = keep[5]; _BCur.w = 1.0


# ================================================================== 四、統計
def cagr(nav, a, b):
    s = nav.loc[a:b].dropna()
    if len(s) < 2:
        return float('nan')
    yrs = (s.index[-1] - s.index[0]).days / 365.25
    return float((s.iloc[-1] / s.iloc[0]) ** (1 / yrs) - 1)


def maxdd(nav, a, b):
    s = nav.loc[a:b].dropna()
    return float((s / s.cummax() - 1).min())


def sharpe(nav, a, b):
    r = nav.loc[a:b].dropna().pct_change().dropna()
    return float(r.mean() / r.std(ddof=1) * math.sqrt(252)) if len(r) > 2 and r.std(ddof=1) > 0 else float('nan')


def pairs(xs, ys, keys, shifts_of):
    """成對差（百分點）：中位數、>0 條數、≥+0.25pp 條數、四個位移各自（4 條資金）的中位數。"""
    d = np.array([(xs[k] - ys[k]) * 100.0 for k in keys])
    per = {}
    for s in SHIFTS:
        ks = [i for i, k in enumerate(keys) if shifts_of[k] == s]
        per[str(s)] = float(np.median(d[ks]))
    return dict(median=float(np.median(d)), npos=int((d > 0).sum()), n_ge025=int((d >= 0.25).sum()), min=float(d.min()), max=float(d.max()),
                per_shift_median=per, all_shifts_positive=bool(all(v > 0 for v in per.values())))


def gate_count(p, med_min, count_field, n_min=GATE_N, per_shift=True):
    ok = p['median'] >= med_min and p[count_field] >= n_min
    return bool(ok and (p['all_shifts_positive'] if per_shift else True))


def jk_memmel_se(r1, r2):
    """成對 Sharpe 差標準誤（Jobson–Korkie，Memmel 2003 修正；日報酬，年化）。只報告。"""
    a, b = pd.Series(r1).dropna(), pd.Series(r2).dropna()
    x = pd.concat([a, b], axis=1).dropna()
    if len(x) < 30:
        return float('nan')
    m1, m2 = x.iloc[:, 0].mean(), x.iloc[:, 1].mean(); s1, s2 = x.iloc[:, 0].std(ddof=1), x.iloc[:, 1].std(ddof=1)
    rho = x.corr().iloc[0, 1]; n = len(x)
    sr1, sr2 = m1 / s1, m2 / s2
    v = (2 - 2 * rho + 0.5 * (sr1 ** 2 + sr2 ** 2 - 2 * sr1 * sr2 * rho ** 2)) / n
    return float(math.sqrt(max(v, 0.0)) * math.sqrt(252))


def dsr(sr_ann, n_obs, n_trials, skew=0.0, kurt=3.0, sr_var_ann=None):
    """Deflated Sharpe Ratio：呼叫 agents/long_base_v3/longlib.dsr（與 R2008 相同；本檔不自訂公式）。"""
    sys.path.insert(0, str(AG / 'long_base_v3'))
    import longlib as LB
    if sr_var_ann is None:
        return LB.dsr(sr_ann, n_obs, n_trials, skew=skew, kurt=kurt)
    return LB.dsr(sr_ann, n_obs, n_trials, skew=skew, kurt=kurt, sr_var_ann=sr_var_ann)


def verdict_status(*conds):
    """任一 False → 不通過；有 None（暫定）且其餘 True → 暫定；全 True → 通過。"""
    if any(c is False for c in conds):
        return '不通過'
    if any(c is None for c in conds):
        return '暫定'
    return '通過'


# ================================================================== 五、真實資料環境（正式執行與 k_checks 用；今天不執行）
class RealEnv:
    """載入正式管線面板（五個開關全開；快取 scratchpad/n07b/cache），提供 E0、CUR、RB_HALF、本格與 RND5 的模擬。
    train=True：K4 比完後，D_MA200B 狀態截到訓練窗結束日（D-346 B4 同精神），之後視為 on（不持籃子），訓練窗以後的淨值不使用。"""

    def __init__(self, train):
        sys.path.insert(0, str(AG / 'n04_regime_base'))
        import n04lib as N4
        from n04lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib
        tmp = SCR / 'cache'; tmp.mkdir(parents=True, exist_ok=True)
        for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                          (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
            setattr(mod, attr, tmp)                              # 蓋掉 n04lib 設的 scratchpad/n04/cache
        self.N4, self.s10lib, self.stlib, self.s2lib, self.BL = N4, s10lib, stlib, s2lib, N4.BL
        P, UA, UT, RT = N4.load()
        self.P, self.UA, self.UT, self.RT = P, UA, UT, RT
        idx = pd.DatetimeIndex(P.IDX); self.idx = idx
        lastb = lambda d: int(np.flatnonzero(idx < pd.Timestamp(d))[-1])
        self.TA, self.TB = lastb(TRAIN_A), lastb(TRAIN_B)
        tdates, tstate = N4.taiex_state()
        self.k4 = N4.lt_events_check(tdates, tstate)
        if not (self.k4['identical'] and self.k4['off_frac_reldiff'] < 1e-12):
            raise Refuse('K4 不符')
        ON = N4.target_on(P.IDX, tdates, tstate)
        if train:
            keep = tdates <= idx[self.TB]; tdates, tstate = tdates[keep], tstate[keep].copy()
            ON = np.r_[N4.target_on(P.IDX[:self.TB + 1], tdates, tstate), np.ones(P.T - self.TB - 1, bool)]
            assert len(ON) == P.T
        self.ON = ON
        self.month_end = N4.month_end_mask(P.IDX)
        self.RF, self.RF_LAST = N4.rf_daily(P.IDX)
        last = np.full(P.N, -1, int)
        lst = P.MK > 0
        anyl = lst.any(axis=0)
        last[anyl] = P.T - 1 - np.argmax(lst[::-1, anyl], axis=0)
        self.A = dict(E50=np.asarray(P.E50, float), E50O=np.asarray(P.E50O, float), E50C_raw=np.asarray(P.E50C_raw, float), R=P.R,
                      AOR=np.where(np.isfinite(P.AO) & (np.r_[np.full((1, P.N), np.nan), P.G[:-1]] > 0), P.AO / np.r_[np.full((1, P.N), np.nan), P.G[:-1]], 1.0),
                      C=P.C, LIMUP=P.LIMUP, LIMDN=P.LIMDN, HAS=np.isfinite(P.C) & (P.C > 0), V60=P.V60s, AMT=P.AMT,
                      last_listed=last, t0=P.t0, IDX=[str(d.date()) for d in idx], etf_tick=N4.ORIG_TICK)
        self.nbar = np.cumsum(P.MK > 0, axis=0)
        self.order = np.argsort(np.array([str(c) for c in P.COLS]), kind='stable')
        self.codes = [str(c) for c in P.COLS]
        self.SIG = {}
        self._e0 = {}
        self.t_end = self.TB if train else P.T - 1
        self.sched = exec_schedule(self.ON, self.month_end, P.t0, P.T - 1)

    # ---- E0（參考）與 CUR
    def signal(self, s):
        if s not in self.SIG:
            self.SIG[s] = self.s10lib.make_signal_s10(self.P, self.UT, self.RT, shift=s)
        return self.SIG[s]

    def e0(self, s, cap, fresh=False, cost='strict', block=None):
        k = (s, cap, fresh, cost, None if block is None else id(block))
        if k not in self._e0:
            nav, lg, st = self.N4.sim(self.P, self.signal(s), self.UT, None, cap=cap, cost=cost, block=block, fresh=fresh)
            self._e0[k] = (nav, lg, st)
        return self._e0[k]

    def cur(self, cap, fresh=False, cost='strict'):
        return self.N4.sim(self.P, self.N4.empty_signal(self.P), self.UA, None, cap=cap, cost=cost, fresh=fresh)

    def rb_half(self, s, cap, fresh=False, cost='strict', block=None):
        w = np.where(self.ON, 1.0, W_OFF)
        mix = self.N4.build_mix(self.P, w, self.RF, cm=self.N4.cost_mult(cost))
        return self.N4.sim(self.P, self.signal(s), self.UT, mix, cap=cap, cost=cost, block=block, fresh=fresh)

    # ---- 合格清單（扣同路徑 E0 於 t 收盤後的衛星持股）
    def eligible_sorted(self, e, held, score_kind):
        t = e - 1; P = self.P
        ok = FL.eligible(self.UA[t], P.V60s[t], self.nbar[t], P.G[t], P.G[t - 21], P.G[t - 252])
        for j in held:
            ok[j] = False
        if int(ok.sum()) < FL.POOL_MIN:
            return None
        if score_kind == 'RND':
            return self.order[ok[self.order]]                    # 依代號排序的合格清單；隨機排列由呼叫者做
        sc = FL.scores(P.G[t], P.G[t - 21], P.G[t - 252])[score_kind]
        cand = self.order[ok[self.order]]
        return cand[np.argsort(sc[cand], kind='stable')]

    def ref_info(self, s, cap, fresh):
        nav, lg, st = self.e0(s, cap, fresh)
        navf = nav.reindex(self.idx).to_numpy(); sf = st['stockfrac'].reindex(self.idx).to_numpy()
        ent, ext, jj, why = lg['ent_t'].to_numpy(), lg['exit_t'].to_numpy(), lg['j'].to_numpy(), lg['why'].to_numpy()
        builds = [e for e, a in self.sched.items() if a[0] == 'build']
        held = {e: set(int(x) for x in jj[(ent <= e - 1) & ((ext > e - 1) | (why == 'open_end'))]) for e in builds}
        amt = {e: float(navf[e] * (1 - sf[e])) for e in self.sched}
        return amt, held

    def sim_mix(self, s, cap, mix, cost='strict', block=None, fresh=False, scale_costs=True):
        """引擎一次模擬（T1：自寫替換 swapped_basket；identity 時不替換）。"""
        B = self.N4.B
        if mix is None or mix.get('identity'):
            return B.sim(self.P, self.signal(s), self.UT, cap=cap, cost=cost, block=block, fresh=fresh)
        keep = (id(self.P.E50), id(self.P.E50O), id(self.P.E50O_raw), id(self.P.E50C_raw))
        with swapped_basket(self.P, mix, self.stlib, self.s10lib, self.N4.ORIG_TICK, scale_costs=scale_costs):
            out = B.sim(self.P, self.signal(s), self.UT, cap=cap, cost=cost, block=block, fresh=fresh)
        if not ((id(self.P.E50), id(self.P.E50O), id(self.P.E50O_raw), id(self.P.E50C_raw)) == keep and self.stlib.etf_tick is self.N4.ORIG_TICK):
            raise Refuse('替換後未還原')
        return out

    def clear_cache(self):
        """V5：每條路徑結束清掉 E0 快取（含禁買版本）。"""
        self._e0.clear(); gc.collect()

    def set_fake(self, ON_fake, seed=268):
        """T8 煙霧測試：假的轉弱日期＋亂數分數（不得用真實 D_MA200B）。"""
        self.ON = np.asarray(ON_fake, bool)
        self.sched = exec_schedule(self.ON, self.month_end, self.P.t0, self.P.T - 1)
        self._fake_rng = np.random.default_rng(seed)
        self._fake = True

    def lists_for(self, s, cap, fresh, kind, rnd_seed, ban_refill=None):
        ref_amt, held = self.ref_info(s, cap, fresh)
        lists = {}
        rng = np.random.default_rng(rnd_seed) if rnd_seed is not None else None
        reseeded = False
        for e in sorted(e for e, a in self.sched.items() if a[0] == 'build'):
            if rng is not None and fresh and not reseeded and e > self.TB:
                rng = np.random.default_rng(rnd_seed); reseeded = True   # V1：驗證窗第一次建籃前以同一種子重建
            c = self.eligible_sorted(e, held[e], kind)
            if c is not None and getattr(self, '_fake', False) and kind != 'RND':
                c = c[self._fake_rng.permutation(len(c))]         # T8：亂數分數
            if c is not None and rng is not None:
                c = c[rng.permutation(len(c))]                    # 依建籃先後連續使用同一個 rng（MON M6）
            lists[e] = c
        return ref_amt, lists

    def cell(self, cell, s, cap, *, fresh=False, cost='strict', block=None, ban=None, drop_seg=None, rnd_seed=None, xslip=0.0,
             delist_zero=False, scale_costs=True):
        """本格（CT12_HALF／CT1_HALF）或 RND5（rnd_seed 不為 None）的一次模擬；固定 N_PASS 輪（T5），最後差距 > GAP_STOP 即拒跑回報。
        回傳 (nav, lg, st, mix, conv)。"""
        kind = 'RND' if rnd_seed is not None else ('CT12_HALF' if cell == 'CT12_HALF' else 'CT1_HALF')
        ref_amt, lists = self.lists_for(s, cap, fresh, kind, rnd_seed)
        picker = lambda e: lists.get(e)
        builds = [e for e, a in self.sched.items() if a[0] == 'build']
        cell_amt = dict(ref_amt)
        cm = self.N4.cost_mult(cost)
        conv = []
        for it in range(N_PASS):
            mix = build_basket_mix(self.A, self.sched, picker, ref_amt, cell_amt, cm=cm, xslip=xslip, delist_zero=delist_zero,
                                   drop_seg=drop_seg, ban=ban, t_end=self.t_end)
            nav, lg, st = self.sim_mix(s, cap, mix, cost=cost, block=block, fresh=fresh, scale_costs=scale_costs)
            navf = nav.reindex(self.idx).to_numpy(); sf = st['stockfrac'].reindex(self.idx).to_numpy()
            new = {e: float(navf[e] * (1 - sf[e])) for e in self.sched}
            gap = max((abs(new[e] / cell_amt[e] - 1) for e in builds if e <= self.t_end and cell_amt.get(e, 0) > 0), default=0.0)
            conv.append(gap)
            cell_amt = new
        if conv[-1] > GAP_STOP:
            raise Refuse(f'迭代 {N_PASS} 輪後差距 {conv[-1]:.2e} > {GAP_STOP:g}：停下回報總監（T5）')
        return nav, lg, st, mix, conv


# ================================================================== 六、合成資料環境（--dry 與單元測試；不讀任何真實資料）
class DryEnv:
    """與 RealEnv 相同介面；面板、0050、E0 淨值全為合成（固定種子）。引擎以簡化模型代替：
    nav[t]＝nav[t−1]×(sf×個股合成報酬＋(1−sf)×M[t]/M[t−1])，sf＝合成的個股占比。只用來測程式路徑、門禁與輸出結構。"""

    def __init__(self, train, seed=268, T=900, N=120):
        rng = np.random.default_rng(seed)
        self.rng_seed = seed
        idx = pd.bdate_range('2015-01-05', periods=T)
        self.idx = idx
        self.TA = int(np.flatnonzero(idx < pd.Timestamp('2015-12-01'))[-1])
        self.TB = int(np.flatnonzero(idx < pd.Timestamp('2017-06-01'))[-1])
        ON = np.ones(T, bool)
        for a, b in ((300, 330), (380, 420), (520, 560), (700, 760)):
            ON[a:b] = False
        if train:
            ON[self.TB + 1:] = True
        self.ON = ON
        ym = idx.to_period('M'); self.month_end = np.r_[ym[1:] != ym[:-1], True]
        self.RF, self.RF_LAST = np.full(T, 0.01 / 252), 'dry'
        C = np.exp(np.cumsum(rng.normal(0, 0.02, (T, N)), axis=0) + np.log(rng.uniform(15, 120, N)))
        R = np.r_[np.zeros((1, N)), C[1:] / C[:-1] - 1]
        G = np.cumprod(1 + R, axis=0)
        E = np.cumprod(np.r_[1.0, 1 + rng.normal(0.0003, 0.01, T - 1)])
        last = np.full(N, T - 1); last[:3] = [500, 650, 800]
        HAS = rng.random((T, N)) > 0.02
        LD = np.where(rng.random((T, N)) < 0.02, C, C * 0.9); LU = np.where(rng.random((T, N)) < 0.02, C, C * 1.1)
        self.A = dict(E50=E, E50O=E * (1 + rng.normal(0, 0.002, T)), E50C_raw=E * 100, R=R, AOR=1 + rng.normal(0, 0.003, (T, N)), C=C, LIMUP=LU, LIMDN=LD,
                      HAS=HAS, V60=np.full((T, N), 2e8), AMT=np.full((T, N), 1e9), last_listed=last, t0=5, IDX=[str(d.date()) for d in idx],
                      etf_tick=lambda p: 0.05)
        self.G, self.N, self.T = G, N, T
        self.UA = np.ones((T, N), bool); self.nbar = np.tile(np.arange(1, T + 1)[:, None], (1, N))
        self.order = np.arange(N)
        self.codes = [f'S{j:03d}' for j in range(N)]
        self.sched = exec_schedule(ON, self.month_end, 5, T - 1)
        self.t_end = self.TB if train else T - 1
        self.stock_ret = rng.normal(0.0006, 0.015, T)
        self.k4 = dict(identical=True, dry=True)
        self._seed = seed

    def _nav(self, M, sf, cap, s):
        rs = np.roll(self.stock_ret, s)
        nav = np.empty(self.T); nav[0] = cap
        for t in range(1, self.T):
            nav[t] = nav[t - 1] * (1 + sf[t] * rs[t] + (1 - sf[t]) * (M[t] / M[t - 1] - 1))
        return pd.Series(nav, index=self.idx)

    def _st(self, s):
        r = np.random.default_rng(self._seed + 17 * s)
        return np.clip(0.35 + 0.1 * np.sin(np.arange(self.T) / 50 + s) + r.normal(0, 0.02, self.T), 0.05, 0.9)

    def _lg(self, s, cap):
        r = np.random.default_rng(self._seed + 31 * s + int(cap) % 997)
        n = 40
        ent = np.sort(r.integers(10, self.T - 30, n)); ext = ent + r.integers(5, 25, n)
        lg = pd.DataFrame(dict(j=r.integers(0, self.N, n), ent_t=ent, exit_t=np.minimum(ext, self.T - 1), why=['rule'] * n, pnl=r.normal(0, 1e4, n)))
        lg['code'] = [f'S{x:03d}' for x in lg['j']]; lg['ent_date'] = self.idx[lg['ent_t'].to_numpy()]; lg['exit_date'] = self.idx[lg['exit_t'].to_numpy()]
        return lg

    def e0(self, s, cap, fresh=False, cost='strict', block=None):
        sf = self._st(s)
        return self._nav(self.A['E50'], sf, cap, s), self._lg(s, cap), dict(stockfrac=pd.Series(sf, index=self.idx))

    def cur(self, cap, fresh=False, cost='strict'):
        sf = np.zeros(self.T)
        return self._nav(self.A['E50'], sf, cap, 0), self._lg(0, cap).iloc[:0], dict(stockfrac=pd.Series(sf, index=self.idx))

    def rb_half(self, s, cap, fresh=False, cost='strict', block=None):
        w = np.where(self.ON, 1.0, W_OFF)
        E = self.A['E50']; M = np.empty(self.T); M[0] = E[0]
        for t in range(1, self.T):
            M[t] = M[t - 1] * (w[t - 1] * E[t] / E[t - 1] + (1 - w[t - 1]) * (1 + self.RF[t]))
        sf = self._st(s)
        return self._nav(M, sf, cap, s), self._lg(s, cap), dict(stockfrac=pd.Series(sf, index=self.idx))

    def eligible_sorted(self, e, held, kind):
        t = e - 1
        ok = FL.eligible(self.UA[t], self.A['V60'][t], self.nbar[t], self.G[t], self.G[t - 21], self.G[t - 252]) if t >= 252 else np.zeros(self.N, bool)
        for j in held:
            ok[j] = False
        if int(ok.sum()) < FL.POOL_MIN:
            return None
        if kind == 'RND':
            return self.order[ok[self.order]]
        sc = FL.scores(self.G[t], self.G[t - 21], self.G[t - 252])[kind]
        cand = self.order[ok[self.order]]
        return cand[np.argsort(sc[cand], kind='stable')]

    def ref_info(self, s, cap, fresh):
        nav, lg, st = self.e0(s, cap, fresh)
        navf, sf = nav.to_numpy(), st['stockfrac'].to_numpy()
        held = {e: set(int(x) for x in lg['j'][(lg['ent_t'] <= e - 1) & (lg['exit_t'] > e - 1)]) for e, a in self.sched.items() if a[0] == 'build'}
        return {e: float(navf[e] * (1 - sf[e])) for e in self.sched}, held

    def clear_cache(self):
        pass

    def lists_for(self, s, cap, fresh, kind, rnd_seed):
        ref_amt, held = self.ref_info(s, cap, fresh)
        rng = np.random.default_rng(rnd_seed) if rnd_seed is not None else None
        lists, reseeded = {}, False
        for e in sorted(e for e, a in self.sched.items() if a[0] == 'build'):
            if rng is not None and fresh and not reseeded and e > self.TB:
                rng = np.random.default_rng(rnd_seed); reseeded = True    # V1
            c = self.eligible_sorted(e, held[e], kind)
            if c is not None and rng is not None:
                c = c[rng.permutation(len(c))]
            lists[e] = c
        return ref_amt, lists

    def cell(self, cell, s, cap, *, fresh=False, cost='strict', block=None, ban=None, drop_seg=None, rnd_seed=None, xslip=0.0,
             delist_zero=False, scale_costs=True):
        kind = 'RND' if rnd_seed is not None else cell
        ref_amt, lists = self.lists_for(s, cap, fresh, kind, rnd_seed)
        builds = [e for e, a in self.sched.items() if a[0] == 'build']
        cm = 2.0 if cost == 'strict_x2' else 1.0
        cell_amt, conv = dict(ref_amt), []
        sf = self._st(s)
        for it in range(N_PASS):
            mix = build_basket_mix(self.A, self.sched, lambda e: lists.get(e), ref_amt, cell_amt, cm=cm, xslip=xslip, delist_zero=delist_zero,
                                   drop_seg=drop_seg, ban=ban, t_end=self.t_end)
            nav = self._nav(mix['E50'], sf, cap, s)
            new = {e: float(nav.iloc[e] * (1 - sf[e])) for e in self.sched}
            gap = max((abs(new[e] / cell_amt[e] - 1) for e in builds if e <= self.t_end and cell_amt.get(e, 0) > 0), default=0.0)
            conv.append(gap); cell_amt = new
        if conv[-1] > GAP_STOP:
            raise Refuse(f'迭代 {N_PASS} 輪後差距 {conv[-1]:.2e} > {GAP_STOP:g}')
        lg = self._lg(s, cap)
        return nav, lg, dict(stockfrac=pd.Series(sf, index=self.idx)), mix, conv


# ================================================================== 七、共用：路徑跑法與指標
def train_window(env):
    return env.idx[env.TA], env.idx[env.TB]


def metrics(nav, a, b):
    return dict(cagr=cagr(nav, a, b), dd=maxdd(nav, a, b), sharpe=sharpe(nav, a, b))


def seg_contrib(nav_c, nav_e0, env, a, b):
    """K7：每段 off（該段第一次建籃日〔含〕～該段 exit 日）對 E0 的對數報酬差合計；只在 (a, b] 內。回傳 {段序號: 貢獻}。"""
    rc = np.log(nav_c / nav_c.shift(1)).fillna(0.0).to_numpy(); re_ = np.log(nav_e0 / nav_e0.shift(1)).fillna(0.0).to_numpy()
    first, last = {}, {}
    for e, (act, sg) in sorted(env.sched.items()):
        if act == 'build':
            first.setdefault(sg, e)
        else:
            last[sg] = e
    out = {}
    ia, ib = int(np.searchsorted(env.idx.values, np.datetime64(a), side='right')), int(np.searchsorted(env.idx.values, np.datetime64(b), side='right')) - 1
    for sg, e1 in first.items():
        e2 = last.get(sg, len(rc) - 1)
        lo, hi = max(e1, ia), min(e2, ib)              # 含建籃日（建倉成本算進該段；MON Q7 建議）
        if lo <= hi:
            out[int(sg)] = float(np.sum(rc[lo:hi + 1] - re_[lo:hi + 1]))
    return out


FIXED_TEXTS = dict(
    gates=['PREREG sha256 不符', '只跑一次，拒絕重跑', '未 commit 或工作樹有改動', '放行檔', RELEASE_SENTENCE],
    notes=['16 條路徑共用同一段市場路徑，條數只當穩健性描述，不當統計證據', '判定待 p_adj 定版：定版前一律暫定',
           '成績只適用於帳戶資金不低於 C*（以建籃當時帳戶大小計）', '凍結格：無（沒有任何格全過訓練關卡；驗證期不跑）'],
    cells=list(CELLS) + ['RND5_HALF', 'RB_HALF', 'E0', 'CUR'])


# ================================================================== 八、執行期保護（V5）與 K 門禁（T6）
RSS_MAX_KB = 3_000_000
K_CHECKS = 'K_CHECKS.json'


def start_watchdog(prog):
    """實體記憶體 > 3GB 即中止（PREREG 第十二節）。禁跑時段不中止：由 pause_if_blocked() 在路徑之間暫停。"""
    def run():
        while True:
            try:
                rss = int([l for l in open('/proc/self/status') if l.startswith('VmRSS')][0].split()[1])
            except Exception:
                rss = 0
            if rss > RSS_MAX_KB:
                run_log(f'{prog} 中止：RSS {rss} KB > 3GB')
                os._exit(3)
            time.sleep(2)
    threading.Thread(target=run, daemon=True).start()


def pause_if_blocked(prog=None, sleep=60):
    """V5：跨入禁跑時段時，在路徑之間暫停到時段結束（不中止、不重跑）。回傳暫停秒數。"""
    n = 0
    while blocked_time():
        if n == 0 and prog:
            run_log(f'{prog} 進入禁跑時段，暫停')
        time.sleep(sleep); n += sleep
    if n and prog:
        run_log(f'{prog} 恢復（暫停 {n} 秒）')
    return n


def read_k_checks(cstar_sha, here=H):
    """T6：K_CHECKS.json 須存在、已 commit、記錄的 CODE_TRAIN／DEPS_TRAIN／CSTAR 雜湊與現檔相符、K1～K8 全部為真，否則拒跑。"""
    f = here / K_CHECKS
    if not f.exists() or not committed(f):
        raise Refuse('K_CHECKS.json 不存在或未 commit（PREREG 第九節：K1～K8 須先全過）')
    k = json.loads(f.read_text(encoding='utf-8'))
    if k.get('dry'):
        raise Refuse('K_CHECKS.json 是乾跑結果')
    if k.get('CODE_TRAIN_sha256') != sha(here / CODE_LOCK) or k.get('DEPS_TRAIN_sha256') != sha(here / DEPS_LOCK) or k.get('CSTAR_sha256') != cstar_sha:
        raise Refuse('K_CHECKS.json 記錄的雜湊與現行 CODE_TRAIN／DEPS_TRAIN／CSTAR 不符')
    need = ('K1', 'K1_trades_equal', 'K1_e0_five_stats', 'K1b', 'K2', 'K2_engine', 'K2c_engine_trades', 'K2b', 'K3', 'K4', 'K5', 'K6_ge_50', 'K8', 'T8_smoke',
            'N2_smoke_gaps', 'N4_smoke_validate')
    bad = [n for n in need if k.get(n) is not True and not (isinstance(k.get(n), dict) and k[n].get('ok') is True)]
    if bad:
        raise Refuse(f'K 檢查未全過：{bad}')
    return k
