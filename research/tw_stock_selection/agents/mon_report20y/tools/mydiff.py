import difflib, sys, json
from pathlib import Path
XQ=Path('/home/user/-/xq_scripts'); D=XQ/'draft_report_20y'
pairs=[('README.md','README_draft.md'),('SURGE月營收驚奇_完整報告.html','SURGE月營收驚奇_完整報告_draft.html'),
('SURGE月營收驚奇_完整報告_手機版.html','SURGE月營收驚奇_完整報告_手機版_draft.html'),('XQ回測步驟_現行策略.md','XQ回測步驟_現行策略_draft.md'),
('底倉衛星_操作說明.md','底倉衛星_操作說明_draft.md'),('每檔金額怎麼算_補充說明.md','每檔金額怎麼算_補充說明_draft.md'),
('策略利潤圖.html','策略利潤圖_draft.html'),('策略利潤圖_2008_2026.html','策略利潤圖_2008_2026_draft.html')]
out=[]
for o,d in pairs:
    a=(XQ/o).read_text(encoding='utf-8'); b=(D/d).read_text(encoding='utf-8')
    sm=difflib.SequenceMatcher(None,a,b,autojunk=False) if len(a)<200000 else None
    if sm is None:
        # line-level then char-level within changed blocks
        al=a.splitlines(True); bl=b.splitlines(True)
        lm=difflib.SequenceMatcher(None,al,bl,autojunk=False)
        hunks=[]
        for tag,i1,i2,j1,j2 in lm.get_opcodes():
            if tag=='equal': continue
            hunks.append((tag,i1,i2,j1,j2,''.join(al[i1:i2]),''.join(bl[j1:j2])))
    else:
        al=a.splitlines(True); bl=b.splitlines(True)
        lm=difflib.SequenceMatcher(None,al,bl,autojunk=False)
        hunks=[(t,i1,i2,j1,j2,''.join(al[i1:i2]),''.join(bl[j1:j2])) for t,i1,i2,j1,j2 in lm.get_opcodes() if t!='equal']
    print('=====',o,'hunks',len(hunks),'orig lines',len(al),'draft lines',len(bl))
    for t,i1,i2,j1,j2,A,B in hunks:
        # char-level refine
        cm=difflib.SequenceMatcher(None,A,B,autojunk=False)
        print('--- hunk',t,'orig L%d-%d draft L%d-%d'%(i1+1,i2,j1+1,j2))
        for ct,c1,c2,d1,d2 in cm.get_opcodes():
            if ct=='equal': continue
            print('  [%s] OLD:%r'%(ct,A[c1:c2][:3000])); print('        NEW:%r'%(B[d1:d2][:6000]))
