import difflib
from pathlib import Path
XQ=Path('/home/user/-/xq_scripts'); D=XQ/'draft_report_20y'
pairs=[('README.md','README_draft.md'),('SURGE月營收驚奇_完整報告.html','SURGE月營收驚奇_完整報告_draft.html'),
('SURGE月營收驚奇_完整報告_手機版.html','SURGE月營收驚奇_完整報告_手機版_draft.html'),('策略利潤圖.html','策略利潤圖_draft.html'),('底倉衛星_操作說明.md','底倉衛星_操作說明_draft.md')]
for o,d in pairs:
    al=(XQ/o).read_text(encoding='utf-8').splitlines(); bl=(D/d).read_text(encoding='utf-8').splitlines()
    lm=difflib.SequenceMatcher(None,al,bl,autojunk=False)
    for t,i1,i2,j1,j2 in lm.get_opcodes():
        if t=='replace':
            print('=====',o,'orig L%d-%d'%(i1+1,i2))
            for x in al[i1:i2]: print('OLD>',x[:2500])
            for x in bl[j1:j2]:
                if x.startswith('<!--') or len(x)>4000: print('NEW> [len %d] %s ...'%(len(x),x[:300]))
                else: print('NEW>',x)
