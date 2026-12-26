import importlib.util,io,os,sys,contextlib,datetime as dt,subprocess,re
from pathlib import Path
P='/home/user/-/research/tw_stock_selection/agents/data_ops/rev_base/test_build_rev_base.py'
src=Path(P).read_text().split("ok = bad = 0")[0]
g={'__file__':P,'__name__':'x'}; exec(compile(src,P,'exec'),g)
B=g['B']; NOWT=dt.datetime.now(dt.timezone.utc)
# 把正式時點移到剛剛過去，模擬 01-19 22:00 後
cut=(NOWT-dt.timedelta(minutes=5)).astimezone(dt.timezone(dt.timedelta(hours=8))).strftime('%Y-%m-%dT%H:%M:%S+08:00')
B.CUTOFF=cut
def ago(m): return (NOWT-dt.timedelta(minutes=m)).strftime('%Y-%m-%dT%H:%M:%S+00:00')
g['setbase']()
u=g['std'](n12=39); a=u.ci(ago(600))
W=g['W']; cl=W/'clone'; subprocess.run(['git','clone','-q',str(u.d),str(cl)],check=True)
u.seen('2026-12','2027-01-18T200000',[(1039,'tpex',0,239)]); b=u.ci(ago(60))
def run(tag):
    o=W/('o_'+tag)
    try: m=B.build(cl,o,B.LAST,cut); print(tag,'做完；用的提交=',{a:'舊',b:'新'}[m['upstream_commit']],m['n_by_month']['2026-12'])
    except Exception as e: print(tag,'停：',e)
run('沒更新')
subprocess.run(['git','-C',str(cl),'fetch','-q','/nonexist/x'],capture_output=True); run('fetch失敗')
subprocess.run(['git','-C',str(cl),'fetch','-q','origin'],check=True); run('fetch成功但沒併入')
subprocess.run(['git','-C',str(cl),'merge','-q','--ff-only','origin/main'],check=True); run('fetch且併入')
