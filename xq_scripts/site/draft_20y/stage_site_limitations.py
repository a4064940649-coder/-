#!/usr/bin/env python3
"""D-318：依 agents/s_core/SITE_LIMITATIONS_DRAFT.md（v2，sha256 3ff2c314a17f…，commit b01f1fea）第四節第 1～6 列與第六節，
把增補文字寫進「暫存複本」，不改線上檔、不重產其他 site/data、不上線。每一處舊句或錨點都必須恰好出現 1 次才換，否則停。
用法：python3 -I -B stage_site_limitations.py <xq_scripts 目錄> <暫存資料夾>
暫存資料夾內照原相對路徑放：README.md、site/index.html、SURGE月營收驚奇_完整報告.html、SURGE月營收驚奇_完整報告_手機版.html、策略利潤圖.html、策略利潤圖_2008_2026.html、底倉衛星_操作說明.md
（site/data/longrun.json 由 patch_longrun_limit.py 另外產生）。並寫 DIFF.txt（unified diff）與 HASHES.txt。"""
import sys, os, difflib, hashlib
XQ, ST = sys.argv[1], sys.argv[2]
sha = lambda b: hashlib.sha256(b).hexdigest()

def once(s, old, new, where):
    n = s.count(old)
    if n != 1: sys.exit(f'停：{where} 舊句／錨點出現 {n} 次（要恰好 1 次）：{old[:60]}')
    return s.replace(old, new)

# ---------------- 文字（照草稿第一、二、六節）
SENT_OLD = '有 9 檔後來下市的股票沒有價格、約兩成下市公司缺營收；'
SENT_README = '有 9 檔後來下市的股票沒有價格；後來下市公司的月營收有缺漏（2013～2023 年缺九成以上，2024 年以後仍缺約六到八成），見下一段；'
SENT_DOCS = ('有 9 檔後來下市的股票沒有價格；後來下市公司的月營收有缺漏（2013～2023 年缺九成以上，2024 年以後仍缺約六到八成；'
             '偏誤方向與幅度未定，2011～2018 年的成績不能當作策略有效的證據，D-302 ②）；')
README_ADD = '''>
> **已知的資料缺漏（2026-12-24 增補，D-317 ①、D-318；不取代上一段）**：
> - ① 2013 年以前（主要成績含 2006～2007），除權息日個股報酬記 0。除權息造成的跌價沒有計為虧損，所以配息大致沒有漏掉；漏掉的是當日真實漲跌，另外也影響均線與漲幅訊號。過去檢查（REP-S154、除權息稽核）判為略偏保守、平均接近 0；淨方向與幅度未量化（D-318）。
> - ② 後來下市公司的月營收有缺漏，2011～2018 年最嚴重。下市原因有被收購、財務困難、換股續掛等，偏誤方向與幅度未定，所以 2011～2018 年的成績不能當作策略有效的證據（D-302 ②、D-305）。2019 年以後這類資料一樣缺，只是當時後來下市的公司較少：占股池約 1.3%，2011～2018 年約 7.9%（MON_SITE_LIMITATIONS.txt 二之 ②）。
> - ③ 2007～2014 年有 49 家公司在現行面板中有一段時間沒有價格，合計 19,024 個「股票×交易日」，回測選不到它們；影響方向與大小未量（D-309 ④）。
> - ④ 贏 0050 的幅度集中在 2019 年以後，見本表上方三段。2013～2018 年的 12.37% 用了事後設計的營收銜接算法，完全照現行凍結規則是 6.93%，輸給 0050 的 8.60%。2019 年以後正是規則被開發、反覆看過的期間（R2008 PREREG 〇節），所以這是過度擬合的跡象（LONG-S46：現行動能門檻在 2008～2018 年 45 種設定中排第 27，2019 年以後排第 1）。另一面：LONG-S72 發現 2019 年以後 300 次隨機挑股沒有一次追上 SURGE；2008～2018 年也贏隨機挑股，但只多 3.95 個百分點，未達 5 個百分點的門檻。
> - ⑤ 兩個研究正在準備，都還沒開始跑：R2008（已定版、未執行；只用 2008～2018 年重新挑規則，2019 年以後只當否證：就算通過也只能說沒被推翻）、S-SURV（草稿；把找得到的下市公司營收補回來重算，仍有幾十家補不到，只能估計一部分影響）。研究中心建議：這些問題釐清以前不要加大投入資金；就算結果好，也不代表可以加碼（D-291 ②）。這是建議，不是規則變更，資金由產品擁有者決定。
'''
LI_OLD = '<li>有 9 檔後來下市的股票沒有股價，約兩成下市公司缺營收資料；2014 年以前除權息當天的漲跌記為 0。</li>'
LI_NEW = '<li>有 9 檔後來下市的股票沒有股價，後來下市公司的營收也有缺漏（見下一小節）；2014 年以前除權息當天的漲跌記為 0。</li>'
# 第 4、5 點與建議（放在 longrun 區塊 class="warnbox" 那一段之後；不加編號）
AFTER_WARN = '''
      <ul class="risks">
        <li><b>贏 0050 的部分，幾乎都集中在 2019 年以後。</b>
          <ul>
            <li>2008～2012 年：策略每年 2.55%，0050 1.58%。</li>
            <li>2013～2018 年：策略每年 12.37%，0050 8.60%。但這一段用了事後設計的營收銜接算法；<b>完全照現行規則是 6.93%，輸給 0050 的 8.60%。</b></li>
            <li>2019 年以後：策略每年 49.52%，0050 28.82%。</li>
            <li>2019 年以後，正是這套規則被開發、反覆看過的期間。只在這段大贏，是<b>過度擬合的跡象</b>：成績可能有一部分是挑規則挑出來的，不一定能延續。</li>
            <li>也要看另一面：2019 年以後，用隨機方式挑股票試了 300 次，沒有一次追上這個策略；2008～2018 年也贏隨機挑股，只是差距小。</li>
          </ul>
        </li>
        <li><b>研究中心正在準備兩個研究來釐清，兩個都還沒開始跑：</b>
          <ul>
            <li>一個是假裝站在 2018 年底，只用 2008～2018 年的資料重新挑規則，再看 2019 年以後的成績。2019 年以後的行情已經被研究過很多次，所以就算通過，也只能說沒有被推翻，不能算證實。</li>
            <li>另一個是把找得到的下市公司營收補回來重算；還有幾十家補不到，所以只能估計其中一部分的影響。</li>
          </ul>
        </li>
      </ul>
      <p class="note"><b>研究中心的建議：在這些問題（包括下面列的資料缺漏）釐清以前，不要加大投入這個策略的資金。</b>就算兩個研究的結果都不錯，也不代表可以加碼。這是建議，不是規則變更，錢怎麼放由你決定。</p>'''
# 第 1～3 點（放在「2006 ～ 2014 的資料比較舊，可信度有保留」小節的 </ul> 之後、逐年報酬 <details> 之前）
NEW_SECTION = '''
      <h3>回測資料還有幾個已知的缺漏</h3>
      <ul class="risks">
        <li><b>2013 年以前，除權息當天個股的漲跌沒有算進去，當天報酬記為 0。</b>
          <ul>
            <li>股價因除權息往下調的部分沒有被當成虧損，所以配息大致沒有漏掉；漏掉的是那一天真正的漲跌。</li>
            <li>這也會影響均線和「近 20 日漲幅」的計算，可能改變選到哪些股票。</li>
            <li>過去的檢查認為平均影響接近 0、略偏保守；對整體成績影響多大、往哪個方向，沒有精確算過。2006～2007 年也是同樣的算法。</li>
          </ul>
        </li>
        <li><b>後來下市的公司，月營收資料缺很多，2011～2018 年最嚴重。</b>
          <ul>
            <li>下市的原因不只一種：有被收購的，也有財務出問題的，還有換成新公司股票繼續掛牌的。所以這會讓回測偏好看還是偏難看，目前<b>還不知道</b>。</li>
            <li>因此 2011～2018 年的成績不能拿來證明策略有效。</li>
            <li>2019 年以後這類資料一樣缺，只是當時後來下市的公司比較少，影響範圍較小。</li>
          </ul>
        </li>
        <li><b>2007～2014 年，有 49 家公司有一段時間在回測資料裡沒有股價，回測選不到它們。</b>這 49 家多半是那幾年從上櫃轉上市的公司，影響多大還沒有算過。</li>
      </ul>'''

def stage(rel, fn):
    src = os.path.join(XQ, rel); old = open(src, encoding='utf-8').read()
    new = fn(old)
    dst = os.path.join(ST, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
    if os.path.exists(dst): sys.exit(f'停：{dst} 已存在')
    open(dst, 'w', encoding='utf-8').write(new)
    d = ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), 'a/' + rel, 'b/' + rel, n=0))
    return rel, sha(old.encode()), sha(new.encode()), d

def f_readme(s):
    s = once(s, SENT_OLD, SENT_README, 'README.md')
    lines = s.split('\n'); idx = [i for i, l in enumerate(lines) if l.startswith('> **資料限制（2006～2014）**')]
    if len(idx) != 1: sys.exit('停：README 資料限制段落不是恰好 1 行')
    lines.insert(idx[0] + 1, README_ADD.rstrip('\n'))
    return '\n'.join(lines)

def f_index(s):
    s = once(s, LI_OLD, LI_NEW, 'index.html li')
    a = s.index('<section class="card" id="longrun">'); b = s.index('</section>', a)
    blk = s[a:b]
    w = '<p class="warnbox">'
    if blk.count(w) != 1: sys.exit(f'停：longrun 區塊內 class 恰為 warnbox 的段落有 {blk.count(w)} 個')
    i = blk.index(w); j = blk.index('</p>', i) + len('</p>')
    blk = blk[:j] + AFTER_WARN + blk[j:]
    h = '<h3>2006 ～ 2014 的資料比較舊，可信度有保留</h3>'
    if blk.count(h) != 1: sys.exit('停：舊小節標題不是恰好 1 次')
    k = blk.index('</ul>', blk.index(h)) + len('</ul>')
    if not blk[k:].lstrip().startswith('<details>'): sys.exit('停：舊小節 </ul> 之後不是 <details>')
    blk = blk[:k] + NEW_SECTION + blk[k:]
    return s[:a] + blk + s[b:]

out = [stage('README.md', f_readme), stage('site/index.html', f_index)]
for rel in ('SURGE月營收驚奇_完整報告.html', 'SURGE月營收驚奇_完整報告_手機版.html', '策略利潤圖.html', '策略利潤圖_2008_2026.html', '底倉衛星_操作說明.md'):
    out.append(stage(rel, lambda s, rel=rel: once(s, SENT_OLD, SENT_DOCS, rel)))
with open(os.path.join(ST, 'DIFF.txt'), 'w', encoding='utf-8') as f:
    for _, _, _, d in out: f.write(d)
with open(os.path.join(ST, 'HASHES.txt'), 'w', encoding='utf-8') as f:
    f.write('檔案\t線上原檔 sha256\t暫存新檔 sha256\n')
    for rel, a, b, _ in out: f.write(f'{rel}\t{a}\t{b}\n')
for rel, a, b, _ in out: print(rel, a[:12], '→', b[:12])
