#!/usr/bin/env python3
"""第 367 行止血加註的修改稿產生器（資料組，2026-12-25）。只讀原頁、寫到指定的新檔；不改線上頁面。
用法：python3 -I -B apply_stopgap.py <原 HTML> <輸出 HTML（必須不存在）>
只接受下列已知版本（sha256），否則拒跑；原句必須恰好出現一次。"""
import sys, hashlib, os
KNOWN = {'ca7f7ebee6fa': 'xq_scripts/SURGE月營收驚奇_完整報告.html 與 site/draft_20y/limits_20261224 版',
         '00e8af948e8a': 'xq_scripts/draft_report_20y 草稿版'}
OLD = '<div class="caveat"><b>2. 多重測試校正後不顯著（前後試過約 4,040 次）</b><br>'
NOTE = ('<span style="color:#b00"><b>【2026-12-25 註】</b>此處試驗次數與 DSR 為 2026-12 上旬的舊值；'
        '目前正式 6,818、上限 15,419（已知下界），DSR 更低，見研究總結。</span><br>')
src, out = sys.argv[1], sys.argv[2]
if os.path.exists(out): sys.exit('輸出已存在，拒跑：' + out)
b = open(src, 'rb').read(); h = hashlib.sha256(b).hexdigest()
if h[:12] not in KNOWN: sys.exit('原頁版本不是已知版本（%s），拒跑' % h[:12])
s = b.decode('utf-8')
if s.count(OLD) != 1: sys.exit('原句出現 %d 次，拒跑' % s.count(OLD))
t = s.replace(OLD, OLD + NOTE).encode('utf-8')
open(out, 'wb').write(t)
print('原 %s → 新 %s（%s）' % (h[:12], hashlib.sha256(t).hexdigest()[:12], KNOWN[h[:12]]))
