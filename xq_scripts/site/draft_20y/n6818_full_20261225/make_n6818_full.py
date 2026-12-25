#!/usr/bin/env python3
"""SURGE 完整報告：試驗次數與 DSR 一次改完的修改稿產生器（資料組，2026-12-25；依總監裁定與 agents/mon_gov07c/MON_ROUND3_RECHECK.txt 第四節）。
只讀原頁、寫到指定的新資料夾（必須不存在）；不改線上頁面與 site/index.html。
DSR 數字取自稽核部照原頁公式重算的結果（agents/mon_gov07c/mon_report_dsr_recalc.py）：
  本策略 N=6,818 81.02%（E[max] 3.641、z 0.879）、N=15,419 75.06%（3.845、0.676）；表內一位小數 81.0%／75.1%；
  0050 36.8%／29.4%；策略−0050 19.3%／14.2%。判定都未到 95%，頁面判定不變。
用法：python3 -I -B make_n6818_full.py <輸出資料夾>
每份原頁必須是已知版本、每個替換的原字串必須恰好出現一次，否則整批拒跑。"""
import sys, os, hashlib
SRC = {  # 路徑: 已知 sha256 前 12 碼
    'xq_scripts/SURGE月營收驚奇_完整報告.html': 'ca7f7ebee6fa',
    'xq_scripts/draft_report_20y/SURGE月營收驚奇_完整報告_draft.html': '00e8af948e8a',
    'xq_scripts/site/draft_20y/limits_20261224/SURGE月營收驚奇_完整報告.html': 'ca7f7ebee6fa',
    'xq_scripts/SURGE月營收驚奇_完整報告_手機版.html': 'ad8e8b28617a',
    'xq_scripts/draft_report_20y/SURGE月營收驚奇_完整報告_手機版_draft.html': 'ebb23c279872',
    'xq_scripts/site/draft_20y/limits_20261224/SURGE月營收驚奇_完整報告_手機版.html': 'ad8e8b28617a',
}
AT = '（2026-12-25，都是至少這麼多）'
REP = [
    ('R1 14 項表格', '我們實際 N=4,040：84%',
     '我們實際 N＝6,818（正式）：81%；連各種變化版本 N＝15,419：75%' + AT),
    ('R2 第 14 項說明', '另加一列我們實際的試驗次數（約 4,040 次，研究紀錄總表累計），見 3.3。',
     '另加兩列我們實際的試驗次數（正式 6,818 次；連各種變化版本也算進去 15,419 次；研究紀錄總表' + AT + '），見 3.3。'),
    ('R3 警示標題', '（前後試過約 4,040 次）', '（正式試過 6,818 次，連各種變化版本 15,419 次，都是至少這麼多）'),
    ('R4 警示內文', 'N＝4,040 時機率 84.47%（z＝1.014）、N＝4500 時 83.78%，都沒有達到 95% 的門檻。',
     'N＝6,818 時機率 81.02%（z＝0.879）、連變化版本 N＝15,419 時 75.06%（z＝0.676），規格列 N＝4500 時 83.78%，都沒有達到 95% 的門檻。'),
    ('R5 口徑說明（新增）', 'S46：進場參數有被挑過的跡象）。</div>',
     'S46：進場參數有被挑過的跡象）。<br>口徑說明：這裡的公式假設各次嘗試之間差異很小，是比較寬鬆的算法。中心正式紀錄用較嚴的假設（年化變異 0.25），同一規則 2008 年起的結果低於 1%。兩種算法都沒過 95%。</div>'),
    ('R6 對照表表頭', '<th>DSR N=4,040</th></tr>', '<th>DSR N=6,818</th><th>DSR N=15,419</th></tr>'),
    ('R7 對照表 本策略', '<td>97.1%</td><td>84.5%</td></tr>', '<td>97.1%</td><td>81.0%</td><td>75.1%</td></tr>'),
    ('R8 對照表 0050', '<td>75.6%</td><td>42.0%</td></tr>', '<td>75.6%</td><td>36.8%</td><td>29.4%</td></tr>'),
    ('R9 對照表 超額', '<td><b>56.3%</b></td><td><b>23.2%</b></td></tr>', '<td><b>56.3%</b></td><td><b>19.3%</b></td><td><b>14.2%</b></td></tr>'),
    ('R10 對照表說明', '但扣掉約 4,040 次試驗後 DSR 只有 23%', '但扣掉 6,818 次試驗後 DSR 只有 19%（連變化版本 15,419 次：14%）'),
    ('R11 3.3 DSR 表',
     '<tr style="background:#fffbf0;"><td>N = 4,040（改編加列：我們實際試驗次數，約）</td><td>3.505</td><td>1.014</td><td>84.47%</td><td>可疑</td></tr><tr><td>N = 4,500</td><td>3.534</td><td>0.986</td><td>83.78%</td><td>可疑</td></tr>',
     '<tr><td>N = 4,500</td><td>3.534</td><td>0.986</td><td>83.78%</td><td>可疑</td></tr>'
     '<tr style="background:#fffbf0;"><td>N = 6,818（改編加列：正式試驗次數，至少，2026-12-25）</td><td>3.641</td><td>0.879</td><td>81.02%</td><td>可疑</td></tr>'
     '<tr style="background:#fffbf0;"><td>N = 15,419（改編加列：連各種變化版本，至少，2026-12-25）</td><td>3.845</td><td>0.676</td><td>75.06%</td><td>可疑</td></tr>'),
    ('R12 判定說明', '但我們實際試了約 4,040 次，那一列是 84.5%，不到 95%',
     '但我們正式試了 6,818 次（連各種變化版本 15,419 次，都是至少這麼多），那兩列是 81.0%、75.1%，都不到 95%'),
    ('R13 總結', '前後試過約 4,040 種組合，DSR 在 N＝4,040 時 84.5%，未達 95%。',
     '正式試過 6,818 種組合（連各種變化版本 15,419 種' + AT + '），DSR 在 N＝6,818 時 81.0%、N＝15,419 時 75.1%，未達 95%。'),
]
ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', '..', '..'))
out = sys.argv[1]
if os.path.exists(out): sys.exit('輸出資料夾已存在，拒跑：' + out)
res = []
for rel, sha in SRC.items():
    b = open(os.path.join(ROOT, rel), 'rb').read(); h = hashlib.sha256(b).hexdigest()
    if h[:12] != sha: sys.exit('%s 版本不符（%s，預期 %s），整批拒跑' % (rel, h[:12], sha))
    s = b.decode('utf-8')
    for name, old, new in REP:
        if s.count(old) != 1: sys.exit('%s：%s 的原字串出現 %d 次，整批拒跑' % (rel, name, s.count(old)))
        s = s.replace(old, new)
    if '4,040' in s: sys.exit('%s：改完仍有「4,040」，整批拒跑' % rel)
    res.append((rel, h, s.encode('utf-8')))
os.makedirs(out)
for rel, h, t in res:
    p = os.path.join(out, rel.replace('/', '__')); open(p, 'wb').write(t)
    print('%s\t%s\t%s\t%+d' % (rel, h[:12], hashlib.sha256(t).hexdigest()[:12], len(t) - len(open(os.path.join(ROOT, rel), 'rb').read())))
