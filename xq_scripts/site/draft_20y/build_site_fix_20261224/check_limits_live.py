#!/usr/bin/env python3
"""P2（D-318；agents/s_core/SITE_LIMITATIONS_DRAFT.md 第五節）：核對網站頁面與 longrun.json 的「回測資料限制」增補。只讀，不改任何檔。
用法：python3 -I -B check_limits_live.py [index.html] [longrun.json]（預設 xq_scripts/site/index.html、xq_scripts/site/data/longrun.json）
結束碼：全部通過 0，有任何不通過 1。"""
import sys, os, re, json
H = os.path.dirname(os.path.abspath(__file__))
IDX = sys.argv[1] if len(sys.argv) > 1 else os.path.join(H, '..', 'index.html')
LRJ = sys.argv[2] if len(sys.argv) > 2 else os.path.join(H, '..', 'data', 'longrun.json')
norm = lambda s: re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', s)).strip()
flat = lambda s: re.sub(r'\s+', '', s)        # 比對時連空白一起去掉（標籤拆開的句子才接得起來）
html = open(IDX, encoding='utf-8').read()
lr = json.load(open(LRJ, encoding='utf-8'))
res = []
def chk(name, ok, note=''):
    res.append((name, bool(ok), note))

# 定位：longrun 區塊；該區塊內 class 恰好等於 warnbox 的段落
m = re.search(r'<section class="card" id="longrun">(.*?)</section>', html, re.S)
chk('找到 id="longrun" 區塊', m)
blk = m.group(1) if m else ''
warns = [w for w in re.finditer(r'<p class="warnbox">', blk)]
chk('longrun 區塊內 class 恰為 warnbox 的段落恰好 1 個', len(warns) == 1, f'{len(warns)} 個')
wend = blk.index('</p>', warns[0].start()) if warns else 0
T = flat(norm(blk)); T_after = flat(norm(blk[wend:]))

NEW_1_3 = ['回測資料還有幾個已知的缺漏',
 '2013 年以前，除權息當天個股的漲跌沒有算進去，當天報酬記為 0。',
 '股價因除權息往下調的部分沒有被當成虧損，所以配息大致沒有漏掉；漏掉的是那一天真正的漲跌。',
 '這也會影響均線和「近 20 日漲幅」的計算，可能改變選到哪些股票。',
 '過去的檢查認為平均影響接近 0、略偏保守；對整體成績影響多大、往哪個方向，沒有精確算過。2006～2007 年也是同樣的算法。',
 '後來下市的公司，月營收資料缺很多，2011～2018 年最嚴重。',
 '下市的原因不只一種：有被收購的，也有財務出問題的，還有換成新公司股票繼續掛牌的。所以這會讓回測偏好看還是偏難看，目前還不知道。',
 '因此 2011～2018 年的成績不能拿來證明策略有效。',
 '2019 年以後這類資料一樣缺，只是當時後來下市的公司比較少，影響範圍較小。',
 '2007～2014 年，有 49 家公司有一段時間在回測資料裡沒有股價，回測選不到它們。這 49 家多半是那幾年從上櫃轉上市的公司，影響多大還沒有算過。']
NEW_4_5 = ['贏 0050 的部分，幾乎都集中在 2019 年以後。',
 '2008～2012 年：策略每年 2.55%，0050 1.58%。',
 '2013～2018 年：策略每年 12.37%，0050 8.60%。但這一段用了事後設計的營收銜接算法；完全照現行規則是 6.93%，輸給 0050 的 8.60%。',
 '2019 年以後：策略每年 49.52%，0050 28.82%。',
 '2019 年以後，正是這套規則被開發、反覆看過的期間。只在這段大贏，是過度擬合的跡象：成績可能有一部分是挑規則挑出來的，不一定能延續。',
 '也要看另一面：2019 年以後，用隨機方式挑股票試了 300 次，沒有一次追上這個策略；2008～2018 年也贏隨機挑股，只是差距小。',
 '研究中心正在做兩個研究來釐清（2026-12-24 的狀態：兩個都還沒有成績）：',
 '一個是假裝站在 2018 年底，只用 2008～2018 年的資料重新挑規則，再看 2019 年以後的成績。2019 年以後的行情已經被研究過很多次，所以就算通過，也只能說沒有被推翻，不能算證實。',
 '另一個是把找得到的下市公司營收補回來重算；還有幾十家補不到，所以只能估計其中一部分的影響。',
 '研究中心的建議：在這些問題（包括下面列的資料缺漏）釐清以前，不要加大投入這個策略的資金。就算兩個研究的結果都不錯，也不代表可以加碼。這是建議，不是規則變更，錢怎麼放由你決定。']
for s_ in NEW_1_3:
    chk('新句出現在 longrun 區塊：' + s_[:24], flat(s_) in T)
for s_ in NEW_4_5:
    chk('第 4、5 點／建議句在 warnbox 之後：' + s_[:24], flat(s_) in T_after)
OLD = ['檢查過，沒有發現偷看未來資料的問題。', '但 2015 年以前的股價只有一個來源，沒有第二份可以對；0050 的含息報酬用的是非官方資料。',
       '有 9 檔後來下市的股票沒有股價', '2014 年以前除權息當天的漲跌記為 0。', '2006 ～ 2007 交易很少']
for s_ in OLD:
    chk('D-152 ④ 舊揭露仍在：' + s_[:24], flat(s_) in T)
rows = {r['項目']: r for r in lr['rows']}
want = [('2008～2012', '現行策略', 2.55), ('2008～2012', '0050', 1.58), ('2013～2018', '現行策略', 12.37), ('2013～2018', '凍結規則版', 6.93),
        ('2013～2018', '0050', 8.60), ('2019～2026', '現行策略', 49.52), ('2019～2026', '0050', 28.82)]
for k, f, v in want:
    got = rows.get(k, {}).get(f)
    chk(f'longrun.json {k} {f} ＝ {v}', got is not None and abs(got - v) < 1e-9, f'json={got}')
    chk(f'頁面文字含 {v:.2f}%', flat(f'{v:.2f}%') in T_after)
BAN = ['沒有算到配息', '沒算配息', '被低估', '低估', '被高價收購', '高價', '偏樂觀', '偏悲觀', '事前已知', '約兩成下市公司缺營收']
P = flat(norm(html))
for w in BAN:
    chk('全頁不出現：' + w, w not in P, f'{P.count(w)} 次')
ADD = ('【2026-12-24 增補，D-318】① 2013 年以前除權息日個股報酬記 0：除權息造成的跌價沒有計為虧損，所以配息大致沒有漏掉；漏掉的是當日真實漲跌，'
       '也影響均線與漲幅訊號；過去檢查判為略偏保守、平均接近 0，淨方向與幅度未量化。② 後來下市公司的月營收，2013～2023 年缺九成以上，2024 年以後仍缺約六到八成；'
       '偏誤方向與幅度未定，2011～2018 年的成績不能當作策略有效的證據（D-302 ②）。③ 2007～2014 年有 49 家公司一段時間沒有價格，合計 19,024 個「股票×交易日」，影響未量（D-309 ④）。')
lim = [x for x in lr['meta'] if x.get('label') == '資料限制（2006～2014）']
chk('longrun.json「資料限制（2006～2014）」恰 1 條', len(lim) == 1)
v = lim[0]['value'] if lim else ''
chk('該條含 P1 增補段全文', ADD in v)
chk('該條不含「約兩成下市公司缺營收」', '約兩成下市公司缺營收' not in v)
w = max(len(n) for n, _, _ in res)
for n, ok, note in res:
    print(('通過' if ok else '不通過') + '　' + n + ('　' + note if note and not ok else ''))
bad = sum(not ok for _, ok, _ in res)
print(f'合計 {len(res)} 項，不通過 {bad} 項'); sys.exit(1 if bad else 0)
