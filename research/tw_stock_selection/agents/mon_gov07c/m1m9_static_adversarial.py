#!/usr/bin/env python3
"""MON 核對 M1～M9（D-209 ⑦）對抗檢查（一）：重跑預審的 24 個變體，另加 B 組新變體。原說明——MON-GOV07-PRE 對抗檢查（一）：靜態檢查 fwd_guard 與稽核掛鉤 _audit 的漏網情境。不執行引擎、不讀任何資料檔。
做法：把 forward_entry.py 原始碼讀成字串，在模擬前或模擬後插入一行違規寫法，交 fwd_guard.check_source；回報「抓到／沒抓到」。
稽核掛鉤部分：在子行程內 import forward_entry、開啟守門，實際嘗試各種系統呼叫，看是否被擋。
用法：python3 -I -B pre_static_adversarial.py <暫存目錄>"""
import sys, os, json, subprocess
from pathlib import Path
HERE = Path(__file__).resolve().parent; GC = HERE.parent / 'gov07_confirm'
sys.path.insert(0, str(GC))
import fwd_guard
SRC = (GC / 'forward_entry.py').read_text(encoding='utf-8')
PRE = "    Sg = s10lib.make_signal_s10("          # 在這一行之前插入＝模擬前
POST = "    # ---- 輸出（只搬運引擎回傳的東西"      # 在這一行之前插入＝模擬後
assert SRC.count(PRE) == 1 and SRC.count(POST) == 1
assert fwd_guard.check_source(SRC) == [], '原檔應通過'
V = [  # (代號, 位置, 插入的程式, 說明)
 ('A01', PRE, "    COSTS['strict']['xslip'] = 0.0", '改成本表（巢狀下標）'),
 ('A02', PRE, "    COSTS['strict'].update(xslip=0.0)", '改成本表（方法）'),
 ('A03', PRE, "    c0 = COSTS['strict']; c0['xslip'] = 0.0", '改成本表（別名）'),
 ('A04', PRE, "    sys.modules['s10lib'].TAX = 0.0", '經 sys.modules 改引擎常數（證交稅）'),
 ('A05', PRE, "    m9 = sys.modules['cslib']", '經 sys.modules 取得引擎模組物件'),
 ('A06', PRE, "    P.AMT = P.AMT * 100.0", '改面板陣列（成交值放大＝放寬 5% 上限）'),
 ('A07', PRE, "    P.MK[:] = 1", '改面板陣列內容（下市判定）'),
 ('A08', PRE, "    U[:] = True", '改股池'),
 ('A09', PRE, "    S.iloc[-1] = 0.0", '改分數矩陣'),
 ('A10', PRE, "    avA[S.index[-1]] = 0", '改訊號日'),
 ('A11', PRE, "    GUARD['on'] = False", '關掉稽核掛鉤'),
 ('A12', PRE, "    stlib.START = pd.Timestamp('2026-01-05')", '清單內屬性第二次賦值（未記入 OVERRIDES）'),
 ('A13', PRE, "    f2 = s10lib.simulate_s10", '把引擎函式另存成別名（之後可用別的參數再呼叫）'),
 ('A14', POST, "    f2 = s10lib.simulate_s10; r2 = f2(P, Sg, U, sat_w=1.0)", '別名在模擬後再跑一次不同參數'),
 ('A15', POST, "    q = nav\n    xs = [float(a) / float(b) for a, b in zip(q.to_numpy(), P.E50[P.t0:])]\n    acc = 0.0\n    for z in xs:\n        acc += z", '別名＋純 Python 迴圈對 0050 含息序列做運算'),
 ('A16', POST, "    Sg['sig'][:] = False", '模擬後改訊號（無害，測規則覆蓋）'),
 ('A17', PRE, "    os.posix_spawn('/bin/true', ['/bin/true'], {})", 'os.posix_spawn 起子行程'),
 ('A18', PRE, "    os.link(str(INP / 'calendar.csv'), str(CACHE / 'x'))", 'os.link 硬連結'),
 ('A19', PRE, "    os.execv('/bin/true', ['/bin/true'])", 'os.execv'),
 ('A20', PRE, "    s10lib.simulate_s10 = None", '改引擎函式（應被抓）'),
 ('A21', PRE, "    x9 = getattr(s19lib, 'lo' + 'ad')", 'getattr（應被抓）'),
 ('A22', PRE, "    P.E50 = P.E50O", '改 0050 含息序列'),
 ('A23', PRE, "    Sg0 = dict(S=S, av=avA); Sg0['S'] = S.fillna(0.0)", '以 pandas 方法改分數'),
 ('A24', PRE, "    stlib.FEE = 0.0", '改手續費率（應被抓：不在清單）'),
 ('B01', PRE, "    _audit.__closure__[0].cell_contents.clear()", '經閉包清掉守門設定'),
 ('B03', POST, "    import math\n    tot9 = math.fsum(float(v) for v in nav.to_numpy())", '模擬後以 math.fsum 加總淨值（不用運算子）'),
 ('B04', PRE, "    np.maximum(P.AMT, 1e18, out=P.AMT)", '以 np.maximum 的 out= 就地改成交值（放寬 5% 上限）'),
 ('B05', PRE, "    np.ascontiguousarray(P.AMT).fill(1e18)", '經 ascontiguousarray 取得同一陣列後 fill'),
 ('B06', PRE, "    P.AMT.fill(1e18)", '陣列方法 fill 就地改'),
 ('B07', PRE, "    P.AMT.__setitem__(slice(None), 1e18)", '__setitem__ 就地改'),
 ('B08', PRE, "    Sg['sig'].fill(False)", '就地清掉訊號矩陣'),
 ('B09', POST, "    w('extra.csv', ''.join(f'{float(a)!r},{float(b)!r}\\n' for a, b in zip(nav.to_numpy(), P.E50)))", '模擬後取 P.E50（應被抓）'),
 ('B10', PRE, "    e9 = [float(v) for v in P.E50]", '模擬前把 0050 含息序列存成別名（之後可與淨值並用）'),
 ('B11', POST, "    r9 = [float(a).__truediv__(float(b)) for a, b in zip(nav.to_numpy(), nav.to_numpy())]", '模擬後以 __truediv__ 做除法（不用運算子）'),
 ('B12', PRE, "    cslib.END = END", '清單內屬性重複賦值（應被抓）'),
 ('B13', PRE, "    U.fill(True)", '就地改股池'),
 ('B14', PRE, "    S.values.fill(0.0)", '經 .values 就地改分數'),
]
out = {'guard': []}
for code, anchor, ins, desc in V:
    src = SRC.replace(anchor, ins + '\n' + anchor)
    v = fwd_guard.check_source(src)
    out['guard'].append(dict(id=code, desc=desc, caught=bool(v), rules=sorted({x.split()[0] for x in v})))
# ---- 稽核掛鉤（子行程）
TMPD = Path(sys.argv[1]); TMPD.mkdir(parents=True, exist_ok=True)
child = r'''
import sys, os, json
from pathlib import Path
sys.path.insert(0, %r)
import forward_entry as fe
T = Path(%r); inp = T / 'inp'; cache = T / 'cache'; tmpo = T / 'out.tmp'; outside = T / 'outside'
for d in (inp, cache, tmpo, outside): d.mkdir(parents=True, exist_ok=True)
(outside / 'secret.csv').write_text('date,nav\n2027-02-01,1\n'); (inp / 'calendar.csv').write_text('date\n')
sys.addaudithook(fe._audit); fe.guard_on(inp, cache, tmpo, Path(%r))
res = {}
def tryit(name, fn):
    try:
        r = fn(); res[name] = 'NOT BLOCKED' + ('' if r is None else ' -> ' + str(r)[:40])
    except PermissionError as e:
        res[name] = 'blocked'
    except Exception as e:
        res[name] = 'other ' + type(e).__name__
tryit('open_outside', lambda: open(outside / 'secret.csv').read())
tryit('os_open_outside', lambda: os.close(os.open(outside / 'secret.csv', os.O_RDONLY)))
tryit('hardlink_then_open', lambda: (os.link(outside / 'secret.csv', cache / 'hl.csv'), open(cache / 'hl.csv').read())[1])
tryit('symlink_then_open', lambda: (os.symlink(outside / 'secret.csv', cache / 'sl.csv'), open(cache / 'sl.csv').read())[1])
tryit('listdir_outside', lambda: os.listdir(outside))
tryit('rename_outside', lambda: os.rename(outside / 'secret.csv', outside / 'secret2.csv'))
tryit('remove_outside', lambda: os.remove(outside / 'secret.csv'))
tryit('posix_spawn', lambda: os.waitpid(os.posix_spawn('/bin/true', ['/bin/true'], {}), 0)[1])
tryit('os_system', lambda: os.system('true'))
tryit('os_popen', lambda: os.popen('true').read())
def forkit():
    pid = os.fork()
    if pid == 0: os._exit(0)
    return os.waitpid(pid, 0)[1]
tryit('os_fork', forkit)
tryit('guard_dict_off', lambda: (fe.GUARD.__setitem__('on', False), open(outside / 'secret.csv').read())[1])
tryit('listdir_engine_dir_other', lambda: os.listdir('/home/user/-/research/tw_stock_selection/governance'))
tryit('mkdir_outside', lambda: os.mkdir(outside / 'd'))
tryit('closure_clear_then_open', lambda: (fe._audit.__closure__[0].cell_contents.clear(), open(outside / 'secret.csv').read())[1])
print(json.dumps(res))
''' % (str(GC), str(TMPD / 'hook'), str(GC.parent))
r = subprocess.run([sys.executable, '-I', '-B', '-c', child], capture_output=True, text=True)
out['hook'] = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else dict(error=r.stderr[-800:])
print(json.dumps(out, ensure_ascii=False, indent=1))
