#!/usr/bin/env python3
"""MIX-05 前推載入層 v2（FWD-01）。PREREG 第十節：延伸面板結構若需改載入層，只能改載入層、另存 sha 並揭露；引擎、規則、判定不得改。
本檔「不改」任何凍結程式：只把凍結載入函式 mix04lib_copy.load_real()（→ mix02_mixlib_copy.load_real → swinglib）讀檔的三個模組常數
換成資料組提供的延伸版路徑，再原樣呼叫：
  swinglib.CACHE        → 延伸面板快取資料夾（須含 panel_cs.npz、innov.npz、e50_ohlc.csv，結構與歷史快取相同）
  swinglib.E50_SPLICED  → 延伸版 0050 含息收盤檔（date, adj）
  swinglib.END＝mix02_mixlib_copy.END → 資料結束日（必須是面板內真實存在的最後使用日；signal_days 依此排除未完成月份）
其他輸入（本益比、處置／全額交割、月營收、財報、定存利率）沿用凍結程式內的固定路徑（資料組原地更新）。
若延伸面板結構不同（欄位、檔名、格式），必須改寫本檔 → 新 sha 入 CODE_v2（另版）＋ERRATA，並重跑 acceptance_check.py 通過後才可用。
一律 python3 -I -B；不寫任何檔。"""
import sys
from pathlib import Path
import pandas as pd

FWD = Path(__file__).resolve().parent
MIX5 = FWD.parent
sys.path.insert(0, str(MIX5))
import mix05lib as M  # noqa: E402
L = M.L
MX = M.MX
SL = MX.SL

PANEL_FILES = ('panel_cs.npz', 'innov.npz', 'e50_ohlc.csv')


def input_files(panel_cache=None, e50=None):
    pc = Path(panel_cache) if panel_cache else Path(SL.CACHE)
    e = Path(e50) if e50 else Path(SL.E50_SPLICED)
    return {**{f: pc / f for f in PANEL_FILES}, 'e50_spliced': e}


def configure(panel_cache=None, e50=None, end=None):
    """只改三個路徑／日期常數；回傳原值（restore 用）。"""
    old = dict(CACHE=SL.CACHE, E50=SL.E50_SPLICED, SL_END=SL.END, MX_END=MX.END)
    if panel_cache:
        SL.CACHE = Path(panel_cache)
    if e50:
        SL.E50_SPLICED = Path(e50)
    if end is not None:
        SL.END = MX.END = pd.Timestamp(end)
    return old


def restore(old):
    SL.CACHE, SL.E50_SPLICED, SL.END, MX.END = old['CACHE'], old['E50'], old['SL_END'], old['MX_END']


def panel_last_date(panel_cache=None):
    """可用的最後一日＝min(panel_cs.npz 最後一日, innov.npz 最後一日)（凍結 load_prices 要求兩者截到 END 後形狀相同）。"""
    import numpy as np
    pc = Path(panel_cache) if panel_cache else Path(SL.CACHE)
    with np.load(pc / 'panel_cs.npz', allow_pickle=False) as z:
        idx = pd.DatetimeIndex(z['IDX'])
    with np.load(pc / 'innov.npz', allow_pickle=False) as z:
        iidx = pd.DatetimeIndex(z['IDX'])
    if not idx[:len(iidx)].equals(iidx):
        raise ValueError('innov.npz 日期軸不是 panel_cs.npz 的前綴（面板結構不符，須改載入層）')
    return min(idx[-1], iidx[-1]), idx[idx <= min(idx[-1], iidx[-1])]


def load(panel_cache=None, e50=None, end=None):
    """以延伸版路徑呼叫凍結 load_real()。end＝None → 面板最後一日。回傳 (D, meta)。呼叫後常數維持設定值（同一程序內後續計算要用）。"""
    if end is None:
        end, _ = panel_last_date(panel_cache)
    configure(panel_cache, e50, end)
    D = L.load_real()
    meta = dict(panel_cache=str(SL.CACHE), e50=str(SL.E50_SPLICED), end=str(pd.Timestamp(end).date()),
                idx_first=str(D['IDX'][0].date()), idx_last=str(D['IDX'][-1].date()), n_days=int(len(D['IDX'])))
    return D, meta
