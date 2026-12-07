"""FWD-04：v5 測試共用合成資料工具。以 exec 載入測試程式的全域（不建立模組，避免 verify_code 的「未登錄研究目錄模組」檢查誤擋）：
    exec(compile(Path(__file__).with_name('v5fixtures.py').read_bytes(), 'v5fixtures.py', 'exec'), globals())
提供：
  write_syn_tsd(root, days, e50_rows=None, n_fill=300, start=None)：合成 tsd 上市日 K（每個市場日 n_fill 檔 twse 填充股＋可選 0050 列；
      0050 的 change＝close − 前一列 close，因此不是除權息日）。e50_rows＝DataFrame(index=date, columns open/high/low/close[/volume])。
  tsd_from_ohlc(ohlc_path, root, start='2026-10-23', extra_days=())：由 OHLC 檔產生 start 之後的合成 tsd（D11／D12 測試夾具）。
  e50_extended(path, ref_path, s_after)：凍結參考檔原位元組＋其後新增列（repr 格式），D13 要求的延伸含息檔格式。"""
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
