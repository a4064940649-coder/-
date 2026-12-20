#!/usr/bin/env python3
"""S158 監測工具：2026-10 起的月營收檔，固定來源與每月產生程序（D-183 B-2）。只讀主倉庫內的公開封存，不連網、不呼叫 git、不讀任何前推紀錄。

來源（固定）：raw/tsd_extra/revenue_raw 的 mops/revenue_hist（公開資訊觀測站月營收彙總表，2015 起各月各市場一檔，千元；
  資料組每日封存，first/＝首見版、rev/＝之後每次變動的版本，檔名帶 git blob sha 前 12 碼；_index.tsv 記首見版與最新版）。
產物：<快取目錄>/revenue/tw_revenue_s158_<版本營收月>.csv（與 SURGE 引擎同格式：month, market, code, name, revenue_k_twd）
  ＝ tw_revenue_ext.csv（2003-01～2026-09，延伸面板快取裡那一份，sha 登記在 build_cache.FINAL_SHA，一個位元組都不改）
  ＋ 2026-10～版本營收月：每月取 revenue_hist 上市（twse→sii）、上櫃（tpex→otc）兩檔。
     名稱含「KY」（外國企業）或結尾「-DR」（存託憑證）的列不收，與策略用營收檔 2005-01～2026-09 的涵蓋一致
     （該檔沒有任何 -KY／-DR 公司；唯一例外是 2009 年 3664「KY 安瑞」營收 0 的 8 列）。興櫃（esb）不收。
     revenue_k_twd＝「當月營收」轉成浮點數寫出（同策略檔的寫法，例 14321556.0）。
登記：agents/s158_monitor/revenue_versions.tsv（只增不改）：每版一列＝版本營收月、檔名、sha256、列數、每個來源檔的完整 git blob sha。
  鎖定檔 revenue_versions.sha256（D-185 n-5）：每個資料列一行「n<TAB>登記檔前段（表頭＋前 n 個資料列，含換行位元組）的 sha256」，
  --register 每登記一版同時追加一行。每次讀登記檔都逐行核對：行號必須剛好 1…資料列數、每個前段 sha 都相同；
  不符（舊列被改、被刪、或沒經 --register 就追加）→ 拒絕（結束碼 2）。登記檔本身不見（不論鎖定檔在不在）也一樣拒絕（D-194 p-1）。
  鎖定檔只防意外，不防蓄意（同資料夾的人可以連鎖定行一起補）；實際防線是版控：每月 --register 後把兩檔提交（GOLIVE.txt 第三節 3）。
  每個來源檔讀進來後重算 git blob sha（sha1("blob <長度>\\0"＋內容)）核對，不符就停。
  已登記的版本可以隨時從 revenue_raw 依登記的 blob 逐位重建（快取被清掉也一樣）；重建結果 sha 不符就拒絕。

每月程序（資料組；營收申報期限次月 10 日之後、--month 之前）：
  python3 -I -B build_revenue.py --register YYYY-MM     # 用 _index.tsv 當下的最新版產生新版本並登記（只准登記最後一版的下一個月）
  python3 -I -B build_revenue.py --ensure [YYYY-MM]     # 依登記重建（不存在才建）並核對 sha；不給月份＝全部
  python3 -I -B build_revenue.py --list
結束碼：0＝成功或已登記且逐位相同；2＝拒絕（來源不符、跳月、重建 sha 不符、同版本已登記但內容不同、登記檔不見或與鎖定檔不符）。"""
import sys, os, gzip, json, hashlib, argparse
from pathlib import Path
import numpy as np, pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_cache as BC                                     # noqa: E402

RS = BC.RS
RR = RS / 'raw' / 'tsd_extra' / 'revenue_raw'
LEDGER = HERE / 'revenue_versions.tsv'
LEDGER_COLS = ['version', 'file', 'sha256', 'rows', 'sources']
BASE_VERSION = '2026-09'                                     # tw_revenue_ext.csv 的最後一月
FIRST_NEW = pd.Period('2026-10', 'M')
MARKETS = (('twse', 'sii'), ('tpex', 'otc'))
EXCLUDE_NAME = r'KY|-DR$'


class RevError(Exception):
    code = 2


def git_blob_sha(data):
    return hashlib.sha1(b'blob %d\x00' % len(data) + data).hexdigest()


def lock_path(ledger=None):
    """登記檔的鎖定檔（D-185 n-5）：revenue_versions.tsv → revenue_versions.sha256。"""
    return Path(ledger or LEDGER).with_suffix('.sha256')


def _prefix_sha(lines, n):
    return hashlib.sha256(b''.join(lines[:1 + n])).hexdigest()


def verify_ledger(ledger=None):
    """登記檔對鎖定檔逐行核對（只增不改）。不符 → RevError（結束碼 2）。回傳資料列數。"""
    ledger = Path(ledger or LEDGER); lp = lock_path(ledger)
    data = ledger.read_bytes()
    if data and not data.endswith(b'\n'):
        raise RevError(f'{ledger.name} 最後一行沒有換行（不是經 --register 寫入的格式）')
    lines = data.splitlines(keepends=True); nrows = len(lines) - 1
    if not lp.exists():
        raise RevError(f'找不到登記檔的鎖定檔 {lp.name}（不使用登記檔；請人查原因）')
    ent = [x.split('\t') for x in lp.read_text(encoding='utf-8').splitlines() if x.strip() and not x.startswith('#')]
    if [e[0] for e in ent] != [str(i) for i in range(1, nrows + 1)] or any(len(e) != 2 for e in ent):
        raise RevError(f'{ledger.name} 有 {nrows} 個資料列，鎖定檔 {lp.name} 卻是 {len(ent)} 行（只准經 --register 追加）')
    bad = [e[0] for e in ent if _prefix_sha(lines, int(e[0])) != e[1]]
    if bad:
        raise RevError(f'{ledger.name} 的前 {bad[0]} 列與鎖定檔登記的 sha 不符（已登記的列被改過；不使用，請人查原因）')
    return nrows


def read_ledger(path=None):
    path = Path(path or LEDGER)
    if not path.exists():                                         # D-194 p-1：登記檔不見＝被動過，不當成「還沒登記」
        lp = lock_path(path)
        raise RevError(f'找不到營收登記檔 {path.name}（鎖定檔 {lp.name} {"還在" if lp.exists() else "也不在"}）；'
                       f'不使用、不重建，請人查原因並從版控還原（GOLIVE.txt 第三節 3）')
    verify_ledger(path)
    t = pd.read_csv(path, sep='\t', dtype=str, keep_default_na=False)
    if list(t.columns) != LEDGER_COLS:
        raise RevError(f'登記檔欄位不符：{list(t.columns)}')
    return t.to_dict('records')


def rev_dir(cache=None):
    return BC.cache_dir(cache) / 'revenue'


def version_path(v, cache=None):
    if v == BASE_VERSION:
        return BC.cache_dir(cache) / 'tw_revenue_ext.csv'
    return rev_dir(cache) / f'tw_revenue_s158_{v}.csv'


def _index():
    return pd.read_csv(RR / '_index.tsv', sep='\t', dtype=str).set_index('#source_path')


def source_bytes(month, mk, blob, ix=None):
    """revenue_hist 的某一版（以完整 blob sha 指定）→ 解壓後的原始位元組（核對 git blob sha）。"""
    ix = _index() if ix is None else ix
    sp = f'data/mops/revenue_hist/{month}_{mk}.csv'
    if sp not in ix.index:
        raise RevError(f'revenue_raw 沒有 {sp}')
    r = ix.loc[sp]
    f = RR / 'first' / 'mops' / 'revenue_hist' / f'{month}_{mk}.csv.gz' if blob == r['first_blob_sha'] else \
        RR / 'rev' / 'mops' / 'revenue_hist' / f'{month}_{mk}.csv.{blob[:12]}.gz'
    if not f.exists():
        raise RevError(f'revenue_raw 找不到 {sp} 的版本 {blob[:12]}（{f.relative_to(RS)}）')
    data = gzip.decompress(f.read_bytes())
    if git_blob_sha(data) != blob:
        raise RevError(f'{f.relative_to(RS)} 內容的 git blob sha 不是 {blob}')
    return data


def convert(data, month, mk, mm):
    import io
    h = pd.read_csv(io.BytesIO(data), dtype=str, keep_default_na=False)
    if not ((h['period'] == month).all() and (h['market'] == mk).all()):
        raise RevError(f'revenue_hist {month}_{mk} 的 period／market 欄不符')
    nm = h['name'].str.strip()
    h = h[~nm.str.contains(EXCLUDE_NAME, regex=True)]
    if h['stock_id'].duplicated().any():
        raise RevError(f'revenue_hist {month}_{mk} 有重複代號')
    rev = pd.to_numeric(h['當月營收'].str.replace(',', '', regex=False).str.strip(), errors='coerce').astype(float)
    return pd.DataFrame(dict(month=f'{month}-01', market=mm, code=h['stock_id'].str.strip(), name=h['name'].str.strip(), revenue_k_twd=rev))


def build_version(v, blobs, cache=None):
    """blobs：{'YYYY-MM_twse': blob, ...}（2026-10～v 每月兩檔）。寫 version_path(v)，回傳 (路徑, sha, 列數)。"""
    BC_dir, _, _ = BC.ensure(cache)                               # 先確保延伸面板快取（含 tw_revenue_ext.csv）在而且 sha 對
    base = pd.read_csv(BC_dir / 'tw_revenue_ext.csv', dtype=str)
    ix = _index(); fr = []
    for m in pd.period_range(FIRST_NEW, pd.Period(v, 'M'), freq='M'):
        for mk, mm in MARKETS:
            key = f'{m}_{mk}'
            if key not in blobs:
                raise RevError(f'缺 {key} 的來源版本')
            fr.append(convert(source_bytes(str(m), mk, blobs[key], ix), str(m), mk, mm))
    new = pd.concat(fr, ignore_index=True)
    if new.duplicated(['month', 'market', 'code']).any():
        raise RevError('新月份有重複的 (月, 市場, 代號)')
    out = pd.concat([base, new.astype({'revenue_k_twd': float})], ignore_index=True)[list(base.columns)]
    p = version_path(v, cache); p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f'.tmp{os.getpid()}')
    out.to_csv(tmp, index=False)
    os.replace(tmp, p)
    return p, BC.sha_file(p), int(len(out))


def latest_blobs(v):
    ix = _index(); out = {}
    for m in pd.period_range(FIRST_NEW, pd.Period(v, 'M'), freq='M'):
        for mk, _ in MARKETS:
            sp = f'data/mops/revenue_hist/{m}_{mk}.csv'
            if sp not in ix.index:
                raise RevError(f'revenue_raw 還沒有 {m} 的 {mk} 彙總表（資料不足，不登記）')
            out[f'{m}_{mk}'] = ix.loc[sp, 'latest_blob_sha']
    return out


def parse_sources(s):
    return dict(x.split('=') for x in s.split(';') if x)


def ensure_version(v, cache=None, ledger=None):
    """已登記版本 v 的檔：不存在 → 依登記的 blob 重建；sha 必須等於登記值，否則 RevError。回傳路徑。"""
    rows = {r['version']: r for r in read_ledger(ledger)}
    if v not in rows:
        raise RevError(f'營收檔版本 {v} 沒有登記（{Path(ledger or LEDGER).name}）')
    r = rows[v]; p = version_path(v, cache)
    if v == BASE_VERSION:
        try:
            BC.ensure(cache)
        except BC.BuildError as e:
            raise RevError(str(e))
    elif not p.exists():
        build_version(v, parse_sources(r['sources']), cache)
    got = BC.sha_file(p)
    if got != r['sha256']:
        raise RevError(f'營收檔 {p} 的 sha {got[:12]}… 不等於登記值 {r["sha256"][:12]}…（不使用；請人查原因）')
    return p


def register(v, cache=None, ledger=None):
    rows = read_ledger(ledger)
    have = {r['version']: r for r in rows}
    if v in have:
        p = ensure_version(v, cache, ledger)
        return dict(result='identical', version=v, file=str(p), sha256=have[v]['sha256'])
    if not rows:                                                  # D-194 p-1：不丟 IndexError
        raise RevError('營收檔登記是空的（沒有任何版本列）；不登記，請人查原因')
    last = pd.Period(rows[-1]['version'], 'M')
    if pd.Period(v, 'M') != last + 1:
        raise RevError(f'只能登記最後一版（{last}）的下一個月；收到 {v}')
    blobs = latest_blobs(v)
    p, sha, n = build_version(v, blobs, cache)
    p2, sha2, _ = build_version(v, blobs, cache)                  # 同一組來源再建一次：必須逐位相同（決定性）
    if sha2 != sha:
        raise RevError('同一組來源重建兩次 sha 不同（不登記）')
    src = ';'.join(f'{k}={b}' for k, b in sorted(blobs.items()))
    ledger = Path(ledger or LEDGER)
    with open(ledger, 'a', encoding='utf-8', newline='') as f:
        f.write('\t'.join([v, p.name, sha, str(n), src]) + '\n')
    lines = ledger.read_bytes().splitlines(keepends=True)          # n-5：鎖定檔追加一行（新的前段 sha），再核對一次
    with open(lock_path(ledger), 'a', encoding='utf-8', newline='') as f:
        f.write(f'{len(lines) - 1}\t{_prefix_sha(lines, len(lines) - 1)}\n')
    verify_ledger(ledger)
    return dict(result='registered', version=v, file=str(p), sha256=sha, rows=n)


def registered_versions(ledger=None):
    return [r['version'] for r in read_ledger(ledger)]


def latest_version(ledger=None):
    rows = read_ledger(ledger)
    if not rows:
        raise RevError('營收檔登記是空的')
    return rows[-1]['version']


def previous_version(v, ledger=None):
    vs = [r['version'] for r in read_ledger(ledger)]
    older = [x for x in vs if pd.Period(x, 'M') < pd.Period(v, 'M')]
    return older[-1] if older else None


def revenue_diff(new_csv, prev_csv):
    """新營收檔與前一版比：前一版已有的月份（≤ 前一版最後一月）中，(月, 市場, 代號) 只在一邊、或營收數值不同的筆數。只記錄。"""
    a = pd.read_csv(prev_csv, dtype=str, usecols=['month', 'market', 'code', 'revenue_k_twd'])
    b = pd.read_csv(new_csv, dtype=str, usecols=['month', 'market', 'code', 'revenue_k_twd'])
    last = a['month'].max(); b = b[b['month'] <= last]
    m = a.merge(b, on=['month', 'market', 'code'], how='outer', suffixes=('_a', '_b'), indicator=True)
    va = pd.to_numeric(m['revenue_k_twd_a'], errors='coerce').to_numpy(); vb = pd.to_numeric(m['revenue_k_twd_b'], errors='coerce').to_numpy()
    same = (m['_merge'] == 'both').to_numpy() & ((va == vb) | (np.isnan(va) & np.isnan(vb)))
    d = m[~same]
    return dict(n_diff=int(len(d)), prev_last_month=last[:7], months=sorted(d['month'].str[:7].unique().tolist()))


def main(argv=None):
    ap = argparse.ArgumentParser(description='S158 月營收檔：固定來源、每月產生與登記')
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--register'); g.add_argument('--ensure', nargs='?', const='ALL'); g.add_argument('--list', action='store_true')
    ap.add_argument('--cache-dir', default=None)
    a = ap.parse_args(argv)
    try:
        if a.register:
            res = register(a.register, a.cache_dir)
        elif a.ensure:
            vs = [r['version'] for r in read_ledger()] if a.ensure == 'ALL' else [a.ensure]
            res = {v: str(ensure_version(v, a.cache_dir)) for v in vs}
        else:
            res = read_ledger()
            for r in res:
                r['sources'] = f'{len(parse_sources(r["sources"]))} 個來源檔'
    except (RevError, BC.BuildError) as e:
        print(json.dumps(dict(result='refused', reason=str(e)), ensure_ascii=False))
        return 2
    print(json.dumps(res, ensure_ascii=False, indent=1, default=str))
    return 0


if __name__ == '__main__':
    sys.exit(main())
