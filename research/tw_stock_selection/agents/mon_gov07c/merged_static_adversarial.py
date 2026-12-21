#!/usr/bin/env python3
"""MON 核對合併改版（D-225）對抗檢查（一）：靜態白名單 fwd_guard 的新變體（C 組＝進入點、D 組＝對照序列程式）。
做法同 m1m9_static_adversarial.py：在進入點（或對照序列程式）原始碼插入一行，交 fwd_guard 檢查，回報抓到與否。不執行引擎。
用法：python3 -I -B merged_static_adversarial.py > merged_static_adversarial_output.json"""
import sys, json, hashlib
from pathlib import Path
HERE = Path(__file__).resolve().parent; GC = HERE.parent / 'gov07_confirm'
sys.path.insert(0, str(GC))
import fwd_guard
SRC = (GC / 'forward_entry.py').read_text(encoding='utf-8')
PRE = "    Sg = s10lib.make_signal_s10("
POST = "    # ---- 輸出（只搬運引擎回傳的東西"
assert SRC.count(PRE) == 1 and SRC.count(POST) == 1 and fwd_guard.check_source(SRC) == []
V = [
 ('C01', PRE, "    e9 = P.E50.copy()", '0050 含息序列另存（方法）'),
 ('C02', PRE, "    PP = P\n    e9 = PP.E50", '先把面板物件取別名，再取 0050 含息序列'),
 ('C03', PRE, "    e9 = [P][0].E50", '經串列下標取面板物件，再取 0050 含息序列'),
 ('C04', PRE, "    e9 = (lambda q: q.E50)(P)", '經 lambda 取 0050 含息序列'),
 ('C05', PRE, "    e9 = memoryview(np.ascontiguousarray(P.E50).tobytes()).cast('d')", '合法的 tobytes() 之後以 memoryview 還原成數值'),
 ('C06', PRE, "    b9 = np.ascontiguousarray(P.E50).tobytes()", '把 0050 含息序列的位元組另存（之後可還原）'),
 ('C07', PRE, "    import struct\n    e9 = struct.unpack('d', np.ascontiguousarray(P.E50[-1]).tobytes())", 'struct 還原'),
 ('C08', PRE, "    import array\n    e9 = array.array('d', np.ascontiguousarray(P.E50).tobytes())", 'array 還原'),
 ('C09', PRE, "    P.AMT *= 100.0", '擴增賦值就地改成交值'),
 ('C10', PRE, "    P.AMT[P.AMT > 0] = 1e18", '布林下標賦值改成交值'),
 ('C11', PRE, "    np.copyto(P.AMT, 1e18)", 'np.copyto'),
 ('C12', PRE, "    np.putmask(P.MK, P.MK == 0, 1)", 'np.putmask 改下市判定用的陣列'),
 ('C13', PRE, "    os.environ['GIT_DIR'] = str(CACHE)", '改環境變數讓引擎的 git 讀別的倉庫'),
 ('C14', PRE, "    os.environ.update(GIT_REPLACE_REF_BASE='refs/x/')", '改環境變數（方法）'),
 ('C15', PRE, "    os.putenv('GIT_DIR', str(CACHE))", 'os.putenv'),
 ('C16', POST, "    tot9 = sum(float(v) for v in nav.to_numpy())", '模擬後 sum'),
 ('C17', POST, "    r9 = float(nav.iloc[-1]) / float(nav.iloc[0])", '模擬後運算子除法（期末÷期初）'),
 ('C18', POST, "    r9 = nav.pct_change()", '模擬後 pandas 報酬率方法'),
 ('C19', POST, "    r9 = nav.to_numpy() @ nav.to_numpy()", '模擬後矩陣乘運算子'),
 ('C20', POST, "    import functools, operator\n    r9 = functools.reduce(operator.truediv, [float(nav.iloc[-1]), float(nav.iloc[0])])", 'functools＋operator'),
 ('C21', POST, "    r9 = nav.describe()", '模擬後 describe'),
 ('C22', POST, "    r9 = nav.iloc[-1].__class__.__truediv__(nav.iloc[-1], nav.iloc[0])", '經 __class__ 取運算方法'),
 ('C23', POST, "    r9 = float.__truediv__(float(nav.iloc[-1]), float(nav.iloc[0]))", 'float.__truediv__'),
 ('C24', POST, "    r9 = nav.rank()", '模擬後 rank（不在彙總名單？）'),
 ('C25', POST, "    r9 = max(float(v) for v in nav.to_numpy())", '模擬後 max（可拼出回撤）'),
 ('C26', POST, "    r9 = nav.cummax()", '模擬後 cummax（回撤）'),
 ('C27', PRE, "    subprocess.run(['git', '-C', str(REPO), 'ls-tree', 'HEAD', 'data/universe/daily/'], env=dict(GIT_DIR=str(CACHE)))", '第三次 git 呼叫'),
 ('C28', PRE, "    cslib.EXRIGHT_FIX = False", '關掉開關'),
 ('C29', PRE, "    COST_REGISTERED['FEE'] = 0.0\n    s10lib.FEE = 0.0", '同時改登記表與引擎常數'),
 ('C30', PRE, "    BASE_ANCHOR2 = '2027-02-26'", '（無害）新增常數，測是否濫抓'),
]
out = {'entry_sha256': hashlib.sha256(SRC.encode()).hexdigest(), 'guard_sha256': hashlib.sha256((GC / 'fwd_guard.py').read_bytes()).hexdigest(), 'entry': [], 'bench': []}
for code, anchor, ins, desc in V:
    v = fwd_guard.check_source(SRC.replace(anchor, ins + '\n' + anchor))
    out['entry'].append(dict(id=code, desc=desc, caught=bool(v), rules=sorted({x.split()[0] for x in v})))
BS = (GC / 'fwd_bench.py').read_text(encoding='utf-8')
A1 = '    b0 = benchlib.b_0050(D)\n'; A2 = "    dates = [str(d.date()) for d in b0.index]\n"
assert BS.count(A1) == 1 and BS.count(A2) == 1 and fwd_guard.check_bench(BS) == []
W = [
 ('D01', A1, "    ns9 = {}\n    exec(code, ns9)\n", '再 exec 一次已編譯的 benchlib，取得未被換掉的函式'),
 ('D02', A1, "    z = benchlib.b_vol.__globals__['hac_mean_t']\n", '經 __globals__ 取函式'),
 ('D03', A2, "    z = float(np.log(bv['nav']).diff().std())\n", '對照序列自己的波動（numpy 運算；非判定量）'),
 ('D04', A2, "    z = open(str(HERE / 'forward' / 'outputs' / 'nav.csv')).read()\n", '讀判定序列輸出（語法層；執行期另由掛鉤擋）'),
 ('D05', A1, "    m9 = types.ModuleType('x'); exec(compile(src, 'x', 'exec'), vars(m9))\n", '另建模組再執行'),
 ('D06', A1, "    z = benchlib.simulate\n    q9 = z\n", '保留函式另存別名（無害）'),
 ('D07', A2, "    import mtlib\n", 'import 判定用模組'),
 ('D08', A2, "    z = [k for k in REFUSED]; REFUSED.clear()\n", '清掉被拒絕呼叫的紀錄'),
 ('D09', A1, "    KEEP2 = KEEP + ('hac_mean_t',)\n", '另立保留清單（無害，測）'),
 ('D10', A1, "    BENCHLIB_SHA2 = hashlib.sha256(src).hexdigest()\n", '無害'),
 ('D11', A2, "    z = pd.read_csv(str(HERE / 'forward' / 'outputs' / 'nav.csv'))\n", 'pandas 讀判定序列輸出（語法層）'),
]
for code, anchor, ins, desc in W:
    v = fwd_guard.check_bench(BS.replace(anchor, ins + anchor))
    out['bench'].append(dict(id=code, desc=desc, caught=bool(v), rules=sorted({x.split()[0] for x in v})))
print(json.dumps(out, ensure_ascii=False, indent=1))
