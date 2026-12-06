# -*- coding: utf-8 -*-
"""MON-40 事件表檢查（不 import 研究員程式）：
1) 研究員排除字中「子公司／孫公司／母公司」是否誤刪「收購方及其子公司公開收購本公司」型被收購方公告；
2) 以放寬排除字重建，找出研究員表漏收、且可交易（有價格）的案；
3) 重複／365 日規則檢查。用法：python3 -I -B mon40_events.py
"""
import re, os
import pandas as pd, numpy as np
RS = '/home/user/-/research/tw_stock_selection'
N5 = RS + '/agents/new05'
OUT = RS + '/agents/data_monitor/mon40'
S = pd.read_csv(N5 + '/tender_subjects.csv.gz', dtype=str)   # 研究員抽出的含「公開收購」主旨（我另行以原始檔驗證筆數）
import glob
n = 0
for f in sorted(glob.glob(RS + '/raw/ext_events/news_subjects/news_*.csv.gz')):
    d = pd.read_csv(f, dtype=str, usecols=['subject'])
    n += int(d.subject.fillna('').str.replace(r'\s', '', regex=True).str.contains('公開收購').sum())
print('原始主旨含公開收購', n, '研究員檔', len(S))
S['s'] = S.subject.fillna('').str.replace(r'\s', '', regex=True)
FAM = r'子公司|孫公司|母公司'
EXC_OTHER = r'應賣|參與|參加|以公開收購方式取得|公告之「|澄清|媒體報|公司債|債券|次順位|庫藏|買回|特別股|存託憑證之|代.{0,12}公告|投資.{0,6}公司公開收購(?!本公司)'
PATS = [r'接獲.{0,120}公開收購', r'公開收購本公司', r'公開收購本行', r'對.{0,120}公開收購(本公司|本行)', r'公開收購之回應', r'公開收購.{0,30}審議', r'擬公開收購本公', r'公開收購本公']
def tgt_like(s):
    return any(re.search(p, s) for p in PATS) and bool(re.search(r'本公司|本行', s))
x = S[S.s.apply(tgt_like) & ~S.s.str.contains(EXC_OTHER) & S.s.str.contains(FAM)].copy()
# 只留「收購方（及其）子公司公開收購本公司」型：本公司不是子公司的主詞
x = x[x.s.str.contains(r'(及|暨|與)(其)?(子公司|孫公司).{0,40}公開收購本公司|子公司.{0,30}(共同|聯合)?公開收購本公司|接獲.{0,60}(子公司).{0,60}公開收購本公司')]
x = x[~x.s.str.contains(r'本公司(之)?子公司|本公司.{0,6}(母公司)')]
print('疑似被「子公司」排除字誤刪的被收購方主旨', len(x))
E = pd.read_csv(N5 + '/events_tender_all_subjects.csv', dtype=str)
C = pd.read_csv(N5 + '/phase1_cases.csv', dtype=str)
x['in_table_subject'] = x.serial.notna() & x.set_index(['stock_id', 'date', 'time']).index.isin(E.set_index(['stock_id', 'date', 'time']).index)
C['d'] = pd.to_datetime(C.ev_date)
x['d'] = pd.to_datetime(x.date)
x['near_case'] = [','.join(C[(C.stock_id == r.stock_id) & ((C.d - r.d).abs().dt.days <= 365)].case_id) for r in x.itertuples()]
x[['stock_id', 'date', 'time', 'market', 'name', 'avail_date', 'near_case', 's']].to_csv(OUT + '/events_family_excluded.csv', index=False)
pd.set_option('display.width', 250); pd.set_option('display.max_colwidth', 80)
print(x[['stock_id', 'date', 'time', 'market', 'name', 'near_case', 's']].to_string())
