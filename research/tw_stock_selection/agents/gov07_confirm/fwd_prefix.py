#!/usr/bin/env python3
"""GOV07c 確認題　前綴一致檢查（每日實作；登記文件 3.8(b)、11.8(b)3；第二層）。不 import 引擎、不用 numpy／pandas；只比對檔案，不算任何績效數字。
比的是「重播對重播」：前一次重播（止日 D′）與這一次重播（止日 D，D′ < D）在 D′ 以前是否逐位相同。本檢查比到 D′ 當天，比條文下限（D′ 往前 10 個交易日）嚴。
**兩邊分開執行**：surge 與 bench 是兩個子指令，一次執行只讀一邊的目錄；沒有任何一次執行同時讀判定序列與對照序列。

surge 子指令（讀進入點的兩個輸出目錄與各自的 ASSEMBLY.json）三層：
  L0 輸入鏈：前一次的 MANIFEST 鏈（ASSEMBLY.json 的 chain）必須是這一次的鏈的前段；不是前段＝輸入在事後被動過。
            補列清單**只由 <forward>/AMEND_LOG.csv 導出**（--forward F；GOV07c_AMEND_SPEC 1.4、6.3）；手寫清單（--amend、--receipts）一律拒絕（結束碼 2）。
            AMEND_LOG 每一列都核：inputs/<包名>/MANIFEST.json 的 sha256＝amend_manifest_sha256、kind amend、amend.earliest_data_date＝該列；
            包內 MON 收件檔（amend.mon_receipt.file）sha256＝mon_receipt_sha256、format GOV07C-RECEIPT-1、kind amend、pack＝包名、date＝所屬日（S16）；
            任一列不符 → 結束碼 2（不默默略過）。
            ruleupd（_ruleupd_<A|B>_<v>；AMEND 規格 v0.3 9.4）：清單**只由 <forward>/RULEUPD_LOG.csv 導出**並逐列核（MANIFEST sha256、kind、pack、effective_signal_date、
            MON 收件檔 sha256／format／kind ruleupd／pack／date＝effective_signal_date；不符 → 2）。這一次的鏈多出、且生效訊號日 ≤ D′（或不在清單內）的 ruleupd
            算「止日前多出的包」；有紀錄者與補列包同樣歸入 PASS_B，第一個不同日不得早於其 effective_signal_date。生效訊號日晚於 D′ 的不影響前段，不列入。
            鏈上的年度檔與臨時休市補記包（_year_、_closure_）不是資料日的包，只比前段關係，不列入「止日前多出的包」。
  L1 中間量：l1.csv（進入點在模擬前算的逐日雜湊：O、C、CF、R、REF、AMT、MK、LIMUP、LIMDN、G、U、F_MA60、RET20、sig、rank、X 十六個矩陣，
            與 E50、E50O、E50O_raw、E50C_raw 四個數的逐日雜湊（N4 起不寫原始數值））日期 ≤ D′ 的每一列逐字相同——列的日期本身就是面板日期索引；
            signals.json 中訊號日 ≤ D′ 的各月（訊號日、n_ma、n_tgt、買進名單、續抱名單）相同。
  L2 輸出：nav.csv、state.csv 日期 ≤ D′ 的各列逐字相同；交易紀錄（排除 open_end；出場日 ≤ D′）以（代號、進場日）對齊後逐欄相同；
            成交紀錄日期 ≤ D′ 者以（日期、代號、買賣）對齊後相同。空表可比。counters.json 不比（avg_npos、avg_idle_frac 的分母隨止日變）。
狀態：
  PASS　　三層全同。
  PASS_A　下市回轉：L0、L1 全同；L2 第一個不同日 s*，前一次的交易紀錄有原因為 delist、出場日＝s* 的代號，且該代號在 (D′, D] 的日 K 內重新出現
          （以這一次組好的日 K 倉庫查）；s* 之前 L2 全同。逐筆列出代號、s*、重新出現日；s* 之後（≤ D′）其他出場日的下市回轉也逐筆列出（S17，只列不另判）。
  PASS_B　有紀錄的補列或 ruleupd：L0 的差異全部在 AMEND_LOG／RULEUPD_LOG 導出的清單；L1、L2 第一個不同日不早於其中最早的所屬日／生效訊號日。
  PASS_AB　兩者同時發生：補列之前另有一筆可歸因的下市回轉。
  FAIL　　其餘一切（有疑義從嚴）。FAIL 時不得改輸入或重跑到相同為止；下一次檢查仍與最近一次執行比（不論其狀態）。
bench 子指令：兩個對照序列輸出目錄的 b0050_nav.csv、bvol_nav.csv 在 D′ 以前逐字相同＝PASS，否則 FAIL（沒有例外類別）。
執行條件一致（S17）：兩次輸出的進入點雜湊、起始日、營收模式（bench：程式、benchlib、σ* 雜湊與起始日）必須相同，否則 FAIL，並記入 run_params 欄。
每次執行在 --log（PREFIX_LOG.csv，只追加）加一列：side,end_date,prev_end_date,level0,level1,level2,status,first_diff_date,run_params,detail_sha256；細節寫 --detail json。
git 子行程（R5，D-232）：照 S7 清掉環境中 GIT_ 開頭的設定，另設 GIT_NO_LAZY_FETCH=1、GIT_NO_REPLACE_OBJECTS=1。
終端只印狀態一行。結束碼：PASS 類 0、FAIL 1、參數或檔案錯 2。
用法：python3 -I -B fwd_prefix.py surge --prev <前一次輸出> --cur <這一次輸出> --prev-assembly <json> --cur-assembly <json> --cur-inputs <這一次組好的目錄>
                                        --log <PREFIX_LOG.csv> --detail <json> [--forward <封存目錄>]
      python3 -I -B fwd_prefix.py bench --prev <目錄> --cur <目錄> --log <PREFIX_LOG.csv> --detail <json>"""
import sys, os, csv, json, hashlib, argparse, subprocess
from pathlib import Path

LOG_COLS = 'side,end_date,prev_end_date,level0,level1,level2,status,first_diff_date,run_params,detail_sha256'
SIG_KEYS = ('sig_date', 'n_ma', 'n_tgt', 'targets', 'keep')


def rows(p):
    with open(p, encoding='utf-8', newline='') as fh:
        return list(csv.DictReader(fh))


def first_diff(a, b, upto):
    """兩個以 date 為第一欄的 csv 在 date ≤ upto 的第一個不同日（含一邊缺列）；相同回傳 None。"""
    da = {r['date']: r for r in a if r['date'] <= upto}; db = {r['date']: r for r in b if r['date'] <= upto}
    for d in sorted(set(da) | set(db)):
        if da.get(d) != db.get(d):
            return d
    return None


def keyed_diff(a, b, key, datecol, upto, before=None):
    """以 key 對齊後比對 datecol ≤ upto（且 < before）的列；回傳第一個不同列的日期或 None。"""
    f = lambda rs: {tuple(r[k] for k in key): r for r in rs if r[datecol] <= upto and (before is None or r[datecol] < before)}
    ka, kb = f(a), f(b)
    bad = sorted((ka.get(k) or kb.get(k))[datecol] for k in set(ka) | set(kb) if ka.get(k) != kb.get(k))
    return bad[0] if bad else None


def reappear(inputs, code, after, upto):
    """code 在 (after, upto] 的日 K 內第一次出現的日期；沒有回傳 None。只讀這一次組好的日 K 倉庫。"""
    repo = str(Path(inputs) / 'daily_repo'); env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}   # R5（D-232）：照 S7 清掉 GIT_ 設定
    env.update(GIT_NO_LAZY_FETCH='1', GIT_NO_REPLACE_OBJECTS='1', GIT_TERMINAL_PROMPT='0')
    ls = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', repo, 'ls-tree', 'HEAD', 'data/universe/daily/'], capture_output=True, env=env)
    if ls.returncode != 0:
        raise ValueError('讀不到這一次的日 K 倉庫')
    ls = ls.stdout.decode()
    for l in sorted(ls.strip().split('\n'), key=lambda x: x.split('\t')[1]):
        d = l.split('\t')[1].rsplit('/', 1)[1][:10]
        if after < d <= upto:
            b = subprocess.run(['git', '--no-optional-locks', '-c', 'gc.auto=0', '-C', repo, 'cat-file', 'blob', l.split()[2]], capture_output=True, env=env).stdout
            if f'\n{d}_{code},'.encode() in b:
                return d
    return None


def amend_list(F):
    """補列清單由 AMEND_LOG.csv 導出並逐列核對（見檔頭）；不符丟 ValueError（結束碼 2）。回傳 [{pack, earliest_data_date}]。"""
    if not F:
        return []
    H = lambda b: hashlib.sha256(b).hexdigest(); out = []
    for x in (rows(Path(F) / 'AMEND_LOG.csv') if (Path(F) / 'AMEND_LOG.csv').is_file() else []):
        d = Path(F) / 'inputs' / x['pack']
        mb = (d / 'MANIFEST.json').read_bytes() if (d / 'MANIFEST.json').is_file() else b''
        man = json.loads(mb) if mb else {}; am = man.get('amend') or {}; rc = am.get('mon_receipt') or {}
        rf = d / str(rc.get('file') or '_')
        rb = rf.read_bytes() if rc.get('file') and rf.is_file() and rf.parent == d else b''
        r = json.loads(rb) if rb else {}
        if not (mb and H(mb) == x['amend_manifest_sha256'] and man.get('kind') == 'amend' and am.get('pack') == x['pack']
                and am.get('earliest_data_date') == x['earliest_data_date'] == x['pack'][:10] and rb and H(rb) == x['mon_receipt_sha256'] == rc.get('sha256')
                and r.get('format') == 'GOV07C-RECEIPT-1' and r.get('kind') == 'amend' and r.get('pack') == x['pack'] and r.get('date') == x['pack'][:10]):
            raise ValueError(f'AMEND_LOG 列與補列包或 MON 收件檔不符：{x["pack"]}')
        out.append(dict(pack=x['pack'], earliest_data_date=x['earliest_data_date']))
    return out


def ruleupd_list(F):
    """ruleupd 清單由 RULEUPD_LOG.csv 導出並逐列核對（AMEND 規格 v0.3 9.2、9.4、9.7）；不符丟 ValueError（結束碼 2）。
    回傳 [{pack, effective_signal_date}]。"""
    if not F:
        return []
    H = lambda b: hashlib.sha256(b).hexdigest(); out = []
    for x in (rows(Path(F) / 'RULEUPD_LOG.csv') if (Path(F) / 'RULEUPD_LOG.csv').is_file() else []):
        d = Path(F) / 'inputs' / x['pack']
        mb = (d / 'MANIFEST.json').read_bytes() if (d / 'MANIFEST.json').is_file() else b''
        man = json.loads(mb) if mb else {}; ru = man.get('ruleupd') or {}; rc = ru.get('mon_receipt') or {}
        rf = d / str(rc.get('file') or '_')
        rb = rf.read_bytes() if rc.get('file') and rf.is_file() and rf.parent == d else b''
        r = json.loads(rb) if rb else {}
        if not (mb and H(mb) == x['ruleupd_manifest_sha256'] and man.get('kind') == 'ruleupd' and ru.get('pack') == x['pack']
                and ru.get('effective_signal_date') == x['effective_signal_date'] and rb and H(rb) == x['mon_receipt_sha256'] == rc.get('sha256')
                and r.get('format') == 'GOV07C-RECEIPT-1' and r.get('kind') == 'ruleupd' and r.get('pack') == x['pack'] and r.get('date') == x['effective_signal_date']):
            raise ValueError(f'RULEUPD_LOG 列與 ruleupd 包或 MON 收件檔不符：{x["pack"]}')
        out.append(dict(pack=x['pack'], effective_signal_date=x['effective_signal_date']))
    return out


def run_params(O, side):
    """S17：兩次執行必須相同的條件。"""
    if side == 'surge':
        env = json.loads((Path(O) / 'ENV.json').read_text(encoding='utf-8')); ov = json.loads((Path(O) / 'OVERRIDES.json').read_text(encoding='utf-8'))
        return dict(entry_sha256=env['entry_sha256'], start=ov['start'], rev_mode=ov['rev_mode'])
    env = json.loads((Path(O) / 'BENCH_ENV.json').read_text(encoding='utf-8'))
    return dict(bench_sha256=env['bench_sha256'], benchlib_sha256=env['benchlib_sha256'], sigma_star_file_sha256=env['sigma_star_file_sha256'],
                start=env['start'], mode=env['mode'])


def surge(a):
    P, C = Path(a.prev), Path(a.cur)
    pn, cn = rows(P / 'nav.csv'), rows(C / 'nav.csv')
    Dp, Dc = pn[-1]['date'], cn[-1]['date']
    if not Dp < Dc:
        raise ValueError('前一次的止日必須早於這一次')
    det = dict(side='surge', prev_end=Dp, cur_end=Dc)
    # ---- L0
    pa, ca = json.loads(Path(a.prev_assembly).read_text(encoding='utf-8')), json.loads(Path(a.cur_assembly).read_text(encoding='utf-8'))
    pc, cc = [tuple(x) for x in pa['chain']], [tuple(x) for x in ca['chain']]
    changed = sorted(n for n, s in pc if dict(cc).get(n) != s)
    extra = sorted(n for n, s in cc if n not in dict(pc) and not n.startswith('_') and n[:10] <= Dp)
    amend = amend_list(a.forward)
    ru = {x['pack']: x['effective_signal_date'] for x in ruleupd_list(a.forward)}
    extra += sorted(n for n, s in cc if n not in dict(pc) and n.startswith('_ruleupd_') and (n not in ru or ru[n] <= Dp))   # 生效訊號日 ≤ D′ 的 ruleupd（或不在清單內者）
    covered = {x['pack'] for x in amend} | set(ru)
    l0_same = cc[:len(pc)] == pc and not extra
    l0_ok_b = (not l0_same) and all(n in covered for n in changed + extra)
    amend_first = min([x['earliest_data_date'] for x in amend if x['pack'] in changed + extra] + [ru[n] for n in changed + extra if n in ru], default=None)
    det['L0'] = dict(same=l0_same, changed=changed[:20], extra=extra[:20], covered_by_amend=l0_ok_b, amend_first=amend_first,
                     amend_packs=sorted({x['pack'] for x in amend} & set(changed + extra)), ruleupd_packs=sorted(set(ru) & set(changed + extra)))
    # ---- L1
    l1d = first_diff(rows(P / 'l1.csv'), rows(C / 'l1.csv'), Dp)
    cols = []
    if l1d:
        ra = {r['date']: r for r in rows(P / 'l1.csv')}.get(l1d, {}); rb = {r['date']: r for r in rows(C / 'l1.csv')}.get(l1d, {})
        cols = sorted(k for k in set(ra) | set(rb) if ra.get(k) != rb.get(k))
    sp = {x['month']: x for x in json.loads((P / 'signals.json').read_text(encoding='utf-8'))['info']}
    sc = {x['month']: x for x in json.loads((C / 'signals.json').read_text(encoding='utf-8'))['info']}
    sigd = sorted(x['sig_date'] for m, x in sp.items() if m not in sc or any(x[k] != sc[m][k] for k in SIG_KEYS))
    sigd += sorted(x['sig_date'] for m, x in sc.items() if m not in sp and x['sig_date'] <= Dp)
    l1_first = min([d for d in (l1d, sigd[0] if sigd else None) if d], default=None)
    det['L1'] = dict(same=l1_first is None, first_diff_date=l1_first, l1_columns=cols, signal_months_diff=len(sigd))
    # ---- L2
    pt, ct = [r for r in rows(P / 'trades.csv') if r['why'] != 'open_end'], [r for r in rows(C / 'trades.csv') if r['why'] != 'open_end']
    pf, cf = rows(P / 'fills.csv'), rows(C / 'fills.csv')
    d2 = [first_diff(pn, cn, Dp), first_diff(rows(P / 'state.csv'), rows(C / 'state.csv'), Dp),
          keyed_diff(pt, ct, ('code', 'ent_date'), 'exit_date', Dp), keyed_diff(pf, cf, ('date', 'code', 'side'), 'date', Dp)]
    l2_first = min([d for d in d2 if d], default=None)
    det['L2'] = dict(same=l2_first is None, first_diff_date=l2_first, by_file=dict(zip(('nav', 'state', 'trades', 'fills'), d2)))
    # ---- 歸類
    back = []
    if l2_first:
        for r in pt:
            if r['why'] == 'delist' and r['exit_date'] == l2_first:
                d = reappear(a.cur_inputs, r['code'], Dp, Dc)
                if d:
                    back.append(dict(code=r['code'], s_star=l2_first, reappear=d))
        # s* 之前（不含）交易與成交也必須相同
        if keyed_diff(pt, ct, ('code', 'ent_date'), 'exit_date', Dp, l2_first) or keyed_diff(pf, cf, ('date', 'code', 'side'), 'date', Dp, l2_first):
            back = []
    if back:                                                 # S17：s* 之後（≤ D′）其他出場日的下市回轉也逐筆列出
        for r in pt:
            if r['why'] == 'delist' and l2_first < r['exit_date'] <= Dp:
                d = reappear(a.cur_inputs, r['code'], Dp, Dc)
                if d:
                    back.append(dict(code=r['code'], s_star=r['exit_date'], reappear=d, after_first_diff=True))
    det['delist_reversals'] = back
    first = min([d for d in (l1_first, l2_first) if d], default=None)
    pe, ce = run_params(P, 'surge'), run_params(C, 'surge')
    det['run_params'] = dict(prev=pe, cur=ce, same=pe == ce)
    if pe != ce:
        status = 'FAIL'
    elif l0_same and first is None:
        status = 'PASS'
    elif l0_same and l1_first is None and back:
        status = 'PASS_A'
    elif l0_ok_b and amend_first and first is not None and first >= amend_first:
        status = 'PASS_B'
    elif l0_ok_b and amend_first and back and (l1_first is None or l1_first >= amend_first) and l2_first < amend_first:
        status = 'PASS_AB'
    elif l0_ok_b and first is None:
        status = 'PASS_B'
    else:
        status = 'FAIL'
    return status, det, Dc, Dp, first


def bench(a):
    P, C = Path(a.prev), Path(a.cur)
    Dp, Dc = rows(P / 'b0050_nav.csv')[-1]['date'], rows(C / 'b0050_nav.csv')[-1]['date']
    if not Dp < Dc:
        raise ValueError('前一次的止日必須早於這一次')
    d = {f: first_diff(rows(P / f), rows(C / f), Dp) for f in ('b0050_nav.csv', 'bvol_nav.csv')}
    first = min([x for x in d.values() if x], default=None)
    pe, ce = run_params(P, 'bench'), run_params(C, 'bench')
    det = dict(side='bench', prev_end=Dp, cur_end=Dc, L2=dict(same=first is None, first_diff_date=first, by_file=d), run_params=dict(prev=pe, cur=ce, same=pe == ce))
    return ('PASS' if first is None and pe == ce else 'FAIL'), det, Dc, Dp, first


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest='side', required=True)
    p = sub.add_parser('surge')
    for k in ('--prev', '--cur', '--prev-assembly', '--cur-assembly', '--cur-inputs', '--log', '--detail'):
        p.add_argument(k, required=True)
    p.add_argument('--forward'); p.add_argument('--amend'); p.add_argument('--receipts')
    p = sub.add_parser('bench')
    for k in ('--prev', '--cur', '--log', '--detail'):
        p.add_argument(k, required=True)
    a = ap.parse_args()
    if a.side == 'surge' and (a.amend or a.receipts):
        print('error prefix 手寫補列清單不收：補列清單只准由 AMEND_LOG.csv 導出（--forward <封存目錄>；GOV07c_AMEND_SPEC 1.4）'); sys.exit(2)
    try:
        status, det, Dc, Dp, first = surge(a) if a.side == 'surge' else bench(a)
    except (OSError, ValueError, KeyError) as e:
        print('error prefix', type(e).__name__, str(e)[:120]); sys.exit(2)
    det['status'] = status
    body = (json.dumps(det, ensure_ascii=False, indent=1, sort_keys=True) + '\n').encode('utf-8')
    Path(a.detail).write_bytes(body)
    lv = lambda k: '' if k not in det else ('same' if det[k]['same'] else 'diff')
    new = not Path(a.log).is_file()
    with open(a.log, 'a', encoding='utf-8', newline='') as fh:
        if new:
            fh.write(LOG_COLS + '\n')
        fh.write(','.join([a.side, Dc, Dp, lv('L0'), lv('L1'), lv('L2'), status, first or '', 'same' if det['run_params']['same'] else 'diff',
                           hashlib.sha256(body).hexdigest()]) + '\n')
    print('prefix', a.side, Dc, Dp, status)
    sys.exit(0 if status.startswith('PASS') else 1)


if __name__ == '__main__':
    main()
