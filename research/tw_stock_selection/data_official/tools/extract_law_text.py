#!/usr/bin/env python3
"""DATA-09: extract relevant articles (第1條, 第2條, 第2-1條) of 證券交易稅條例 from raw law.moj HTML versions,
plus the full text of MOF rulings / TPEx tax section, into one plain-text file with provenance.
Usage: python3 -I -B extract_law_text.py <raw_official_root> <out_txt>"""
import sys, os, re, html, hashlib, glob
root, out = sys.argv[1:3]

def text_of(path):
    t = open(path, encoding='utf-8', errors='replace').read()
    s = re.sub(r'<script.*?</script>|<style.*?</style>', '', t, flags=re.S)
    s = html.unescape(re.sub(r'<[^>]+>', '\n', s))
    s = re.sub(r'[ \t\r　]+', ' ', s)
    return re.sub(r'\n\s*\n+', '\n', s)

def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()

def articles(s, wanted):
    # law.moj layout: '第 N 條' line then content lines until next '第 x 條'
    s = s.replace('\n', '¶')
    out = []
    for w in wanted:
        m = re.search(r'第 ' + re.escape(w) + r' 條¶(.*?)(?=¶第 [0-9-]+ 條¶|¶:::|$)', s)
        out.append(f'第 {w} 條：' + (re.sub(r'¶', '', m.group(1)) if m else '（此版本無此條）'))
    return out

L = []
lawdir = sorted(glob.glob(os.path.join(root, 'law_moj', '*')))[-1]
for fn, label in [('G0340078_OldVer_19930730.html', '民國82年7月30日版（2008-01-01～2009-12-30 期間有效之第1、2條文字；第2條最後修正為82年1月30日）'),
                  ('G0340078_OldVer_20091230.html', '民國98年12月30日版（增訂第2-1條）'),
                  ('G0340078_OldVer_20161230.html', '民國105年12月30日版（修正第2-1條延長至115年底）'),
                  ('G0340078_LawAll.html', '現行版（修正日期民國114年1月2日；全國法規資料庫整編截止日 115年11月27日）')]:
    p = os.path.join(lawdir, fn)
    s = text_of(p)
    L.append('=' * 70); L.append(f'證券交易稅條例 {label}'); L.append(f'原檔：{os.path.relpath(p, root)}  sha256={sha(p)}')
    L += articles(s, ['1', '2', '2-1'])
p = os.path.join(lawdir, 'G0340078_LawHistory.html'); s = text_of(p)
i = s.find('13. 中華民國'); j = s.find(':::', i)
L.append('=' * 70); L.append('沿革（全國法規資料庫）'); L.append(f'原檔：{os.path.relpath(p, root)}  sha256={sha(p)}'); L.append(s[i:j].strip())

mofdir = sorted(glob.glob(os.path.join(root, 'mof_law', '*')))[-1]
for fn in ['GL004276_cb_tax_rule_941219.html', 'GL006251_cb_conversion_not_stt.html']:
    p = os.path.join(mofdir, fn); s = text_of(p)
    i = s.find('法規名稱'); j = s.find(':::', i)
    L.append('=' * 70); L.append('財政部函釋（財政部主管法規查詢系統）'); L.append(f'原檔：{os.path.relpath(p, root)}  sha256={sha(p)}')
    L.append(re.sub(r'\n(法規功能按鈕區|法規內容|條文檢索)', '', s[i:j]).strip())

p = sorted(glob.glob(os.path.join(root, 'mof_dot', '*', 'dot_stt_overview.html')))[-1]; s = text_of(p)
i = s.find('從事買賣公司債及金融債券者'); j = s.find('點閱次數', i)
L.append('=' * 70); L.append('財政部賦稅署 投資臺灣＞證券交易稅'); L.append(f'原檔：{os.path.relpath(p, root)}  sha256={sha(p)}'); L.append(s[i:j].strip())

p = sorted(glob.glob(os.path.join(root, 'tpex_bond_info', '*', 'tpex_bond_baintro.html')))[-1]; s = text_of(p)
i = s.find('證券交易稅：'); j = s.find('手續費率', i)
L.append('=' * 70); L.append('櫃買中心 櫃檯買賣市場債券制度簡介（投資債券稅負＞證券交易稅）'); L.append(f'原檔：{os.path.relpath(p, root)}  sha256={sha(p)}'); L.append(s[i:j].strip())
open(out, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
print('\n'.join(L))
