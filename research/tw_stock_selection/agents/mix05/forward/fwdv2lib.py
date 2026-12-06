#!/usr/bin/env python3
"""MIX-05 前推工具 v2 共用程式庫（FWD-01，2026-12-06）。一律 python3 -I -B。不連網、不下單、不呼叫 git。
本檔只提供：路徑常數、sha256、CODE_v2.sha256 核對、證交所市場層級交易日曆、嚴格讀檔（空白／重複／非交易日列即報錯）、只追加寫 CSV。
不含任何策略規則；規則一律以 agents/mix05/PREREG.txt 與凍結程式（mix05lib.py、mix04lib_copy.py、mix02_mixlib_copy.py、forward_eval.py）為準。

交易日曆來源（寫明；不可用 0050 日期當日曆，見 DATA_MAP「MON-40 交易日曆陷阱」：0050 分割停牌 2025-06-11～17 市場照常交易）：
  主來源 PRIMARY＝raw/tsd_extra/daily/*/*.parquet 中 market=='twse' 且當日有收盤價的股票數 ≥300 的日期
         （＝GOV-01 市場層級主日曆 2015-01-05 起的定義；GOV-01 以 8 個來源交叉核對 0 缺漏、0 多餘；資料組每日更新）。
  交叉核對 SECONDARY＝raw/ext_ownership/trading_days.txt（2015-01-05 起；GOV-01 列為獨立交叉來源；目前比主來源晚 1 日）。
  另 agents/data02_collect/trading_days_twse_2004_2026.txt 2015 起與主來源逐日相同，但為一次性快照（不再更新），只作參考，不用。
  本機沒有證交所官方「未來」休市日檔：日曆只能確認「已發生」的交易日，所以「該月最後交易日」要等日曆出現下月日期，
  或日曆最後一日剛好是該月最後一個日曆日（例 12-31）才算確認；否則只能人工 --assume-last（限制見 monthly_check_v2.py）。
"""
import sys, csv, glob, hashlib, time
from pathlib import Path
import numpy as np, pandas as pd

RS = Path('/home/user/-/research/tw_stock_selection')
MIX5 = RS / 'agents' / 'mix05'
FWD = MIX5 / 'forward'
CODE_V2 = FWD / 'CODE_v2.sha256'
OFFICIAL_TRACKER = FWD / 'forward_tracker.csv'
PRIMARY_CAL = RS / 'raw' / 'tsd_extra' / 'daily'
SECONDARY_CAL = RS / 'raw' / 'ext_ownership' / 'trading_days.txt'
CAL_MIN_STOCKS = 300
TPE_CLOSE_UTC = pd.Timedelta(hours=5, minutes=30)      # 台北 13:30 收盤＝UTC 05:30


class DataError(Exception):
    """輸入資料本身有錯（空白值、重複日期、非交易日列、無法解析）：直接報錯、不寫任何列。"""


class Refused(Exception):
    """程序拒絕（sha 不符、鎖定、資料不足等）：不寫任何結果。"""


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def sha_text(s):
    return hashlib.sha256(s.encode('utf-8')).hexdigest()


def utc_now():
    return time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())


def same_path(a, b):
    try:
        return Path(a).resolve() == Path(b).resolve()
    except OSError:
        return False


# ================================================================ CODE_v2.sha256 核對
def read_code_v2(path=CODE_V2):
    """回傳 {相對 agents/mix05/ 的路徑: sha256}。檔案不存在 → Refused。"""
    p = Path(path)
    if not p.exists():
        raise Refused(f'{p} 不存在：v2 程式尚未定版，拒絕寫入')
    out = {}
    for line in p.read_text(encoding='utf-8').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        h, f = line.split()[:2]
        out[f] = h
    return out


def verify_code(script_path, needed, code_file=CODE_V2):
    """script_path（正在執行的程式）與 needed（相對 agents/mix05/ 的依賴檔）都必須與 CODE_v2.sha256 相符；不符 → Refused。
    script 以「實際執行的檔案內容」計算 sha，鍵為 forward/<檔名>：被改過或被複製到別處修改的版本一律不符。"""
    exp = read_code_v2(code_file)
    bad = []
    key = f'forward/{Path(script_path).name}'
    got = sha(script_path)
    if exp.get(key) != got:
        bad.append(f'{key}（執行檔 {Path(script_path)} sha {got[:16]}…，登記 {str(exp.get(key))[:16]}…）')
    for rel in needed:
        p = MIX5 / rel
        g = sha(p) if p.exists() else 'MISSING'
        if exp.get(rel) != g:
            bad.append(f'{rel}（現檔 {g[:16]}…，登記 {str(exp.get(rel))[:16]}…）')
    if bad:
        raise Refused('程式或輸入檔 sha 與 CODE_v2.sha256 不符，拒寫：' + '；'.join(bad))
    prereg = (MIX5 / 'PREREG.sha256').read_text().split()[0]
    if sha(MIX5 / 'PREREG.txt') != prereg:
        raise Refused('PREREG.txt 與 PREREG.sha256 不符，拒寫')
    return dict(code_v2_sha256=sha(code_file), script_sha256=got, prereg_sha256=prereg)


# 各程式共用的依賴（相對 agents/mix05/）
DEPS_CORE = ['forward/fwdv2lib.py', 'mix05lib.py', 'mix04lib_copy.py', 'mix02_mixlib_copy.py', 'PREREG.txt']
DEPS_ENGINE = DEPS_CORE + ['forward_eval.py', 'forward/loader_v2.py',
                           '../swing02/swinglib.py', '../o_ext_canslim_xs/cslib.py', '../long_base_v3/longlib.py']


# ================================================================ 交易日曆
def _cal_from_list(dates, src, file_sha=''):
    idx = pd.DatetimeIndex(sorted(dates))
    return dict(dates=idx, src=str(src), sha=sha_text('\n'.join(d.strftime('%Y-%m-%d') for d in idx)), file_sha=file_sha,
                first=str(idx[0].date()) if len(idx) else '', last=str(idx[-1].date()) if len(idx) else '')


def load_calendar_file(path):
    """日期清單檔：純文字一行一個 YYYY-MM-DD，或 CSV 含 date 欄。重複、無法解析 → DataError。"""
    p = Path(path)
    txt = p.read_text(encoding='utf-8').splitlines()
    vals = [x.strip() for x in txt if x.strip()]
    if vals and vals[0].lower().startswith('date'):
        df = pd.read_csv(p, dtype=str, keep_default_na=False)
        vals = [x.strip() for x in df['date']]
        if any(v == '' for v in vals):
            raise DataError(f'日曆檔 {p} 有空白日期')
    try:
        d = pd.to_datetime(pd.Series(vals), format='%Y-%m-%d')
    except (ValueError, TypeError) as e:
        raise DataError(f'日曆檔 {p} 有無法解析的日期：{e}')
    if d.duplicated().any():
        raise DataError(f'日曆檔 {p} 有重複日期：{sorted(set(d[d.duplicated()].dt.strftime("%Y-%m-%d")))[:5]}')
    return _cal_from_list(list(d), p, sha(p))


def load_calendar_primary(root=PRIMARY_CAL):
    fs = sorted(glob.glob(str(Path(root) / '*' / '*.parquet')))
    if not fs:
        raise DataError(f'主日曆來源 {root} 沒有 parquet 檔')
    parts = []
    for f in fs:
        x = pd.read_parquet(f, columns=['date', 'market', 'close'])
        x = x[(x['market'] == 'twse') & pd.to_numeric(x['close'], errors='coerce').gt(0)]
        parts.append(x['date'].astype(str).str.slice(0, 10))
    s = pd.concat(parts, ignore_index=True)
    cnt = pd.to_datetime(s, format='%Y-%m-%d').value_counts()
    days = sorted(cnt[cnt >= CAL_MIN_STOCKS].index)
    cal = _cal_from_list(days, f'{root}（market=twse、有收盤 ≥{CAL_MIN_STOCKS} 檔；GOV-01 主日曆定義）')
    cal['n_files'] = len(fs)
    return cal


def load_calendar(src=None):
    """src=None → 主來源（tsd 上市日 K）；src 為資料夾 → 同主來源格式；src 為檔案 → 日期清單。"""
    if src is None:
        return load_calendar_primary()
    p = Path(src)
    return load_calendar_primary(p) if p.is_dir() else load_calendar_file(p)


def month_last_trading_day(cal, per, assume_last=False, now_utc=None):
    """以交易日曆確認 per 月最後交易日。回傳 (日期 or None, confirm, 說明)。
    confirm：calendar_next_month（日曆已有下月日期）、calendar_last_calendar_day（日曆最後一日就是該月最後一個日曆日）、
            manual_assume_last（人工確認；限制：日曆須已含該日、該日之後到月底只剩週六日、執行時間在該日台北 13:30 收盤後）。"""
    dates = cal['dates']
    md = dates[dates.to_period('M') == per]
    if not len(md):
        return None, '', f'交易日曆（最後一日 {cal["last"]}）尚無 {per} 的交易日'
    mend = per.end_time.normalize()
    if (dates > mend).any():
        return md[-1], 'calendar_next_month', ''
    if md[-1] == mend:
        return md[-1], 'calendar_last_calendar_day', ''
    if not assume_last:
        return None, '', (f'交易日曆最後一日 {md[-1].date()} 不是 {per} 最後一個日曆日、也還沒有下月日期，無法確認為該月最後交易日；'
                          f'待日曆更新，或確認後加 --assume-last')
    rest = pd.date_range(md[-1] + pd.Timedelta(days=1), mend)
    wk = [str(d.date()) for d in rest if d.weekday() < 5]
    if wk:
        return None, '', f'--assume-last 拒絕：日曆最後一日 {md[-1].date()} 之後本月仍有平日 {wk}（可能是交易日）；請等日曆更新'
    now = pd.Timestamp(now_utc.replace('Z', '')) if now_utc else pd.Timestamp.utcnow().tz_localize(None)
    if now < md[-1] + TPE_CLOSE_UTC:
        return None, '', f'--assume-last 拒絕：執行時間 {now}（UTC）早於 {md[-1].date()} 台北 13:30 收盤（UTC 05:30）'
    return md[-1], 'manual_assume_last', '人工確認（之後日曆出現下月日期時會自動複核）'


def year_last_trading_day(cal, year):
    """該年證交所最後交易日（須日曆已有下一年日期，或最後一日＝12-31）。回傳 (日期 or None, 說明)。"""
    d, conf, why = month_last_trading_day(cal, pd.Period(f'{year}-12', 'M'), assume_last=False)
    return d, (conf if d is not None else why)


def secondary_check(cal1, per, path=SECONDARY_CAL):
    """以交叉來源核對 per 月的交易日集合；交叉來源未涵蓋（沒有下月日期）→ 只註記。不同 → DataError。"""
    p = Path(path)
    if not p.exists():
        return f'交叉日曆 {p} 不存在（未核對）'
    c2 = load_calendar_file(p)
    mend = per.end_time.normalize()
    if not (c2['dates'] > mend).any():
        return f'交叉日曆最後一日 {c2["last"]} 未涵蓋 {per}（未核對）'
    a = set(cal1['dates'][cal1['dates'].to_period('M') == per])
    b = set(c2['dates'][c2['dates'].to_period('M') == per])
    if a != b:
        raise DataError(f'{per} 交易日主日曆與交叉日曆不一致：主有交叉無 {sorted(str(x.date()) for x in a - b)}、交叉有主無 {sorted(str(x.date()) for x in b - a)}')
    return f'交叉日曆 {p.name} 一致（{len(a)} 日）'


# ================================================================ 嚴格讀檔
def read_strict(path, value_cols, required=None):
    """讀 CSV（全部當文字）：缺欄、空白值、無法解析的日期或數值、非正值、重複日期 → DataError。回傳依日期排序的 DataFrame（index＝date）。"""
    p = Path(path)
    df = pd.read_csv(p, dtype=str, keep_default_na=False)
    need = ['date'] + list(required or value_cols)
    miss = [c for c in need if c not in df.columns]
    if miss:
        raise DataError(f'{p.name} 缺欄位 {miss}')
    for c in need:
        bl = df.index[df[c].astype(str).str.strip() == ''].tolist()
        if bl:
            raise DataError(f'{p.name} 欄 {c} 有空白值：第 {[i + 2 for i in bl[:5]]} 行（日期 {df.loc[bl[:5], "date"].tolist()}）')
    try:
        d = pd.to_datetime(df['date'].str.strip(), format='%Y-%m-%d')
    except (ValueError, TypeError) as e:
        raise DataError(f'{p.name} 有無法解析的日期：{e}')
    dup = d[d.duplicated(keep=False)]
    if len(dup):
        raise DataError(f'{p.name} 有同日重複列：{sorted(set(dup.dt.strftime("%Y-%m-%d")))[:5]}（共 {len(dup)} 列）')
    out = pd.DataFrame(index=pd.DatetimeIndex(d, name='date'))
    for c in need[1:]:
        v = pd.to_numeric(df[c].str.strip(), errors='coerce').to_numpy(float)
        bad = ~np.isfinite(v) | (v <= 0)
        if bad.any():
            ii = np.where(bad)[0][:5]
            raise DataError(f'{p.name} 欄 {c} 有非數值或非正值：日期 {df["date"].iloc[ii].tolist()}')
        out[c] = v
    return out.sort_index()


def rows_not_in_calendar(dates, cal):
    """dates 中落在日曆涵蓋範圍內、卻不是交易日的日期（例：週末假列）。"""
    c = cal['dates']
    if not len(c):
        return []
    x = dates[(dates >= c[0]) & (dates <= c[-1])]
    return [str(v.date()) for v in x.difference(c)]


# ================================================================ 只追加 CSV
def read_rows(path):
    p = Path(path)
    if not p.exists():
        return []
    with open(p, newline='', encoding='utf-8') as f:
        return list(csv.DictReader(f))


def append_row(path, cols, row):
    """只追加；檔案已存在但表頭不同 → Refused（不改舊檔）。寫前後核對舊內容是新檔的前綴。"""
    p = Path(path)
    assert p.suffix == '.csv', f'{p} 不是 .csv'
    new = not p.exists()
    if not new:
        with open(p, newline='', encoding='utf-8') as f:
            head = next(csv.reader(f), None)
        if head != list(cols):
            raise Refused(f'{p} 表頭與 v2 欄位不同（可能是舊版檔），拒絕追加')
        before = p.read_bytes()
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, 'a', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(cols))
        if new:
            w.writeheader()
        w.writerow({c: row.get(c, '') for c in cols})
    if not new:
        assert p.read_bytes().startswith(before), f'{p} 追加後舊內容被改動'


# ================================================================ 合成測試專用
def truncate_synth(D, end):
    """合成資料截到 ≤ end（等同載入層 END＝end）：日期軸第一維的陣列切片、財報事件只留 avail < 截點者；其餘（月營收、代碼）不變。只供合成測試。"""
    IDX = D['IDX']
    t = int(np.searchsorted(IDX.values, np.datetime64(pd.Timestamp(end)), side='right'))
    T = len(IDX)
    out = {}
    for k, v in D.items():
        if k == 'IDX':
            out[k] = IDX[:t]
        elif isinstance(v, np.ndarray) and v.ndim >= 1 and v.shape[0] == T and k not in ('COLS', 'common'):
            out[k] = v[:t]
        elif k == 'FIN':
            out[k] = v[v['avail'] < t].reset_index(drop=True)
        else:
            out[k] = v
    return out

