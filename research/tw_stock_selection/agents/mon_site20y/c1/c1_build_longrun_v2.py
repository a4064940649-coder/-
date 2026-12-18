#!/usr/bin/env python3
# MON C1 步驟 5：由現行 site/data/longrun.json 出發，只換「逐年」21 列、兩列「資料不足」、4 條 meta → site/draft_20y/longrun_v2.json
# 數字取自 MON 自己的重算（c1_recalc_result.json），不取 REP 草稿。不改 data/longrun.json。python3 -I -B c1_build_longrun_v2.py
import json, hashlib, copy
from pathlib import Path
HERE = Path(__file__).resolve().parent
SITE = Path('/home/user/-/xq_scripts/site'); SRC = SITE / 'data/longrun.json'; DST = SITE / 'draft_20y/longrun_v2.json'
raw = SRC.read_text(encoding='utf-8'); d = json.loads(raw)
assert hashlib.sha256(raw.encode()).hexdigest().startswith('052391dd8d6d'), '現行檔與 D-163 登記的不同'
ser = lambda o: json.dumps(o, ensure_ascii=False)
tail = raw[len(ser(d)):] if raw.startswith(ser(d)) else None
assert tail is not None and tail.strip() == '', '序列化方式無法逐位重現現行檔'      # 確保未改的列逐位不動
M = json.load(open(HERE / 'c1_recalc_result.json')); mm = M['主數字']
assert M['贏的年數'] == 16 and M['輸的年度'] == [2006, 2012, 2014, 2016, 2019]
p2 = lambda x: round(x * 100, 2)
assert (p2(mm['策略年化_365_25']), p2(mm['策略回撤']['maxdd']), p2(mm['e50年化_365_25']), p2(mm['e50回撤']['maxdd'])) == (23.82, -51.69, 14.53, -55.75)
new = copy.deepcopy(d); R = new['rows']
P = 'research/tw_stock_selection/agents/'
SRC_Y = '；'.join([P + 'rep_s154c/nav_strict_2006_10_20.csv.gz（逐日淨值，sha256 %s…）' % M['nav_sha256'][:12], P + 'rep_s154c/yearly_strict.csv',
                  P + 'mon_site20y/c1/c1_yearly_mon.csv（數據稽核部重算）', P + 'mon_site20y/c1/c1_diff_table.tsv'])
BASE = '整體 20 年嚴格版（帳戶 2006-10-20 開張；23.82%、16 年贏的那一版，和主要成績同一個帳戶）。凍結規則版欄：資料不足（這個算法下沒有算過）。'
REV = ('回測本身只有 REP-S154 自寫引擎一套程式跑過（REP-S154C 補件存檔）。數據稽核部（MON-SITE-20Y C1）由逐日淨值檔獨立重算，'
       '策略、0050、勝負 21 列全部相同；0050 欄與帳戶 2006-01 開張版逐年表相同。')
yi = [i for i, r in enumerate(R) if r['區塊'] == '逐年']; assert len(yi) == 21 and yi == list(range(yi[0], yi[0] + 21))
for i, m in zip(yi, M['逐年']):
    o = R[i]; assert o['項目'] == str(m['year'])
    assert o['0050'] == p2(m['e0050']), ('0050 欄與現行檔不同', m['year'])          # 0050 欄不該變
    r = dict(o)                                                                      # 欄位順序照舊
    r['現行策略'] = p2(m['strict']); r['凍結規則版'] = None; r['贏0050'] = '是' if m['win'] else '否'
    r['說明'] = BASE; r['複核'] = REV; r['出處'] = SRC_Y
    if m['year'] == 2006:
        n06 = M['合理性']['2006年列數(含首日)']
        r['說明'] = BASE + ('這一年只有 2006-10-20～2006-12-29（含開張當天共 %d 個交易日）；帳戶到 2006-11-14 才第一次買股，之前全放 0050。'
                          '輸 0050 %.2f 個百分點，是與帳戶 2006-01 開張版（17 年贏；該版這一年 %.2f%%）唯一勝負不同的年度。' % (n06, -m['diff'] * 100, o['現行策略']))
    R[i] = r
def find(name): return next(i for i, r in enumerate(R) if r['項目'] == name)
i = find('嚴格版_逐年21列'); r = dict(R[i])
r.update(項目='嚴格版_凍結規則版逐年21列', 說明='完全照現行規則（V_MASK）、帳戶 2006-10-20 開張的逐年數字沒有人算過，所以逐年表「凍結規則版」欄 21 列都是空值。'
         '（原「嚴格版_逐年21列」資料不足項已補齊：見「逐年」區塊；輸 0050 的 5 年是 2006、2012、2014、2016、2019。）', 複核='資料不足',
         出處=P + 'rep_s154c/FINDINGS.md（限制與沒做的事）')
R[i] = r
i = find('嚴格版_最大回撤起訖日'); r = dict(R[i]); dd = mm['策略回撤']; de = mm['e50回撤']
r.update(區塊='補充', 期間='%s～%s' % (dd['peak'], dd['trough']), 單位='%', 策略最大回撤=p2(dd['maxdd']), **{'0050最大回撤': p2(de['maxdd'])},
         說明='嚴格版 −51.69%%：高點 %s → 低點 %s，%s 收復。0050 同期 −55.75%%：高點 %s → 低點 %s，%s 收復。' % (dd['peak'], dd['trough'], dd['recovered'], de['peak'], de['trough'], de['recovered']),
         複核='REP-S154（原 log 與 REP-S154C 補件）與數據稽核部由逐日淨值檔重算，日期與數值相同。',
         出處='；'.join([P + 'rep_s154/audit_3_coverage_exdiv.log 最後一行', P + 'rep_s154c/nav_strict_2006_10_20.csv.gz', P + 'mon_site20y/c1/c1_recalc_result.json']))
R[i] = r
def meta(label, fn):
    k = next(k for k, m in enumerate(new['meta']) if m['label'] == label); new['meta'][k] = dict(new['meta'][k], value=fn(new['meta'][k]['value']))
meta('產生程式', lambda v: v + '；逐年 21 列、兩列補件與 4 條 meta 由 research/tw_stock_selection/agents/mon_site20y/c1/c1_build_longrun_v2.py 替換（C1 補件），其餘逐位不動')
meta('狀態', lambda v: '已上線（2026-12-18；數據稽核部 MON-SITE-20Y 附條件通過，D-163）。限期補件 C1 已完成（D-165；REP-S154C 存檔，數據稽核部由逐日淨值檔獨立重算相符）：'
     '逐年表改列嚴格版 21 列，輸 0050 的 5 年是 2006、2012、2014、2016、2019。嚴格版的回測本身仍只有 REP-S154 一套程式跑過；凍結規則版在嚴格算法下的數字：資料不足。')
meta('出處', lambda v: v + '；' + P + 'rep_s154c/FINDINGS.md；' + P + 'mon_site20y/c1/MON_C1.txt')
meta('欄位', lambda v: v.replace('回撤機率／資料不足', '回撤機率／補充／資料不足'))
assert '補充／資料不足' in next(m['value'] for m in new['meta'] if m['label'] == '欄位')
# 自我檢查：除了指定列，其餘逐位不動
changed = [k for k, (a, b) in enumerate(zip(d['rows'], R)) if ser(a) != ser(b)]
assert changed == yi + [find('嚴格版_凍結規則版逐年21列'), find('嚴格版_最大回撤起訖日')], changed
assert len(R) == len(d['rows']) == 42 and len(set(r['項目'] for r in R)) == 42
assert all(list(a.keys()) == list(b.keys()) for a, b in zip(d['rows'], R))
mchg = [m['label'] for a, m in zip(d['meta'], new['meta']) if a != m]; assert mchg == ['產生程式', '狀態', '出處', '欄位'], mchg
assert new['updated'] == d['updated'] and list(new.keys()) == list(d.keys())
DST.write_text(ser(new) + tail, encoding='utf-8')
rep = dict(來源sha256=hashlib.sha256(raw.encode()).hexdigest(), 產出sha256=hashlib.sha256(DST.read_bytes()).hexdigest(), 產出位元組=DST.stat().st_size,
           改動列索引=changed, 改動meta=mchg, 逐年新舊=[[d['rows'][k]['項目'], d['rows'][k]['現行策略'], R[k]['現行策略'], d['rows'][k]['凍結規則版'], d['rows'][k]['0050'], d['rows'][k]['贏0050'], R[k]['贏0050']] for k in yi])
json.dump(rep, open(HERE / 'c1_longrun_v2_build.json', 'w'), ensure_ascii=False, indent=1); print(json.dumps(rep, ensure_ascii=False))
