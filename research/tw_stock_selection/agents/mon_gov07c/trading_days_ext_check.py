import sys,shutil,json,hashlib,importlib.util,numpy as np
from pathlib import Path
R=Path('/home/user/-/research/tw_stock_selection'); S=Path(sys.argv[1])
rel=['raw/ext_ownership/trading_days.txt','agents/s75_continuous_2008_2026/v2_2026-11-21/e50_spliced.csv']
rate=next((R/'raw/ext_macro/cbc').glob('10359_*'))/'A13Rate.csv.gz'
def mk(n,ext):
    T=S/n; shutil.copytree(R/'benchmark',T/'benchmark',ignore=shutil.ignore_patterns('__pycache__','out*'))
    (T/'governance').mkdir(); shutil.copy(R/'governance/mtlib.py',T/'governance')
    for r in rel+[str(rate.relative_to(R))]: (T/r).parent.mkdir(parents=True,exist_ok=True); shutil.copy(R/r,T/r)
    if ext: open(T/rel[0],'a').write(''.join(x+'\n' for x in ext))
    return T
import pandas as pd
new=[str(d.date()) for d in pd.bdate_range('2026-12-04','2026-12-31') if str(d.date())!='2026-12-25']
A=mk('old',[]); B=mk('new',new)
def man(end):
    td=(R/rel[0]).read_text()+''.join(x+'\n' for x in new if x<=end); e=(R/rel[1]).read_text(); last=e.strip().split('\n')[-1]
    days=[str(d.date()) for d in pd.bdate_range(last[:10],end)][1:]; v=last.split(',')[1]
    e+=''.join(f'{d},{v}\n' for d in days if d!='2026-12-25'); p=S/f'e_{end}.csv'; q=S/f't_{end}.txt'; p.write_text(e); q.write_text(td); h=lambda x:hashlib.sha256(x.read_bytes()).hexdigest()
    m=S/f'm_{end}.json'; m.write_text(json.dumps(dict(version='x',e50=dict(path=str(p),sha256=h(p)),trading_days=dict(path=str(q),sha256=h(q))))); return m
for lib in('benchlib_v14','benchlib'):
    out={}
    for n,T in(('old',A),('new',B)):
        sys.path[:0]=[str(T/'benchmark'),str(T/'governance')]
        sp=importlib.util.spec_from_file_location(f'{lib}_{n}',T/'benchmark'/f'{lib}.py'); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m); assert str(T) in str(m.TD_FILE)
        for k,e in(('none',None),('1231',man('2026-12-31')),('1210',man('2026-12-10'))):
            try: r=m.load_calendar_and_e50(m.E50_FILE,m.TD_FILE,ext=str(e) if e else None); out[n,k]=(len(r[0]),hashlib.sha256(r[0].asi8.tobytes()+np.asarray(r[1]).tobytes()+np.asarray(r[2]).tobytes()).hexdigest()[:10])
            except Exception as x: out[n,k]=repr(x)[:90]
        del sys.path[:2]
    print(lib,out)
