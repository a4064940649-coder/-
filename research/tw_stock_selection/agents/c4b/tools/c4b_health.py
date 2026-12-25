#!/usr/bin/env python3
"""C4-B 健康檔小程式（D-416 ②；規格 governance/FORWARD_LINES_HEALTH_SPEC.txt r3 第四節 4、D-410）。草稿：稽核部看過才用。

做什麼：每月執行 C4-B 的已核准工具（c4b_signal.py、c4b_t1.py）時，把那一次的執行包起來，只記「成功或失敗」，
  並寫 governance/forward_health/HEALTH/C4-B.json（七個欄位，不多不少）。
不做什麼：
  * 不改、不 import 已核准的 c4b_signal.py、c4b_t1.py（D-073 核准檔不動）；只以子程序執行呼叫端給的指令。
  * 不讀、不擷取、不轉存子程序的輸出：stdout、stderr 直接交給終端（不經本程式），本程式只取結束碼。
  * 不讀訊號帳、vintage 表、淨值、報酬、部位或判定量；只對 MANIFEST 一個檔算 sha256（讀位元組、不解析內容）。
  * 不連網。
用法（在 research/tw_stock_selection 下）：
  python3 -I -B agents/c4b/tools/c4b_health.py --manifest <MANIFEST_D 路徑> -- <已核准工具的完整指令>
  例：python3 -I -B agents/c4b/tools/c4b_health.py --manifest <MANIFEST_D> -- python3 -I -B agents/c4b/tools/c4b_signal.py --through 2027-01 --calendar <日曆版本檔> --t3 fixed --as-of 2027-01-05
  MANIFEST 須在 research/tw_stock_selection 之內、檔名以 MANIFEST 開頭（check_health_fields r2 的允許清單）；否則拒跑（結束碼 5，不執行子程序）。
  --dry：不執行子程序、不寫正式健康檔；把會寫的內容寫到 --out（必填）並用 check_health_fields 自驗，供測試。
欄位寫法（check_health_fields.py 的格式）：
  線代號＝C4-B；成功或失敗＝子程序結束碼為 0 才是「成功」，其餘（含 2 未完成、3 待定、1 拒跑、無法啟動）都是「失敗」；
  最後成功時間＝本次成功時為本次結束時間（台北，含時區），失敗時沿用舊健康檔的這一欄（只讀這一欄），沒有舊檔則 null；
  MANIFEST 鏈頭＝--manifest 檔的 sha256（MANIFEST_D 與 MIX-05 共用）；讀不到則 null 並記失敗；
  前綴檢查結果＝「未實作」（C4-B 沒有前綴一致檢查）；
  檔名、sha256＝只列 MANIFEST 一個檔（相對 research/tw_stock_selection 的路徑）與其 sha256；不列 vintage 表、訊號帳與任何輸出檔。
寫檔前一律以 check_health_fields.check_obj 自驗；不通過就不寫，結束碼 4。
結束碼：子程序的結束碼原樣回傳（0 成功）；4＝健康檔自驗不通過或寫檔失敗；5＝參數錯誤。"""
import argparse, datetime, hashlib, importlib.util, json, os, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, '..', '..', '..'))            # research/tw_stock_selection
HEALTH_DIR = os.path.join(ROOT, 'governance', 'forward_health', 'HEALTH')
CHECKER = os.path.join(ROOT, 'governance', 'forward_health', 'check_health_fields.py')
LINE = 'C4-B'
TZ = datetime.timezone(datetime.timedelta(hours=8))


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


def previous_success(path):
    """只讀舊健康檔的「最後成功時間」一欄；讀不到回 None。"""
    try:
        with open(path, encoding='utf-8') as f:
            v = json.load(f).get('最後成功時間')
        return v if isinstance(v, str) else None
    except Exception:
        return None


def manifest_ok(p):
    r = rel(p)
    return not os.path.isabs(r) and '..' not in r.split(os.sep) and os.path.basename(r).startswith('MANIFEST')


def build(exit_code, manifest, prev_success, now):
    names, shas, head = [], [], None
    try:
        head = sha256_file(manifest)
        names, shas = [rel(manifest)], [head]
    except OSError:
        pass
    success = (exit_code == 0) and head is not None
    return {
        '線代號': LINE,
        '最後成功時間': now.isoformat(timespec='seconds') if success else prev_success,
        'MANIFEST 鏈頭': head,
        '前綴檢查結果': '未實作',
        '檔名': names,
        'sha256': shas,
        '成功或失敗': '成功' if success else '失敗',
    }


def write_checked(obj, out, checker):
    errs = checker.check_obj(obj, out)
    if errs:
        print('健康檔自驗不通過，不寫：' + '；'.join(errs), file=sys.stderr)
        return False
    os.makedirs(os.path.dirname(out), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(out), suffix='.tmp')
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write('\n')
    os.replace(tmp, out)
    errs = checker.check_file(out)
    if errs:
        print('寫出後複核不通過：' + '；'.join(errs), file=sys.stderr)
        return False
    return True


def main(argv=None, now=None, runner=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if '--' in argv:
        k = argv.index('--'); own, cmd = argv[:k], argv[k + 1:]
    elif '--dry' in argv:
        own, cmd = argv, []
    else:
        print(__doc__, file=sys.stderr); return 5
    ap = argparse.ArgumentParser(add_help=False)
    ap.add_argument('--manifest', required=True)
    ap.add_argument('--dry', action='store_true')
    ap.add_argument('--out')
    try:
        a = ap.parse_args(own)
    except SystemExit:
        return 5
    if a.dry and not a.out:
        print('--dry 必須給 --out', file=sys.stderr); return 5
    if not a.dry and a.out:
        print('正式執行不得改輸出位置（固定寫 HEALTH/C4-B.json）', file=sys.stderr); return 5
    if not cmd and not a.dry:
        print('沒有要執行的指令', file=sys.stderr); return 5
    if not manifest_ok(a.manifest):
        print('MANIFEST 須在 research/tw_stock_selection 之內、檔名以 MANIFEST 開頭', file=sys.stderr); return 5
    out = a.out or os.path.join(HEALTH_DIR, LINE + '.json')
    if a.dry:
        code = 0
    else:
        run = runner or (lambda c: subprocess.run(c).returncode)      # 不擷取輸出：stdout／stderr 直接交給終端
        try:
            code = int(run(cmd))
        except OSError:
            code = 127
    now = now or datetime.datetime.now(TZ)
    obj = build(code, a.manifest, previous_success(out), now)
    if not write_checked(obj, out, load_checker()):
        return 4
    print(f'健康檔已寫：{rel(out)}（{obj["成功或失敗"]}）')
    return code


if __name__ == '__main__':
    sys.exit(main())
