#!/usr/bin/env python3
"""MON-GOV07c-2 工具 1：import 追蹤＋雜湊重算（不呼叫 load()、不跑引擎、不算績效）。
用法：python3 -I -B t2_import_trace.py
只 import agents/s19_xq_threshold/s19lib.py（run_official.py 第 36～38 行的做法），列出載入的研究中心模組與 sha256；
另以靜態方式（ast）列出 run_official.py 的 import，確認進入點沒有另外載入研究中心模組；重算 1.4 資料檔雜湊。"""
import sys, ast, hashlib, json, subprocess, os
from pathlib import Path
ROOT = Path('/home/user/-/research/tw_stock_selection')
AG = ROOT / 'agents'
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest()
before = set(sys.modules)
sys.path.insert(0, str(AG / 's19_xq_threshold'))
import s19lib  # noqa
mods = {}
for n in sorted(set(sys.modules) - before):
    m = sys.modules[n]; f = getattr(m, '__file__', None)
    if f and str(ROOT) in f:
        mods[n] = f
out = dict(python=sys.version.split()[0])
import numpy, pandas
out['numpy'] = numpy.__version__; out['pandas'] = pandas.__version__
out['modules'] = {n: dict(path=str(Path(f).relative_to(ROOT)), sha256=sha(f)) for n, f in mods.items()}
ep = AG / 'official_nav' / 'run_official.py'
out['entry'] = dict(path=str(ep.relative_to(ROOT)), sha256=sha(ep))
tree = ast.parse(ep.read_text())
imps = []
for nd in ast.walk(tree):
    if isinstance(nd, ast.Import):
        imps += [a.name for a in nd.names]
    elif isinstance(nd, ast.ImportFrom):
        imps.append(nd.module)
out['entry_imports'] = sorted(set(imps))
# 模組層級的開關與常數（只讀屬性）
cs = sys.modules['cslib']; st = sys.modules['stlib']
out['defaults'] = dict(EXRIGHT_FIX=cs.EXRIGHT_FIX, DEADLINE_FIX=cs.DEADLINE_FIX, INS15_MASK=cs.INS15_MASK, REDUCE_FIX=cs.REDUCE_FIX,
                       E50_SOURCE=cs.E50_SOURCE, END=str(cs.END.date()), ODD_DATE=str(cs.ODD_DATE.date()), START=str(st.START.date()),
                       FEE=st.FEE, TAX=st.TAX, MINFEE=st.MINFEE, TAX_ETF=st.TAX_ETF, REV_CSV=st.REV_CSV, TWII_CSV=cs.TWII_CSV, E50_CSV=cs.E50_CSV)
# 資料檔
data = {}
for lab, p in (('rev', st.REV_CSV), ('deadline_exceptions', cs.REV_DEADLINE_DIR / 'deadline_exceptions.csv'), ('ins15_list', cs.REV_DEADLINE_DIR / 'ins15_list.csv'),
               ('reduce', cs.REDUCE_CSV), ('e50_official', cs.E50_OFFICIAL_CSV), ('twii', cs.TWII_CSV)):
    data[lab] = dict(path=str(p), sha256=sha(p) if Path(p).exists() else None)
fs = sorted(Path(cs.TWT49U_DIR).glob('*/*.csv.gz'))
h = hashlib.sha256()
for f in fs:
    h.update((sha(f) + '  ' + str(f.relative_to(cs.TWT49U_DIR)) + '\n').encode())
data['twt49u'] = dict(n_files=len(fs), first=str(fs[0].relative_to(cs.TWT49U_DIR)), last=str(fs[-1].relative_to(cs.TWT49U_DIR)), concat_sha=h.hexdigest())
for cand in ('SHA256SUMS',):
    for q in (Path(cs.TWT49U_DIR) / cand, Path(cs.TWT49U_DIR).parent / cand):
        if q.exists():
            data['twt49u'][str(q.relative_to(ROOT))] = sha(q)
env = dict(os.environ, GIT_NO_LAZY_FETCH='1')
data['raw_daily_head'] = subprocess.run(['git', '--no-optional-locks', '-C', str(cs.RAW), 'rev-parse', 'HEAD'], capture_output=True, text=True, env=env).stdout.strip()
out['data'] = data
json.dump(out, open(Path(__file__).with_name('t2_import_trace.json'), 'w'), ensure_ascii=False, indent=1, default=str)
print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
