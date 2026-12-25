#!/usr/bin/env python3
"""前推監測線健康檔欄位檢查（資料組，2026-12-25；規格 governance/FORWARD_LINES_HEALTH_SPEC.txt r3 第四節 4，D-410）。
已經稽核部核過、可用（agents/mon_gov07c/MON_FWD_HEALTH_R2_AND_C4B_TOOL.txt，commit e8859738）。r2（2026-12-26）依 agents/mon_gov07c/MON_FWD_HEALTH_PREP_REVIEW.txt 第一節必改 3 處與建議 1 修改。

只核欄位名稱、型別與格式，拒絕多出的欄位；不讀任何淨值，不開健康檔以外的檔，也不連網。
用法：python3 -I -B check_health_fields.py <HEALTH 資料夾或單一 json 檔> [...]
結束碼：0＝全部通過；1＝任一份不通過（多一欄、少一欄、型別或格式不符、檔名與線代號不符、讀不到或不是 JSON）。
不通過的檔整份退回，程式只印「哪一份、哪一欄、為什麼」，不印欄位的值。

健康檔格式（JSON 物件，恰好下列七個鍵，不多不少）：
  線代號          字串，須是規格第五節列出的線代號之一，且等於檔名（<線代號>.json）
  最後成功時間    字串，ISO 8601 含時區，例 2026-12-28T07:05:00+08:00；沒有成功過寫 null
  MANIFEST 鏈頭   字串，64 碼小寫十六進位（sha256）；沒有輸入包寫 null
  前綴檢查結果    字串，只能是「通過」「不通過」「未實作」
  檔名            字串陣列：只列輸入包與 MANIFEST，不列淨值檔與判定檔。須過允許清單（英數字、底線、連字號、點、斜線；
                  不得以斜線開頭或含 ..；檔名須以 MANIFEST 開頭或等於 SHA256SUMS，否則路徑須含 /inputs/），且不得含禁用字樣
  sha256          字串陣列：和「檔名」一一對應，每個都是 64 碼小寫十六進位
  成功或失敗      字串，只能是「成功」「失敗」
"""
import datetime, json, os, re, sys

LINES = ('SURGE-LIVE', 'MIX-05', 'C4-A', 'C4-B', 'C4-D', 'GOV07c', 'NEW-10', 'S158')   # 規格第五節
FIELDS = ('線代號', '最後成功時間', 'MANIFEST 鏈頭', '前綴檢查結果', '檔名', 'sha256', '成功或失敗')
HEX64 = re.compile(r'[0-9a-f]{64}')                       # 一律用 fullmatch（r2，稽核部必改 2）
ISO = re.compile(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?(Z|[+-]\d{2}:\d{2})')
# 檔名允許清單（r2，稽核部必改 1）：只准英數字、底線、連字號、點、斜線；不得以斜線開頭、不得含 ..；
# 且檔名（最後一段）須以 MANIFEST 開頭或等於 SHA256SUMS，否則路徑須含 /inputs/。禁用字樣照舊，兩道都要過。
NAME_CHARS = re.compile(r'[A-Za-z0-9_./-]+')
# 產出檔只列輸入包與 MANIFEST（規格第四節 4）：檔名含下列字樣一律退回
BANNED = re.compile(r'nav|淨值|judge|判定|eval|評估|ret(urn)?s?[._]|報酬|pnl|損益|position|部位|holding|持股|account|帳戶|owner|verdict', re.I)


def check_obj(obj, fname):
    """回傳錯誤訊息清單（空＝通過）。訊息只含欄名與原因，不含值。"""
    errs = []
    if not isinstance(obj, dict):
        return ['最上層不是 JSON 物件']
    keys = list(obj.keys())
    extra = [k for k in keys if k not in FIELDS]
    missing = [k for k in FIELDS if k not in obj]
    if extra: errs.append('多出 %d 個欄位（整份退回；欄名不印出）' % len(extra))   # r2 必改 3：不印多出的欄名
    if missing: errs.append('缺欄位：%s' % '、'.join(missing))
    if extra or missing:
        return errs
    line = obj['線代號']
    if not isinstance(line, str) or line not in LINES:
        errs.append('線代號 不是規格第五節的線代號')
    elif os.path.basename(fname) != line + '.json':
        errs.append('檔名和線代號不符（應為 <線代號>.json）')
    t = obj['最後成功時間']
    if t is not None and not _iso_ok(t):
        errs.append('最後成功時間 不是含時區、可解析的 ISO 8601 字串或 null')
    m = obj['MANIFEST 鏈頭']
    if m is not None and (not isinstance(m, str) or not HEX64.fullmatch(m)):
        errs.append('MANIFEST 鏈頭 不是 64 碼小寫十六進位或 null')
    if obj['前綴檢查結果'] not in ('通過', '不通過', '未實作'):
        errs.append('前綴檢查結果 只能是 通過／不通過／未實作')
    if obj['成功或失敗'] not in ('成功', '失敗'):
        errs.append('成功或失敗 只能是 成功／失敗')
    names, shas = obj['檔名'], obj['sha256']
    if not isinstance(names, list) or not all(isinstance(x, str) and x for x in names):
        errs.append('檔名 不是非空字串的陣列')
        names = None
    if not isinstance(shas, list) or not all(isinstance(x, str) and HEX64.fullmatch(x) for x in shas):
        errs.append('sha256 不是 64 碼小寫十六進位字串的陣列')
        shas = None
    if names is not None and shas is not None and len(names) != len(shas):
        errs.append('檔名 與 sha256 個數不同')
    if names is not None:
        badn = [i for i, x in enumerate(names) if not _name_ok(x)]
        if badn: errs.append('檔名 第 %s 個不在允許清單（只准英數字、底線、連字號、點、斜線；須是 MANIFEST、SHA256SUMS 或 /inputs/ 下的檔）' % '、'.join(str(i + 1) for i in badn))
        bad = [i for i, x in enumerate(names) if BANNED.search(x)]
        if bad: errs.append('檔名 第 %s 個含淨值、判定或帳戶類字樣（只准列輸入包與 MANIFEST）' % '、'.join(str(i + 1) for i in bad))
    if obj['成功或失敗'] == '成功' and obj['最後成功時間'] is None:
        errs.append('成功或失敗 寫成功，但最後成功時間是 null')
    return errs


def _iso_ok(t):
    if not isinstance(t, str) or not ISO.fullmatch(t):
        return False
    try:
        d = datetime.datetime.fromisoformat(t.replace('Z', '+00:00'))
    except ValueError:
        return False
    return d.tzinfo is not None


def _name_ok(x):
    if not NAME_CHARS.fullmatch(x) or x.startswith('/') or '..' in x:
        return False
    base = x.rsplit('/', 1)[-1]
    return base.startswith('MANIFEST') or base == 'SHA256SUMS' or '/inputs/' in '/' + x


def check_file(path):
    try:
        with open(path, encoding='utf-8') as fh:
            obj = json.load(fh, object_pairs_hook=_no_dup)
    except _Dup:
        return ['有重複的鍵（鍵名不印出）']
    except Exception as e:
        return ['讀不到或不是 JSON（%s）' % type(e).__name__]
    return check_obj(obj, path)


class _Dup(Exception):
    pass


def _no_dup(pairs):
    seen = set()
    for k, _ in pairs:
        if k in seen: raise _Dup(k)
        seen.add(k)
    return dict(pairs)


def main(argv):
    if not argv:
        print(__doc__); return 1
    files = []
    for a in argv:
        if os.path.isdir(a):
            for f in sorted(os.listdir(a)):
                files.append(os.path.join(a, f))                 # r2 建議：.json 以外的檔也列入，於下方退回
        else:
            files.append(a)
    if not files:
        print('沒有健康檔可核'); return 1
    bad = 0
    for p in files:
        errs = check_file(p) if p.endswith('.json') else ['不是 .json 檔（健康資料夾只准放健康檔）']
        if errs:
            bad += 1
            print('退回 %s：%s' % (p, '；'.join(errs)))
        else:
            print('通過 %s' % p)
    print('%d 份通過、%d 份退回' % (len(files) - bad, bad))
    return 0 if bad == 0 else 1


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
