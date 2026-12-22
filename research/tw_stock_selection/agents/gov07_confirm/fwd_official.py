#!/usr/bin/env python3
"""GOV07c 確認題　官方原始檔 → 日 K 轉檔（第二層；登記前寫好並鎖雜湊——D-237 ③、GOV07c_AMEND_SPEC 3.4、草稿 9.2(c)、9.6 (E)）。
不 import 引擎、不讀任何淨值、持股、交易紀錄、訊號；不連網（官方原始檔由資料組另行取得並存進 <forward>/evidence/）；不算任何績效數字。
用途：(E) 類補列（首見日 K 確有官方出處的錯誤）以官方原始檔**整檔**轉成日 K 取代（不挑格、不得人工編輯）；9.2(c) 官方補件也可共用。

convert　--date D --twse <證交所每日收盤行情 JSON> --tpex <櫃買每日收盤行情 JSON> --carry <現行（首見或最近一次補列）日 K> --out <日 K csv> --record <轉檔紀錄 json>
  官方原始檔：證交所 afterTrading/MI_INDEX（type＝ALLBUT0999）、櫃買 afterTrading/otc 的 JSON 回應原檔。表的形狀三種都收（tables 陣列、fields＋data、fieldsN＋dataN），
  以欄名辨識（含「代號」與「收盤」的表；開盤、最高、最低、收盤、成交股數、成交金額、漲跌（價差＋方向欄或帶號單欄）、成交筆數、發行股數）。
  日期必核：回應的 date 欄（YYYYMMDD、YYYY/MM/DD 或民國 YYY/MM/DD）須等於 D，沒有 date 欄或不符即拒絕；有 stat 欄者須為 OK。
  轉換規則（寫死；與上游日 K 寫法一致，逐列）：
    數字：去千分位、去「+」「%」與空白；空、X、N/A、全破折號 → 空字串（不填 0）；轉不成數字 → 空字串。
    無成交（收盤空）：price_basis＝「無成交」，開高低收照官方（空）。
    change：證交所＝方向欄（含「-」為負）×漲跌價差，寫成 Python float 字串（例 1.9、-0.05、5.0）；櫃買＝帶號單欄原字串。
      方向欄只認欄名含「漲跌」且含「+」、而且不是「漲跌價差」欄本身（D-247 S3）；有價差欄但找不到方向欄 → 不乘號，照價差欄原值。
    limit：開＝高＝低＝收（且四者非空）時寫 up／down／flat（依 change 正負；change 轉不成數字＝flat），否則空（不是漲跌停旗標）。
    shares：官方有「發行股數」欄就用；證交所 MI_INDEX 沒有這一欄 → 沿用 carry 同代號同市場那一列的 shares（紀錄記 carried 筆數；引擎不讀此欄）。
    興櫃（market＝emerging）：官方兩檔都不含 → carry 的興櫃列逐字沿用（紀錄記筆數；引擎母體只用上市、上櫃）。
    carry 有、官方沒有的上市櫃代號 → 不收（以官方為準），紀錄記清單。代號首字須是數字；同一代號在官方出現兩次或跨兩個市場 → 拒絕。
    輸出：欄名列同 fwd_archive.DAILY_COLS；資料列依 key 排序（C locale）；csv 寫法、換行 \n、UTF-8 無位元組順序記號；必須有 0050 一列。
  轉檔紀錄（format GOV07C-CONVERT-1）：date、program（fwd_official.py）、program_sha256、inputs [{role: twse|tpex|carry, file（檔名）, sha256}]、
    output_file、output_sha256、n_rows（各市場）、carried（twse_shares、emerging_rows）、dropped_codes、rules（本段規則版本字串）。
    fwd_archive amend --class E 核對：轉檔程式雜湊＝現行本檔、官方原始檔在補列出處清單內、carry＝現行日 K、輸出檔與紀錄雜湊相符。

crosscheck（3.1 (b) 第二來源系統性比對；**預設關閉**）：證交所、櫃買每日收盤行情作 (E) 第二來源屬開放新對外資料來源，須產品擁有者核准（D-237 ③）；
  未核准前 SECOND_SOURCE_APPROVED＝False，本子指令一律拒絕（結束碼 2）。核准後要開，須改這個常數並重走 MON 差異核對、以新雜湊登記。
  介面（已寫、合成測試過函式本身）：逐列比對引擎讀到的欄位（open、high、low、close、volume、amount、market），數值以上面的數字規則去千分位後再去尾端 0 比字串，
  完全相等才算相符、沒有容許差；兩邊代號集合不同也算不符。結果一列寫 <forward>/COMPARE_LOG.csv（date、status、symbol_count、mismatch_count、mismatches_sha256、
  second_source_archive_sha256、program_sha256、run_utc；全部相符也寫），不符時在 amend_pending/ 開待補列紀錄的工作由 fwd_archive 負責（本程式不寫）。
結束碼：0 成功；2 參數或規則拒絕（含 crosscheck 未核准）；4 官方原始檔內容不符轉換條件（日期、表、欄位、重複代號、沒有 0050）。"""
import sys, io, csv, json, hashlib, argparse, datetime as dt
from pathlib import Path

DAILY_COLS = 'key,date,stock_id,name,market,open,high,low,close,volume,amount,change,limit,shares,transactions,price_basis,last_price'
RULES = 'GOV07C-CONVERT-RULES-2'                        # D-247 S3：方向欄辨識改版
SECOND_SOURCE_APPROVED = False                               # D-237 ③：第二來源未獲產品擁有者核准；改值須重走 MON 核對
CHECK_FIELDS = ('open', 'high', 'low', 'close', 'volume', 'amount', 'market')
DASHES = set('-－—–‐‑‒―')


class ConvertError(Exception):
    def __init__(self, msg, code=4):
        super().__init__(msg); self.code = code


def sha_b(b):
    return hashlib.sha256(b).hexdigest()


def num(v):
    """官方數字字串 → 純數字字串；轉不了回空字串（不填 0）。"""
    if v is None:
        return ''
    t = ''.join(str(v).replace(',', '').replace('+', '').replace('%', '').split())
    if t in ('', 'X', 'N/A', 'null', 'None') or all(ch in DASHES for ch in t):
        return ''
    try:
        float(t)
    except ValueError:
        return ''
    return t


def canon_num(v):
    """比對用：num 之後去尾端 0 與小數點（80.00 → 80、1.50 → 1.5）；非數字照原字串。"""
    t = num(v)
    if t == '':
        return str(v or '').strip()
    neg = t.startswith('-'); t = t.lstrip('-')
    if '.' in t:
        t = t.rstrip('0').rstrip('.')
    t = t.lstrip('0') or '0'
    if t.startswith('.'):
        t = '0' + t
    return ('-' if neg and t != '0' else '') + t


def tables(d):
    if not isinstance(d, dict):
        return []
    if isinstance(d.get('tables'), list):
        return [t for t in d['tables'] if isinstance(t, dict)]
    if d.get('fields') and d.get('data'):
        return [dict(fields=d['fields'], data=d['data'])]
    out = []
    for k in sorted(d):
        if k.startswith('fields') and isinstance(d.get(k), list) and isinstance(d.get('data' + k[6:]), list):
            out.append(dict(fields=d[k], data=d['data' + k[6:]]))
    return out


def col(fields, *options):
    """依序試多組關鍵字（每組全部包含才算），回第一個命中的欄位位置（0 也算命中）。"""
    for kws in options:
        kws = kws if isinstance(kws, tuple) else (kws,)
        for i, f in enumerate(fields):
            if all(k in f for k in kws):
                return i
    return None


def lock_dir(chg):
    try:
        v = float(str(chg).replace(',', '').strip())
    except (TypeError, ValueError):
        return 'flat'
    return 'up' if v > 0 else ('down' if v < 0 else 'flat')


def one_price(o, h, l, c, chg):
    return lock_dir(chg) if o and h and l and c and o == h == l == c else ''


def resp_day(d):
    v = str(d.get('date') or '').strip() if isinstance(d, dict) else ''
    if len(v) == 8 and v.isdigit():
        return f'{v[:4]}-{v[4:6]}-{v[6:]}'
    p = v.split('/')
    if len(p) == 3 and all(x.isdigit() for x in p):
        y = int(p[0]) + (1911 if len(p[0]) <= 3 else 0)
        try:
            return dt.date(y, int(p[1]), int(p[2])).isoformat()
        except ValueError:
            return None
    return None


def parse_market(b, day, market):
    """官方原始檔（bytes）→ {代號: 17 欄 list}。"""
    try:
        d = json.loads(b.decode('utf-8-sig'))
    except (UnicodeDecodeError, ValueError):
        raise ConvertError(f'{market} 官方原始檔不是 JSON')
    if isinstance(d, dict) and 'stat' in d and str(d['stat']).strip().lower() != 'ok':
        raise ConvertError(f'{market} 官方原始檔 stat 不是 OK：{d["stat"]}')
    if resp_day(d) != day:
        raise ConvertError(f'{market} 官方原始檔的日期（{(d or {}).get("date") if isinstance(d, dict) else None}）不是 {day}')
    t = next((t for t in tables(d) if any('代號' in str(f) for f in t.get('fields') or []) and any('收盤' in str(f) for f in t.get('fields') or [])), None)
    if t is None:
        raise ConvertError(f'{market} 官方原始檔找不到含「代號」與「收盤」欄的表')
    f = [str(x) for x in t['fields']]
    i_code, i_name = col(f, '證券代號', '股票代號', '代號'), col(f, '證券名稱', '股票名稱', '名稱')
    i_o, i_h, i_l, i_c = col(f, '開盤'), col(f, '最高'), col(f, '最低'), col(f, '收盤')
    i_v, i_a, i_chg = col(f, '成交股數'), col(f, '成交金額'), col(f, '漲跌價差')
    i_sh, i_tx = col(f, '發行股數'), col(f, '成交筆數')
    i_sign = next((i for i, x in enumerate(f) if i != i_chg and '漲跌' in x and '+' in x), None)   # D-247 S3：方向欄只認含「+」（如「漲跌(+/-)」）、且不是價差欄本身
    i_one = col(f, '漲跌') if i_chg is None else None                                              # 沒有價差欄時：帶號單欄（櫃買）
    if None in (i_code, i_o, i_h, i_l, i_c, i_v, i_a):
        raise ConvertError(f'{market} 官方原始檔欄位對不上：{f}')
    out = {}
    for r in t.get('data') or []:
        if not r or len(r) <= max(i_code, i_o, i_h, i_l, i_c, i_v, i_a):
            continue
        code = str(r[i_code]).strip()
        if not code or not code[0].isdigit():
            continue
        if code in out:
            raise ConvertError(f'{market} 官方原始檔代號重複：{code}')
        o, h, l, c = num(r[i_o]), num(r[i_h]), num(r[i_l]), num(r[i_c])
        if i_chg is not None:                                # 方向欄找不到時不乘號（價差照官方原值）
            ch = num(r[i_chg]); ch = str((-1 if i_sign is not None and '-' in str(r[i_sign]) else 1) * float(ch)) if ch else ''
        else:
            ch = num(r[i_one]) if i_one is not None else ''
        out[code] = [f'{day}_{code}', day, code, str(r[i_name]).strip() if i_name is not None else '', market, o, h, l, c, num(r[i_v]), num(r[i_a]), ch,
                     one_price(o, h, l, c, ch), num(r[i_sh]) if i_sh is not None else '', num(r[i_tx]) if i_tx is not None else '',
                     '無成交' if not c else '', '']
    if not out:
        raise ConvertError(f'{market} 官方原始檔沒有資料列')
    return out


def read_daily(b):
    rd = list(csv.reader(io.StringIO(b.decode('utf-8'))))
    if not rd or ','.join(rd[0]) != DAILY_COLS:
        raise ConvertError('carry 日 K 欄名不符')
    return [r for r in rd[1:] if r]


def convert(twse_b, tpex_b, carry_b, day):
    """回傳 (日 K bytes, 資訊 dict)。規則見檔頭。"""
    tw, tp = parse_market(twse_b, day, 'twse'), parse_market(tpex_b, day, 'tpex')
    both = sorted(set(tw) & set(tp))
    if both:
        raise ConvertError(f'同一代號同時出現在上市與上櫃：{both[:5]}')
    carry = read_daily(carry_b)
    if any(len(r) != 17 or r[1] != day for r in carry):
        raise ConvertError('carry 日 K 欄數不是 17 或日期不符')
    shares = {(r[4], r[2]): r[13] for r in carry}
    n_sh = 0
    for code, r in tw.items():
        if r[13] == '' and shares.get(('twse', code), ''):
            r[13] = shares[('twse', code)]; n_sh += 1
    emer = [r for r in carry if r[4] == 'emerging']
    dropped = sorted(r[2] for r in carry if r[4] in ('twse', 'tpex') and r[2] not in (tw if r[4] == 'twse' else tp))
    rows = sorted(list(tw.values()) + list(tp.values()) + emer, key=lambda r: r[0].encode('utf-8'))
    if len({r[0] for r in rows}) != len(rows):
        raise ConvertError('輸出 key 重複')
    if '0050' not in tw:
        raise ConvertError('官方原始檔沒有 0050 一列')
    buf = io.StringIO(); w = csv.writer(buf, lineterminator='\n'); w.writerow(DAILY_COLS.split(',')); w.writerows(rows)
    info = dict(n_rows=dict(twse=len(tw), tpex=len(tp), emerging=len(emer)), carried=dict(twse_shares=n_sh, emerging_rows=len(emer)), dropped_codes=dropped)
    return buf.getvalue().encode('utf-8'), info


def crosscheck_rows(daily_b, official):
    """3.1 (b) 介面：首見日 K 對第二來源（{代號: 17 欄 list}）逐欄比對。回傳不符清單 [[代號, 欄, 首見值, 官方值]]（代號集合不同記欄 '_row'）。"""
    first = {r[2]: r for r in read_daily(daily_b) if len(r) == 17 and r[4] in ('twse', 'tpex')}
    hdr = DAILY_COLS.split(','); bad = []
    for code in sorted(set(first) | set(official)):
        a, b = first.get(code), official.get(code)
        if a is None or b is None:
            bad.append([code, '_row', 'present' if a else 'absent', 'present' if b else 'absent']); continue
        for k in CHECK_FIELDS:
            i = hdr.index(k)
            if (a[i] if k == 'market' else canon_num(a[i])) != (b[i] if k == 'market' else canon_num(b[i])):
                bad.append([code, k, a[i], b[i]])
    return bad


def cmd_convert(a):
    tb, pb, cb = Path(a.twse).read_bytes(), Path(a.tpex).read_bytes(), Path(a.carry).read_bytes()
    out, info = convert(tb, pb, cb, a.date)
    if Path(a.out).exists() or Path(a.record).exists():
        raise ConvertError('輸出檔或紀錄檔已存在（不覆寫）', 2)
    Path(a.out).write_bytes(out)
    rec = dict(format='GOV07C-CONVERT-1', date=a.date, program='fwd_official.py', program_sha256=sha_b(Path(__file__).read_bytes()), rules=RULES,
               inputs=[dict(role=r, file=Path(p).name, sha256=sha_b(b)) for r, p, b in (('twse', a.twse, tb), ('tpex', a.tpex, pb), ('carry', a.carry, cb))],
               output_file=Path(a.out).name, output_sha256=sha_b(out), **info)
    Path(a.record).write_text(json.dumps(rec, ensure_ascii=False, indent=1, sort_keys=True) + '\n', encoding='utf-8')
    return f'converted {a.date} {sha_b(out)}'


def cmd_crosscheck(a):
    if not SECOND_SOURCE_APPROVED:
        raise ConvertError('第二來源（證交所、櫃買每日收盤行情）未獲產品擁有者核准（D-237 ③）：本版關閉，(E) 類只靠上游改寫自動列出', 2)
    raise ConvertError('核准後須另行接上 COMPARE_LOG 寫出並重走 MON 核對', 2)


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('convert')
    for k in ('--date', '--twse', '--tpex', '--carry', '--out', '--record'):
        p.add_argument(k, required=True)
    p = sub.add_parser('crosscheck'); p.add_argument('--date'); p.add_argument('--forward')
    a = ap.parse_args()
    try:
        print(dict(convert=cmd_convert, crosscheck=cmd_crosscheck)[a.cmd](a)); code = 0
    except ConvertError as e:
        print(f'error {a.cmd} {e}'); code = e.code
    except (OSError, ValueError) as e:
        print(f'error {a.cmd} {type(e).__name__} {str(e)[:160]}'); code = 2
    sys.exit(code)


if __name__ == '__main__':
    main()
