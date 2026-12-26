# 稽核部自測：用修改稿的 test_rate_land 已建好的合成鏈 $W/rl/f0，另試它沒測的情況
import sys,subprocess,gzip,json,hashlib,shutil
from pathlib import Path
W=Path(sys.argv[1]); S=W/'rl'; H=Path('/home/user/-/research/tw_stock_selection/agents/gov07_confirm'); D=W/'mine'; D.mkdir()
PY=[sys.executable,'-I','-B']; COL='定存利率-一年期-機動'; L,B='土地銀行','臺灣銀行'
sha=lambda b:hashlib.sha256(b).hexdigest()
base=[(y-1911)*100+m for y in range(2014,2027) for m in range(1,13)]
def gz(rows): return gzip.compress((f'銀行,年月,{COL}\n'+''.join(f'{b},{m},{v}\n' for b,m,v in rows)).encode(),mtime=0)
def full(extra=(),last=11511,bot=1.69): return gz([(L,m,'1.700') for m in base if m<=last]+[(B,m,f'{bot:.3f}') for m in base if m<=11411]+list(extra))
def chain(n,packs):
    F=D/n; subprocess.run(['cp','-a',str(S/'f0'),str(F)],check=True); rc=[]
    for i,(M,b,kw) in enumerate(packs):
        f=D/f'{n}{i}.gz'; f.write_bytes(b); (F/'receipts'/f'm{i}.json').write_text(json.dumps(dict(format='GOV07C-RECEIPT-1',kind='rate',date=M,evidence_sha256=sha(b),**kw)))
        r=subprocess.run([*PY,str(H/'fwd_archive.py'),'rate','--forward',str(F),'--month',M,'--file',str(f),'--receipt',f'm{i}.json','--now','2027-02-18T00:00:00Z'],capture_output=True,text=True); rc.append((r.returncode,(r.stdout+r.stderr).strip()[-140:]))
    return F,rc
def bench(F,n):
    r=subprocess.run([*PY,str(H/'fwd_bench.py'),'--end','2027-02-17','--out',str(D/n),'--sigma-star-file',str(S/'sigma.json'),'--inputs',str(S/'work'),'--forward',str(F)],capture_output=True,text=True); return r.returncode,(r.stdout+r.stderr).strip()[-200:]
hs=lambda n:[sha((D/n/x).read_bytes())[:12] for x in ('b0050_nav.csv','bvol_nav.csv')]
X=[(L,11512,'1.700')]; Y=X+[(L,11601,'1.725')]
F,rc=chain('ok',[('2027-01',full(X),{}),('2027-02',full(Y),{})]); print('A 正常',rc,bench(F,'o_ok')[0]); ref=hs('o_ok')
F,rc=chain('land9',[('2027-01',full([(L,11512,'9.000')]),{}),('2027-02',full([(L,11512,'9.000'),(L,11601,'9.000')]),{})]); print('B 土地銀行改 9%（應改變結果）',bench(F,'o_9')[0],hs('o_9')!=ref)
print('C 沒有土地銀行列',chain('noland',[('2027-01',gz([(B,m,'1.690') for m in base+[11512]]),{})])[1])
F,rc=chain('blank',[('2027-01',full([(L,11512,'')]),{}),('2027-02',full([(L,11512,''),(L,11601,'1.725')]),{})]); print('D 土地銀行最新月有列但值空白',rc,bench(F,'o_blank'))
F,rc=chain('dash',[('2027-01',full([(L,11512,'-')]),{})]); print('E 值是「-」',rc,bench(F,'o_dash'))
F,rc=chain('late',[('2027-01',full(X),{}),('2027-02',full(Y+[(L,11512,'1.700')][:0]),{})])
F,rc=chain('rev',[('2027-01',full(X),{}),('2027-02',full([(L,11512,'5.000'),(L,11601,'1.725')]),{})]); print('F 事後修正舊月（應採首版）',bench(F,'o_rev')[0],hs('o_rev')==ref)
F,rc=chain('name',[('2027-01',gz([('臺灣土地銀行',m,'1.700') for m in base+[11512]]),{})]); print('G 銀行改名',rc)
