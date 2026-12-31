#!/usr/bin/env python3
"""python3 -I -B patch_page.py <現行 index.html（d097964eab98）> <候選頁>
D-542：23.82% 旁邊緊鄰並列 20 種做法的中間值與範圍。四段文字由 governance/DECISIONS.md 的 D-542 ④ 擷取，限制由 agents/strict20_sens/PLAN.md 第六節擷取，不手打。
不改主要數字、不改資料集；原文找不到（或不只一處）就停，不寫檔。"""
import re, sys
from pathlib import Path
S = Path(__file__).resolve().parents[3]
row = [l for l in open(S / 'governance/DECISIONS.md', encoding='utf-8') if '| D-542 |' in l]
if len(row) != 1: sys.exit('停：決策列 D-542 不是剛好一列')
Q = re.findall('「([^」]+)」', row[0].split('④ 逐字文字：')[1].split('⑤')[0])
if len(Q) != 5 or not Q[0].startswith('同一套規則') or not Q[1].startswith('名單不變') or not Q[2].startswith('不買最賺') or not Q[3].startswith('名單與帳戶模擬') or Q[4] != '過去的模擬，不代表以後': sys.exit('停：D-542 ④ 的文字和預期不同')
sec = open(S / 'agents/strict20_sens/PLAN.md', encoding='utf-8').read().split('## 六、')[1].split('## 七')[0]
L = [x[2:] for x in sec.split('\n') if x.startswith('- ')]
if len(L) != 3: sys.exit('停：PLAN.md 第六節不是三點')
L1 = L[0]; L2 = L[1].replace('(1) 和 23.82% 並列，低的也照放，不換主要數字。', '20 種做法和 23.82% 並列，低的也照放，不換主要數字。').replace('(3) 的 5 筆', '「不買最賺的 5 筆」那 5 筆'); L3 = '資料限制：' + L[2].split('原文：')[1]
if L2 == L[1] or '(' in L2: sys.exit('停：PLAN.md 第六節第 2 點的寫法變了')
m = re.search(r'每年 ([\d.]+%～[\d.]+%)，中間值 ([\d.]+%)', Q[0]); RNG, MED = m.groups(); TRIO = f'20 種做法的中間值 {MED}、範圍 {RNG}'
MAIN = '<b class="n" data-draw="lr" data-source="longrun" data-field="現行策略" data-where="項目=整體20年_嚴格版" data-fmt="p2">—</b>'
CH = [
# 1 主要數字旁邊
('<div class="fact"><div class="k">策略：平均每年</div><div class="v">' + MAIN + '</div><div class="sub">100 萬 → 約 7,183 萬</div></div>', None,
 '<div class="fact"><div class="k">策略：平均每年</div><div class="v">' + MAIN + '</div><div class="sub">100 萬 → 約 7,183 萬</div></div>\n'
 f'        <div class="fact"><div class="k">策略：20 種做法的中間值</div><div class="v"><b class="n">{MED}</b></div><div class="sub">範圍 {RNG}</div></div>'),
('      <p class="warnbox"><b>這是歷史回測，不是實際帳戶，也不保證未來。</b>', None, f'''      <p class="note">{Q[0]}</p>
      <h3>換個做法，過去會差多少</h3>
      <ul class="risks">
        <li>{Q[1]}</li>
        <li>{Q[2]}</li>
      </ul>
      <p class="note"><b>{Q[4]}。</b>{L1}{L2}{L3}</p>
      <p class="note">{Q[3]}</p>
      <p class="warnbox"><b>這是歷史回測，不是實際帳戶，也不保證未來。</b>'''),
# 2 其他寫到 23.82% 的地方
('20 年回測每年由 23.82% 變成 24.72%，最深跌幅沒有改善，一樣是 51.69%。</b>', None, f'20 年回測每年由 23.82%（{TRIO}）變成 24.72%，最深跌幅沒有改善，一樣是 51.69%。</b>'),
('是同一個帳戶。這是歷史回測，不是實際帳戶。<b>贏 0050', None, f'是同一個帳戶：每年 23.82%，在 20 種做法裡偏高（中間值 {MED}、範圍 {RNG}；說明看「長期成績」）。這是歷史回測，不是實際帳戶。<b>贏 0050'),
# 3 舊的 20 種情況（另一個帳戶）換掉，免得頁面上有兩組範圍
('        <li><b>換不同本金、晚幾天出名單</b>（用的是 2006 年 1 月就開張的帳戶', '</li>\n', ''),
# 4 折疊區：已有 20 年版本的兩個近年數字拿掉，免得被拿來直接比
('；事後拿掉最賺的 5 筆交易（那幾檔只在當時持有的那段期間不准買，也不補別檔；其他時候照買）會降到 ', '；每月都準時', '；每月都準時'),
('        <li><b>2019 年起，每次都固定晚下單</b>（名單不變', '</li>\n', ''),
# 5 風險提示與出處指過去
('賣出和買進都要在換股隔天開盤做。</li>', None, '名單不變、只有買賣晚的，看上面「換個做法，過去會差多少」。賣出和買進都要在換股隔天開盤做。</li>'),
('；627 筆交易與 32 筆大贏家出自', None, '；20 種做法、買賣晚 1～2 天、不買最賺 5 筆出自 agents/strict20_sens/（獨立複核 agents/indep_verify/strict20/）；627 筆交易與 32 筆大贏家出自'),
]


def patch(s):
    for a, z, b in CH:
        if s.count(a) != 1: sys.exit(f'停：頁面裡找到 {s.count(a)} 處：{a[:60]}')
        i = s.index(a); j = i + len(a)
        if z is not None: j = s.index(z, j) + len(z)
        s = s[:i] + b + s[j:]
    return s


if __name__ == '__main__':
    if len(sys.argv) != 3: sys.exit(__doc__)
    s = patch(open(sys.argv[1], encoding='utf-8').read()); open(sys.argv[2], 'w', encoding='utf-8').write(s); print('改好', len(CH), '處')
