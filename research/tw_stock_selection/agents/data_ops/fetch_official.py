#!/usr/bin/env python3
"""資料組 D-278 官方資料抓取工具（輕量、單執行緒）。

用法：python3 -I -B fetch_official.py <輸出目錄> <清單檔>
清單檔每行：<存檔名>\t<URL>
規則：
- 同站請求間隔 >= 3.2 秒。
- 不跟隨轉址；任何 3xx、401、403、405、429、451，或內容含 WAF 字樣 -> 記 blocked，整個工具停止（不重試）。
- 其他非 200（例如 5xx）-> 記 fail，該站停止。
- 固定 UA，不送 cookie、不帶個人資料。
- 每發都寫一列到 <輸出目錄>/MANIFEST.csv：utc,name,url,http,bytes,sha256,result
- 已存在且 MANIFEST 有 ok 紀錄的檔名跳過（可續抓）。
- 台北 08:00~08:50、18:15~19:10 不發請求（到點就停）。
"""
import csv, hashlib, os, sys, time, datetime as dt, urllib.request, urllib.error, gzip

UA = "Mozilla/5.0 (research data fetch; contact withheld)"
WAF = ("因為安全性考量", "FOR SECURITY REASONS")
GAP = 3.2
TPE = dt.timezone(dt.timedelta(hours=8))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def quiet_window():
    t = dt.datetime.now(TPE).time()
    return (dt.time(8, 0) <= t < dt.time(8, 50)) or (dt.time(18, 15) <= t < dt.time(19, 10))


def main(out, listfile):
    os.makedirs(out, exist_ok=True)
    man = os.path.join(out, "MANIFEST.csv")
    done = set()
    if os.path.exists(man):
        for r in csv.DictReader(open(man, encoding="utf-8")):
            if r["result"] == "ok":
                done.add(r["name"])
    else:
        with open(man, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow(["utc", "name", "url", "http", "bytes", "sha256", "result"])
    opener = urllib.request.build_opener(NoRedirect)
    last = {}
    items = [l.rstrip("\n").split("\t") for l in open(listfile, encoding="utf-8") if l.strip()]
    n_ok = 0
    for name, url in items:
        if name in done:
            continue
        if quiet_window():
            print("STOP quiet window"); return 4
        host = url.split("/")[2]
        w = GAP - (time.time() - last.get(host, 0))
        if w > 0:
            time.sleep(w)
        last[host] = time.time()
        utc = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        code, body = None, b""
        try:
            with opener.open(req, timeout=60) as r:
                code, body = r.status, r.read()
        except urllib.error.HTTPError as e:
            code, body = e.code, e.read() or b""
        except Exception as e:
            code, body = "ERR:" + type(e).__name__, b""
        txt = body[:4000].decode("utf-8", "ignore")
        if isinstance(code, int) and (300 <= code < 400 or code in (401, 403, 405, 429, 451)) or any(k in txt for k in WAF):
            res = "blocked"
        elif code != 200:
            res = "fail"
        else:
            res = "ok"
        sha = hashlib.sha256(body).hexdigest()
        if res == "ok":
            path = os.path.join(out, name)
            data = body
            if len(body) > 4_500_000 and not name.endswith(".gz"):
                path += ".gz"; data = gzip.compress(body, mtime=0)
            with open(path, "wb") as f:
                f.write(data)
            n_ok += 1
        with open(man, "a", newline="", encoding="utf-8") as f:
            csv.writer(f).writerow([utc, name, url, code, len(body), sha, res])
        print(utc, name, code, len(body), res, flush=True)
        if res != "ok":
            print("STOP", res, host); return 3
    print("DONE ok", n_ok)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1], sys.argv[2]))
