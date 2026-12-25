#!/usr/bin/env python3
"""C4-B 健康檔小程式（D-416 ②；規格 governance/FORWARD_LINES_HEALTH_SPEC.txt r3 第四節 4、D-410）。
r2：依稽核部 agents/mon_gov07c/MON_FWD_HEALTH_R2_AND_C4B_TOOL.txt 第三節必改 3 處與建議修改；稽核部已核過（MON_C4B_HEALTH_R2_CHECK.txt，commit e14e2f78）。
r3：加一道「--through 早於台北當月就拒跑」（MON_C4B_HEALTH_R2_CHECK 建議 1）。

做什麼：每月寫 C4-B 訊號帳時，由本程式**自己組指令**、固定執行已核准的 agents/c4b/tools/c4b_signal.py（F 段），
  只記那一次「成功或失敗」，寫 governance/forward_health/HEALTH/C4-B.json（七個欄位，不多不少）。
不做什麼：
  * 只包 c4b_signal.py。c4b_t1.py 會產生淨值，屬評估用引擎，不包（規格第四節 4 只記產生資料的例行）。
  * 不改、不 import c4b_signal.py、c4b_t1.py（D-073 核准檔不動）；執行前核 c4b_signal.py 的 sha256 等於 CODE_C4B.sha256 所列，不符即拒跑。
  * 不讀、不擷取子程序的輸出：stdout、stderr 直接交給終端，本程式只取結束碼。
  * 不讀訊號帳、vintage 表、淨值、報酬、部位或判定量；只在有給 --manifest 時對該檔算 sha256（讀位元組、不解析）。不連網。
用法（在 research/tw_stock_selection 下）：
  python3 -I -B agents/c4b/tools/c4b_health.py [--manifest <MANIFEST 路徑>] -- <c4b_signal.py 的參數>
  例：python3 -I -B agents/c4b/tools/c4b_health.py -- --through 2027-01 --calendar <日曆版本檔> --t3 fixed --as-of 2027-01-05
  c4b_signal.py 的參數只准下列旗標，須**逐字相等**、一律以「旗標 值」兩個分開的字給（不接受縮寫、不接受「旗標=值」）：
    --through、--calendar、--t3、--as-of、--unfetched、--halt-days（各至多一次）；--attest、--disclosed（可重複）。
    --through、--calendar、--t3 必給；--through 須為 YYYY-MM，且不得早於執行當時的台北年月（防止忘了改月份而只重算舊月、做出假綠燈）。值不得以「-」開頭。其餘任何字（含 --dry、--dr、--segment、--ledger、--vintage、--approval…）一律拒跑。
  --manifest 可不給（MANIFEST_D 是評估時才用的延伸資料；寫訊號帳用不到）：
    不給 → MANIFEST 鏈頭 null、檔名與 sha256 為空陣列，成功與否只看結束碼；
    有給 → 須在 research/tw_stock_selection 之內、檔名以 MANIFEST 開頭；讀不到則記失敗並回傳非 0（6）。
  --dry --out <路徑>：只供測試。不執行子程序，直接以「成功」組健康檔，寫到 --out 並自驗；
    --out 解析成真實路徑後須在系統暫存目錄內、且不在 repo 內，否則拒跑。正式執行不得給 --out。
欄位：線代號 C4-B；成功或失敗＝子程序結束碼 0（且有給的 MANIFEST 讀得到）才是「成功」，其餘都是「失敗」；
  最後成功時間＝成功時為本次開始執行的時間（台北，含時區；程式開頭取時間），失敗時沿用舊健康檔這一欄（只讀這一欄），沒有則 null；
  前綴檢查結果＝「未實作」。寫檔前後都以 check_health_fields 自驗；不通過不寫（中途的 .tmp 一律清掉）。
結束碼：子程序結束碼原樣回傳（0 成功）；4＝自驗不通過或寫檔失敗；5＝參數錯誤或拒跑（不執行子程序）；6＝有給 MANIFEST 但讀不到。"""
import datetime, hashlib, importlib.util, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))            # research/tw_stock_selection
REPO = os.path.abspath(os.path.join(ROOT, '..', '..'))                  # git 頂層
HEALTH_DIR = os.path.join(ROOT, 'governance', 'forward_health', 'HEALTH')
CHECKER = os.path.join(ROOT, 'governance', 'forward_health', 'check_health_fields.py')
SIGNAL = os.path.join(HERE, 'c4b_signal.py')
APPROVAL = os.path.join(ROOT, 'agents', 'c4b', 'CODE_C4B.sha256')
LINE = 'C4-B'
TZ = datetime.timezone(datetime.timedelta(hours=8))
SINGLE = ('--through', '--calendar', '--t3', '--as-of', '--unfetched', '--halt-days')
MULTI = ('--attest', '--disclosed')
REQUIRED = ('--through', '--calendar', '--t3')


class Refuse(Exception):
    pass


def load_checker(path=CHECKER):
    spec = importlib.util.spec_from_file_location('check_health_fields', path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    return m


def sha256_file(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def rel(p):
    a = os.path.abspath(p)
    return os.path.relpath(a, ROOT) if a.startswith(ROOT + os.sep) else a


def approved_signal_sha(approval=APPROVAL):
    """CODE_C4B.sha256 所列 c4b_signal.py 的 sha256。"""
    for ln in open(approval, encoding='utf-8').read().splitlines():
        parts = ln.split()
        if len(parts) == 2 and os.path.basename(parts[1]) == 'c4b_signal.py':
            return parts[0]
    raise Refuse('CODE_C4B.sha256 沒有 c4b_signal.py 這一列')


def validate_signal_args(args, now=None):
    """逐字允許清單；回傳原樣的參數串列。now（台北）給時另核 --through 不早於當月。"""
    if len(args) % 2:
        raise Refuse('參數須成對（旗標 值）')
    seen = {}
    for i in range(0, len(args), 2):
        flag, val = args[i], args[i + 1]
        if flag not in SINGLE and flag not in MULTI:
            raise Refuse('不在允許清單的旗標（逐字比對，不接受縮寫或「旗標=值」）')
        if not val or val.startswith('-'):
            raise Refuse('旗標的值不得為空或以「-」開頭')
        seen[flag] = seen.get(flag, 0) + 1
        if flag in SINGLE and seen[flag] > 1:
            raise Refuse('同一旗標給了兩次')
    miss = [f for f in REQUIRED if f not in seen]
    if miss:
        raise Refuse('缺必給旗標：' + '、'.join(miss))
    thr = args[args.index('--through') + 1]
    try:
        ty, tm = (int(x) for x in thr.split('-'))
        if len(thr) != 7 or not 1 <= tm <= 12:
            raise ValueError
    except ValueError:
        raise Refuse('--through 須為 YYYY-MM')
    if now is not None and (ty, tm) < (now.year, now.month):
        raise Refuse('--through 早於台北當月（忘了改月份？只會重算舊月）')
    return list(args)


def manifest_ok(p):
    r = rel(p)
    return not os.path.isabs(r) and '..' not in r.split(os.sep) and os.path.basename(r).startswith('MANIFEST')


def dry_out_ok(p):
    real = os.path.realpath(p)
    tmp = os.path.realpath(tempfile.gettempdir())
    repo = os.path.realpath(REPO)
    in_tmp = real.startswith(tmp + os.sep)
    in_repo = real == repo or real.startswith(repo + os.sep)
    return in_tmp and not in_repo


def previous_success(path):
    """只讀舊健康檔的「最後成功時間」一欄；讀不到回 None。"""
    try:
        with open(path, encoding='utf-8') as f:
            v = json.load(f).get('最後成功時間')
        return v if isinstance(v, str) else None
    except Exception:
        return None


def build(exit_code, manifest, prev_success, now):
    """manifest 為 None＝沒給。回傳 (健康檔物件, manifest 讀不到與否)。"""
    names, shas, head, unreadable = [], [], None, False
    if manifest is not None:
        try:
            head = sha256_file(manifest)
            names, shas = [rel(manifest)], [head]
        except OSError:
            unreadable = True
    success = (exit_code == 0) and not unreadable
    obj = {
        '線代號': LINE,
        '最後成功時間': now.isoformat(timespec='seconds') if success else prev_success,
        'MANIFEST 鏈頭': head,
        '前綴檢查結果': '未實作',
        '檔名': names,
        'sha256': shas,
        '成功或失敗': '成功' if success else '失敗',
    }
    return obj, unreadable


def write_checked(obj, out, checker):
    errs = checker.check_obj(obj, out)
    if errs:
        print('健康檔自驗不通過，不寫：' + '；'.join(errs), file=sys.stderr)
        return False
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out), suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            json.dump(obj, f, ensure_ascii=False, indent=1)
            f.write('\n')
        os.replace(tmp, out)
    except Exception:
        print('寫檔失敗', file=sys.stderr)
        return False
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)                                           # 建議：中途出錯不留 .tmp
    errs = checker.check_file(out)
    if errs:
        print('寫出後複核不通過：' + '；'.join(errs), file=sys.stderr)
        return False
    return True


def parse_own(own):
    """本程式自己的參數（也是逐字比對）。"""
    r = dict(manifest=None, dry=False, out=None)
    i = 0
    while i < len(own):
        t = own[i]
        if t == '--dry':
            r['dry'] = True; i += 1
        elif t in ('--manifest', '--out'):
            if i + 1 >= len(own) or not own[i + 1] or own[i + 1].startswith('-'):
                raise Refuse(t + ' 缺值')
            key = t[2:]
            if r[key] is not None:
                raise Refuse(t + ' 給了兩次')
            r[key] = own[i + 1]; i += 2
        else:
            raise Refuse('不認得的參數（逐字比對）')
    return r


def main(argv=None, now=None, runner=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    now = now or datetime.datetime.now(TZ)
    try:
        if '--' in argv:
            k = argv.index('--'); own, sig = argv[:k], argv[k + 1:]
        else:
            own, sig = argv, None
        o = parse_own(own)
        if o['dry']:
            if not o['out'] or not dry_out_ok(o['out']):
                raise Refuse('--dry 須給 --out，且只准在系統暫存目錄內、不在 repo 內')
            out = o['out']
        else:
            if o['out'] is not None:
                raise Refuse('正式執行不得給 --out（固定寫 HEALTH/C4-B.json）')
            if sig is None:
                raise Refuse('缺「--」與 c4b_signal.py 的參數')
            sig = validate_signal_args(sig, now.astimezone(TZ))
            if sha256_file(SIGNAL) != approved_signal_sha():
                raise Refuse('c4b_signal.py 的 sha256 與 CODE_C4B.sha256 不符')
            out = os.path.join(HEALTH_DIR, LINE + '.json')
        if o['manifest'] is not None and not manifest_ok(o['manifest']):
            raise Refuse('MANIFEST 須在 research/tw_stock_selection 之內、檔名以 MANIFEST 開頭')
    except Refuse as e:
        print('拒跑：' + str(e), file=sys.stderr)
        return 5
    if o['dry']:
        code = 0
    else:
        cmd = [sys.executable, '-I', '-B', SIGNAL] + sig
        run = runner or (lambda c: subprocess.run(c, cwd=ROOT).returncode)   # 不擷取輸出：stdout／stderr 直接交給終端
        try:
            code = int(run(cmd))
        except OSError:
            code = 127
    obj, unreadable = build(code, o['manifest'], previous_success(out), now)
    if not write_checked(obj, out, load_checker()):
        return 4
    print(f'健康檔已寫：{rel(out)}（{obj["成功或失敗"]}）')
    if unreadable:
        return 6
    return code


if __name__ == '__main__':
    sys.exit(main())
