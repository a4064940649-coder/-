#!/usr/bin/env python3
"""【草稿，未上線】把 xq_scripts/ 對外說明檔改成「整體 20 年嚴格版」為主的草稿。
用法：python3 -I -B xq_scripts/draft_report_20y/build_draft.py
原則：
  1. 只讀原檔；只在本資料夾寫 *_draft.* 、*.patch、CHECK.md、check_numbers.tsv。
  2. 新增的數字不手打：一律從 xq_scripts/site/data/longrun.json 的列（rows）讀值後排版；
     整段文字（聲明、資料限制、回撤說法）逐字取自 longrun.json 的 meta 與已上線的 site/index.html。
  3. 每一處修改用「原文恰好出現 1 次」的字串定位，不符就報錯、不寫檔。
  4. 寫完後把草稿新增／改寫的每一行重新掃一次數字，逐一對來源；對不到的列為「找不到來源」。
  5. 不讀任何前推／實盤目錄；不連網；約 2 秒。
"""
import json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
XQ = HERE.parent
ROOT = XQ.parent
LR_PATH = XQ / 'site' / 'data' / 'longrun.json'
IDX_PATH = XQ / 'site' / 'index.html'
LR = json.loads(LR_PATH.read_text(encoding='utf-8'))
ROWS = {r['項目']: r for r in LR['rows']}
META = {m['label']: m['value'] for m in LR['meta']}
USED = []                      # (顯示字串, longrun 項目, 欄位, 原值)


def _fmt(v, unit='%'):
    s = ('%.2f' % abs(v)) + unit
    return ('−' + s) if v < 0 else s


def P(item, field):
    """longrun 列的百分比欄位 → 「23.82%」「−51.69%」。"""
    v = ROWS[item][field]
    assert isinstance(v, (int, float)), (item, field, v)
    s = _fmt(v)
    USED.append((s, item, field, v))
    return s


def W(item):
    """贏 0050 年數「16／21」→ (16, 21)。"""
    v = ROWS[item]['贏0050']
    a, b = v.split('／')
    USED.append((a, item, '贏0050（分子）', v)); USED.append((b, item, '贏0050（分母）', v))
    return a, b


def T(item, field='期間'):
    v = ROWS[item][field]
    USED.append((v, item, field, v))
    return v


# ---------------------------------------------------------------- 逐字引用的三段文字
# (1) 「沒有通過」聲明：照已上線網站頁面 warnbox 那一句
m = re.search(r'<p class="warnbox">(.*?)</p>', IDX_PATH.read_text(encoding='utf-8'), re.S)
assert m, '網站頁面找不到 warnbox'
DISCLAIM_HTML = m.group(1).strip()
assert '沒有通過' in DISCLAIM_HTML and '照研究中心現行的嚴格檢定標準' in DISCLAIM_HTML
DISCLAIM_TXT = re.sub(r'<[^>]+>', '', DISCLAIM_HTML)
DISCLAIM_MD = DISCLAIM_TXT.replace('沒有通過', '**沒有通過**', 1)
# 同一句的前半也在 longrun meta「說明」裡（稽核阻擋項 B1）
assert '照研究中心現行的嚴格檢定標準（把試過的所有做法都算進去），這份回測沒有通過：目前不能證明贏 0050 不是運氣。' in META['說明']
# (2) 2006～2014 資料限制、(3) 回撤說法：照 longrun.json meta
LIMIT = META['資料限制（2006～2014）']
DD = META['回撤怎麼講（D-157 ②）']
NOTE19 = META['2019 年起的數字']
assert '有保留' in LIMIT and '−55%～−65%' in DD and '48.86%' in NOTE19

S, A06, C08 = '整體20年_嚴格版', '整體20年_帳戶2006-01開張版', '2008年起連續帳戶'
w_a, w_b = W(S)
MAIN = ('年化 %s、最大回撤 %s、%s 個年度中 %s 年贏 0050；0050 同期年化 %s、最大回撤 %s'
        % (P(S, '現行策略'), P(S, '策略最大回撤'), w_b, w_a, P(S, '0050'), P(S, '0050最大回撤')))
PERIOD = T(S)
MAIN_SHORT = '年化 %s、最大回撤 %s' % (P(S, '現行策略'), P(S, '策略最大回撤'))
SEGS = ['2008～2012', '2013～2018', '2019～2026']
c_a, c_b = W(C08)


def seg_cells(item):
    r = ROWS[item]
    return [item if item != C08 else '2008 年起連續帳戶（全期）', T(item), P(item, '現行策略'), P(item, '凍結規則版'),
            P(item, '0050'), P(item, '策略最大回撤'), T(item, '贏0050')]


SEG_HEAD = ['段', '期間', '策略年化', '完全照現行凍結規則', '0050 年化', '策略段內最大回撤', '贏 0050 年數']
SEG_ROWS = [seg_cells(x) for x in SEGS + [C08]]
SEG_CAPTION = '三段拆解（2008 年起連續帳戶的分段，不是 20 年嚴格版帳戶的分段；嚴格版分段：資料不足）'
SRC = '出處：xq_scripts/site/data/longrun.json（每列的「出處」欄有來源檔與行號）；決策 D-150、D-152、D-155、D-157。'
NOTE19_LINE = ('附註（不是主要成績）：%s（2015-07 起、官方資料管線）是「近年正式回測」，和 20 年帳戶不是同一個帳戶；'
               '本檔其他地方出現的 2019 年起數字都屬這個附註口徑。' % '2019 年起、單一路徑的年化 48.86%')
USED.append(('48.86%', 'meta「2019 年起的數字」', '（文字）', NOTE19))


def seg_table_html():
    h = '<table><tr>' + ''.join('<th>%s</th>' % x for x in SEG_HEAD) + '</tr>\n'
    for r in SEG_ROWS:
        h += '<tr>' + ''.join('<td>%s</td>' % x for x in r) + '</tr>\n'
    return '<div style="overflow-x:auto">' + h + '</table></div>'


def seg_table_md(prefix='> '):
    out = [prefix + '| ' + ' | '.join(SEG_HEAD) + ' |', prefix + '|' + '---|' * len(SEG_HEAD)]
    out += [prefix + '| ' + ' | '.join(r) + ' |' for r in SEG_ROWS]
    return '\n'.join(out)


def banner_html(cls, body_note):
    """HTML 版主要成績區塊。cls＝該頁既有的樣式類別。"""
    return (
        '<!-- 20 年口徑改版草稿（2026-12-18）：以下區塊為新增 -->\n'
        '<div class="%s" id="main20y">\n'
        '<p><b>主要成績：整體 20 年嚴格版（%s，歷史回測）</b>：%s。</p>\n'
        '<p>%s</p>\n'
        '<p><b>%s</b></p>\n%s\n'
        '<p><b>資料限制（2006～2014）</b>：%s</p>\n'
        '<p><b>回撤怎麼講（D-157 ②）</b>：%s</p>\n'
        '<p>%s</p>\n'
        '<p>%s %s</p>\n'
        '</div>\n' % (cls, PERIOD, MAIN, DISCLAIM_HTML, SEG_CAPTION, seg_table_html(), LIMIT, DD, NOTE19_LINE, body_note, SRC))


def banner_md(body_note):
    return (
        '> **主要成績：整體 20 年嚴格版（%s，歷史回測；2026-12-18 改版草稿）**：%s。\n>\n'
        '> %s\n>\n'
        '> %s：\n>\n%s\n>\n'
        '> **資料限制（2006～2014）**：%s\n>\n'
        '> **回撤怎麼講（D-157 ②）**：%s\n>\n'
        '> %s\n>\n'
        '> %s %s\n' % (PERIOD, MAIN, DISCLAIM_MD, SEG_CAPTION, seg_table_md(), LIMIT, DD, NOTE19_LINE, body_note, SRC))


# ---------------------------------------------------------------- 各檔的修改清單
# 每筆：(說明, 原文, 新文)；原文在該檔必須恰好出現 1 次
REPORT_NOTE = ('本報告正文（第一章以後）的計算樣本仍是 2008-01-02～2026-10-22 連續帳戶（年化 %s、最大回撤 %s），沒有用 20 年嚴格版重算；'
               '正文的檢定、圖表、蒙地卡羅、滾動報酬、夏普若要改用 20 年嚴格版：資料不足。'
               % (P(C08, '現行策略'), P(C08, '策略最大回撤')))


def report_edits(cls):
    return [
        ('E1 頁首新增「主要成績：整體 20 年嚴格版」區塊（含沒有通過聲明、三段、資料限制、回撤說法、2019 附註）',
         '不適用的標 N/A。產出日 2026-11-27。</p>\n',
         '不適用的標 N/A。產出日 2026-11-27。</p>\n\n' + banner_html(cls, REPORT_NOTE)),
        ('E2 1.1 口徑表：最上面加一列 20 年嚴格版；原「主要樣本」改稱「本報告計算樣本」（數字不動）',
         '<tr><td><b>主要樣本：2008～2026 連續帳戶 v3</b></td>',
         '<tr><td><b>主要成績：整體 20 年嚴格版（%s）</b></td><td>%s</td>'
         '<td>對外主要數字（D-152 ③、D-155 ⑤）。帳戶在 2006-10-20 當天才開張。回測只有一套程式跑過；稽核部由每日淨值獨立重算相同（D-166）。'
         '照現行嚴格檢定標準沒有通過（見頁首）。本報告正文沒有用這個樣本重算。</td></tr>\n'
         '<tr><td><b>本報告計算樣本：2008～2026 連續帳戶 v3</b></td>' % (PERIOD, MAIN)),
        ('E3 1.1 口徑表：2015-07 起那一列標成附註（數字不動）',
         '<tr><td>註記：2015-07 起官方口徑（正式引擎）</td><td>全期年化 34.46%、2019 起 48.86%、381 筆</td><td>引自 xq_scripts/README.md 第 12 節的正式數字；本報告沒有重算、也不另做一整套。</td></tr>',
         '<tr><td>附註（不是主要成績）：2015-07 起官方口徑（正式引擎）</td><td>全期年化 34.46%、2019 起 48.86%（單一路徑）、381 筆</td><td>引自 xq_scripts/README.md 第 12 節的正式數字；本報告沒有重算、也不另做一整套。主要成績請看上面的整體 20 年嚴格版。</td></tr>'),
        ('E4 回撤準備改引 D-157 ② 說法；−35%～−40% 降為附註',
         '既有文件的建議是回撤準備 −35%～−40%（2019 年起樣本），2008 年出現過更深的。</div>',
         '回撤怎麼講（D-157 ②）：%s（附註：既有文件的「回撤準備 −35%%～−40%%」是 2019 年起樣本的說法，不再當主要說法。）</div>' % DD),
        ('E5 預期績效改以長期口徑為主；年化約 40% 降為附註',
         '既有文件對模型帳戶的預期（2019 年起樣本，不是本報告的 2008～2026 樣本）：心裡放年化約 40%、回撤準備 −35%～−40%；參數挑選後的參考預期約 40%（S46）。本報告的 2008～2026 連續帳戶年化是 23.50%、最大回撤 -49.91%，明顯低於 2019 年起的數字。</p>',
         '預期績效以長期口徑為主：整體 20 年嚴格版%s（歷史回測；照現行嚴格檢定標準沒有通過，不能當成對未來的保證）；本報告的 2008～2026 連續帳戶年化是 23.50%%、最大回撤 -49.91%%。'
         '回撤：%s 附註（2019 年起樣本，不是主要預期）：既有文件寫「心裡放年化約 40%%、回撤準備 −35%%～−40%%；參數挑選後的參考預期約 40%%（S46）」，明顯高於長期數字。</p>'
         % (MAIN_SHORT, DD)),
    ]


MD_NOTE_README = '本文第 1～33 節是各版本的研究與工程紀錄，數字多為 2019 年起或 2015-07 起口徑，保留作附註與回歸基準，沒有逐句改寫；各節若要換成 20 年口徑：資料不足。'
EDITS = {
    'SURGE月營收驚奇_完整報告.html': report_edits('warning'),
    'SURGE月營收驚奇_完整報告_手機版.html': report_edits('warning'),
    'README.md': [
        ('R1 文首新增「主要成績：整體 20 年嚴格版」區塊',
         '> **正式數字（2026-11-21 起）**：2019 起年化 48.86%、全期 34.46%、最大回撤 −31.61%（',
         banner_md(MD_NOTE_README) + '\n'
         '> **附註：近年正式回測（2015-07 起、官方資料管線；2026-11-21 起的回歸基準，不是主要成績）**：2019 起年化 48.86%（單一路徑）、2015-07 起全期 34.46%、最大回撤 −31.61%（'),
        ('R2 第 31 節開頭加長期口徑提醒',
         '回測 48.86%（2026-11-21 起正式數字；修正前 48.76%，期限修正前寫 48.99%）是單一路徑＋理想執行。',
         '> **長期口徑為主（2026-12-18 改版草稿）**：對未來的預期先看整體 20 年嚴格版：%s（歷史回測；照研究中心現行的嚴格檢定標準沒有通過，不能當成對未來的保證）。'
         '本節以下全部是 2019 年起樣本的數字，只當附註；用長期口徑重算的「實盤可預期」各檔位：資料不足。\n\n'
         '回測 48.86%%（2026-11-21 起正式數字；修正前 48.76%%，期限修正前寫 48.99%%）是單一路徑＋理想執行。' % MAIN_SHORT),
        ('R3 第 31 節「心裡放約 40%、回撤準備」改引 D-157 ② 說法，原句降為附註',
         '- 心裡放約 40%、回撤準備 −35%～−40%。準時開盤、滑價壓在 0.3% 內約可保住 45%。',
         '- 回撤怎麼講（D-157 ②）：%s\n'
         '- 附註（2019 年起樣本，不是主要預期）：原寫「心裡放約 40%%、回撤準備 −35%%～−40%%。準時開盤、滑價壓在 0.3%% 內約可保住 45%%。」' % DD),
    ],
    '底倉衛星_操作說明.md': [
        ('B1 第 1 節績效表前加 20 年主要成績區塊；原表標成附註（數字不動）',
         '研究中心回測（主格，嚴成本；2026-11-21 起正式數字＝除權息＋期限修正，',
         banner_md('下表與本檔其餘數字沒有用 20 年口徑重算（各格的 20 年數字：資料不足）。') + '\n'
         '附註（近年正式回測，2015-07 起；不是主要成績）：研究中心回測（主格，嚴成本；2026-11-21 起正式數字＝除權息＋期限修正，'),
    ],
    'XQ回測步驟_現行策略.md': [
        ('X1 第 4 節對帳表前加口徑提醒',
         '| 項目 | 研究中心算的 XQ 版（只算衛星、空位現金、70 萬） |',
         '> **口徑提醒（2026-12-18 改版草稿）**：下表是拿來和你的 XQ 回測對帳用的（2019 年起、只算衛星），不是策略的主要成績。'
         '主要成績是整體 20 年嚴格版（%s，歷史回測）：%s。%s\n'
         '> XQ 版用 20 年口徑重算的對帳數字：資料不足。%s\n\n'
         '| 項目 | 研究中心算的 XQ 版（只算衛星、空位現金、70 萬） |' % (PERIOD, MAIN, DISCLAIM_MD, SRC)),
    ],
    '每檔金額怎麼算_補充說明.md': [
        ('M1 第 5 節版本對照表前加口徑提醒',
         '> 這張表是 2026-11-15 修正前口徑（除權息、期限修正之前），只供各版本互相比較。',
         '> **口徑提醒（2026-12-18 改版草稿）**：這一節全部是 2019 年起／2015-07 起的數字，只供各版本互相比較，不是策略的主要成績。'
         '主要成績是整體 20 年嚴格版（%s，歷史回測）：%s。%s 各版本用 20 年口徑重算的數字：資料不足。%s\n>\n'
         '> 這張表是 2026-11-15 修正前口徑（除權息、期限修正之前），只供各版本互相比較。' % (PERIOD, MAIN, DISCLAIM_MD, SRC)),
    ],
    '策略利潤圖.html': [
        ('G1 標題下新增 20 年主要成績區塊；說明下面的卡片與圖是 2015-07 起的附註口徑',
         '<div class="tiles" id="tiles"></div>',
         banner_html('note', '下面三張卡、圖與逐年表是 2015-07-01 起的近年正式回測（附註口徑），沒有用 20 年口徑重畫；20 年嚴格版的圖：資料不足（長期圖另見 策略利潤圖_2008_2026.html，起點是 2008 年）。')
         + '<div class="tiles" id="tiles"></div>'),
        ('G2 卡片上的「2019 年起每年」前加「附註口徑」字樣（數字不動）',
         '<div class="m">2019 年起每年 ${p.c19.toFixed(1)}%',
         '<div class="m">附註口徑｜2019 年起每年 ${p.c19.toFixed(1)}%'),
    ],
    '策略利潤圖_2008_2026.html': [
        ('L1 標題下新增 20 年主要成績區塊；說明本圖是 2008 年起連續帳戶',
         '<div class="tiles" id="tiles"></div>',
         banner_html('note', '下面的卡片、圖與逐年表是 2008 年起連續帳戶（年化 %s、最大回撤 %s，%s 個年度中 %s 年贏 0050），不是 20 年嚴格版；20 年嚴格版的圖：資料不足。'
                     % (P(C08, '現行策略'), P(C08, '策略最大回撤'), c_b, c_a))
         + '<div class="tiles" id="tiles"></div>'),
    ],
}

# ---------------------------------------------------------------- 套用、寫草稿與 patch
changes = []                   # (檔, 編號說明, 原文, 新文)
for name, edits in EDITS.items():
    src = XQ / name
    text = src.read_text(encoding='utf-8')
    for desc, old, new in edits:
        n = text.count(old)
        if n != 1:
            raise SystemExit('定位失敗：%s「%s」出現 %d 次' % (name, old[:40], n))
        text = text.replace(old, new)
        changes.append((name, desc, old, new))
    stem, ext = name.rsplit('.', 1)
    dst = HERE / ('%s_draft.%s' % (stem, ext))
    dst.write_text(text, encoding='utf-8')
    r = subprocess.run(['diff', '-u', '--label', 'a/xq_scripts/' + name, '--label', 'b/xq_scripts/' + name, str(src), str(dst)],
                       capture_output=True)
    assert r.returncode == 1, (name, r.returncode)
    (HERE / (name + '.patch')).write_bytes(r.stdout)

# ---------------------------------------------------------------- 核對：草稿新增文字裡的每個數字
LR_TEXT = LR_PATH.read_text(encoding='utf-8')
NUM = re.compile(r'\d{4}-\d{2}-\d{2}|\d{4}-\d{2}(?!\d)|[−\-]?\d[\d,]*(?:\.\d+)?(?:%|／\d+)?')


def strip_ids(s):
    s = re.sub(r'\$\{[^}]*\}', ' ', s)                        # 程式樣板
    s = re.sub(r'D-\d+|S\d+|v3|id="main20y"|策略利潤圖_2008_2026\.html|README\.md', ' ', s)
    s = re.sub(r'<[^>]+>', ' ', s)
    return s


def where(tok, old):
    """回傳 (類別, 來源說明)。"""
    if tok in strip_ids(old):
        return '原文既有', '該處原文（未改動的數字）'
    for shown, item, field, v in USED:
        if tok == shown:
            src = ROWS[item]['出處'] if item in ROWS else 'xq_scripts/site/data/longrun.json meta'
            return 'longrun 列', 'longrun.json「%s」.%s＝%s｜%s' % (item, field, v, src)
    for lab in ('資料限制（2006～2014）', '回撤怎麼講（D-157 ②）', '2019 年起的數字', '說明'):
        if tok in META[lab]:
            return 'longrun meta（逐字）', 'longrun.json meta「%s」' % lab
    for it in ROWS:
        for f in ('期間', '贏0050'):
            if ROWS[it][f] and tok in str(ROWS[it][f]):
                return 'longrun 列', 'longrun.json「%s」.%s＝%s｜%s' % (it, f, ROWS[it][f], ROWS[it]['出處'])
    if tok in DISCLAIM_TXT:
        return '網站頁面（逐字）', 'xq_scripts/site/index.html warnbox'
    for it in ROWS:
        if tok in it:
            return '非績效數字', '年代名稱（longrun.json 列名「%s」）' % it
    return '找不到來源', ''


EXPLAIN = {   # 不是績效數字的字樣（日期、決策或檔名的一部分、年代名稱），逐一說明
    '2026-12-18': '改版草稿日期（今天；D-150 日期）',
    '2015-07': '「近年正式回測」起點，longrun.json meta「版本怎麼分」原文有「2015-07 起、官方資料管線」',
    '2015-07-01': '策略利潤圖.html 原頁副標的起始日（原文既有）',
    '2019': '年代名稱（2019 年起）',
    '20': '「20 年」口徑名稱（D-150、D-152 ③）',
    '2008': '年代名稱（2008 年起連續帳戶；longrun 列名）',
    '2006': '年代名稱（資料限制 2006～2014；longrun meta 標題）',
    '2014': '年代名稱（資料限制 2006～2014；longrun meta 標題）',
    '0050': '股票代號',
    '2008-01-02': None, '2026-10-22': None, '2006-10-20': None,
    '1': '章節編號（第 1 節／第一章）', '33': 'README 章節編號（第 1～33 節）', '2026': '年代名稱',
}
check_rows, missing = [], []
for name, desc, old, new in changes:
    seen = set()
    for tok in NUM.findall(strip_ids(new)):
        tok = tok.rstrip('／') if tok.endswith('／') else tok
        if tok in seen:
            continue
        seen.add(tok)
        kind, src = where(tok, old)
        if kind == '找不到來源' and EXPLAIN.get(tok):
            kind, src = '非績效數字', EXPLAIN[tok]
        if kind == '找不到來源':
            # 日期可能在 longrun 期間欄
            if tok in LR_TEXT:
                kind, src = 'longrun（文字）', 'longrun.json 內文有此字串'
        if kind == '找不到來源':
            missing.append((name, desc, tok))
        check_rows.append((name, desc.split(' ')[0], tok, kind, src))

# 來源檔逐行回查：USED 每個值，在 longrun 所標「檔:L行」之一真的找得到
def back_check(shown, item):
    if item not in ROWS:
        return 'meta 文字', ''
    num = shown.replace('%', '').replace('−', '').replace('-', '')
    hits = []
    for part in ROWS[item]['出處'].split('；'):
        mm = re.match(r'(\S+?):L(\d+)', part.strip())
        if not mm:
            continue
        fp = ROOT / mm.group(1)
        if not fp.exists():
            continue
        lines = fp.read_text(encoding='utf-8').split('\n')
        ln = int(mm.group(2))
        if ln <= len(lines) and num in lines[ln - 1]:
            hits.append('%s:L%d' % (mm.group(1), ln))
    return ('相符' if hits else '該行未直接出現（見說明）'), '；'.join(hits)


back = []
for shown, item, field, v in dict.fromkeys(USED):
    st, hit = back_check(shown, item)
    back.append((shown, item, field, st, hit))

with (HERE / 'check_numbers.tsv').open('w', encoding='utf-8') as f:
    f.write('檔\t修改\t數字\t類別\t來源\n')
    for r in check_rows:
        f.write('\t'.join(r) + '\n')

# ---------------------------------------------------------------- CHECK.md
import csv
INV_MD = ['| 檔 | 48.86 | 34.46 | 2019年起 | WFE | 容量 | 最大回撤 | 回撤準備 | 年化 | 夏普 | 合計 | 處置 |', '|---|' + '---|' * 11]
_cats = ['48.86', '34.46', '2019年起', 'WFE', '容量', '最大回撤', '回撤準備', '年化', '夏普']
_inv = list(csv.reader((HERE / 'INVENTORY.tsv').open(encoding='utf-8'), delimiter='\t', quoting=csv.QUOTE_NONE))[1:]
_files = sorted({r[0] for r in _inv} | {'SURGE公式說明.html'})
_disp = {'site/index.html': '已上線改版（D-163、D-166），不在本草稿範圍', '操作規則.md': '不改（已停用的舊策略，非 SURGE）', 'SURGE公式說明.html': '不改（沒有績效敘述）'}
INV_N = 0
for f_ in _files:
    c_ = [sum(1 for r in _inv if r[0] == f_ and r[2] == k) for k in _cats]
    if f_ != 'site/index.html':
        INV_N += sum(c_)
    INV_MD.append('| %s | %s | %d | %s |' % (f_, ' | '.join(map(str, c_)), sum(c_), _disp.get(f_, '有草稿（%d 處修改）' % len(EDITS.get(f_, [])))))
INV_MD += ['', '不含已上線的 site/index.html，對外說明檔 10 個（*.md 5 個、*.html 5 個）共 %d 處命中；其中 8 個檔出草稿。' % INV_N,
           '同一行可同時命中多個類別（例如一句話同時有「2019 年起」「年化」「最大回撤」），所以處數大於行數。沒有列入修改的命中多數是各版本比較、工程驗收與回歸基準的紀錄，保留原樣並由文首區塊統一標為附註口徑。']
from collections import Counter
cnt = Counter(r[3] for r in check_rows)
md = ['# CHECK：20 年口徑改版草稿的數字核對表', '',
      '產生：`python3 -I -B xq_scripts/draft_report_20y/build_draft.py`（%s；資料最後一天 %s）。草稿，未上線、未覆蓋任何原檔。' % (LR['updated'], META['資料最後一天']), '',
      '## 〇、盤點（明細 INVENTORY.tsv，由 make_inventory.py 產生）', ''] + INV_MD + ['',
      '## 一、結論', '',
      '- 修改 %d 個檔、%d 處（每處用「原文恰好出現 1 次」定位）。' % (len(EDITS), len(changes)),
      '- 草稿新增或改寫的文字中，數字字樣共 %d 個（同一處重複的只算一次）：%s。' % (len(check_rows), '、'.join('%s %d' % kv for kv in cnt.most_common())),
      '- **找不到來源的數字：%d 個。**%s' % (len(missing), ('' if not missing else ' ' + '；'.join('%s %s「%s」' % m for m in missing))),
      '- 新增的績效數字全部由程式從 `xq_scripts/site/data/longrun.json` 讀值排版，沒有手打；聲明、資料限制、回撤說法三段是逐字引用。',
      '- 沒有以 20 年嚴格版重算來源的項目，草稿一律寫「資料不足」（見第五節）。', '',
      '## 二、新增的績效數字 → longrun.json 列 → 來源檔行', '',
      '| 草稿顯示 | longrun.json 項目 | 欄位 | 來源檔該行回查 | 回查到的位置 |', '|---|---|---|---|---|']
for shown, item, field, st, hit in back:
    md.append('| %s | %s | %s | %s | %s |' % (shown, item, field, st, hit or '—'))
md += ['',
       '說明：回查＝到 longrun.json 該列「出處」所標的「檔:L行」找這個數字字串。「該行未直接出現」的只有期間字串（來源檔把起訖日分開寫）。',
       '年數這類一、兩位數的整數用字串比對，證明力弱；這些列已由數據稽核部 MON-SITE-20Y 逐項核對（結構化 150 項、文字 154 個，0 不符；D-163、D-166），本草稿只轉引、沒有重算。', '',
       '## 三、逐字引用的三段文字', '',
       '| 段 | 來源 | 檢查 |', '|---|---|---|',
       '| 「照研究中心現行的嚴格檢定標準……這份回測沒有通過……」聲明 | `xq_scripts/site/index.html` 的 `<p class="warnbox">` 整句（已上線，D-163 阻擋項 B1）；同句前半亦見 longrun.json meta「說明」 | 程式執行時從頁面擷取；Markdown 版只把 `<b>` 拿掉、「沒有通過」加粗，字不動 |',
       '| 資料限制（2006～2014），可信度「有保留」 | longrun.json meta「資料限制（2006～2014）」全文（D-152 ④） | 逐字 |',
       '| 回撤怎麼講 | longrun.json meta「回撤怎麼講（D-157 ②）」全文 | 逐字 |',
       '| 2019 年起 48.86% 降為附註 | longrun.json meta「2019 年起的數字」；數值在 `xq_scripts/site/data/risk.json`「年化_全部」＝48.86 | 原檔既有數字，草稿只改標示 |', '',
       '## 四、每一處修改、每個數字的來源（完整明細見 check_numbers.tsv）', '']
cur = None
for name, tag, tok, kind, src in check_rows:
    if (name, tag) != cur:
        cur = (name, tag)
        d = [c[1] for c in changes if c[0] == name and c[1].split(' ')[0] == tag][0]
        md += ['', '### %s｜%s' % (name, d), '', '| 數字 | 類別 | 來源 |', '|---|---|---|']
    md.append('| %s | %s | %s |' % (tok, kind, src.replace('|', '｜')))
md += ['', '## 五、寫「資料不足」的項目', '',
       '| 項目 | 原因 | 依據 |', '|---|---|---|',
       '| 20 年嚴格版帳戶自己的三段拆解 | 三段是 2008 年起連續帳戶的 | longrun.json「嚴格版_三段拆解」 |',
       '| 完整報告正文（檢定、圖表、蒙地卡羅、滾動報酬、夏普）改用 20 年嚴格版 | 報告正文樣本是 2008～2026 連續帳戶；20 年夏普、20 年樣本蒙地卡羅皆無已複核來源 | longrun.json「夏普_整體20年」「蒙地卡羅_整體20年樣本」 |',
       '| README 第 31 節「實盤可預期」各檔位的長期口徑 | 只有 2019 年起樣本算過 | longrun.json 無對應列 |',
       '| 底倉衛星說明、每檔金額對照表、XQ 對帳表各格的 20 年數字 | 各版本（W7、WN、RW10、XQ 固定門檻版等）沒有 20 年口徑回測 | longrun.json 無對應列 |',
       '| 20 年嚴格版的利潤圖 | 兩個利潤圖頁面的內嵌資料是 2015-07 起與 2008 年起 | 本草稿不重畫圖 |',
       '| 完全照現行凍結規則、帳戶 2006-10-20 開張的 20 年數字 | 沒有人算過 | longrun.json「嚴格版_凍結規則版20年」 |', '',
       '## 六、沒有改、請知悉', '',
       '- SURGE 的選股、出場、資金配置規則文字：一字未動（修改處都不在規則段落；見各 patch）。',
       '- 回歸基準與工程紀錄（README 第 12 節「2026-11-21 起正式數字」的 48.86%／34.46%／46.42%／381 筆等）：不改。稽核部意見「48.86 等回歸基準不要因主呈現改口徑而更動」（MON_AUDIT_SITE20Y.txt 第四節）。',
       '- 完整報告第 673 行（手機版第 650 行）「警戒線門檻用 2019 年起樣本訂」：口徑說明，照稽核部建議保留。',
       '- WFE／滾動推進：xq_scripts/ 各說明檔可見文字 0 處（與稽核部盤點一致）。容量上限：0 處。',
       '- `操作規則.md` 第 40 行「回測最大回撤 25.2%」是已停用的 02＋03 號舊策略，不是 SURGE；沒有 20 年來源，未改。',
       '- `策略利潤圖_2008_2026.html` 第 111 行既有句「對未來比較合理的期待是長期每年 20% 出頭」：longrun.json 沒有對應來源，本草稿未動；建議送稽核另審是否保留。',
       '- `SURGE公式說明.html`：沒有績效敘述，不改。`site/index.html`：已上線改版，不在本草稿範圍。',
       '- 草稿未經數據稽核部稽核；未上傳、未 commit。', '']
(HERE / 'CHECK.md').write_text('\n'.join(md), encoding='utf-8')
print('修改 %d 檔 %d 處；數字字樣 %d 個；找不到來源 %d 個' % (len(EDITS), len(changes), len(check_rows), len(missing)))
for m_ in missing:
    print('  找不到來源：', m_)
print(cnt)
for b in back:
    print(b)
