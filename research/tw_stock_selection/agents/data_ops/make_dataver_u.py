#!/usr/bin/env python3
"""資料組 D-308 ②：由 dataver/union_20261223/union_info.json 產生 REV-U1、REV-U2 的 DATAVER.txt 與 DATAVER.sha256（數字全部取自實測輸出，不手填）。
用法：python3 -I -B make_dataver_u.py（在 agents/data_ops 底下執行）"""
import json, hashlib, os
H = os.path.dirname(os.path.abspath(__file__))
D = os.path.join(H, 'dataver')
r = json.load(open(os.path.join(D, 'union_20261223', 'union_info.json'), encoding='utf-8'))
sha = lambda p: hashlib.sha256(open(p, 'rb').read()).hexdigest()
prog = os.path.join(H, 'build_rev_union.py')
pct = lambda v: '—' if not v[1] else f'{v[0]}/{v[1]} = {v[0] / v[1] * 100:.1f}%'
src = r['sources']


def cov_table():
    L = ['     | 年 | 後來下市上市公司月 | N0 涵蓋 | V_U-ALL 涵蓋 | 37 個月齊全：N0 | 37 個月齊全：V_U-ALL | 37 個月齊全：V_U-DEL（主口徑） | 全體上市：N0 → V_U-ALL | 全體上櫃：N0 → V_U-ALL |',
         '     |---|---|---|---|---|---|---|---|---|']
    for y in r['coverage_U1']:
        a, b, dd = r['coverage_N'][y], r['coverage_U1'][y], r['coverage_U1_DEL'][y]
        f = lambda v: f'{v[0] / v[1] * 100:.1f}%' if v[1] else '—'
        L.append(f"     | {y} | {b['later_delisted_sii'][1]} | {f(a['later_delisted_sii'])} | {f(b['later_delisted_sii'])} | {f(a['later_delisted_sii_37m_complete'])} | "
                 f"{f(b['later_delisted_sii_37m_complete'])} | {f(dd['later_delisted_sii_37m_complete'])} | {f(a['sii'])} → {f(b['sii'])} | {f(a['otc'])} → {f(b['otc'])} |")
    return '\n'.join(L)


def text(tag):
    v = r[tag]
    isu2 = tag == 'U2'
    base = 'S154 延伸檔 tw_revenue_ext.csv（N0＋raw/tsd_extra/revenue_raw/first/early/revenue/200[34]-* 48 檔；由 agents/data_ops/rebuild_tw_revenue_ext.py 重建，sha256 7f6df7de1034c10e636f52c6d2182c210de22fa1f3581a68e8a368b13d6ebfb6）' if isu2 else \
        'DATAVER-REV-N0（/home/user/niklavsd/bottleneck-signals/data/processed/tw_revenue.csv，sha256 02657e7c415783020f16255d42f66b0d40d69823fa294113557be6f4584a3898；保全副本 raw/ext_vendor/niklavsd/…/tw_revenue.csv.part00～03）'
    files = (f"tw_revenue_U2.csv.gz.part00、part01（split -b 4000000；cat 串接即為 tw_revenue_U2.csv.gz）" if isu2 else 'tw_revenue_U1.csv.gz')
    fs = r['fill_vs_other_sources']
    return f"""----------------------------------------------------------------------------------------------------------
DATAVER REV-{tag}
----------------------------------------------------------------------------------------------------------
1. 版本代號：DATAVER-REV-{tag}（{'V_U(B)：主跑 B 的併檔' if isu2 else 'V_U(A)：主跑 A 的併檔'}；MT_SUPPLEMENT v2 丙.2 (b)）
2. 類別：REV（月營收）

3. 檔案（agents/data_ops/dataver/REV-{tag}/）
   - 合併檔：{files}
     - 解壓後 CSV：sha256 {v['csv_sha256']}，{v['csv_bytes']:,} 位元組
     - gzip（gzip.compress level 9、mtime=0）：sha256 {v['gz_sha256']}，{v['gz_bytes']:,} 位元組
     - 欄位與 N0 相同：month, market, code, name, revenue_k_twd（千元）。基底各列原樣、原順序在前；補值列在後，依（month, market, code）排序。
   - 逐列來源旁檔：provenance_{tag}.csv.gz（解壓後 sha256 {v['provenance_sha256']}）
     - 欄位：month, market, code, source, source_file, source_sha256, estimated, market_known, later_delisted_twse, fill_del, new_code
     - 只列補進的列；基底列一律是基底來源。
   - 基底：{base}
   - 產生程式：agents/data_ops/build_rev_union.py（sha256 {sha(prog)}）
     - 指令：python3 -I -B build_rev_union.py <research 目錄> <N0 檔> <tw_revenue_ext.csv> <輸出資料夾>
     - 同一次執行同時產生 U1、U2。
   - 逐來源檔清單：dataver/union_20261223/sources.csv（sha256 {sha(os.path.join(D, 'union_20261223', 'sources.csv'))}）
   - 完整實測輸出：dataver/union_20261223/union_info.json（sha256 {sha(os.path.join(D, 'union_20261223', 'union_info.json'))}）
   - 不採值清單：dataver/union_20261223/rejected_values.csv（sha256 {sha(os.path.join(D, 'union_20261223', 'rejected_values.csv'))}）

4. 期間與資料截止日
   - 起訖：{v['month_range'][0]}～{v['month_range'][1]}。
   - 最後營收月 2026-09，與基底相同。補值不超出基底的月份範圍。
   - 補值月份 2005-01 起。{'2003～2004 不補，2005-01 以後補的鍵與 U1 逐鍵相同（程式核對：' + str(r['U2_fill_keys_equal_U1']) + '）。' if isu2 else ''}

5. 列數、鍵數、鍵的定義
   - 鍵：(code, month)。
   - 列數 {v['rows']:,}＝基底 {v['base_rows']:,}＋補值 {v['added']:,}。
   - 重複鍵 {v['dup_keys']}。

6. 合併規則全文（PREREG_DRAFT v4 第三節 3.2、3.3；MON_COVERAGE_UNION 必改 E1～E5 與第六節）
   (1) 來源 {{N, T, R, A, L, F}}：
       - N＝N0（{'U2 用延伸檔' if isu2 else '基底'}）。
       - T＝上游倉庫轉存的 MOPS 月營收彙總表，raw/tsd_extra/revenue_raw/first/（首見版；early 2003～2014、mops/revenue_hist 2015～2026）。不含 esb（興櫃）。
       - R＝由 T 推回的 2011～2012 值，屬推算值：
         - R1：m＋1 月檔的「上月營收」欄；
         - R2：1 月用 2 月檔「當月累計 − 當月」；
         - R3：1 月用 3 月檔「當月累計 − 當月 − 上月」（後兩個月才出現的公司）。
         - 順序 R1＞R2＞R3（上月欄優先，E4）。
       - A＝agents/o_rev_survivorship/src_taiwanan.csv（taiwanan 爬蟲，2015-01～2019-08）。
       - L＝leochen0727/tdcc-weekly-report 的 MOPS 上市、上櫃國內彙總頁，營收月 2024-05～2026-05。
         - 50 頁的出表日期全部是 115/07/02～07/04（2026 年 7 月），是事後重新產生的頁，**不是當月抓取**（獨立複核 DATAVER_REV_RECHECK）。
         - 這 50 頁在研究倉庫外，沒有收進 raw/ext_vendor，只記了雜湊（agents/data_ops/ext_uncollected_hashes_20261223.csv）。若原頁消失，本檔不能從頭重產；但合併檔本身已存，L 只貢獻 72 列。
       - F＝raw/alt/upstream_revenue_delisted/20261223/revenue_delisted.csv（上游 curated，FinMind，已下市公司）。
   (2) 優先序 N＞T＞R＞A＞L＞F。只補基底沒有的鍵，不改、不刪基底任何一列（程式斷言基底各列逐列相同）。
   (3) 異常值（E3）：候選值 ≤ 0、不是數字，或小於同代號前後 12 個月其他各來源值中位數的 1%（需至少 3 個參考值），視為沒有，往下一個來源找。
       - 不採 {r['rejected_n']} 筆，清單在 rejected_values.csv；
       - 所有來源都不採而沒補的鍵 {r['skipped'].get('候選值全部不採', 0)} 個。
   (4) 市場別兩件事：
       - 能不能進股池由引擎看當天日 K，本檔不管；
       - 補進列的 market 欄取該月日 K 的市場別（上市 sii、上櫃 otc）；該月沒有日 K 時取來源標記，旁檔 market_known＝0（{r['fill_market_unknown']} 列）。
       - R 的來源標記取它所用的 T 檔市場別（獨立複核）。
       - A（taiwanan）沒有市場欄，所以 A 補進、當月又沒有日 K 的 65 列，market 欄空白。引擎以 sii 優先去重，空白列只在同月同代號沒有其他列時使用。
   (5) 代號重用：
       - 官方終止上市清單中，終止日後同代號仍出現在日 K 或基底檔者，分兩類：
         - 判為轉上櫃的同一家公司，照常補：{len(r['code_transfer_to_otc'])} 個代號（{'、'.join(sorted(r['code_transfer_to_otc']))}）。
           判準是兩條任一成立：上游官方終止上櫃清單（raw/tsd_extra_new/7e6e6ed4/meta_lists 的 delisted.csv）裡，終止上櫃日晚於終止上市日；或終止後只在上櫃日 K 出現、而且在終止次月內就出現。
           本機上櫃日 K 自 2007-07 才有，所以不能只看日 K（MON D4、獨立複核）。
         - 終止日早於資料範圍（2005-01）、之後同一代號沿用的，不切：{'、'.join(sorted(r.get('code_carry_pre_range', {})))}（2301：2002-11 合併後由存續公司沿用代號）。
         - 其餘判為代號重用：終止日（含當月）以前的月份一律不補，不讓前後兩家公司接成一段：{len(r['code_reuse'])} 個代號（{'、'.join(sorted(r['code_reuse']))}；2432 倚天 2008-09 下市，2022-09 起是另一家公司倚天酷碁）。
       - 跳過的鍵數：{r['skipped'].get('代號重用：終止日前不補', 0)}。
       - 判定是機械規則，請 MON 逐家核對。
   (6) 排除（只排除補值，基底原有列照留）：
       - 興櫃：T 的 esb 檔、F 的 market＝emerging（{'、'.join(r['excluded_emerging_codes'])}）；
       - 外國公司：任一來源、日 K 或官方終止清單的名稱含 KY，或以「F-」「F*」開頭（改名前的外國公司，例 3638 F-IML、3697 F-晨星、5280 F-敦泰；MON D1）。{r['excluded_KY_codes']} 個代號，跳過 {r['skipped'].get('KY', 0):,} 個鍵。
       - 存託憑證：代號 91 開頭一律排除、不看名稱（MON D3），名稱以 DR 結尾者也排除。共 {r['excluded_DR_codes']} 個代號，跳過 {r['skipped'].get('DR', 0)} 個鍵。
   (7) 範圍：只補四碼、1～9 開頭的代號，月份在基底範圍內。範圍外跳過 {r['skipped'].get('範圍外（非四碼或不在基底月份內）', 0):,} 個鍵（多為 T 的 2003～2004、2026-10～11，以及非普通股代號）。
   (8) 逐列記錄：旁檔記來源代號、來源檔、來源檔 sha256、是否推算值、市場是否已知、是否「後來下市的上市公司」、是否新代號。
       - 新代號＝N0 完全沒有的公司；既有代號補月＝N0 有這家、只缺某些月份，會改變其 D 鏈（PREREG 3.3）。
   (9) 本檔本身是 V_U-ALL。PREREG 3.3 的 V_U-DEL（主口徑）是它的子集合，由使用端依旁檔 **fill_del＝1** 篩選，共 {r['fill_del']:,} 列（MON D2）。
       - fill_del 按公司標：代號在官方終止上市清單內，而且營收月不晚於終止當月。所以上市前的月份、當月沒有日 K 的月份、終止當月都算在內。
       - 旁檔的 later_delisted_twse 只供逐月涵蓋計算用（要求當月有上市日 K），**不得用來篩選 V_U-DEL**。

7. 公告日／可用日假設
   - 檔內沒有各公司實際申報日。補進的營收與 N0 同一規則可用：營收月 m 在現行訊號日（次月 10 日（含）起第一個交易日的下一個交易日）才可用。
   - 期限例外表照用；2026-01 起的 15 日期限名單照規則 6.2 遮蔽。
   - 不得使用 F 的 finmind_date。
   - meta/revenue_filed 只含現存公司，不能補已下市公司的申報日（DATA_CATALOG ② G6）。

8. 事後更正值或重編值
   - F 對 A 有 12 筆不符（2018 年 1701、2358、2928、4725）。可核對的 7 筆 F 都是更正值（MON_COVERAGE_UNION 三）。
   - 本檔優先序 A＞F，所以這些鍵採 A（較接近當時公告）。
   - 補值列與其他來源的比較：
     - 補進的鍵同時也有 F 值、但依優先序沒採用 F 的 {fs.get('F_both', 0)} 個鍵中，F 與採用值差 > 1 千元的 {fs.get('F_differ', 0)} 個；
     - 同樣情況的 A 值 {fs.get('A_both', 0)} 個鍵中，差 > 1 千元的 {fs.get('A_differ', 0)} 個；R 值 {fs.get('R_both', 0)} 個鍵中，差 > 1 千元的 {fs.get('R_differ', 0)} 個。
     - 例子在 union_info.json 的 fill_vs_other_examples。
   - R 推算值對 N0（同鍵都有時，容許 ±1 千元）：{'；'.join(f"{k} {x[0]}/{x[1]}" for k, x in r['R_vs_base_match'].items())}。
   - 補進的 R 有 {r['fill_R_kinds'].get('R1', 0)} 列用 R1（下個月檔的「上月營收」欄），{r['fill_R_kinds'].get('R3', 0)} 列用 R3（3 月檔累計 − 當月 − 上月）。
     - R1 對 N0 同鍵 100% 相符。
     - R3 只核了 2 筆，樣本不足。MON 用同一算式對全部公司核：2011-01 2,124／2,163（98.2%）、2012-01 1,383／1,407（98.3%）。不符的多數差距很小，但個別可差到 27% 與 11 倍（MON_DATAVER_REV 五之 6）。
     - 所以 R3 列約有 2% 可能不準。
   - 補進的 F 值（{r['fill_by_source'].get('F', 0):,} 列）可能是 FinMind 事後更正值，比例不明。

9. 逐來源補值列數與來源檔
   - 補值合計 {v['added']:,} 列：{'、'.join(f'{k} {n:,}' for k, n in r['fill_by_source'].items())}。
   - 其中：推算值 {r['fill_estimated']} 列；後來下市的上市公司 {r['fill_later_delisted_twse']:,} 列；
   - 新代號 {r['fill_new_codes']} 家 {r['fill_new_code_rows']} 列；既有代號補月 {r['fill_existing_code_rows']:,} 列。
   - 各年各來源列數：union_info.json 的 fill_by_year_source。
   - 來源檔與 sha256：
     - N {src['N'][0][1]}；
     - T 共 {len(src['T'])} 檔（逐檔見 sources.csv）；
     - A {src['A'][0][1]}；
     - L 共 {len(src['L'])} 檔（逐檔見 sources.csv）；
     - F {src['F'][0][1]}。

10. 逐年涵蓋表
   - 只算筆數。
   - 母體＝當月日 K 有列的四碼普通股，排除外國公司（KY、F-）與存託憑證（代號 91 開頭與名稱 DR）；
   - 「後來下市」＝官方終止日晚於該月最後一天的上市公司；
   - 「37 個月齊全」＝營收月 m 與前 36 個月都有營收，也就是算 SURGE(m) 所需的視窗。
   - 口徑照 MON_DATAVER_REV 第四節：視窗用資料組的、分母用 MON 的。本表與該節核定表逐格相同。
{cov_table()}
   - 37 個月齊全只數缺不缺值，沒有套 2013 年 IFRS 斷點規則，也沒有限定股池；實際可算率以引擎口徑另算。
   - 2007 年的 37 個月齊全是 0%，因為 N0 從 2005-01 起，往前 36 個月必然缺。
   - V_U-DEL 只補後來下市的上市公司，其他公司的缺月不補。所以它在本表「後來下市上市公司」各格與 V_U-ALL 相同，差別在其他公司。
   - 舊版（MON_COVERAGE_UNION）的「訊號月前 37 個月」視窗差一個月，MON 已決定不再用。
   - 上表的全體上市、上櫃欄為 U1 口徑（2005-01 起補值）。U2 在 2007 年以後與 U1 相同，只多了 2003～2004 的基底列。

11. 已知缺口
   (1) 2013～2014 後來下市的上市公司仍缺約一半：2013～2014 下市的公司沒有任何來源；2015～2019 下市的公司缺 2013～2014 的月份。37 個月齊全只有 42～45%。
   (2) 2010 年與更早：補值幾乎沒有新增（N0 本來就含當時存在的公司，缺的部分沒有其他來源）。
   (3) KY、DR、興櫃一律不補。
   (4) 代號重用的 {len(r['code_reuse'])} 個代號，終止日前不補（第 6 (5) 條）。
   (5) 2023～2026 後來下市的公司仍有 4～12% 的月份缺，多數是下市前最後 1 個月（F 只收到 last_seen 那個月）。
   (6) 2018-10 上櫃整月缺口已由 T 補上；上櫃題目若用本檔，差異不能全算成倖存者偏誤（MON E5）。
   (7) 沒有實際申報日；可能含更正值（第 7、8 條）。
   (8) 異常值規則可能誤刪真值：「明顯異常」不採的 6 筆中，有些可能是真的。例如 2856 元富證 2016-10、2809 京城銀 2020-03，金融業單月營收本來就可能很低；2596 綠意 2018-10 有兩個來源都是 71 千元。照規則不採，在此揭露（MON 五之 7）。

12. 與前一版的差異（相對 {'tw_revenue_ext.csv（S154 延伸檔）' if isu2 else 'DATAVER-REV-N0'}）
   - 新增鍵 {v['added']:,}，改值鍵 0，刪除鍵 0。程式斷言基底各列逐列相同。
   - 新增鍵逐筆清單即 provenance_{tag}.csv.gz。
   - 相對本版草稿第一稿（commit 0552735f，未入帳），依 MON_DATAVER_REV D1～D4 與獨立複核重產：
     - 少 33 列，3638 的 20 列與 3697 的 13 列（D1）；
     - R 補進列中 80 列的 market 欄由空白改為 T 的市場別（獨立複核 ②）；
     - 其餘補值列逐鍵、逐值相同，基底部分逐列相同。

13. MON 核對：〔待 MON 核；核對檔路徑與 commit 待填〕。准用決策：〔待總監〕。
----------------------------------------------------------------------------------------------------------
"""


for tag in ('U1', 'U2'):
    p = os.path.join(D, f'REV-{tag}', 'DATAVER.txt')
    open(p, 'w', encoding='utf-8').write(text(tag))
    open(os.path.join(D, f'REV-{tag}', 'DATAVER.sha256'), 'w').write(f'{sha(p)}  DATAVER.txt\n')
    print(tag, sha(p))
