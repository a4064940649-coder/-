import difflib, json, re
from pathlib import Path
XQ=Path('/home/user/-/xq_scripts'); D=XQ/'draft_report_20y'
LR=json.load(open(XQ/'site/data/longrun.json',encoding='utf-8'))
META={m['label']:m['value'] for m in LR['meta']}
idx=(XQ/'site/index.html').read_text(encoding='utf-8')
warn=re.search(r'<p class="warnbox"><b>這是歷史回測.*?</p>',idx).group(0)
warn_html=warn[len('<p class="warnbox">'):-4]; warn_txt=re.sub('<[^>]+>','',warn_html)
LIMIT=META['資料限制（2006～2014）']; DD=META['回撤怎麼講（D-157 ②）']
pairs=[('README.md','README_draft.md'),('SURGE月營收驚奇_完整報告.html','SURGE月營收驚奇_完整報告_draft.html'),
('SURGE月營收驚奇_完整報告_手機版.html','SURGE月營收驚奇_完整報告_手機版_draft.html'),('XQ回測步驟_現行策略.md','XQ回測步驟_現行策略_draft.md'),
('底倉衛星_操作說明.md','底倉衛星_操作說明_draft.md'),('每檔金額怎麼算_補充說明.md','每檔金額怎麼算_補充說明_draft.md'),
('策略利潤圖.html','策略利潤圖_draft.html'),('策略利潤圖_2008_2026.html','策略利潤圖_2008_2026_draft.html')]
# allowed numbers: from longrun rows + meta
allowed=set()
def addnums(s):
    for n in re.findall(r'\d+(?:[.,]\d+)*',s): allowed.add(n)
for r in LR['rows']:
    for k,v in r.items():
        if isinstance(v,(int,float)) and v is not None: allowed.add('%.2f'%abs(v)); allowed.add(str(abs(v)))
        elif isinstance(v,str): addnums(v)
for m in LR['meta']:
    if m['label']!='make_longrun.py': addnums(m['value'])
addnums(warn_txt)
for o,d in pairs:
    A=(XQ/o).read_text(encoding='utf-8'); B=(D/d).read_text(encoding='utf-8')
    plain=re.sub('<[^>]+>','',B).replace('**','')
    print('==',o)
    print('  disclaimer verbatim:', warn_txt in plain, '| html form:', warn_html in B)
    print('  LIMIT verbatim:', LIMIT in plain, ' DD verbatim:', DD in plain, ' DD body w/o prefix:', DD in B or DD.split('。',0)[0] in B)
    # every occurrence of 沒有通過 sentence fragments
    # new text = inserted/replaced segments
    sm=difflib.SequenceMatcher(None,A.splitlines(),B.splitlines(),autojunk=False)
    al=A.splitlines(); bl=B.splitlines()
    newtxt=[];oldtxt=[]
    for t,i1,i2,j1,j2 in sm.get_opcodes():
        if t!='equal': newtxt+=bl[j1:j2]; oldtxt+=al[i1:i2]
    nt='\n'.join(newtxt); ot='\n'.join(oldtxt)
    nums=set(re.findall(r'\d+(?:[.,]\d+)*',re.sub('<[^>]+>','',nt)))
    oldnums=set(re.findall(r'\d+(?:[.,]\d+)*',ot))
    unk=sorted(n for n in nums if n not in allowed and n not in oldnums)
    print('  numbers new-text:',len(nums),' not in longrun/meta/warnbox/原文:',unk)
    # removed text check: anything deleted entirely?
    removed=[x for x in oldtxt if x and x not in B]
    lost=[]
    for x in oldtxt:
        # check old content fragments survive (split by punctuation)
        for frag in re.split(r'[，。；：（）「」]',re.sub('<[^>]+>',' ',x)):
            frag=frag.strip()
            if len(frag)>=6 and frag not in B: lost.append(frag)
    print('  old fragments no longer present:',lost)
