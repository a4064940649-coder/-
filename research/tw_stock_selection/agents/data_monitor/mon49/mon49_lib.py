# -*- coding: utf-8 -*-
"""MON-49 稽核員自寫共用函式（不 import data_panel/scripts_v2 任何程式）。
只讀：data_panel/panel、data_panel/panel_v2、raw/tsd_extra/daily、raw/twt49u、raw/twse_reduce、raw/pre2015、
agents/integrate_o6/data/taiex_twii.csv、agents/o_pit_margin_qfii_inventory2/raw/joeyc_mi_index_4digit_2014_2026.parquet（第二上游 MI_INDEX）、
scratchpad s75/cache_cont/panel_cs.npz。執行一律 python3 -I -B。
"""
import glob, os
from pathlib import Path
import numpy as np, pandas as pd
import pyarrow.parquet as pq

ROOT = Path('/home/user/-/research/tw_stock_selection')
P1 = ROOT / 'data_panel' / 'panel'
P2 = ROOT / 'data_panel' / 'panel_v2'
RAW = ROOT / 'raw'
OUT = ROOT / 'agents' / 'data_monitor' / 'mon49'
SP = Path('/tmp/claude-0/-home-user/4a4e211a-f98b-5aa5-8802-26f871eea688/scratchpad')
PCS = SP / 's75' / 'cache_cont' / 'panel_cs.npz'
JOEYC = ROOT / 'agents/o_pit_margin_qfii_inventory2/raw/joeyc_mi_index_4digit_2014_2026.parquet'
FIELDS = ['close_raw', 'open', 'high', 'value', 'adj', 'ret', 'flag', 'src']
G_LO, G_HI = pd.Timestamp('2024-01-02'), pd.Timestamp('2024-02-05')


def panel(which, names=FIELDS):
    d = P1 if which == 1 else P2
    out = {}
    for n in names:
        t = pq.read_table(d / f'{n}.parquet').to_pandas()
        t.index = pd.DatetimeIndex(t.index)
        out[n] = t
    return out


def tsd(ym_lo, ym_hi, cols=('date', 'code', 'market', 'open', 'high', 'close', 'volume', 'amount', 'change')):
    fs = [f for f in sorted(glob.glob(str(RAW / 'tsd_extra/daily/*/*.parquet'))) if ym_lo <= Path(f).stem <= ym_hi]
    d = pd.concat([pq.read_table(f, columns=list(cols)).to_pandas() for f in fs], ignore_index=True)
    d['date'] = pd.to_datetime(d['date'])
    d['code'] = d['code'].astype(str)
    return d


def exright():
    ex = pd.concat([pd.read_csv(f, dtype={'code': str}) for f in sorted(glob.glob(str(RAW / 'twt49u/twse-exright/*/*.csv.gz')))], ignore_index=True)
    ex['date'] = pd.to_datetime(ex['date'])
    return ex


def reduce_ev():
    r = pd.read_csv(RAW / 'twse_reduce/twse_reduce_events.csv', dtype={'code': str})
    r['date'] = pd.to_datetime(r['date'])
    return r


def joeyc():
    j = pq.read_table(JOEYC).to_pandas()
    j['date'] = pd.to_datetime(j['date']); j['code'] = j['code'].astype(str)
    return j
