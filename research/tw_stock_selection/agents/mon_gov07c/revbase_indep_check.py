# 獨立重建 2026-10、11 首見值，不用 fwd_revenue.py
import json,subprocess,csv,io,sys,hashlib
from decimal import Decimal
T='/home/user/gov07_trial/revbase_2026-11/'; m=json.load(open(T+'REV_BASE.meta.json')); c=m['upstream_commit']; R=sys.argv[1]
g=lambda *a:subprocess.run(['git','-c','gc.auto=0','-C',R,*a],check=True,capture_output=True,env={'GIT_NO_LAZY_FETCH':'1','PATH':'/usr/bin:/bin'}).stdout
print(c[:12],m['upstream_commit_utc'],m['next_upstream_commit_utc'],m['cutoff_utc'],g('log','-3','--format=%h %cI').decode())
fs=[l for l in g('ls-tree','-r','--name-only',c,'data/meta/revenue_seen').decode().split('\n') if l.endswith('.csv')]
first={}
for p in sorted(fs,key=lambda p:(p.split('/')[-2],p.split('/')[-1][:17])):
    mo=p.split('/')[-2]
    if mo not in('2026-10','2026-11'): continue
    for r in csv.DictReader(io.StringIO(g('cat-file','blob',f'{c}:{p}').decode('utf-8-sig'))):
        if r['market'] not in('twse','tpex','sii','otc'): continue
        first.setdefault((mo,'sii' if r['market'] in ('twse','sii') else 'otc',r['stock_id']),(r['part'].strip(),r['revenue']))
want={k:Decimal(v[1]) for k,v in first.items() if v[0]=='0'}
b=open(T+'REV_BASE.csv','rb').read(); o=open('/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv','rb').read()
assert b.startswith(o); L=[x.split(',') for x in b[len(o):].decode().split('\n') if x]
got={(x[0][:7],x[1],x[2]):Decimal(x[4]) for x in L}
print('列',len(L),'不同',len({k for k in set(want)|set(got) if want.get(k)!=got.get(k)}),{q:sum(k[0]==q for k in got) for q in('2026-10','2026-11')},hashlib.sha256(b).hexdigest()[:12], len(L)==len(got))
print(len(want),len(got))
from decimal import ROUND_HALF_EVEN
d=[k for k in want if abs(want[k]-got.get(k,Decimal(-9)))>Decimal('0.05')]; print('逐格不同',len(d),d[:5])
