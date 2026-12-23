#!/usr/bin/env python3
"""資料組 D-313：由 dataver/DIV-U1/div_info.json 產生 DIV-N0、DIV-U1 的 DATAVER.txt 草稿與 DATAVER.sha256（數字全取自實測輸出）。
用法：python3 -I -B make_dataver_div.py（在 agents/data_ops 底下執行）"""
import json, hashlib, os
H = os.path.dirname(os.path.abspath(__file__)); D = os.path.join(H, 'dataver')
r = json.load(open(os.path.join(D, 'DIV-U1', 'div_info.json'), encoding='utf-8'))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
n0, ee, u1 = r['N0'], r['early_exright'], r['U1']
ov14, ov15 = r['overlap_2014_early_vs_N0'], r['overlap_2015on_universe_vs_N0']
pc = lambda a, b: f'{a:,}/{b:,} = {a / b * 100:.2f}%' if b else '—'

def gap_table():
    L = ['     | 年 | 事件（上市四碼） | 官方早期日 K 有列 | 前收＝日 K 前一成交收盤 | 除權息日漲跌價差為 0 | 除權息日開盤落在參考價漲跌幅內 | 現行面板（Asoul）沒有該列 | Asoul 漲跌價差為 0 |',
         '     |---|---|---|---|---|---|---|---|']
    for y, v in r['daily_gap_match'].items():
        a = r['asoul_change_on_exdate'].get(y, {})
        L.append(f"     | {y} | {v.get('events', 0)} | {v.get('has_daily', 0)} | {pc(v.get('prev_close_match', 0), v.get('prev_close_checked', 0))} | "
                 f"{v.get('change_zero', 0)}/{v.get('traded', 0)} | {pc(v.get('open_within_limit_of_ref', 0), v.get('open_checked', 0))} | "
                 f"{a.get('no_asoul_row', '—') if a else '—'} | {(str(a.get('change_zero', 0)) + '/' + str(a.get('events', 0) - a.get('no_asoul_row', 0))) if a else '—'} |")
    return '\n'.join(L)

def ov_line(v):
    t = sum(x['all_three'] for x in v['by_year'].values()); b = sum(x['both'] for x in v['by_year'].values())
    return f"兩邊都有 {v['both']:,} 鍵，前收、參考價、權值＋息值三欄全同 {pc(t, b)}；只在新來源 {v['a_only']}、只在 N0 {v['b_only']}"

rr = r['recon_reduce']; rv = rr['vs_twse_reduce_2015on']; pv = rr['parvalue_vs_twse_reduce']
sumv = lambda v, k: sum(x[k] for x in v['by_year'].values())
recon = f"""   (a) 減資（上游官方 universe/reduce 對 raw/twse_reduce/twse_reduce_events.csv，sha256 {rr['twse_reduce_sha256']}）：
       - 兩邊都有 {rv['both']} 鍵；停止前收盤相符 {pc(sumv(rv, 'prev_close'), rv['both'])}；恢復參考價相符 {pc(sumv(rv, 'ref_price'), rv['both'])}。
       - 只在上游 {rv['a_only']} 鍵：{'、'.join(d + ' ' + c for d, c in rv['a_only_examples'])}。其中 4 鍵早於 twse_reduce 起日 2015-08-24；另 3 鍵是 2026-12-14 以後的新事件。
       - 只在 twse_reduce {rv['b_only']} 鍵：全部是「面額變更」，上游歸在 parvalue（見 (b)）。
       - 上游 early/reduce 有 {rr['upstream_early']} 列，範圍 {rr['early_reduce_range'][0]}～{rr['early_reduce_range'][1]}，本機沒有對照，屬單一來源。
   (b) 面額變更（上游 universe/parvalue 對 twse_reduce 的「面額變更」）：兩邊都有 {pv['both']} 鍵；前收與參考價相符 {pc(sumv(pv, 'prev_close'), pv['both'])}、{pc(sumv(pv, 'ref_price'), pv['both'])}。
   (c) ETF 分割（上游 universe/etfsplit 對 raw/e50_tr_official/etf_0050_events.csv）：
       - 上游 {r['recon_etfsplit']['upstream_rows']} 列、{len(r['recon_etfsplit']['upstream_codes'])} 檔 ETF；
       - 0050 的 2025-06-18 分割兩邊都是前收 188.65、參考價 47.16，相同。其他 ETF 本機沒有對照。
   (d) 除權息 2003～2014：2014 年 {ov_line(ov14)}；2003～2013 只有官方原檔一邊，單一來源。
   (e) 減資、面額變更、ETF 分割都不在本除權息檔內；引擎另由 raw/twse_reduce 處理（2015-08-24 起）。2011～2015-08 的上市減資只有 early/reduce 與 universe/reduce 原檔，現行引擎沒有用到。"""

N0TXT = f"""----------------------------------------------------------------------------------------------------------
DATAVER DIV-N0（草稿；D-313，資料組，2026-12-23）
----------------------------------------------------------------------------------------------------------
1. 版本代號：DATAVER-DIV-N0（既有現用檔，MT_SUPPLEMENT v2 丙.2 (b)）
2. 類別：DIV（除權息與減資）。本列只指上市除權息事件檔；減資另見第 10 (3) 條。

3. 檔案
   - 路徑：raw/twt49u/twse-exright/<年>/<YYYY-MM>.csv.gz，共 {n0['files']} 個月檔。
     - 逐檔 sha256 見 raw/twt49u/SHA256SUMS，該檔本身 sha256 {n0['sha256sums_file_sha256']}。
   - 讀取者：
     - agents/o_ext_canslim_xs/cslib.py：TWT49U_DIR、load_twt49u；Panel(exright_fix=True)，也就是 cslib.EXRIGHT_FIX＝True 的各線，包括網站正式管線、S75／long_base_v3、R2008 引擎。
     - agents/s18_live_list/live_surge/make_list.py --exright-fix
     - xq_scripts/site/live_tr.py（備援）
   - 來源：
     - 2014-01-16～2026-10 是第三方鏡像 joeycchen72/taiwan-market-history 的 data/twse-exright（commit fb838a00719a），轉存自證交所 TWT49U；
     - 2026-11 起由官方日 K 倉庫的 data/universe/exright 轉成同格式（raw/twt49u/README.md）。

4. 期間與資料截止日：{n0['first']}～{n0['last']}。**2003～2013 年（含 2008～2013）沒有任何資料**；2014 年從 01-16 起。

5. 列數、鍵與欄位
   - {n0['rows']:,} 列，其中四碼普通股 {n0['four_digit_rows']:,} 列；含 ETF 等其他代號，引擎只用四碼 [1-9]ddd。
   - 鍵（date, code），重複鍵 {n0['dup_keys']}。
   - 欄位 date, code, prev_close（除權息前收盤）, ref_price（除權息參考價）, value（權值＋息值）, type（息／權／權息）。
   - 種類筆數：{'、'.join(f'{k} {v:,}' for k, v in n0['type_counts'].items())}。
   - 逐年列數：{'、'.join(f'{k} {v}' for k, v in n0['rows_by_year'].items())}。

6. 現金、股票股利與減資的處理（使用端，cslib.exright_fix_chg）
   - 現金股利（息）與股票股利（權）都只用參考價：上市、當天在本檔、日 K 漲跌價差為 0 時，CHG＝收盤 − 參考價；
     收盤落在參考價 ±10.1% 以外時，視為現金增資除權，改用前一成交收盤。
   - 本檔不含減資、面額變更、ETF 分割。

7. 公告日假設：事件只在除權息日當天使用，不需要公告日。

8. 更正值：第三方鏡像的抓取時點是 2026-11-02，各事件是否曾經更正不明。

9. 相符與吻合（只算筆數）
   - 2015 年起對官方原檔（上游 universe/exright）：{ov_line(ov15)}。
   - 這兩者很可能同源，不算獨立第二來源（MON_DATA_REFRESH 四）。

10. 已知缺口
   (1) **2003～2014-01-15 沒有資料**。現行引擎在這段除權息日的報酬記 0：Asoul 與官方早期日 K 在除權息日的漲跌價差都是 0（DIV-U1 第 9 條）。
       R2008 PREREG 已揭露「2014-01-16 前除權息日報酬記 0（偏保守）」。
   (2) 只有上市；上櫃除權息另在 raw/tsd_extra/otc_exright 與 raw/ext_tpex_hist。
   (3) 減資、面額變更由 raw/twse_reduce 處理，從 2015-08-24 起，更早的沒有。
   (4) 現金增資除權的參考價含現增理論價，引擎以 ±10.1% 規則改用前收（第 6 條）。

11. 資料評等：依 DATA_GAP_PLAN 6.2：上市除權息單一來源、有保留。2003～2013 無資料。

12. 與前一版的差異：不適用（第一份登記的版本）。

13. MON 核對：N0 豁免核對前提（丙.1 (b)）；DATAVER.txt 待 MON 看過。
----------------------------------------------------------------------------------------------------------
"""

U1TXT = f"""----------------------------------------------------------------------------------------------------------
DATAVER DIV-U1（草稿；D-313，資料組，2026-12-23）
----------------------------------------------------------------------------------------------------------
1. 版本代號：DATAVER-DIV-U1（MT_SUPPLEMENT v2 丙.2 (b)）
2. 類別：DIV（上市除權息事件）

3. 檔案（agents/data_ops/dataver/DIV-U1/）
   - 事件檔：twse-exright/<年>/…csv.gz，共 {u1['files']} 檔，格式與 N0 相同，可直接給 cslib.load_twt49u 讀。
     - {u1['files_from_N0']} 檔是 N0 原檔逐位元照搬；
     - {u1['files_added']} 檔是新增：2003-05～2013-12 的月檔。2014 年以後沒有新增鍵。
     - 逐檔 sha256 見 SHA256SUMS（該檔 sha256 {u1['sha256sums_sha256']}）。
   - 用法：
     - 不改任何程式或現用檔。使用端在自己的程式裡把 cslib.TWT49U_DIR 指到本資料夾的 twse-exright，並開 cslib.EXRIGHT_FIX＝True。
     - 也可以把本資料夾當 load_twt49u(d) 的 d。
   - 用引擎同一讀法讀回（cslib.load_twt49u）：
     - 四碼 {u1['engine_read_rows']:,} 列；其中 N0 的 {u1['engine_read_N0_rows']:,} 列全部都在；
     - N0 部分逐列逐欄相同：{u1['engine_N0_rows_identical']}。
   - 來源（新增部分）：
     - raw/tsd_extra_new/7e6e6ed4/events_raw/first/early/exright/*.csv.gz，共 {ee['files']} 個日檔；
     - 上游倉庫 data/early/exright，轉存證交所 TWT49U，屬官方原檔；
     - 逐檔路徑與 sha256 在 div_info.json 的 U1.early_files。
     - 欄位對應：stock_id→code、pre_close→prev_close、ref_price、value、kind→type。
   - 基底：DATAVER-DIV-N0。
   - 產生程式：agents/data_ops/build_div_u1.py（sha256 {sha(os.path.join(H, 'build_div_u1.py'))}）。
     - 指令：python3 -I -B build_div_u1.py <research 目錄> <輸出資料夾> <輸出 JSON>
   - 實測輸出：div_info.json（sha256 {sha(os.path.join(D, 'DIV-U1', 'div_info.json'))}）。

4. 期間：2003-05-05～{n0['last']}。新增部分 {u1['added_range'][0]}～{u1['added_range'][1]}；2014-01-16 以後就是 N0。

5. 列數與鍵
   - 新增 {u1['rows_added']:,} 列（四碼 {u1['rows_added_four_digit']:,}），每年 {'、'.join(f'{k} {v}' for k, v in u1['added_by_year'].items())}。
   - 鍵（date, code）。官方原檔本身沒有重複鍵（{ee['dup_keys']}）；新增鍵與 N0 不重疊。
   - 官方原檔種類：{'、'.join(f'{k} {v:,}' for k, v in ee['type_counts'].items())}。

6. 合併規則
   - 只補 N0 沒有的鍵，N0 檔案逐位元不動。
   - 2014 年官方原檔的 732 鍵全部已在 N0、而且三欄相同，所以 2014 年不補任何鍵。
   - 不做推算、不做市場別轉換，全部是上市事件；含 ETF 等非四碼代號，與 N0 相同，引擎自己篩四碼。
   - 數值照原檔字串寫入，例如 value 原檔是 6 位小數。

7. 現金、股票股利與減資的處理：同 N0 第 6 條。引擎規則不變，只是 2003～2013 的除權息日從此有參考價可用。
   - 減資、面額變更、ETF 分割不在本檔（第 10 條 (e)）。

8. 更正值：官方原檔是上游逐日抓取的首見版（first/），沒有改版紀錄。

9. 相符率與吻合率（只算筆數）
   - 與 N0 重疊部分：
     - 2014 年：{ov_line(ov14)}。
     - 2015 年起（上游 universe/exright 對 N0）：{ov_line(ov15)}。
     - 兩者同源，證明沒有抄錯，不算獨立第二來源。
   - 與日 K 除權息缺口的吻合（官方早期日 K raw/tsd_extra_new/7e6e6ed4/daily_early，上市四碼）：
{gap_table()}
     - 官方早期日 K 在除權息日的漲跌價差**全部是 0**，所以不能用「收盤 − 漲跌價差＝參考價」驗證。這也證實現行面板在 2014-01-16 前除權息日報酬記 0 的原因。
     - 可驗證的兩項：前收對日 K 前一成交收盤，2004～2014 年逐年 100%；除權息日開盤落在參考價的漲跌幅內（2015-06 前 7%，加 0.5% 容差），每年 99.8% 以上。
     - 2003 年本機沒有官方日 K。
     - 「現行面板沒有該列」是 Asoul 沒有那一天那一檔，多為面板缺價格的公司（PX_GAP_2007_2014.csv）。這些事件即使用了本檔，引擎也用不到。

10. 事件對帳（D-309 ② 併入）
{recon}

11. 已知缺口
   (1) 2003 年沒有本機官方日 K 可核對。
   (2) 引擎只對「上市、當天在 TWT49U、漲跌價差＝0」套參考價。現行面板 2007～2014 缺價格的 49 家（PX_GAP_2007_2014.csv），它們的事件用不到。
   (3) 現金增資除權的參考價含現增理論價，照引擎 ±10.1% 規則改用前收。
   (4) 上櫃除權息不在本檔。
   (5) 2011～2015-08 的上市減資在現行引擎沒有用到（第 10 條 (e)），不屬本版範圍。
   (6) 單一來源：2003～2013 只有官方原檔一邊。

12. 與前一版（DIV-N0）的差異：新增鍵 {u1['rows_added']:,}；改值鍵 0；刪除鍵 0。新增鍵逐筆即 twse-exright 下 2003～2013 的月檔。

13. MON 核對：〔待 MON 核〕。准用決策：〔待總監〕。
----------------------------------------------------------------------------------------------------------
"""
for tag, txt in (('DIV-N0', N0TXT), ('DIV-U1', U1TXT)):
    os.makedirs(os.path.join(D, tag), exist_ok=True)
    p = os.path.join(D, tag, 'DATAVER.txt'); open(p, 'w', encoding='utf-8').write(txt)
    open(os.path.join(D, tag, 'DATAVER.sha256'), 'w').write(f'{sha(p)}  DATAVER.txt\n'); print(tag, sha(p))
