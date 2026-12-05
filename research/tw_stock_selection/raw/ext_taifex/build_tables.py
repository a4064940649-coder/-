#!/usr/bin/env python3
"""把 raw/ 的期交所原始下載檔（Big5）整理成 UTF-8 日表，放在 tables/。用法：python3 -I -B build_tables.py
只讀本資料夾底下的檔案；逐檔串流處理，記憶體 < 500MB。欄名改成英文，數值原樣（'-' 與空白轉成空值），日期轉 YYYY-MM-DD。
輸出：
  tables/fut_daily_{TX,MTX,TMF}.csv.gz      期貨每日行情（各到期月份／週別、一般＋盤後時段、價差列 is_spread=1）
  tables/opt_daily_TXO/<年>.csv.gz           臺指選擇權每日行情（全部履約價、全部到期別、一般＋盤後）
  tables/large_fut.csv.gz、large_opt.csv.gz  大額交易人未沖銷部位（全部商品；trader_type 0＝全部前五／十大，1＝其中的特定法人）
  tables/pcr.csv.gz                          臺指選擇權 Put/Call 比
  tables/inst_*.csv.gz                       三大法人（官方近三年）
  tables/fsp_index_futures.csv.gz、fsp_index_options.csv.gz  最後結算價
  tables/margin_index_current.csv            保證金（只有抓取當下的現行值）
  tables/vix_daily.csv.gz                    臺指選擇權波動率指數日收盤（若有抓）
  tables/secondary_*.csv.gz                  GitHub 第二來源（個人整理，未經官方核對，見 SOURCE.txt）
  tables/daily_summary.csv.gz                每日一列的彙整表（總未平倉、大額交易人、PCR、三大法人、散戶多空比）
  tables/manifest.json                       每個輸出檔的列數、起訖日、sha256
"""
import csv, gzip, hashlib, io, json, re, sys, zipfile
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
RAW = HERE / 'raw'
OUT = HERE / 'tables'
DATE = re.compile(r'^(\d{4})/(\d{1,2})/(\d{1,2})$')

FUT_MAP = {'交易日期': 'date', '契約': 'product', '到期月份(週別)': 'expiry', '開盤價': 'open', '最高價': 'high', '最低價': 'low',
           '收盤價': 'close', '漲跌價': 'change', '漲跌%': 'change_pct', '成交量': 'volume', '結算價': 'settle',
           '未沖銷契約數': 'oi', '最後最佳買價': 'best_bid', '最後最佳賣價': 'best_ask', '歷史最高價': 'hist_high',
           '歷史最低價': 'hist_low', '是否因訊息面暫停交易': 'halt', '交易時段': 'session', '價差對單式委託成交量': 'spread_order_volume',
           '履約價': 'strike', '買賣權': 'cp', '契約到期日': 'expiry_date'}
FUT_COLS = ['date', 'product', 'expiry', 'session', 'is_spread', 'open', 'high', 'low', 'close', 'change', 'change_pct', 'volume',
            'settle', 'oi', 'best_bid', 'best_ask', 'hist_high', 'hist_low', 'halt', 'spread_order_volume']
OPT_COLS = ['date', 'product', 'expiry', 'strike', 'cp', 'session', 'open', 'high', 'low', 'close', 'change', 'change_pct', 'volume',
            'settle', 'oi', 'best_bid', 'best_ask', 'hist_high', 'hist_low', 'halt', 'expiry_date']
SESSION = {'一般': 'regular', '盤後': 'after_hours', '': 'regular'}
CP = {'買權': 'C', '賣權': 'P', 'CALL': 'C', 'PUT': 'P', 'Call': 'C', 'Put': 'P'}
WHO = {'自營商': 'dealer', '投信': 'trust', '外資及陸資': 'foreign', '外資': 'foreign'}

manifest = {}


def rows_of_text(text):
    rd = csv.reader(io.StringIO(text.lstrip('\ufeff')))
    header = [h.strip() for h in next(rd)]
    def it():
        for r in rd:
            if r and DATE.match(r[0].strip()):
                yield [x.strip() for x in r]
    return header, it()


def rows_of(path):
    """讀一個原始 gzip（MS950）。回傳 (header, 資料列 iterator)。只留第一欄是日期的列（去掉頁尾說明）。"""
    return rows_of_text(gzip.open(path, 'rb').read().decode('cp950', errors='replace'))


def fut_sources(cid):
    """年度壓縮檔（全部商品）在前、逐月檔在後；同一個（日期, 到期, 時段）以後讀到的為準由呼叫端去重。"""
    for z in sorted((RAW / 'fut_annual').glob('*.zip')):
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                yield f'{z.name}:{info.filename}', rows_of_text(zf.read(info).decode('cp950', errors='replace'))
    for f in sorted((RAW / f'fut_daily_{cid}').glob('*.csv.gz')):
        yield f.name, rows_of(f)


def iso(d):
    m = DATE.match(d)
    return f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'


def clean(v):
    return '' if v in ('-', '') else v


class Writer:
    def __init__(self, rel, cols):
        self.rel, self.cols = rel, cols
        self.path = OUT / rel
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, 'wb')
        self.gz = gzip.GzipFile(filename='', mode='wb', fileobj=self.fh, mtime=0)
        self.tx = io.TextIOWrapper(self.gz, encoding='utf-8', newline='')
        self.w = csv.writer(self.tx, lineterminator='\n')
        self.w.writerow(cols)
        self.n, self.dates = 0, set()

    def row(self, r):
        self.w.writerow(r)
        self.n += 1
        self.dates.add(r[0])

    def close(self, extra=None):
        self.tx.flush(); self.gz.close(); self.fh.close()
        ds = sorted(self.dates)
        manifest[self.rel] = {'rows': self.n, 'days': len(ds), 'first': ds[0] if ds else None, 'last': ds[-1] if ds else None,
                              'sha256': hashlib.sha256(self.path.read_bytes()).hexdigest(), 'columns': self.cols}
        if extra:
            manifest[self.rel].update(extra)
        print(self.rel, self.n, ds[0] if ds else None, ds[-1] if ds else None, flush=True)
        return ds


def build_fut(cid, summary):
    w = None
    seen = set()
    for name, (header, it) in fut_sources(cid):
        idx = {FUT_MAP[h]: i for i, h in enumerate(header) if h in FUT_MAP}
        for r in it:
            g = lambda k: clean(r[idx[k]]) if k in idx and idx[k] < len(r) else ''
            if g('product') != cid:
                continue
            if w is None:
                w = Writer(f'fut_daily_{cid}.csv.gz', FUT_COLS)
            d = iso(r[idx['date']])
            exp = g('expiry')
            ses = SESSION.get(g('session'), g('session'))
            key = (d, exp, ses)
            if key in seen:
                continue
            seen.add(key)
            spread = 1 if '/' in exp else 0
            w.row([d, cid, exp, ses, spread] + [g(k) for k in FUT_COLS[5:]])
            if ses == 'regular' and not spread:
                s = summary[d]
                oi = g('oi')
                if oi:
                    s[f'{cid.lower()}_oi_total'] = s.get(f'{cid.lower()}_oi_total', 0) + int(float(oi))
                vol = g('volume')
                if vol:
                    s[f'{cid.lower()}_vol_regular'] = s.get(f'{cid.lower()}_vol_regular', 0) + int(float(vol))
                # 近月（一般月份契約裡到期月份最小者；週別契約不算）
                if re.fullmatch(r'\d{6}', exp) and g('close'):
                    k = f'{cid.lower()}_near'
                    if k not in s or exp < s[k][0]:
                        s[k] = (exp, g('open'), g('high'), g('low'), g('close'), g('settle'), g('volume'), g('oi'))
    if w:
        w.close({'note': '列順序＝原始檔順序（依年、日期）；一般時段的 volume 不含盤後；settle 與 oi 只在一般時段列有值'})


def build_opt():
    files = sorted((RAW / 'opt_daily_TXO').glob('*.csv.gz'))
    cur, w = None, None
    for f in files:
        y = f.name[:4]
        if y != cur:
            if w:
                w.close()
            cur, w = y, Writer(f'opt_daily_TXO/{y}.csv.gz', OPT_COLS)
        header, it = rows_of(f)
        idx = {FUT_MAP[h]: i for i, h in enumerate(header) if h in FUT_MAP}
        for r in it:
            g = lambda k: clean(r[idx[k]]) if k in idx and idx[k] < len(r) else ''
            st = g('strike')
            if st and '.' in st:
                st = st.rstrip('0').rstrip('.')
            w.row([iso(r[idx['date']]), g('product'), g('expiry'), st, CP.get(g('cp'), g('cp')), SESSION.get(g('session'), g('session'))]
                  + [g(k) for k in OPT_COLS[6:]])
    if w:
        w.close()


def build_large(summary):
    cols = ['date', 'product', 'product_name', 'expiry', 'trader_type', 'top5_long', 'top5_short', 'top10_long', 'top10_short', 'market_oi']
    files = sorted((RAW / 'large_fut').glob('*.csv.gz'))
    if files:
        w = Writer('large_fut.csv.gz', cols)
        for f in files:
            _, it = rows_of(f)
            for r in it:
                d = iso(r[0])
                row = [d, r[1], r[2], r[3], r[4]] + [clean(x) for x in r[5:10]]
                w.row(row)
                if r[1] == 'TX' and r[3] == '999999':
                    s = summary[d]
                    p = 'lt_tx_all' if r[4] == '0' else 'lt_tx_spec'
                    for k, v in zip(['top5_long', 'top5_short', 'top10_long', 'top10_short'], row[5:9]):
                        s[f'{p}_{k}'] = v
                    s['lt_tx_market_oi'] = row[9]
        w.close({'note': 'TX 列＝臺股期貨(TX+MTX/4+TMF/20) 合併口數；expiry 999999＝全部契約、666666＝全部週別契約、yyyymm＝近月'})
    cols = ['date', 'product', 'product_name', 'cp', 'expiry', 'trader_type', 'top5_long', 'top5_short', 'top10_long', 'top10_short', 'market_oi']
    files = sorted((RAW / 'large_opt').glob('*.csv.gz'))
    if files:
        w = Writer('large_opt.csv.gz', cols)
        for f in files:
            _, it = rows_of(f)
            for r in it:
                d = iso(r[0])
                cp = CP.get(r[3], r[3])
                row = [d, r[1], r[2], cp, r[4], r[5]] + [clean(x) for x in r[6:11]]
                w.row(row)
                if r[1] == 'TXO' and r[4] == '999999':
                    s = summary[d]
                    p = f"lt_txo_{cp.lower()}_{'all' if r[5] == '0' else 'spec'}"
                    for k, v in zip(['top5_long', 'top5_short', 'top10_long', 'top10_short'], row[6:10]):
                        s[f'{p}_{k}'] = v
                    s[f'lt_txo_{cp.lower()}_market_oi'] = row[10]
        w.close({'note': 'long＝買方、short＝賣方；cp C＝買權、P＝賣權'})


def build_pcr(summary):
    files = sorted((RAW / 'pcr').glob('*.csv.gz'))
    if not files:
        return
    rows = {}
    for f in files:
        _, it = rows_of(f)
        for r in it:
            rows[iso(r[0])] = [clean(x) for x in r[1:7]]
    w = Writer('pcr.csv.gz', ['date', 'put_volume', 'call_volume', 'pcr_volume_pct', 'put_oi', 'call_oi', 'pcr_oi_pct'])
    for d in sorted(rows):
        w.row([d] + rows[d])
        summary[d].update(pcr_volume_pct=rows[d][2], pcr_oi_pct=rows[d][5], txo_put_oi=rows[d][3], txo_call_oi=rows[d][4])
    w.close()


INST_NUM = ['long_trade_lots', 'long_trade_amt_k', 'short_trade_lots', 'short_trade_amt_k', 'net_trade_lots', 'net_trade_amt_k',
            'long_oi_lots', 'long_oi_amt_k', 'short_oi_lots', 'short_oi_amt_k', 'net_oi_lots', 'net_oi_amt_k']
FUT_CODE = {'臺股期貨': 'tx', '小型臺指期貨': 'mtx', '微型臺指期貨': 'tmf'}


def build_inst(summary):
    d0 = RAW / 'inst_official_3y'
    def cat(name):
        out = []
        hdr = None
        for f in sorted(d0.glob(f'{name}_*.csv.gz')):
            hdr, it = rows_of(f)
            out.extend(it)
        seen, uniq = set(), []
        for r in out:
            k = tuple(r)
            if k not in seen:
                seen.add(k); uniq.append(r)
        uniq.sort(key=lambda r: iso(r[0]))
        return hdr, uniq
    hdr, rows = cat('inst_fut_by_product')
    if rows:
        w = Writer('inst_fut_by_product.csv.gz', ['date', 'product_name', 'investor'] + INST_NUM)
        for r in rows:
            d = iso(r[0]); who = WHO.get(r[2], r[2])
            w.row([d, r[1], who] + [clean(x) for x in r[3:15]])
            if r[1] in FUT_CODE:
                c = FUT_CODE[r[1]]
                summary[d][f'inst_{c}_{who}_long_oi'] = r[9]
                summary[d][f'inst_{c}_{who}_short_oi'] = r[11]
        w.close({'note': '金額單位＝千元；官方只提供近三年'})
    hdr, rows = cat('inst_opt_by_product')
    if rows:
        w = Writer('inst_opt_by_product.csv.gz', ['date', 'product_name', 'investor'] + INST_NUM)
        for r in rows:
            w.row([iso(r[0]), r[1], WHO.get(r[2], r[2])] + [clean(x) for x in r[3:15]])
        w.close({'note': '選擇權買賣權合計；long＝多方（買 call＋賣 put）、short＝空方；金額千元'})
    hdr, rows = cat('inst_opt_callput')
    if rows:
        cols = ['date', 'product_name', 'cp', 'investor', 'buy_trade_lots', 'buy_trade_amt_k', 'sell_trade_lots', 'sell_trade_amt_k',
                'net_trade_lots', 'net_trade_amt_k', 'buy_oi_lots', 'buy_oi_amt_k', 'sell_oi_lots', 'sell_oi_amt_k', 'net_oi_lots', 'net_oi_amt_k']
        w = Writer('inst_opt_callput.csv.gz', cols)
        for r in rows:
            d = iso(r[0]); cp = CP.get(r[2], r[2]); who = WHO.get(r[3], r[3])
            w.row([d, r[1], cp, who] + [clean(x) for x in r[4:16]])
            if r[1] == '臺指選擇權':
                summary[d][f'inst_txo_{who}_{cp.lower()}_buy_oi'] = r[10]
                summary[d][f'inst_txo_{who}_{cp.lower()}_sell_oi'] = r[12]
                summary[d][f'inst_txo_{who}_{cp.lower()}_buy_oi_amt_k'] = r[11]
                summary[d][f'inst_txo_{who}_{cp.lower()}_sell_oi_amt_k'] = r[13]
        w.close({'note': '選擇權依買賣權分計；buy＝買方、sell＝賣方；金額千元'})
    hdr, rows = cat('inst_total')
    if rows:
        w = Writer('inst_total.csv.gz', ['date', 'investor'] + [c.replace('_amt_k', '_amt_m') for c in INST_NUM])
        for r in rows:
            w.row([iso(r[0]), WHO.get(r[1], r[1])] + [clean(x) for x in r[2:14]])
        w.close({'note': '期貨＋選擇權總表；金額單位＝百萬元'})
    hdr, rows = cat('inst_futopt_split')
    if rows:
        cols = ['date', 'investor']
        for c in INST_NUM:
            cols += ['fut_' + c, 'opt_' + c]
        w = Writer('inst_futopt_split.csv.gz', cols)
        for r in rows:
            w.row([iso(r[0]), WHO.get(r[1], r[1])] + [clean(x) for x in r[2:26]])
        w.close({'note': '區分期貨與選擇權二類（全部商品合計）；金額千元'})


def build_misc():
    d0 = RAW / 'misc'
    for name, rel in [('fsp_index_futures.html.gz', 'fsp_index_futures.csv.gz'), ('fsp_index_options.html.gz', 'fsp_index_options.csv.gz')]:
        p = d0 / name
        if not p.exists():
            continue
        s = gzip.open(p, 'rb').read().decode('utf-8', errors='replace')
        best = None
        for t in re.findall(r'(?is)<table[^>]*>(.*?)</table>', s):
            # 官方 HTML 的 <TR> 沒有成對關閉，所以不靠 <tr>，改成「遇到日期儲存格就開新列」
            cells = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', c)).strip() for c in re.findall(r'(?is)<td[^>]*>(.*?)</td>', t)]
            data = []
            for c in cells:
                if DATE.match(c):
                    data.append([c])
                elif data:
                    data[-1].append(c)
            head = [re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', '', c)).strip() for c in re.findall(r'(?is)<th[^>]*>(.*?)</th>', t)]
            if data and (best is None or len(data) > len(best[1])):
                best = (head, data)
        if not best:
            print('FSP 表解析不到：', name); continue
        head, data = best
        n = max(len(r) for r in data)
        cols = ['final_settlement_date', 'contract_month'] + [f'fsp_{i}' for i in range(n - 2)]
        w = Writer(rel, cols)
        for r in sorted(data, key=lambda r: iso(r[0])):
            w.row([iso(r[0])] + [clean(x) for x in r[1:]] + [''] * (n - len(r)))
        w.close({'header_original': head, 'note': 'fsp_0 起依 header_original 第 3 欄起的商品順序'})
    p = d0 / 'margin_index_current.csv.gz'
    if p.exists():
        t = gzip.open(p, 'rb').read().decode('cp950', errors='replace')
        (OUT / 'margin_index_current.csv').write_text(t.replace('\r\n', '\n'), encoding='utf-8')
        manifest['margin_index_current.csv'] = {'note': '只有抓取當下的現行保證金；第一列是官方更新日期', 'first_line': t.splitlines()[0]}
    vd = RAW / 'vix'
    if vd.exists():
        day = {}
        for f in sorted(vd.glob('*.txt.gz')):
            for line in gzip.open(f, 'rb').read().decode('cp950', errors='replace').splitlines():
                parts = line.split()
                if len(parts) >= 3 and re.fullmatch(r'\d{8}', parts[0]):
                    d = f'{parts[0][:4]}-{parts[0][4:6]}-{parts[0][6:]}'
                    day[d] = (parts[1], parts[2])  # 欄位：日期、時間、波動率指數、收盤前 1 分鐘平均；同一天最後一筆＝收盤
        if day:
            w = Writer('vix_daily.csv.gz', ['date', 'last_time', 'vix_last'])
            for d in sorted(day):
                w.row([d, day[d][0], day[d][1]])
            w.close({'note': '每日最後一筆（日盤收盤時點）的臺指選擇權波動率指數'})
            return day
    return {}


def build_secondary(summary):
    d0 = HERE / 'github_secondary' / 'Joshua6300018_Taifex_Crawler'
    if d0.exists():
        w = Writer('secondary_joshua_inst_net_oi.csv.gz', ['date', 'product', 'investor', 'net_oi_lots'])
        acc = {}
        for prod in ['TXF', 'MXF']:
            for who, key in [('Foreign', 'foreign'), ('Dealer', 'dealer'), ('InvestmentTrust', 'trust')]:
                for line in (d0 / f'{prod}_{who}.csv').read_text(encoding='utf-8', errors='replace').splitlines():
                    a = line.strip().split(',')
                    if len(a) >= 2 and DATE.match(a[0]):
                        acc[(iso(a[0]), prod, key)] = a[1]
        for (d, prod, key) in sorted(acc):
            w.row([d, prod, key, acc[(d, prod, key)]])
            summary[d][f"sec_{'tx' if prod == 'TXF' else 'mtx'}_{key}_net_oi"] = acc[(d, prod, key)]
        w.close({'note': '第二來源（GitHub 個人倉庫，從期交所舊版下載端點整理）：三大法人多空未平倉口數淨額；只有淨額'})
    d1 = HERE / 'github_secondary' / 'Andrew810523_taifex-data'
    for nm in ['stats', 'options']:
        p = d1 / f'{nm}.json.gz'
        if not p.exists():
            continue
        data = json.loads(gzip.open(p, 'rb').read().decode('utf-8'))
        cols = []
        for r in data:
            for k in r:
                if k not in cols:
                    cols.append(k)
        w = Writer(f'secondary_andrew_{nm}.csv.gz', ['date'] + [c for c in cols if c != '日期'])
        for r in sorted(data, key=lambda r: str(r.get('日期'))):
            d = str(r.get('日期'))[:10]
            w.row([d] + ['' if r.get(c) is None else r.get(c) for c in cols if c != '日期'])
        w.close({'note': '第二來源（GitHub 個人倉庫的整理表，欄名保留原文）；未經官方逐筆核對，官方近三年以外的日期無法驗證'})


def build_summary(summary, vix):
    keys = ['tx_near_month', 'tx_near_open', 'tx_near_high', 'tx_near_low', 'tx_near_close', 'tx_near_settle', 'tx_near_volume', 'tx_near_oi',
            'tx_oi_total', 'mtx_oi_total', 'tmf_oi_total', 'tx_vol_regular', 'mtx_vol_regular', 'tmf_vol_regular',
            'pcr_volume_pct', 'pcr_oi_pct', 'txo_put_oi', 'txo_call_oi', 'vix_last']
    for p in ['lt_tx_all', 'lt_tx_spec']:
        keys += [f'{p}_{k}' for k in ['top5_long', 'top5_short', 'top10_long', 'top10_short']]
    keys.append('lt_tx_market_oi')
    for cp in 'cp':
        for t in ['all', 'spec']:
            keys += [f'lt_txo_{cp}_{t}_{k}' for k in ['top5_long', 'top5_short', 'top10_long', 'top10_short']]
        keys.append(f'lt_txo_{cp}_market_oi')
    for c in ['tx', 'mtx', 'tmf']:
        for who in ['foreign', 'trust', 'dealer']:
            keys += [f'inst_{c}_{who}_long_oi', f'inst_{c}_{who}_short_oi']
    for who in ['foreign', 'dealer', 'trust']:
        for cp in 'cp':
            keys += [f'inst_txo_{who}_{cp}_{k}' for k in ['buy_oi', 'sell_oi', 'buy_oi_amt_k', 'sell_oi_amt_k']]
    keys += ['mtx_retail_ratio_official', 'tmf_retail_ratio_official']
    for c in ['tx', 'mtx']:
        keys += [f'sec_{c}_{who}_net_oi' for who in ['foreign', 'trust', 'dealer']]
    keys.append('mtx_retail_ratio_secondary')
    w = Writer('daily_summary.csv.gz', ['date'] + keys)
    for d in sorted(summary):
        s = summary[d]
        if 'tx_oi_total' not in s and 'mtx_oi_total' not in s:
            continue  # 沒有期貨行情的日期不列（避免第二來源的雜訊日期）
        if 'tx_near' in s:
            for k, v in zip(['month', 'open', 'high', 'low', 'close', 'settle', 'volume', 'oi'], s['tx_near']):
                s[f'tx_near_{k}'] = v
        if d in vix:
            s['vix_last'] = vix[d][1]
        for c in ['mtx', 'tmf']:
            try:
                lo = sum(int(s[f'inst_{c}_{w_}_long_oi']) for w_ in ['foreign', 'trust', 'dealer'])
                sh = sum(int(s[f'inst_{c}_{w_}_short_oi']) for w_ in ['foreign', 'trust', 'dealer'])
                oi = s[f'{c}_oi_total']
                s[f'{c}_retail_ratio_official'] = f'{(sh - lo) / oi:.6f}' if oi else ''
            except KeyError:
                pass
        try:
            net = sum(int(float(s[f'sec_mtx_{w_}_net_oi'])) for w_ in ['foreign', 'trust', 'dealer'])
            s['mtx_retail_ratio_secondary'] = f"{-net / s['mtx_oi_total']:.6f}" if s.get('mtx_oi_total') else ''
        except (KeyError, ValueError):
            pass
        w.row([d] + [s.get(k, '') for k in keys])
    w.close({'note': '每日一列。*_oi_total＝一般時段、非價差列、全部到期別的未沖銷契約數加總；tx_near_*＝一般月份契約裡最近月（結算日當天仍是當月契約）；'
                     'lt_*＝大額交易人（全部契約合計；TX 列是 TX+MTX/4+TMF/20 合併口數；all＝全部前五／十大、spec＝其中特定法人）；'
                     'inst_*＝官方三大法人未平倉口數（只有近三年）；*_retail_ratio_official＝（法人空方未平倉−法人多方未平倉）÷全市場未平倉＝散戶淨多÷全市場；'
                     'sec_*＝GitHub 第二來源的法人淨未平倉；mtx_retail_ratio_secondary＝−(三大法人淨額合計)÷小台全市場未平倉。'
                     '時點：以上全部是 date 當日收盤後（約 15:00 以後）才公布，最早只能用在當日夜盤或隔日日盤。'})


def main():
    OUT.mkdir(exist_ok=True)
    summary = defaultdict(dict)
    for cid in ['TX', 'MTX', 'TMF']:
        build_fut(cid, summary)
    build_large(summary)
    build_pcr(summary)
    build_inst(summary)
    vix = build_misc()
    build_secondary(summary)
    build_summary(summary, vix)
    if '--no-opt' not in sys.argv:
        build_opt()
    (OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding='utf-8')


if __name__ == '__main__':
    main()
