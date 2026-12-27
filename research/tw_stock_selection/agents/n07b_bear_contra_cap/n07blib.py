#!/usr/bin/env python3
"""N07b 訓練段與驗證段共用程式庫（PREREG.txt 1550f2195ff1…；第三～十二節；補充檔 PREREG_ADDENDUM_1.txt、PREREG_ADDENDUM_2.txt、PREREG_ADDENDUM_3.txt，D-465～D-469、D-481、D-483）。

不改 n04、n07、s10lib 或任何共用檔；可 import n04lib（PREREG 3.2）。快取一律 scratchpad/n07b/cache。
有解讀空間處照 TRAIN_QUESTIONS.md 與稽核部裁定（MON_N07B_TRAIN_CODE、_R2；D-358）。

0050 部位的混合指數（PREREG 4.1～4.4；n04lib 寫法的「0050＋輸家籃」版）：
  M＝0050 部位的指數；籃內各股以指數單位記，元＝指數單位×S（S＝本格 0050 部位金額÷指數值，每次建籃更新）。
  建籃：目標張數＝floor(該路徑 E0 的 0050 部位×0.5÷5÷(收盤×1,000))；合計超過本格 0050 部位×0.5 時依代號由大到小每檔輪流減一張；
    重建日先把現有持股取整到整張（零頭 ≤ 0.5 張與 0050 對轉，記「換算調整」），再以整張下單到目標（MON R3 P1）；
    收盤漲停不買、跌停不賣、無成交不動；5% 成交值上限取整到張、不足一張不成交（買單留 0050、賣單順延）。
  本格 0050 部位金額要模擬後才知道 → 固定迭代 4 輪；最後一輪差距 > 1e-4 時，非隨機的模擬即停下回報（MON T5）；
    RND5 個別組只列出、不剔除，停止規則見 RndFlags（D-465）。
  成本：籃子逐筆＝max(COST_RULES 4.2 分級, 0.3%)＋半跳動、手續費 0.1425%×0.28（最低 20 元）、賣出證交稅 0.3%；建籃、換股、出場時 0050 那一腿照 COST_RULES 第三節（D-468 C5）。
  引擎內部 0050 停泊流量：自寫 swapped_basket，滑價＝f×0050 半跳動率＋(1−f)×籃子加權個股滑價，稅＝f×0.1%＋(1−f)×0.3%（MON T1）。
  下市：最後上市日之後以最後收盤扣賣出成本出場；壓力情境「下市 ×0」歸零。"""
import sys, os, re, json, time, math, hashlib, subprocess, csv, gc, contextlib, threading, importlib.util, datetime as dt
from pathlib import Path
import numpy as np, pandas as pd

H = Path(__file__).resolve().parent
AG = H.parent
RS = AG.parent
sys.path.insert(0, str(H))
import fcaplib as FL                                          # noqa: E402  （K＝5、合格條件、分數、pick、ledger_tail、k8_scan、leaks_in_obj）

SCR = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad/n07b')
PREREG_SHA = '1550f2195ff195846401d2e0d365e16163d9e7bb9c8c124afac6f8a6e357e3d4'
ADDENDUM = 'PREREG_ADDENDUM_1.txt'
ADDENDUM_SHA = 'd922af6233aa8e6416ef8f63a4ccf0996f1041b7955e309e77753e08a2883b00'
ADDENDUM2 = 'PREREG_ADDENDUM_2.txt'
ADDENDUM2_SHA = 'cf85b8ea926eef468b2a8a628549fc29e55d083618c8f89fb5264a2be631bb65'
ADDENDUM3 = 'PREREG_ADDENDUM_3.txt'
ADDENDUM3_SHA = '826f407addef3c0c6f4f43f4ed3ccea97f424a32222675e80527a2d05d8dd50f'
PANEL_CUT = '2026-12-03'                                       # 補充檔二（D-481）：官方日 K 封存只讀到這一天
PANEL_SHA = {'panel_cs.npz': 'fe45bc80efdbc054d9f1f51367679d6d7a5907805aeb16411b089a05e21b6050', 'e50_ohlc.csv': 'dc32812bb2b2ad9a44e0a692f4da1348be156795f13f261e34aff64122485b20'}
INNOV_FILE = 'innov.npz'
TOPIC = 'N07b'
TOPIC_LOTS = 'N07b-A7-LOTS'                                    # 「張數不動」加計列（D-466 ③）；入帳前 validate.py 拒跑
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
RND_FAIL_PCT = 1                                              # D-465 D2：每種情境 800 組，不收斂超過 1% 即停
RND_PATH_MAX = 2                                              # D-465 D8：同情境、同路徑不收斂超過 2 組即停
SWEEP_MIN = 20000.0                                           # 引擎 s10lib 的 0050 掃入門檻：未滿的現金留著不買 0050
LOTS = '張數不動'                                              # D-465 A7、D-466 ①：複核口徑（cell 的 lots=True）；判定口徑為「等比例動」
# D-465 D7：判定用的模擬（補充檔乙）。RND5 另依 RndFlags；其餘一律不收斂或縮放超過 ±5% 即停。
JUDGED = dict(train=['兩格 16 條路徑', '兩格主跑拿掉最大一段（T0-K7）', 'E0、CUR、RB_HALF 16 條路徑', '選出格張數不動：16 條路徑、主跑拿掉最大一段'],
              validate=['凍結格全期連續主跑（B-VOL）', '凍結格主跑重新起跑', '凍結格 16 條路徑：一般、禁買 5 筆、成本 ×2', '主跑拿掉最大一段（V-K7）',
                        '以上各項的張數不動', 'E0 16 條路徑：一般、成本 ×2', 'CUR 16 條路徑：一般', 'E0 主跑'],
              report_only_but_stop=['兩格主跑成本 ×2（訓練）', 'CUR 成本 ×2（驗證）', '滑價壓力', '下市歸零'], report_only_no_stop=['成本 ×2 另報 B-VOL（不收斂時寫「不收斂」）'])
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
    if sha(here / ADDENDUM) != ADDENDUM_SHA or sha(here / ADDENDUM2) != ADDENDUM2_SHA or sha(here / ADDENDUM3) != ADDENDUM3_SHA:
        raise Refuse('登記補充檔 sha256 不符')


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


def require_lots_booked(here=RS):
    """D-466 ③：「張數不動」加計列入帳前，validate.py 不得執行。"""
    with open(here / 'governance' / 'trial_registry.csv', encoding='utf-8') as f:
        n = sum(1 for r in csv.DictReader(f) if r['題目代號'] == TOPIC_LOTS)
    if n != 1:
        raise Refuse(f'帳本沒有唯一的 {TOPIC_LOTS} 列（D-466 ③：入帳前不得執行驗證）')


RELEASE_SENTENCE = '放行執行：N07b validate'


def release_text_ok(row, sentence=RELEASE_SENTENCE):
    """決策列須含固定句「放行執行：N07b validate」：句子前面只能是列首、句號、分號、直線或圈號（可有空白），
    後面須是字串結尾或非英數字元；「不得放行…」「尚未放行…」等寫法一律不通過（MON 建議 1、D-358）。"""
    return re.search(r'(?:^|[。；|①-⑳])\s*' + re.escape(sentence) + r'(?![A-Za-z0-9_])', row) is not None


def require_exec(prog, here=H, rs=RS):
    """D-465、D-466：k_checks、train 也須有總監的執行決策列：唯一一列含固定句「放行執行：N07b <程式>」，並寫現行 CODE_TRAIN.sha256 檔的雜湊（至少前 12 碼）。"""
    decf = rs / 'governance' / 'DECISIONS.md'
    if not committed(decf):
        raise Refuse('DECISIONS.md 有未 commit 的改動')
    lock = sha(here / CODE_LOCK)[:12]
    rows = [ln for ln in decf.read_text(encoding='utf-8').splitlines() if release_text_ok(ln, f'放行執行：N07b {prog}') and lock in ln]
    if len(rows) != 1:
        raise Refuse(f'沒有唯一的執行決策列（須含「放行執行：N07b {prog}」與 CODE_TRAIN.sha256 的 {lock}）')
    return rows[0].split('|')[2].strip()


# ---------------------------------------------------------------- 存檔：寫出後一律讀回比對，型別不明就停
def plain(x):
    """轉成 JSON 原生型別；遇到不認得的型別直接報錯（不默默轉成字串）。"""
    if x is None or isinstance(x, (str, bool)):
        return x
    if isinstance(x, np.bool_):
        return bool(x)
    if isinstance(x, (int, np.integer)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        return float(x)
    if isinstance(x, (pd.Timestamp, dt.date)):
        return str(x)
    if isinstance(x, dict):
        out = {(k if isinstance(k, str) else str(plain(k))): plain(v) for k, v in x.items()}
        if len(out) != len(x):
            raise Refuse('存檔：鍵值轉成文字後重複')
        return out
    if isinstance(x, (list, tuple, np.ndarray)):
        return [plain(v) for v in x]
    raise Refuse(f'存檔：不認得的型別 {type(x).__name__}')


def save_json(path, obj):
    """寫 JSON 並讀回比對。回傳 sha256。"""
    s = json.dumps(plain(obj), ensure_ascii=False, indent=1)
    Path(path).write_text(s, encoding='utf-8')
    if json.dumps(json.loads(Path(path).read_text(encoding='utf-8')), ensure_ascii=False, indent=1) != s:
        raise Refuse(f'存檔讀回不符：{Path(path).name}')
    return sha(path)


def save_csv(path, df, index=True):
    """寫 CSV 並讀回比對（欄名、列數、索引、數值逐位、文字）。"""
    num = {c: pd.api.types.is_numeric_dtype(df[c]) or len(df) == 0 for c in df.columns}      # 空表沒有值可比，只比欄名與列數
    df.to_csv(path, index=index)
    b = pd.read_csv(path, index_col=0 if index else None, float_precision='round_trip', dtype={str(c): str for c in df.columns if not num[c]})
    ok = [str(c) for c in df.columns] == list(b.columns) and len(df) == len(b)
    if ok and index:
        ok = [str(x)[:10] for x in df.index] == [str(x)[:10] for x in b.index]
    for c, d in zip(df.columns, b.columns) if ok and len(df) else ():
        ok = ok and (np.array_equal(df[c].to_numpy(dtype=float), b[d].to_numpy(dtype=float), equal_nan=True) if num[c] else [str(x) for x in df[c]] == [str(x) for x in b[d]])
    if not ok:
        raise Refuse(f'存檔讀回不符：{Path(path).name}')


def check_saved(out_dir, names):
    """該有的結果檔都在、不是空的、不超過 5 MB。"""
    for n in names:
        f = Path(out_dir) / n
        if not f.exists() or f.stat().st_size == 0:
            raise Refuse(f'結果檔沒有寫出：{n}')
        if f.stat().st_size > 5 * 1024 * 1024:
            raise Refuse(f'{n} > 5MB')


def mark_unfinished(prog, msg, here=H):
    """D-465 X1：開始後沒有跑完 → 記「未完成」；不得寫通過，已算出的部分不得開啟，重跑須另記決策列。"""
    run_log(f'{prog} 未完成：{msg}', here)
    (here / f'UNFINISHED_{prog}.txt').write_text(f'{prog} 未完成（D-465 X1）：不得寫通過；已算出的部分不得開啟或引用；重跑須總監另記決策列。\n原因：{msg}\n', encoding='utf-8')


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
    """資料雜湊：fcap.py 登記的 DATA_SHA、DIV-N0 逐檔、FD_SHA、F-CAP 三支程式的 commit 檢查，另加 A13Rate（RB_HALF 用）。
    與 fcap.gates_real 逐項相同，只少了封存版本：改由 build_locked_panel 核截止日與面板雜湊（補充檔二、D-481）。"""
    FC = own_module('fcap')
    g = {}
    for k, (p, h) in FC.DATA_SHA.items():
        if sha(p) != h:
            raise Refuse(f'資料雜湊不符：{k}')
        g[k] = h
    base = FC.ROOT / 'raw/twt49u'; n = 0
    for l in (base / 'SHA256SUMS').read_text().split('\n'):
        if l.strip():
            h, f = l.split(None, 1); n += 1
            if sha(base / f.strip()) != h:
                raise Refuse(f'DIV-N0 月檔不符：{f}')
    g['DIV-N0 月檔逐檔相符'] = n
    for (nm, y), h in FC.FD_SHA.items():
        if sha(FC.FD_DIR / nm / str(y) / f'{y}.parquet') != h:
            raise Refuse(f'資料雜湊不符：{nm} {y}')
    g['全額交割／變更交易名單年檔逐檔相符'] = len(FC.FD_SHA)
    check_committed(FC.CODE_FILES + ('CODE.sha256', 'PREREG.txt'), FC.HERE)
    if sha(A13) != A13_SHA:
        raise Refuse('A13Rate 雜湊不符')
    g['A13Rate'] = A13_SHA
    return g


def clip_blobs(blobs, cut=PANEL_CUT):
    """補充檔二第二節 1：官方日 K 封存只讀檔名日期 ≤ cut 的日檔（包在 cslib._git_blobs 外面，引擎檔不改）。"""
    def go(sub):
        for path, fh in blobs(sub):
            if os.path.basename(path) <= cut + '.csv':
                yield path, fh
    return go


def build_locked_panel(stlib, cslib, out):
    """補充檔二第二節 1、2：刪掉舊快取、截到 PANEL_CUT 重建面板，兩檔雜湊須等於登記值，否則拒跑。之後讀創新板標記也經同一個截止日。"""
    for n in tuple(PANEL_SHA) + (INNOV_FILE,):
        (out / n).unlink(missing_ok=True)
    cslib._git_blobs = clip_blobs(cslib._git_blobs)
    stlib.build_panel()
    got = {n: sha(out / n) if (out / n).exists() else '沒有建出' for n in PANEL_SHA}
    if got != PANEL_SHA:
        raise Refuse(f'面板雜湊與登記不符（截止日 {PANEL_CUT}，numpy {np.__version__}）：' + '、'.join(f'{n} {got[n][:12]}' for n in got if got[n] != PANEL_SHA[n]))
    return got


def own_module(name):
    """載入本題自己的程式：照完整路徑，不經搜尋路徑（引擎載入後，搜尋路徑前面有別題的同名檔；補充檔三、D-483）。"""
    f = H / f'{name}.py'; key = f'n07b_own_{name}'
    if key not in sys.modules:
        spec = importlib.util.spec_from_file_location(key, f); m = importlib.util.module_from_spec(spec); sys.modules[key] = m
        try:
            spec.loader.exec_module(m)
        except BaseException:
            del sys.modules[key]; raise
    return check_origin(sys.modules[key], f)


def check_origin(m, f):
    if Path(m.__file__).resolve() != Path(f).resolve():
        raise Refuse(f'載入位置不對：要 {f}，載到 {m.__file__}')
    return m


def longlib():
    p = AG / 'long_base_v3'
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))
    import longlib as LB
    return check_origin(LB, p / 'longlib.py')


def import_engine():
    """只 import 引擎程式，不讀資料；並先載入執行途中才會用到的本題程式與計分程式，核對位置。回傳 n04lib。"""
    sys.path.insert(0, str(AG / 'n04_regime_base'))
    import n04lib as N4
    check_origin(N4, AG / 'n04_regime_base/n04lib.py')
    for n in ('fcap', 'validate'):
        own_module(n)
    longlib()
    return N4


def load_engine():
    """import 引擎、把快取目錄改到本題，建好並核過面板。回傳 (n04lib, 快取目錄, 面板雜湊)；還沒有載入面板。"""
    N4 = import_engine()
    from n04lib import s19lib, s10lib, s9lib, s8lib, s7lib, s6lib, s5lib, s4lib, s3lib, s2lib, stlib, cslib
    tmp = SCR / 'cache'; tmp.mkdir(parents=True, exist_ok=True)
    for mod, attr in ((s19lib, 'S19'), (s10lib, 'S10'), (s9lib, 'S9'), (s8lib, 'S8'), (s7lib, 'S7'), (s6lib, 'S6'), (s5lib, 'S5'),
                      (s4lib, 'S4'), (s3lib, 'S3'), (s2lib, 'S2'), (stlib, 'S1'), (cslib, 'TMP')):
        setattr(mod, attr, tmp)                                  # 蓋掉 n04lib 設的 scratchpad/n04/cache
    return N4, tmp, build_locked_panel(stlib, cslib, tmp)


def archive_head(raw):
    """封存版本：只記錄，不是門檻（補充檔二第二節 3）。"""
    return subprocess.run(['git', '--no-optional-locks', '-C', str(raw), 'rev-parse', 'HEAD'], capture_output=True, text=True, env=dict(os.environ, GIT_NO_LAZY_FETCH='1')).stdout.strip()


def check_inputs(env, here=H):
    """訓練、驗證開始前：依賴檔雜湊相符，且面板與創新板標記和 K_CHECKS.json 記的同一份（補充檔二第二節 5）。"""
    check_deps()
    k = json.loads((here / K_CHECKS).read_text(encoding='utf-8')).get('data_files')
    if set(env.files) != set(PANEL_SHA) | {INNOV_FILE} or k != env.files:
        raise Refuse('面板或創新板標記與 K_CHECKS.json 記的不同')


@contextlib.contextmanager
def prestart(prog):
    """正式開始之前：任何錯誤都寫進執行紀錄、註明未開始，然後停下（補充檔二第三節）。"""
    try:
        yield
    except Exception as e:
        m = f'拒跑：{e}' if isinstance(e, Refuse) else f'開跑前錯誤：{type(e).__name__}：{" ".join(str(e).split())[:200]}'
        run_log(f'{prog} 未開始，{m}'); sys.exit(m)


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


def tick_size(p):
    return 0.01 if p < 10 else 0.05 if p < 50 else 0.1 if p < 100 else 0.5 if p < 500 else 1.0 if p < 1000 else 5.0


def slip_rate(v60, price, prev):
    """COST_RULES 4.2 分級、0.3%、一個跳動單位÷前收（D-465 C1）三者取大，再加半個跳動單位÷價格（PREREG 4.4）。V60 < 3,000 萬以 0.5% 計（已在形成日合格條件排除，賣出時才可能遇到）。"""
    tier = 0.0015 if v60 >= 5e8 else (0.003 if v60 >= 1e8 else 0.005)
    p, q = float(price), float(prev)
    return max(tier, 0.003, tick_size(q) / q) + 0.5 * tick_size(p) / p


# ================================================================== 三、混合指數（0050＋輸家籃）
def _min_left(ntd, trad, c, ld, amt_day, listed):
    """一檔現有部位（元）今天全力賣出後最少還剩多少元：無成交、跌停全剩；5% 成交值上限只能賣整數張。"""
    if not trad:
        return ntd
    unit = float(c) * LOT
    q = ntd / unit
    if c <= ld + 1e-9:
        return max(ntd, math.floor(q + 0.5) * unit) if listed else ntd      # 名單內的檔跌停仍可補零頭取整
    if listed:
        q = max(q, math.floor(q + 0.5))                         # 名單內的檔會先取整
    capn = int(np.floor(0.05 * (float(amt_day) if np.isfinite(amt_day) else 0.0) / unit + 1e-12))
    capn = max(capn, 0)
    return 0.0 if capn >= math.ceil(q - 1e-9) else (q - capn) * unit


def _tradable(HS, C, t, j):
    c = C[t, j]
    return bool(HS[t, j] and np.isfinite(c) and c > 0)


def leg50_cost(ntd, sell):
    """籃子建籃、換股、出場時 0050 那一腿的成本（元）：滑價 0.1%、手續費 0.0399%（最低 20 元）、賣出稅 0.1%（COST_RULES 第三節；D-468 C5）。"""
    return ntd * (0.001 + (0.001 if sell else 0.0)) + max(FEE * ntd, MIN_FEE)


def last_close(C, t, j):
    """t 日（含）以前最近一個有成交的收盤；沒有則 1.0。"""
    while t >= 0:
        c = float(C[t, j])
        if np.isfinite(c) and c > 0:
            return c
        t -= 1
    return 1.0


def park_units(P, M):
    """每日 0050 部位（含籃子）的單位數＝金額÷指數值；衛星在開盤進出錢才會變。沒有值的日子為 NaN。"""
    with np.errstate(all='ignore'):
        return np.asarray(P, float) / np.asarray(M, float)


def open_px(A, t, j):
    """當日開盤價（未還原）；合成資料沒有開盤價欄時，以前一個收盤×開盤報酬代替。"""
    return float(A['O'][t, j]) if 'O' in A else last_close(A['C'], t - 1, j) * float(A['AOR'][t, j])


def sell_to_cover(A, t, hold, need, rate, cm):
    """D-467 A12：0050 不夠付時，同一開盤賣籃子補足。hold：{j: 開盤市值（元）}；rate(j, 開盤價)：單邊滑價。
    依代號由大到小，每檔輪流賣一張（不足一張時零頭一次賣），直到淨得 ≥ need；開盤跌停、停牌不賣，每檔 ≤ 當日成交值 5%；每檔手續費最低 20 元。
    回傳 ({j: (張數, 金額, 成本)}, 淨得, 補足與否)。"""
    st = {}
    for j, v in hold.items():
        o = open_px(A, t, j); u = o * LOT
        ok = bool(A['HAS'][t, j] and np.isfinite(o) and o > 0 and o > A['LIMDN'][t, j] + 1e-9)
        am = float(A['AMT'][t, j]) if np.isfinite(A['AMT'][t, j]) else 0.0
        st[j] = dict(o=o, u=u if ok else 0.0, left=v / u if ok else 0.0, cap=int(np.floor(0.05 * am / u + 1e-12)) if ok else 0, n=0.0, used=0)
    cost = lambda j: (st[j]['n'] * st[j]['u'] * (rate(j, st[j]['o']) + TAX_STOCK) + max(FEE * st[j]['n'] * st[j]['u'], MIN_FEE)) * cm if st[j]['n'] > 0 else 0.0
    net = lambda: sum(x['n'] * x['u'] - cost(j) for j, x in st.items())
    moved = True
    while net() < need and moved:
        moved = False
        for j in sorted(st, reverse=True):
            x = st[j]
            if net() >= need:
                break
            if x['left'] > 1e-9 and x['used'] < x['cap']:
                q = 1.0 if x['left'] >= 1.0 - 1e-9 else x['left']
                x['n'] += q; x['left'] = max(x['left'] - q, 0.0); x['used'] += 1; moved = True
    return {j: (x['n'], min(x['n'] * x['u'], hold[j]), cost(j)) for j, x in st.items() if x['n'] > 0}, net(), net() >= need - 1e-6


def build_basket_mix(A, sched, picker, ref_amt, cell_amt, *, cm=1.0, xslip=0.0, delist_zero=False, drop_seg=None, ban=None, t_end=None, units=None, lots=False, ev=None):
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
    units：前一輪的 park_units（每天 0050 部位的單位數；不給＝不算零碎進出的最低手續費）。
    lots=False（等比例動）：衛星進出錢時籃子每檔都有一筆零碎進出，手續費不足 20 元者以 20 元計，補收的部分由指數扣（D-467 A11；引擎已收比例手續費）。
      沒有買賣 0050、只是帳上剩餘現金（< 2 萬）沒跟著漲跌造成的差，不算進出。
      ev：哪幾天算有進出（布林陣列）；None＝當場判斷。迭代第 3 輪起沿用第 2 輪的判斷，避免剛好在門檻上的那一天每輪翻來翻去。
    lots=True（張數不動）：開盤進出錢只動 0050，籃子不變；0050 不夠時由 sell_to_cover 賣籃子補足（flow_sell，D-467 A12），補不足記在 short_fail。
    回傳 dict(E50, E50O, f_open, sb_open, builds, trades, spells, bret, n_pending_days, identity)。"""
    E, EO = A['E50'], A['E50O']
    R, AOR, C, LU, LD, HS, V6, AM = A['R'], A['AOR'], A['C'], A['LIMUP'], A['LIMDN'], A['HAS'], A['V60'], A['AMT']
    T, t0 = len(E), int(A['t0'])
    t_end = T - 1 if t_end is None else t_end
    M = np.array(E, float).copy(); MO = np.array(EO, float).copy()
    f_open = np.ones(T); sb_open = np.zeros(T); bret = np.full(T, np.nan)
    val, tl = {}, {}                                           # val：持有（指數單位）；tl：目標張數（整數）
    S = 0.0
    spells, open_sp, builds, trades = [], {}, [], []
    pend, dev = 0, False
    bits_n, bits_ntd, bits_fee = np.zeros(T, int), np.zeros(T), np.zeros(T)      # 零碎進出：筆數、金額、補收的最低手續費（元）
    short_fail = []
    pend_set = set()                                           # 建籃日賣不完、要順延減碼的檔
    for t in range(t0 + 1, T):
        Mp = M[t - 1]
        hb = sum(val.values())
        f0 = (Mp - hb) / Mp if Mp > 0 else 1.0
        f_open[t] = 1.0 if lots else f0                        # 張數不動：進出只有 0050 的成本
        used = {}                                              # 當日開盤已賣的金額（與收盤共用 5% 上限）
        U0, U1 = (float(units[t - 1]), float(units[t])) if units is not None else (float('nan'),) * 2
        F = max(U1 / U0, 1e-9) if np.isfinite(U0) and np.isfinite(U1) and U0 > 0 else 1.0
        if hb > 0 and not lots:                                # 引擎停泊流量的籃子滑價（前一日 V60 與收盤；含壓力加碼）
            sb_open[t] = sum(v * (slip_rate(float(V6[t - 1, j]) if np.isfinite(V6[t - 1, j]) else 0.0, last_close(C, t - 1, j), last_close(C, t - 1, j)) + xslip)
                             for j, v in val.items()) / hb
        MO[t] = (Mp - hb) * EO[t] / E[t - 1] + sum(v * AOR[t, j] for j, v in val.items())
        g0 = E[t] / E[t - 1]; keep_val = val
        v0 = (Mp - hb) * g0
        if hb > 0:
            nb = {j: v * (1.0 + R[t, j]) for j, v in val.items()}
            bret[t] = sum(nb.values()) / hb - 1.0
            for j, v in val.items():
                if j in open_sp:
                    open_sp[j]['pnl_ntd'] += v * S * R[t, j]
            val = nb
        cost = 0.0
        if hb > 0 and F != 1.0:
            vo = {j: v * AOR[t, j] for j, v in keep_val.items()}   # 開盤市值（指數單位）
            if not lots:                                       # D-467 A11：每檔每次最低 20 元
                if ev[t] if ev is not None else abs(U1 - U0) * (v0 + sum(val.values())) > SWEEP_MIN * abs((v0 + sum(val.values())) / Mp - 1.0) + 0.01 * SWEEP_MIN:
                    am_ = {j: abs(U1 - U0) * x for j, x in vo.items() if x > 0}
                    top = sum(max(MIN_FEE - FEE * a_, 0.0) for a_ in am_.values()) * cm
                    bits_n[t], bits_ntd[t], bits_fee[t] = len(am_), sum(am_.values()), top
                    cost += top / U1 if U1 > 0 else 0.0
            else:                                              # 張數不動：換成進出後的指數單位（籃子金額不變，差額全由 0050 吸收）
                S *= F
                vo = {j: x / F for j, x in vo.items()}; hbo = sum(vo.values()); o50 = MO[t] - hbo
                if o50 < -1e-12 * MO[t]:                       # D-467 A12：0050 不夠付
                    rate = lambda j, o: slip_rate(float(V6[t - 1, j]) if np.isfinite(V6[t - 1, j]) else 0.0, o, last_close(C, t - 1, j)) + xslip
                    sold, _, ok_ = sell_to_cover(A, t, {j: x * S for j, x in vo.items()}, -o50 * S, rate, cm)
                    if not ok_:
                        short_fail.append(int(t))
                    for j, (n_, amt, c_) in sold.items():
                        x = amt / S; vo[j] -= x; o50 += x - c_ / S; used[j] = float(amt)
                        if j in open_sp:
                            open_sp[j]['pnl_ntd'] -= c_ + amt * ((1.0 + R[t, j]) / AOR[t, j] - 1.0)
                        trades.append(dict(j=int(j), t=t, side='flow_sell', lots=n_, price=open_px(A, t, j), ntd=amt, cost_ntd=c_, idx_amt=x))
                        if j in tl:
                            tl[j] = min(tl[j], int(math.floor(vo[j] * S / (open_px(A, t, j) * LOT) + 1e-6)))      # 下次建籃前不買回
                val = {j: x * (1.0 + R[t, j]) / AOR[t, j] for j, x in vo.items()}
                v0 = o50 * E[t] / EO[t]                        # 補不足時會是負數，由 short_fail 停下，不會留到結果
                for j in [j for j in val if val[j] * S < 0.5]:
                    v0 += val.pop(j); tl.pop(j, None); pend_set.discard(j)
                    if j in open_sp:
                        sp_ = open_sp.pop(j); sp_.update(exit_t=t, why='flow'); spells.append(sp_)
        V = v0 + sum(val.values())
        v0_pre = v0                                            # 0050 那一腿的起點（下市收回的錢也要買 0050）
        # ---- 下市
        for j in [j for j in val if t > A['last_listed'][j]]:
            x = val.pop(j); tl.pop(j, None)
            pd_ = last_close(C, t - 1, j); a_ = x * S          # D-467 A10：下市照一般賣出全收（滑價、最低 20 元、稅）
            cdl = 0.0 if delist_zero else min((a_ * (slip_rate(float(V6[t - 1, j]) if np.isfinite(V6[t - 1, j]) else 0.0, pd_, pd_) + xslip + TAX_STOCK) + max(FEE * a_, MIN_FEE)) * cm / S, x)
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
                # D-465 A3：今天賣不掉的舊股（名單內外）算進 50% 上限
                left, other_left = {}, 0.0
                for j, v in val.items():
                    x = _min_left(v * S, _tradable(HS, C, t, j), C[t, j], LD[t, j], AM[t, j] - used.get(j, 0.0) / 0.05, j in want)
                    if j in want:
                        left[j] = x
                    else:
                        other_left += x
                over = lambda j: want[j] * px(j) * LOT > left.get(j, 0.0) + 1e-6     # 減了才有用的檔
                tot = lambda: other_left + sum(max(n * px(j) * LOT, left.get(j, 0.0)) for j, n in want.items())
                while tot() > cap_amt + 1e-6 and any(n > 0 and over(j) for j, n in want.items()):   # T4：依代號由大到小，每檔輪流減一張
                    for j in sorted(want, reverse=True):
                        if want[j] > 0 and over(j) and tot() > cap_amt + 1e-6:
                            want[j] -= 1
                tl = dict(want)
                info.update(list=listed, want=dict(want), target=0.5 * ref_amt[t], cap_amt=cap_amt, S=S, stuck_ntd=other_left + sum(left.values()),
                            ban_held=sorted(int(j) for j in val if ban and (int(j), ym) in ban))
            else:
                tl = {}
            builds.append(info)
        elif act is not None and act[0] == 'exit':
            tl = {}
        # ---- 執行（整張）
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
            capn = max(int(np.floor((0.05 * (float(AM[t, j]) if np.isfinite(AM[t, j]) else 0.0) - used.get(j, 0.0)) / unit + 1e-12)), 0)      # 開盤與收盤、買與賣合計（D-468 A13、D-469 A15）
            s = slip_rate(float(V6[t - 1, j]) if np.isfinite(V6[t - 1, j]) else 0.0, c, last_close(C, t - 1, j)) + xslip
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
        # ---- 0050 這一側的移轉成本：COST_RULES 第三節（D-468 C5）
        x50 = abs(v0 - v0_pre)
        if x50 * S > 0.01:
            cost += leg50_cost(x50 * S, v0 < v0_pre) * cm / S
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
        return dict(identity=True, E50=A['E50'], E50O=A['E50O'], f_open=np.ones(T), sb_open=np.zeros(T), builds=builds, trades=[], spells=[], bret=bret, n_pending_days=0, bits_n=bits_n, bits_ntd=bits_ntd, bits_fee=bits_fee, short_fail=[])
    return dict(identity=False, E50=M, E50O=MO, f_open=f_open, sb_open=sb_open, builds=builds, trades=trades, spells=spells, bret=bret, n_pending_days=pend, bits_n=bits_n, bits_ntd=bits_ntd, bits_fee=bits_fee, short_fail=short_fail)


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
    LB = longlib()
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
def iter_gap(new, old, builds, t_end):
    """一輪迭代的差距：各建籃日本格 0050 部位金額的最大相對變動。有缺值時回傳 NaN（不可被 max 略過）。"""
    v = [abs(new[e] / old[e] - 1) for e in builds if e <= t_end and not old.get(e, 0) <= 0]
    return float(np.max(v)) if v else 0.0


def round_gap(new, old, builds, t_end, nav, nav_prev, end):
    """D-465 D1：建籃日 0050 部位金額與逐日淨值（到 end 為止），兩種最大相對差取大。第一輪沒有前一輪淨值，只看前者。"""
    g = iter_gap(new, old, builds, t_end)
    if nav_prev is None:
        return g
    a, b = nav.loc[:end].to_numpy(float), nav_prev.loc[:end].to_numpy(float)
    return float(np.max([g, np.max(np.abs(a / b - 1))]))


def check_cover(mix, t_end):
    """D-467 A12：最後一輪仍有賣籃子也補不足的日子 → 停下（任何組），不得改用其他處理。"""
    if any(t <= t_end for t in mix['short_fail']):
        raise Refuse('張數不動：衛星要拿的錢，0050 加上賣籃子仍補不足（D-467 A12）')


def check_gap(gap, is_rnd):
    """D-463 ②：非隨機的模擬不收斂照停；RND5 個別組由呼叫者用 RndFlags 列出。差距不是有限值一律停。"""
    if not np.isfinite(gap) or (not is_rnd and gap > GAP_STOP):
        raise Refuse(f'迭代 {N_PASS} 輪後差距 {gap:.2e} > {GAP_STOP:g}：停下回報總監（T5）')


class RndFlags:
    """RND5 不收斂的組逐組列出（D-463 ②、D-465）：每種情境超過 800 組的 1%，或同情境、同路徑超過 2 組，即停。總組數事前固定。"""
    def __init__(self, n_total):
        self.n_total, self.items = int(n_total), {}

    def add(self, scen, path, grp, info):
        self.items[(scen, path, grp)] = info
        n_s = sum(1 for k in self.items if k[0] == scen); n_p = sum(1 for k in self.items if k[:2] == (scen, path))
        if n_s * 100 > RND_FAIL_PCT * self.n_total or n_p > RND_PATH_MAX:
            raise Refuse(f'RND5 不收斂：情境「{scen}」{n_s} 組（上限 {self.n_total} 組的 {RND_FAIL_PCT}%），其中路徑 {path} 有 {n_p} 組（上限 {RND_PATH_MAX}）：停下回報總監（D-465）；'
                         + '、'.join('|'.join(map(str, k)) for k in self.items))

    def flagged(self, scen, path, grp):
        return (scen, path, grp) in self.items

    def summary(self):
        by = lambda f: {k: sum(1 for x in self.items if f(x) == k) for k in sorted({f(x) for x in self.items})}
        return dict(n_total_per_scenario=self.n_total, n_flagged=len(self.items), by_scenario=by(lambda x: x[0]), by_scenario_path=by(lambda x: f'{x[0]}|{x[1]}'),
                    flagged={'|'.join(map(str, k)): v for k, v in self.items.items()})


def both(a, b):
    """D-465 D3：含全部與排除不收斂組，兩個都過才算過；排除後變成過不改判。"""
    return {k: bool(a[k] and b[k]) for k in a} if isinstance(a, dict) else bool(a and b)


def side_report(lg, mix, idx, a, b):
    """補充檔要求另列的次數與金額（不判定；a 不含、b 含）：零碎進出、名單重疊、同日交易。"""
    ix = pd.DatetimeIndex(idx); w = np.asarray((ix > a) & (ix <= b)); bn, ba, bf = (np.asarray(mix[x])[w] for x in ('bits_n', 'bits_ntd', 'bits_fee'))
    orders = float(sum(t['ntd'] for t in mix['trades'] if t['side'] in ('buy', 'sell') and w[t['t']]))
    ent, ext, jj = (lg[c].to_numpy() if len(lg) else np.array([], int) for c in ('ent_t', 'exit_t', 'j'))
    bl = [x for x in mix['builds'] if not x['skipped'] and w[x['t']]]
    same = {(int(t['t']), int(t['j'])) for t in mix['trades'] if w[t['t']]} & ({(int(t), int(j)) for t, j in zip(ent, jj)} | {(int(t), int(j)) for t, j in zip(ext, jj)})
    return dict(bits_days=int((bn > 0).sum()), bits_trades=int(bn.sum()), bits_ntd=float(ba.sum()), bits_min_fee_topup_ntd=float(bf.sum()),
                bits_share_of_orders=float(ba.sum() / orders) if orders > 0 else None,
                n_list_overlap_satellite=int(sum(int(((ent <= x['t']) & (ext > x['t']) & (jj == j)).sum() > 0) for x in bl for j in x['list'])),
                n_same_day_same_stock=len(same))


class CoverLog:
    """D-467 A12：0050 不夠付而賣籃子的次數、路徑（組）數與金額，依情境累計。"""
    def __init__(self, idx, a, b):
        self.idx, self.a, self.b, self.d = idx, a, b, {}

    def add(self, scen, mix, a=None):
        """a：這一次改從哪天起算（全期連續主跑用模擬起點）；不給＝建立時的窗。"""
        a = self.a if a is None else a
        x = [t for t in mix['trades'] if t['side'] == 'flow_sell' and a < self.idx[t['t']] <= self.b]
        r = self.d.setdefault(scen, dict(n_runs=0, n_runs_with=0, n_events=0, ntd=0.0))
        r['n_runs'] += 1; r['n_runs_with'] += int(bool(x)); r['n_events'] += len({t['t'] for t in x}); r['ntd'] += float(sum(t['ntd'] for t in x))


def ban_report(builds, t_from):
    """D-465 B3：禁買月剛好重建而被賣掉的續抱股次數，以及下一次建籃又買回的次數。"""
    bl = [x for x in builds if not x['skipped'] and x['t'] > t_from]
    sold = [(i, j) for i, x in enumerate(bl) for j in x['ban_held']]
    return dict(n_sold_by_ban=len(sold), n_rebought_next=int(sum(1 for i, j in sold if i + 1 < len(bl) and j in bl[i + 1]['list'])))


def rnd_median(lst):
    """一條路徑的 RND5 對照值：各指標分別取各組的中位數（PREREG 第五節）。"""
    if not lst:
        raise Refuse('RND5 沒有可用的組')
    out = {f: float(np.median([x[f] for x in lst])) for f in ('cagr', 'dd', 'sharpe')}
    if 'seg' in lst[0]:
        out['seg'] = {sg: float(np.median([x['seg'][sg] for x in lst])) for sg in lst[0]['seg']}
    return out


class RealEnv:
    """載入正式管線面板（五個開關全開；快取 scratchpad/n07b/cache），提供 E0、CUR、RB_HALF、本格與 RND5 的模擬。
    train=True：K4 比完後，D_MA200B 狀態截到訓練窗結束日（D-346 B4 同精神），之後視為 on（不持籃子），訓練窗以後的淨值不使用。"""

    def __init__(self, train):
        N4, tmp, files = load_engine()
        from n04lib import s10lib, s2lib, stlib, cslib
        self.N4, self.s10lib, self.stlib, self.s2lib, self.BL = N4, s10lib, stlib, s2lib, N4.BL
        P, UA, UT, RT = N4.load()
        self.files = dict(files, **{INNOV_FILE: sha(tmp / INNOV_FILE)}); self.archive_head = archive_head(cslib.RAW)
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
                      C=P.C, O=P.O, LIMUP=P.LIMUP, LIMDN=P.LIMDN, HAS=np.isfinite(P.C) & (P.C > 0), V60=P.V60s, AMT=P.AMT,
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

    def e0_units(self, s, cap, fresh):
        nav, _, st = self.e0(s, cap, fresh)
        return park_units(nav.reindex(self.idx).to_numpy() * (1 - st['stockfrac'].reindex(self.idx).to_numpy()), self.A['E50'])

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
             delist_zero=False, scale_costs=True, lots=False):
        """本格（CT12_HALF／CT1_HALF）或 RND5（rnd_seed 不為 None）的一次模擬；固定 N_PASS 輪（T5），最後差距的停止規則見 check_gap。
        lots=True：「張數不動」（補充檔甲 2），每輪用前一輪的 0050 部位回推每天進出倍數，第一輪用 E0。回傳 (nav, lg, st, mix, conv)。"""
        kind = 'RND' if rnd_seed is not None else ('CT12_HALF' if cell == 'CT12_HALF' else 'CT1_HALF')
        ref_amt, lists = self.lists_for(s, cap, fresh, kind, rnd_seed)
        picker = lambda e: lists.get(e)
        builds = [e for e, a in self.sched.items() if a[0] == 'build']
        cell_amt = dict(ref_amt)
        cm = self.N4.cost_mult(cost)
        conv, prev = [], None
        units, ev = self.e0_units(s, cap, fresh), None
        for it in range(N_PASS):
            mix = build_basket_mix(self.A, self.sched, picker, ref_amt, cell_amt, cm=cm, xslip=xslip, delist_zero=delist_zero,
                                   drop_seg=drop_seg, ban=ban, t_end=self.t_end, units=units, lots=lots, ev=ev)
            nav, lg, st = self.sim_mix(s, cap, mix, cost=cost, block=block, fresh=fresh, scale_costs=scale_costs)
            navf = nav.reindex(self.idx).to_numpy(); sf = st['stockfrac'].reindex(self.idx).to_numpy()
            units = park_units(navf * (1 - sf), mix['E50']); ev = mix['bits_n'] > 0 if it == 1 else ev
            new = {e: float(navf[e] * (1 - sf[e])) for e in self.sched}
            gap = round_gap(new, cell_amt, builds, self.t_end, nav, prev, self.idx[self.t_end]); prev = nav
            conv.append(gap)
            cell_amt = new
        check_gap(conv[-1], rnd_seed is not None); check_cover(mix, self.t_end)
        return nav, lg, st, mix, conv


# ================================================================== 六、合成資料環境（--dry 與單元測試；不讀任何真實資料）
class DryEnv:
    """與 RealEnv 相同介面；面板、0050、E0 淨值全為合成（固定種子）。引擎以簡化模型代替：
    nav[t]＝nav[t−1]×(sf×個股合成報酬＋(1−sf)×M[t]/M[t−1])，sf＝合成的個股占比。只用來測程式路徑、門禁與輸出結構。"""

    def __init__(self, train, seed=268, T=900, N=120):
        rng = np.random.default_rng(seed)
        self.rng_seed = seed
        self.force_lots = True                                 # 乾跑：即使沒有格過關也走一次「張數不動」的程式路徑（不改判定）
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

    def e0_units(self, s, cap, fresh):
        nav, _, st = self.e0(s, cap, fresh)
        return park_units(nav.reindex(self.idx).to_numpy() * (1 - st['stockfrac'].reindex(self.idx).to_numpy()), self.A['E50'])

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
             delist_zero=False, scale_costs=True, lots=False):
        kind = 'RND' if rnd_seed is not None else cell
        ref_amt, lists = self.lists_for(s, cap, fresh, kind, rnd_seed)
        builds = [e for e, a in self.sched.items() if a[0] == 'build']
        cm = 2.0 if cost == 'strict_x2' else 1.0
        cell_amt, conv, prev = dict(ref_amt), [], None
        units, ev = self.e0_units(s, cap, fresh), None
        sf = self._st(s)
        for it in range(N_PASS):
            mix = build_basket_mix(self.A, self.sched, lambda e: lists.get(e), ref_amt, cell_amt, cm=cm, xslip=xslip, delist_zero=delist_zero,
                                   drop_seg=drop_seg, ban=ban, t_end=self.t_end, units=units, lots=lots, ev=ev)
            nav = self._nav(mix['E50'], sf, cap, s)
            units = park_units(nav.to_numpy() * (1 - sf), mix['E50']); ev = mix['bits_n'] > 0 if it == 1 else ev
            new = {e: float(nav.iloc[e] * (1 - sf[e])) for e in self.sched}
            gap = round_gap(new, cell_amt, builds, self.t_end, nav, prev, self.idx[self.t_end]); prev = nav
            conv.append(gap); cell_amt = new
        check_gap(conv[-1], rnd_seed is not None); check_cover(mix, self.t_end)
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
           '成績只適用於帳戶資金不低於 C*（以建籃當時帳戶大小計）', '凍結格：無（沒有任何格全過訓練關卡，或選出格的張數不動複核不過；驗證期不跑）'],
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
    if 'error' in k:
        raise Refuse('K_CHECKS.json 是中途停下的結果，不得當成通過')
    if k.get('dry'):
        raise Refuse('K_CHECKS.json 是乾跑結果')
    if k.get('CODE_TRAIN_sha256') != sha(here / CODE_LOCK) or k.get('DEPS_TRAIN_sha256') != sha(here / DEPS_LOCK) or k.get('CSTAR_sha256') != cstar_sha:
        raise Refuse('K_CHECKS.json 記錄的雜湊與現行 CODE_TRAIN／DEPS_TRAIN／CSTAR 不符')
    need = ('K1', 'K1_trades_equal', 'K1_e0_five_stats', 'K1b', 'K2', 'K2_engine', 'K2c_engine_trades', 'K2b', 'K3', 'K4', 'K5', 'K6_ge_50', 'K8', 'T8_smoke',
            'N2_smoke_gaps', 'N4_smoke_validate', 'K2_lots', 'LOTS_smoke_gaps')
    bad = [n for n in need if k.get(n) is not True and not (isinstance(k.get(n), dict) and k[n].get('ok') is True)]
    if bad:
        raise Refuse(f'K 檢查未全過：{bad}')
    return k
