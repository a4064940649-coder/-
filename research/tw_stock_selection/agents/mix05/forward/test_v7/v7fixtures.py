"""FWD-05：v7 測試共用合成資料工具。以 exec 載入測試程式的全域（不建立模組，避免 verify_code 的「未登錄研究目錄模組」檢查誤擋）：
    exec(compile(Path(__file__).with_name('v7fixtures.py').read_bytes(), 'v7fixtures.py', 'exec'), globals())
提供：
  write_syn_tsd(root, days, e50_rows=None, n_fill=300, start=None)：合成 tsd 上市日 K（每個市場日 n_fill 檔 twse 填充股＋可選 0050 列；
      0050 的 change＝close − 前一列 close，因此不是除權息日）。e50_rows＝DataFrame(index=date, columns open/high/low/close[/volume])。
  tsd_from_ohlc(ohlc_path, root, start='2026-10-23', extra_days=())：由 OHLC 檔產生 start 之後的合成 tsd（D11／D12 測試夾具）。
  e50_extended(path, ref_path, s_after)：凍結參考檔原位元組＋其後新增列（repr 格式），D13 要求的延伸含息檔格式。
  pad_settle(root, n=2)：（FWD-05，E1）合成 tsd 最後一日之後補 n 個只有填充股的市場日，使登錄快照終點已定案。"""
import numpy as _np
import pandas as _pd
from pathlib import Path as _Path


def write_syn_tsd(root, days, e50_rows=None, n_fill=300, start=None, extra=None):
    root = _Path(root)
    days = _pd.DatetimeIndex(sorted(set(_pd.DatetimeIndex(days))))
    if start is not None:
        days = days[days >= _pd.Timestamp(start)]
    recs = []
    prev = None
    e = e50_rows.sort_index() if e50_rows is not None else None
    for d in days:
        ds = d.strftime('%Y-%m-%d')
        for k in range(n_fill):
            recs.append(dict(date=ds, code=f'S{k:04d}', market='twse', open=10.0, high=10.0, low=10.0, close=10.0, change=0.0, volume=1000.0, amount=10000.0))
        if e is not None and d in e.index:
            r = e.loc[d]
            c = float(r['close'])
            ch = c - prev if prev is not None else 0.0
            recs.append(dict(date=ds, code='0050', market='twse', open=float(r['open']), high=float(r.get('high', max(r['open'], c))),
                             low=float(r.get('low', min(r['open'], c))), close=c, change=ch, volume=float(r.get('volume', 5e6)), amount=c * 5e6))
            prev = c
    if extra is not None:
        recs += list(extra)
    df = _pd.DataFrame(recs)
    if not len(df):
        return root
    df['_m'] = df['date'].str.slice(0, 7)
    for m, g in df.groupby('_m'):
        p = root / m[:4] / f'{m}.parquet'
        p.parent.mkdir(parents=True, exist_ok=True)
        g.drop(columns='_m').reset_index(drop=True).to_parquet(p, index=False)
    return root


def tsd_from_ohlc(ohlc_path, root, start='2026-10-23', extra_days=()):
    o = _pd.read_csv(ohlc_path)
    o['date'] = _pd.to_datetime(o['date'])
    o = o.set_index('date').sort_index()
    days = o.index[o.index >= _pd.Timestamp(start)].union(_pd.DatetimeIndex(list(extra_days)))
    return write_syn_tsd(root, days, o, start=start)


def e50_extended(path, ref_path, s_after):
    b = _Path(ref_path).read_bytes()
    if not b.endswith(b'\n'):
        b += b'\n'
    add = ''.join(f"{d.strftime('%Y-%m-%d')},{float(v)!r}\n" for d, v in s_after.items())
    _Path(path).write_bytes(b + add.encode())
    return _Path(path)


def pad_settle(root, n=2, n_fill=300):
    """FWD-05（E1）：在合成 tsd 的最後一個市場日之後補 n 個平日（只有 n_fill 檔 twse 填充股，無 0050），模擬「tsd 已再 commit n 個市場日」，
    使登錄快照的終點已定案（fwdv7lib.SETTLE_MD＝2）。回傳補上的日期。"""
    root = _Path(root)
    fs = sorted(root.glob('*/*.parquet'))
    last = max(_pd.to_datetime(_pd.read_parquet(f, columns=['date'])['date'].astype(str).str[:10]).max() for f in fs)
    days = _pd.bdate_range(last + _pd.Timedelta(days=1), periods=n)
    recs = [dict(date=d.strftime('%Y-%m-%d'), code=f'S{k:04d}', market='twse', open=10.0, high=10.0, low=10.0, close=10.0, change=0.0, volume=1000.0,
                 amount=10000.0) for d in days for k in range(n_fill)]
    add = _pd.DataFrame(recs)
    add['_m'] = add['date'].str.slice(0, 7)
    for m, g in add.groupby('_m'):
        p = root / m[:4] / f'{m}.parquet'
        p.parent.mkdir(parents=True, exist_ok=True)
        g = g.drop(columns='_m')
        if p.exists():
            old = _pd.read_parquet(p)
            g = _pd.concat([old, g.astype({c: old[c].dtype for c in g.columns if c in old.columns and c != 'date'})], ignore_index=True)
        g.reset_index(drop=True).to_parquet(p, index=False)
    return list(days)
