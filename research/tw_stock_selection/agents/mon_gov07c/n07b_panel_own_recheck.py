import subprocess,csv,io,re,sys,collections,hashlib
import numpy as np
R='/home/user/-/research/tw_stock_selection/raw/jb7k6295r7-bot_tw-stock-data'
g=lambda *a,**k:subprocess.run(['git','--no-optional-locks','-C',R,*a],capture_output=True,check=True,**k).stdout
L=[l.split('\t') for l in g('ls-tree','HEAD','data/universe/daily/').decode().splitlines()]
L=[(a.split()[2],p[-14:-4]) for a,p in L if p.endswith('.csv')]
use=[x for x in L if x[1]<='2026-12-03'];print('files',len(L),len(use),use[0][1],use[-1][1],'later',[x[1] for x in L if x[1]>'2026-12-03'])
z=np.load(sys.argv[1]);cols=list(map(str,z['COLS']));ci={c:j for j,c in enumerate(cols)};idx=[str(x)[:10] for x in z['IDX']]
print('dates==filenames',idx==[x[1] for x in use])
A={k:z[k] for k in 'O H L C VOL AMT CHG MK'.split()};F=dict(O='open',H='high',L='low',C='close',VOL='volume',AMT='amount',CHG='change')
p=subprocess.Popen(['git','--no-optional-locks','-C',R,'cat-file','--batch'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
bad=collections.Counter();miss=0;dup=0;seen=set();n=0;datebad=0
def num(s):
    try:return float(s)
    except:return np.nan
for t,(h,d) in enumerate(use):
    p.stdin.write((h+'\n').encode());p.stdin.flush();hd=p.stdout.readline().split()
    if len(hd)<3: miss+=1;continue
    b=p.stdout.read(int(hd[2]));p.stdout.read(1)
    assert hashlib.sha1(b'blob %d\0'%len(b)+b).hexdigest()==h
    rows={}
    for r in csv.DictReader(io.StringIO(b.decode('utf-8-sig'))):
        if r['date']!=d: datebad+=1
        if re.fullmatch('[1-9][0-9]{3}',r['stock_id']) and r['market'] in('twse','tpex'):
            dup+=r['stock_id'] in rows; rows[r['stock_id']]=r
    n+=len(rows);seen|=set(rows)
    js=np.array([ci[c] for c in rows]);V=list(rows.values())
    for k,f in F.items():
        e=np.full(len(cols),np.nan);e[js]=[num(r[f]) for r in V];w=A[k][t]
        bad[k]+=int((~((e==w)|((e!=e)&(w!=w)))).sum())
    e=np.zeros(len(cols));e[js]=[1 if r['market']=='twse' else 2 for r in V];bad['MK']+=int((e!=A['MK'][t]).sum())
p.stdin.close()
print('missing blob',miss,'dup',dup,'datebad',datebad,'rows',n,'codes same',seen==set(cols),'diff',dict(bad))
