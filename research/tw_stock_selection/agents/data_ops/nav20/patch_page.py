#!/usr/bin/env python3
"""把網站回測圖表與文字改成 2006～2026 的 20 年口徑。只讀輸入的 index.html，寫到另一個檔；任何一處原文找不到（或不只一處）就停，不寫檔。
python3 -I -B patch_page.py <現行 index.html> <輸出檔> [1|12]
1＝第一批（回測圖、回撤圖、逐年表；要先上傳資料集 nav20）；12＝第一批加第二批（風險提示與其他文字，預設）。"""
import sys
N = lambda src, f, item, draw='rk', fmt='': f'<b class="n" data-draw="{draw}" data-source="{src}" data-field="{f}" data-where="項目={item}"{fmt}>—</b>'
R = lambda item: N('risk', '數值', item)
L = lambda f, item, fmt='p2': N('longrun', f, item, 'lr', f' data-fmt="{fmt}"')
A = lambda draw, f: f'<b class="n" data-draw="{draw}" data-source="worst_year" data-field="{f}" data-row="0">—</b>'

B1 = [  # （開頭, 結尾, 新內容）：把從「開頭」到「結尾」（含）整段換掉；結尾 None＝只換開頭那一段字
('      <details>\n        <summary>逐年報酬（21 個年度，點開）</summary>', '      </details>\n', '      <p class="note">21 個年度的逐年報酬在下面「逐年報酬」。</p>\n'),
('    <h2>近年回測圖（2015-07 起）：100 萬會變多少</h2>', '回測不保證未來。</p>\n  </section>\n', '''    <h2>20 年回測圖（2006-10 起）：100 萬會變多少</h2>
    <p class="note">帳戶在 2006-10-20 開張，算到 2026-10-22，和上面「長期成績」的主要數字是同一個帳戶。這是歷史回測，不是實際帳戶。<b>贏 0050 的部分，幾乎都來自 2019 年以後</b>；2013～2018 年用了事後設計的營收銜接算法，完全照現行規則算會比較低。這份回測沒有通過嚴格檢定，不能證明贏 0050 不是運氣。</p>
    <div class="legend">
      <span><i class="sw" data-draw="sw0"></i>現行策略（研究中心版）</span>
      <span><i class="sw" data-draw="sw2"></i>0050（含息）</span>
    </div>
    <div class="chartbox" data-draw="nav20" data-source="nav20"></div>
    <h2 class="sub">回撤：從最高點跌了多少</h2>
    <div class="chartbox small" data-draw="dd20" data-source="nav20"></div>
    <p class="note">上圖是對數縱軸。每週畫一點，另外加上最大回撤的高點、低點和收復那一天，所以圖上最深的地方就是日資料的最大回撤。嚴成本：手續費 2.8 折、證交稅、每邊半個跳動點＋0.3% 滑價；只上市、排除創新板。單一條回測路徑。回測不保證未來。</p>
    <p class="note"><b>資料限制：</b>2015 年以前的股價只有一個來源，沒有第二份可以對；0050 的含息報酬用的是非官方資料。其他限制看上面「長期成績」。XQ 版（用看盤軟體 XQ 的固定門檻腳本跑的版本）只有 2015-07 以後才有，所以這張圖不畫。</p>
  </section>
'''),
('    <h2>逐年報酬（近年回測，2015-07 起）</h2>', '（點開「逐年報酬」）。</p>\n', '''    <h2>逐年報酬（20 年回測，2006-10 起）</h2>
    <div class="tw">
      <table data-source="longrun" data-row-key="項目">
        <thead><tr><th class="l" data-field="項目">年</th><th data-field="現行策略">現行策略</th><th data-field="0050">0050</th><th class="l" data-field="贏0050">贏 0050</th></tr></thead>
        <tbody data-draw="lr-yr"></tbody>
      </table>
    </div>
    <p class="note">2006 年從 10 月 20 日起算；2026 年到 10 月 22 日。這是嚴格算法（帳戶 2006-10-20 開張），和上面的圖、「長期成績」的主要數字是同一個帳戶：21 個年度裡 16 年贏 0050，輸的是 2006、2012、2014、2016、2019（灰字）。2006 年只有兩個多月，帳戶到 11 月 14 日才第一次買股，之前全放 0050，小輸 0.36 個百分點；另一種算法（帳戶 2006 年 1 月就開張）這一年是贏的，其餘 20 年兩種算法勝負相同。完全照現行規則、從 2006-10-20 開張的逐年數字沒有算過（資料不足），所以沒有列。</p>
    <details id="xq-box">
      <summary>XQ 版比較（只有 2015-07 以後的資料，點開）</summary>
      <p class="note">XQ 版沒有更早的資料，只能這樣比。這段剛好是策略表現最好的年代，不能代表長期；和上面 20 年的圖、表不是同一個帳戶，同一年的數字會差一點。</p>
      <div class="legend">
        <span><i class="sw" data-draw="sw0"></i>現行策略（研究中心版）</span>
        <span><i class="sw" data-draw="sw1"></i>XQ 版（用看盤軟體 XQ 的固定門檻腳本跑的版本）</span>
        <span><i class="sw" data-draw="sw2"></i>0050（含息）</span>
      </div>
      <div class="chartbox" data-draw="nav" data-source="nav"></div>
      <div class="tw">
        <table data-source="yearly" data-row-key="年">
          <thead><tr><th class="l" data-field="年">年</th><th data-field="現行策略">現行策略</th><th data-field="XQ版">XQ 版</th><th data-field="0050">0050</th></tr></thead>
          <tbody data-draw="yearly"></tbody>
        </table>
      </div>
      <p class="note">2015 年從 7 月起（還沒有訊號，資金全在 0050）；2026 年到 10 月 22 日。</p>
    </details>
'''),
("    ['項目', 'l'], ['現行策略', '', pctM], ['凍結規則版', '', pctM], ['0050', '', pctM], ['贏0050', 'l', txt]] },", None, "    ['項目', 'l'], ['現行策略', '', pctM], ['0050', '', pctM], ['贏0050', 'l', txt]] },"),
# 圖：同一支畫法給 nav20（兩條線）與 nav（三條線，折疊區）用
("  dash.draw('nav', (box) => {\n    const s = dash.data('nav');", None, "  const navChart = (id, keys, ci, aria) => (box) => {\n    const s = dash.data(id);"),
("    const keys = ['現行策略', 'XQ版', '0050'];\n    const rows = s.data.map((r) => ({ t: P(r['日期']), v: keys.map((k) => +r[k]) }));", None, "    const rows = s.data.map((r) => ({ t: P(r['日期']), v: keys.map((k) => +r[k]) }));"),
("domain([7e5, d3.max(rows, (r) => d3.max(r.v)) * 1.1])", None, "domain([Math.min(7e5, d3.min(rows, (r) => d3.min(r.v)) * 0.95), d3.max(rows, (r) => d3.max(r.v)) * 1.1])"),
(".attr('aria-label', '現行策略、XQ 版與 0050 的 100 萬回測資產成長曲線（2015-07 起，對數縱軸）');", None, ".attr('aria-label', aria);"),
(".style('stroke', dash.colors[i])\n        .attr('d', d3.line().x((r) => x(r.t)).y((r) => y(r.v[i])));\n    });\n    const last", None, ".style('stroke', dash.colors[ci[i]])\n        .attr('d', d3.line().x((r) => x(r.t)).y((r) => y(r.v[i])));\n    });\n    const last"),
("sw.style.background = dash.colors[i];", None, "sw.style.background = dash.colors[ci[i]];"),
("      .on('pointerleave', () => { hl.attr('opacity', 0); tip.hidden = true; });\n  });\n\n  function lineChart(", None, """      .on('pointerleave', () => { hl.attr('opacity', 0); tip.hidden = true; });
  };
  dash.draw('nav20', navChart('nav20', ['現行策略', '0050'], [0, 2], '現行策略與 0050 的 100 萬回測資產成長曲線（2006-10 起，對數縱軸）'));
  const navXq = navChart('nav', ['現行策略', 'XQ版', '0050'], [0, 1, 2], '現行策略、XQ 版與 0050 的 100 萬回測資產成長曲線（2015-07 起，對數縱軸）');
  dash.draw('nav', navXq);
  // 折疊時量不到寬度，點開再畫一次
  document.querySelectorAll('.mx #xq-box').forEach((d) => d.addEventListener('toggle', () => { if (d.open) d.querySelectorAll('[data-draw="nav"]').forEach(navXq); }));

  function lineChart("""),
("  dash.draw('dd', (box) => {\n    const s = dash.data('nav');", None, "  dash.draw('dd20', (box) => {\n    const s = dash.data('nav20');"),
("    const keys = ['現行策略', 'XQ版', '0050']; const pk = [0, 0, 0];", None, "    const keys = ['現行策略', '0050']; const pk = [0, 0];"),
("mr: 16, hi: 0, tf: '%Y', aria: '現行策略、XQ 版與 0050 的回測回撤曲線（週資料，%）'", None, "mr: 16, hi: 0, tf: '%Y', ci: [0, 2], aria: '現行策略與 0050 的回測回撤曲線（2006-10 起，%）'"),
]

B2 = [
('<p class="note"><b>附註（不是主要成績）：</b>只看 2019 年起，回測每年是', '以上面的 20 年數字為準。</p>\n', '<p class="note">只有 2015-07 或 2019 年以後才有的數字，都收在下面「風險提示」最後的折疊區，不當主要成績。</p>\n'),
('2019～2026 這一段和附註的「2019 年起」不是同一個帳戶算的，數字會差一點。', None, '2019～2026 這一段和「風險提示」折疊區的 2019 年起數字不是同一個帳戶算的，會差一點。'),
('扣除實盤損耗後年化約 20%（0050 約 14.5%），最大回撤約 −50%。近幾年', None, '扣除實盤損耗後年化約 20%（0050 約 14.5%），最大回撤約 −51%。這項損耗只從 2008 年起算過。近幾年'),
('，一樣是腰斬。只看近年（2015-07 起）最深是', '不要當成最壞情況。</li>', '，一樣是腰斬。</li>'),
('）。近年（2016 年起）最差是', '的時間是落後的。</li>', f"）。也會整年輸 0050：21 個年度裡輸 5 年，輸最多的是 2012 年，策略 {L('現行策略', '2012')}、0050 {L('0050', '2012')}。</li>"),
('<li><b>報酬集中在少數大贏家</b>：', '不要自己加條件，可能剛好篩掉下一個大贏家。</li>', '<li><b>報酬集中在少數大贏家</b>（2008～2026，627 筆交易）：只有 47.8% 的交易賺錢；報酬率最高的 32 筆就占了選股損益的七成。不要自己加條件，可能剛好篩掉下一個大贏家。</li>'),
('<li><b>晚下單的代價</b>：', '賣出和買進都要在換股隔天開盤做。</li>', '<li><b>晚下單的代價</b>（2008～2026）：有時晚 0～4 天下單，每年少約 1.25 個百分點。傷害幾乎都在 2019 年以後，那段每年少約 3.4 個百分點；2008～2018 年幾乎沒差。賣出和買進都要在換股隔天開盤做。</li>'),
('    <p class="note">20 年的最大回撤與 2008 年的數字出自上面「長期成績」（2008 年那一格取自逐年表，和主要成績同樣是嚴格算法）。</p>\n    <p class="note"><b>附註（只看 2019 年起，不是主要成績）：</b>', '長期請看上面「長期成績」。</p>\n', f'''    <p class="note">20 年的最大回撤與 2008、2012 年的數字出自上面「長期成績」與下面「逐年報酬」，都是嚴格算法。</p>
    <details>
      <summary>只有近年才有的數字（不是主要成績，點開）</summary>
      <p class="note">下面這些還沒有算過 20 年版本。近年是這個策略最順的一段，不能代表長期。</p>
      <ul class="risks" data-source="risk">
        <li><b>2019 年起的回測</b>：每年 {R('年化_全部')}；完全不買最賺的 5 檔會降到 {R('年化_不買最賺5檔')}；每月都準時開盤下單可預期每年約 {R('準時可預期')}，有時晚 0～4 天約 {R('有時晚可預期')}。</li>
        <li><b>2019 年起，每次都固定晚下單</b>：晚 1 天每年少約 {R('晚1天少')}，晚 2 天少約 {R('晚2天少')}、最大回撤變 {R('晚2天回撤')}。</li>
        <li><b>2015-07 起的最大回撤</b>：{R('回撤_單一路徑')}（2024-07 到 2025-04 關稅衝擊），0050 是 {R('0050_回撤')}；換 20 個起始日的中位數 {R('回撤_20條中位數')}，差的時候 {R('回撤_壞的時候')}。比 20 年的淺，不要當成最壞情況。</li>
        <li><b>2015-07 起，落後 0050 的情形</b>：2025 年滾動 12 個月最多落後 {R('落後0050最多')}，約 {R('落後時間比例')} 的時間是落後的。2016 年起最差的年份是 {A('worst-year', '年')} 年，策略 {A('worst-ret', '現行策略')}、0050 {A('worst-etf', '0050')}。</li>
        <li><b>2015-07 起的逐筆交易</b>：最賺 5 筆占已平倉損益 {R('最賺5筆占比')}；{R('勝率')} 的交易賺錢，賺的平均 {R('賺的平均')}，賠的平均 {R('賠的平均')}。</li>
      </ul>
    </details>
'''),
('與 long_base_v3/（2008 起連續帳戶，最大回撤發生在 2008 年）。其餘出處：', None, '與 long_base_v3/（2008 起連續帳戶，最大回撤發生在 2008 年）；627 筆交易與 32 筆大贏家出自 xq_scripts/README.md 第 32.1 節。折疊區的出處：'),
('最差年份由逐年報酬算出。回測不保證未來。', None, '回測不保證未來。'),
('都是歷史回測，不保證未來；這不是投資建議。</p>', None, '都是 2008～2026 年的歷史回測（條文裡寫 2016 年後的除外），用較早的版本算，沒有用最新版重算；不保證未來，這不是投資建議。</p>'),
('（回測 11 年沒發生過）', None, '（2015-07 起的回測沒發生過，更早沒查過）'),
]


def patch(s, ch):
    for a, z, b in ch:
        if s.count(a) != 1: sys.exit(f'停：頁面裡找到 {s.count(a)} 處：' + a.strip()[:70])
        i = s.index(a); j = i + len(a)
        if z is not None:
            j = s.find(z, i)
            if j < 0: sys.exit('停：找不到結尾：' + z.strip()[:70])
            j += len(z)
        s = s[:i] + b + s[j:]
    return s


if __name__ == '__main__':
    if len(sys.argv) not in (3, 4) or sys.argv[3:] not in ([], ['1'], ['12']): sys.exit(__doc__)
    s = patch(open(sys.argv[1], encoding='utf-8').read(), B1)
    if sys.argv[3:] != ['1']: s = patch(s, B2)
    open(sys.argv[2], 'w', encoding='utf-8').write(s); print('改好', len(B1) + (0 if sys.argv[3:] == ['1'] else len(B2)), '處')
