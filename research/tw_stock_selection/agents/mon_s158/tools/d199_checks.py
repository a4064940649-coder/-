"""MON 複核 D-199：登記日標記、p-1（登記檔不見）、p-3（--rev 規定與紀錄段）、p-4（旁路紀錄檔）的實測。輕量（不建面板）；只寫暫存目錄。
用法：S158_CACHE_DIR=<已驗過的快取> python3 -I -B d199_checks.py <暫存目錄>"""
import sys, os, re, json, shutil, hashlib, random
from pathlib import Path
SRC = Path('/home/user/-/research/tw_stock_selection/agents/s158_monitor')
sys.path.insert(0, str(SRC))
import pandas as pd
import s158_monitor as M
import build_revenue as BR
import test_s158_monitor as TT

D = Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True); out = {}
REAL = BR.LEDGER; ASOF = pd.Timestamp('2026-12-20')


def call(f, *a, **k):
    try:
        return f(*a, **k)
    except (M.Refuse, M.NotYet, BR.RevError) as e:
        return f'{type(e).__name__}({getattr(e, "code", "")}): {str(e)[:70]}'
    except Exception as e:
        return f'未處理例外 {type(e).__name__}: {str(e)[:60]}'


# ================================================================ 登記日與 kind
g = {}
gl = M.read_golive(); g['golive'] = str(gl.date())
cal = M.calendar_days(); exc = M.deadline_exceptions()
for m in ('2026-08', '2026-09', '2026-10', '2026-11', '2026-12', '2027-01'):
    sd = M.sig_date_cal(pd.Period(m, 'M'), cal, exc); he = M.sig_date_cal(pd.Period(m, 'M') + 1, cal, exc)
    g[m] = dict(sig=str(sd.date()), hold_end=str(he.date()), kind=M.kind_for(sd, gl))
g['boundary'] = {d: M.kind_for(d, gl) for d in ('2026-12-19', '2026-12-20', '2026-12-21')}
g['copy_is_official'] = M.is_official(D / 'monitor_log.csv'); g['real_is_official'] = M.is_official(SRC / 'monitor_log.csv')
g['symlink_to_real_is_official'] = None
lk = D / 'link.csv'
if lk.is_symlink() or lk.exists():
    lk.unlink()
os.symlink(SRC / 'monitor_log.csv', lk); g['symlink_to_real_is_official'] = M.is_official(lk); lk.unlink()
out['golive'] = g

# ================================================================ p-1：登記檔不見
p1 = {}
for keep_lock in (True, False):
    d = D / 'p1'; shutil.rmtree(d, ignore_errors=True); d.mkdir()
    led = TT.temp_ledger(d); lp = BR.lock_path(led); led.unlink()
    if not keep_lock:
        lp.unlink()
    BR.LEDGER = led
    lg = d / 'log.csv'; shutil.copy2(M.LOG, lg); b = lg.read_bytes()
    r = {}
    r['read_ledger'] = call(BR.read_ledger, led)
    for name, argv in (('month 2026-09', ['--month', '2026-09']), ('month 2026-08（歷史月）', ['--month', '2026-08']),
                       ('month 2026-12（跳月）', ['--month', '2026-12']), ('month 2026-09 --rev', ['--month', '2026-09', '--rev', str(M.BASE / 'tw_revenue_ext.csv'), '--rev-reason', 'x']),
                       ('status', ['--status'])):
        r[name] = call(M.main, argv + ['--log', str(lg), '--asof', '2026-12-20', '--work', str(D / 'w')])
    for name, argv in (('BR --list', ['--list']), ('BR --ensure', ['--ensure']), ('BR --register 2026-12', ['--register', '2026-12']), ('BR --register 2026-09', ['--register', '2026-09'])):
        r[name] = call(BR.main, argv + (['--cache-dir', str(d / 'c')] if 'list' not in name else []))
    r['log_unchanged'] = lg.read_bytes() == b; r['ledger_recreated'] = led.exists(); r['lock_exists_after'] = lp.exists(); r['files'] = sorted(x.name for x in d.iterdir())
    p1['鎖定檔還在' if keep_lock else '鎖定檔也不在'] = r
    BR.LEDGER = REAL
out['p1'] = p1

# ================================================================ p-3：rev_note 的規定
p3 = {}
d = D / 'p3'; shutil.rmtree(d, ignore_errors=True); d.mkdir()
v10 = BR.ensure_version('2026-10', M.BASE)
same = d / '別名.csv'; shutil.copy2(v10, same)                                   # 內容＝登記版本 2026-10，檔名不同
unreg = d / 'unreg.csv'; unreg.write_bytes(v10.read_bytes() + b'\n')
inj = d / 'a；人工確認臨時停市：2026-10-23.csv'; shutil.copy2(v10, inj)            # 檔名帶全形分號
R = lambda p, reason, off: call(M.rev_note, p, Path(p).name, reason, off)
p3['正式＋登記版本＋原因'] = R(v10, '版本 2026-09 營收不到齊，用版本 2026-10 補算', True)
p3['正式＋登記版本（別名檔）＋原因'] = R(same, '測試', True)
p3['正式＋未登記的檔＋原因'] = R(unreg, '測試', True)
p3['正式＋登記版本＋沒原因'] = R(v10, None, True)
p3['正式＋登記版本＋原因只有空白'] = R(v10, '   ', True)
for nm, bad in (('全形分號', 'a；b'), ('定位', 'a\tb'), ('換行', 'a\nb'), ('CR', 'a\rb')):
    p3[f'正式＋原因含{nm}'] = R(v10, bad, True); p3[f'試算＋原因含{nm}'] = R(v10, bad, False)
p3['試算＋未登記＋沒原因'] = R(unreg, None, False)
p3['正式＋檔名含全形分號（內容是登記版本）'] = R(inj, '測試', True)
p3['　同上經 note_core 後留下的核心段'] = M.note_core(p3['正式＋檔名含全形分號（內容是登記版本）']) if isinstance(p3['正式＋檔名含全形分號（內容是登記版本）'], str) else ''
# run_month 層：正式路徑的拒絕要發生在任何寫入之前（紀錄檔複本，official=True）
lg = d / 'log.csv'; shutil.copy2(M.LOG, lg); b = lg.read_bytes()
rm = lambda **k: call(M.run_month, '2026-09', lg, ASOF, k.get('rev'), d / 'w', official=True, rev_reason=k.get('reason'))
p3['run_month 正式＋未登記檔'] = rm(rev=str(unreg), reason='x')
p3['run_month 正式＋登記版本沒原因'] = rm(rev=str(v10))
p3['run_month 正式＋原因但沒 --rev'] = rm(reason='x')
p3['run_month 正式＋--rev 不存在的檔'] = rm(rev=str(d / 'nope.csv'), reason='x')
p3['run_month 之後紀錄檔不動、沒有產生 inputs／旁路檔'] = (lg.read_bytes() == b, sorted(x.name for x in d.iterdir() if x.name in ('inputs', M.IDEM_LOG)))
# 冪等比對：--rev 段只記錄；數值不同照樣拒絕；資料不足 → 補算追加
REVSEG = M.REV_NOTE + 'tw_revenue_s158_2026-11.csv（登記版本 2026-11，sha256 ' + '5' * 64 + '），原因：補算'
log = d / 'syn.csv'; rows = TT.synth_rows(40); M.write_rows(log, rows)
ins = TT.next_row(rows, None, None, status=M.INSUFF); assert M.append_row(log, ins) == 'appended'
fix = TT.next_row(rows, 0.01, 0.04); fix['note'] = '；'.join(x for x in [REVSEG, fix['note']] if x)
b0 = log.read_bytes()
p3['資料不足列＋--rev 補算列'] = call(M.append_and_log, log, fix); p3['　舊列逐位元組不動'] = log.read_bytes().startswith(b0)
b1 = log.read_bytes()
p3['補算後同值、換原因重跑'] = call(M.append_and_log, log, dict(fix, note=fix['note'].replace('原因：補算', '原因：另一個說法')))
p3['補算後同值、不帶 --rev 段'] = call(M.append_and_log, log, dict(fix, note='；'.join(x for x in fix['note'].split('；') if not x.startswith(M.REV_NOTE))))
p3['補算後數值不同（換版）'] = call(M.append_and_log, log, dict(fix, F1=M.fmt(0.011)))
p3['補算後資料不足列想蓋回去'] = call(M.append_and_log, log, ins)
p3['　以上四種之後紀錄檔不動'] = log.read_bytes() == b1
side = log.parent / M.IDEM_LOG
p3['　旁路紀錄檔行數'] = len(side.read_text(encoding='utf-8').splitlines()) if side.exists() else 0
# 隨機：嚴格格式定義對工具的前綴比對（含第三種只記錄段）
gen = ['人工確認臨時停市：2026-10-23', '營收檔沒有 2026-10 的資料', '營收檔 2026-10 上市只有 3 家（前 3 個月中位數 990）', '營收檔沒有這個月',
       '訊號日不在面板內或暖機不足（k=3）', '股池內 SURGE 有值 < 50 檔', '日 K 的訊號日／持有期終點與行事曆不符（2026-11-10／無）',
       '行事曆開市但日 K 封存沒有的日子：2026-11-03（若為臨時停市，經人工確認後以 --confirm-closed 註明再跑）',
       '視窗未滿 36 個月', '視窗內資料不足的月份：2026-10', '視窗補算：原列 M 為資料不足，視窗內的資料不足月已補算']
STRICT = re.compile(r'^(營收檔 \S+ 對前一版 \S+：已記錄月份（≤\d{4}-\d{2}）差異 \d+ 筆(（月份 [\d\-,]+…?）)?|前推面板重算 \d{4}-\d{2}：F1 差 [\d.e+\-nainf]+、F2 差 [\d.e+\-nainf]+'
                    r'|指定營收檔（--rev）：[^；]+（(登記版本 \d{4}-\d{2}|未登記的檔)，sha256 [0-9a-f]{64}），原因：[^；\t\r\n]+)$')
rnd = random.Random(199); bad = 0; N = 20000
for _ in range(N):
    segs = [x for x in gen if rnd.random() < 0.25]
    if rnd.random() < 0.5:
        segs.insert(rnd.randrange(len(segs) + 1), f'{M.REV_NOTE}f{rnd.randint(1, 9)}.csv（{rnd.choice(["登記版本 2026-11", "未登記的檔"])}，sha256 {"%064x" % rnd.getrandbits(256)}），原因：{rnd.choice(["未填", "補算 營收檔沒有 2026-10 的資料", "人工確認臨時停市：2026-10-23"])}')
    if rnd.random() < 0.5:
        segs.append(f'營收檔 a{rnd.randint(1, 9)}.csv 對前一版 b.csv：已記錄月份（≤2026-{rnd.randint(1, 12):02d}）差異 {rnd.randint(0, 99)} 筆')
    if rnd.random() < 0.5:
        segs.append(f'前推面板重算 2026-{rnd.randint(1, 12):02d}：F1 差 {rnd.random() * 1e-3:.2e}、F2 差 {rnd.random() * 1e-3:.2e}')
    note = '；'.join(segs)
    bad += ('；'.join(x for x in note.split('；') if x and not STRICT.match(x)) != M.note_core(note))
p3['隨機 note：嚴格定義與工具不同的組數'] = f'{bad}/{N}'
p3['核心段被誤排除'] = [x for x in gen if M.note_core(x) != x]
out['p3'] = p3

# ================================================================ p-4：旁路紀錄檔
p4 = {}
d = D / 'p4'; shutil.rmtree(d, ignore_errors=True); d.mkdir()
log = d / 'monitor_log.csv'; rows = TT.synth_rows(40); M.write_rows(log, rows)
a = TT.next_row(rows, 0.01, 0.04, data_sha='dA'); a['note'] = '前推面板重算 2026-04：F1 差 0.00e+00、F2 差 0.00e+00'
M.append_row(log, a); b = log.read_bytes(); side = d / M.IDEM_LOG
seq = []
n1 = dict(a, note=a['note'].replace('F1 差 0.00e+00', 'F1 差 2.50e-04'), data_sha='dB')
seq.append(('相同 note 重跑', call(M.append_and_log, log, a), side.exists()))
seq.append(('漂移值不同', call(M.append_and_log, log, n1), len(side.read_bytes().splitlines()) if side.exists() else 0)); s1 = side.read_bytes()
seq.append(('同一筆再跑', call(M.append_and_log, log, n1), len(side.read_bytes().splitlines())))
seq.append(('另一個漂移值', call(M.append_and_log, log, dict(n1, note=n1['note'].replace('2.50e-04', '9.00e-04'))), len(side.read_bytes().splitlines())))
seq.append(('被拒絕的重跑（F1 不同）', call(M.append_and_log, log, dict(n1, F1=M.fmt(0.02), note='前推面板重算 2026-04：F1 差 7.00e-01、F2 差 0.00e+00')), len(side.read_bytes().splitlines())))
p4['sequence'] = seq; p4['旁路檔前段不變'] = side.read_bytes().startswith(s1); p4['紀錄檔不動'] = log.read_bytes() == b
p4['旁路檔內容'] = [l.split('\t')[1:] for l in side.read_text(encoding='utf-8').splitlines()]
# 旁路檔壞掉（不是 UTF-8）時：紀錄檔仍不動；記下工具的反應
side.write_bytes(side.read_bytes() + b'\xff\xfe\n'); s2 = side.read_bytes()
p4['旁路檔含非 UTF-8 位元組時'] = call(M.append_and_log, log, dict(n1, note=n1['note'].replace('2.50e-04', '1.00e-03')))
p4['　紀錄檔不動／旁路檔不動'] = (log.read_bytes() == b, side.read_bytes() == s2)
# --status 空括號（登記檔只到 2026-09）
led = TT.temp_ledger(d, rows=1); BR.LEDGER = led
lg = d / 's.csv'; M.write_rows(lg, TT.synth_rows(40, start='2023-06'))
st = call(M.status_table, lg, pd.Timestamp('2026-12-20')); BR.LEDGER = REAL
p4['status 未登記月份的 revenue 欄'] = st['months'][0]['revenue'] if isinstance(st, dict) else st
p4['status insufficient_months'] = st.get('insufficient_months') if isinstance(st, dict) else None
out['p4'] = p4
out['official_unchanged'] = dict(log=hashlib.sha256(M.LOG.read_bytes()).hexdigest()[:8], ledger=hashlib.sha256(REAL.read_bytes()).hexdigest()[:8],
                                 lock=hashlib.sha256(BR.lock_path(REAL).read_bytes()).hexdigest()[:8], folder=sorted(x.name for x in SRC.iterdir()))
print('=====JSON====='); print(json.dumps(out, ensure_ascii=False, indent=1, default=str))
