#!/usr/bin/env python3
"""no_list_log.py 的測試：全用假資料，寫在暫存資料夾。python3 -I -B test_no_list_log.py"""
import json, os, subprocess, sys, tempfile
T = os.path.join(os.path.dirname(os.path.abspath(__file__)), "no_list_log.py"); bad = 0


def run(*a):
    r = subprocess.run([sys.executable, "-I", "-B", T, *a], capture_output=True, text=True); return r.returncode, r.stdout + r.stderr


def ok(name, cond):
    global bad; bad += not cond; print(("過　" if cond else "不過") + name)


with tempfile.TemporaryDirectory() as d:
    def J(m, n=600, st="有訊號", sig=None, f=None):
        p = os.path.join(d, f or m + ".json"); j = dict(signal_month=m, sig_date=sig or m + "-12", status=st)
        if n is not None: j["n_univ_surge"] = n
        json.dump(j, open(p, "w", encoding="utf-8"), ensure_ascii=False); return p
    def add(log, m, dv, n=600, st="有訊號", why=None, js=True):
        return run("add", "--log", log, "--month", m, "--sig", m + "-12", "--delivered", dv, *(["--list-json", J(m, n, st)] if js else []), *(["--reason", why] if why else []))
    L = lambda k: os.path.join(d, k + ".csv")
    st = lambda log, m: run("status", "--log", log, "--month", m)
    a = L("a"); add(a, "2026-12", "是"); ok("正常月份回 0", st(a, "2026-12")[0] == 0)
    add(a, "2027-01", "否", None, "資料不足", "資料不足"); r = st(a, "2027-01"); ok("第 1 個月不示警", r[0] == 0 and "連續沒交表 1 個月" in r[1])
    add(a, "2027-02", "否", 600, "有訊號", "獨立重算不符"); r = st(a, "2027-02"); ok("第 2 個月示警（原因不同也算）", r[0] == 20 and "連續第 2 個月" in r[1] and "跌破季線" in r[1])
    add(a, "2027-03", "否", 600, "有訊號", "KY示警"); r = st(a, "2027-03"); ok("第 3 個月再示警一次", r[0] == 20 and "連續第 3 個月" in r[1])
    add(a, "2027-04", "是"); ok("換了股就歸零", st(a, "2027-04")[0] == 0)
    b = L("b"); add(b, "2026-12", "否", 30, "無訊號", "有分數公司少於50家"); ok("少於 50 家第 1 個月", st(b, "2026-12")[0] == 0)
    add(b, "2027-01", "否", 12, "無訊號", "有分數公司少於50家"); r = st(b, "2027-01"); ok("少於 50 家連 2 個月升級、跨年", r[0] == 30 and "長期問題" in r[1] and "連續第 2 個月" in r[1])
    c = L("c"); add(c, "2027-01", "否", 30, "無訊號", "有分數公司少於50家"); add(c, "2027-02", "否", None, "資料不足", "資料不足"); add(c, "2027-03", "否", 20, "無訊號", "有分數公司少於50家")
    ok("檔數不明的月份不歸零", st(c, "2027-03")[0] == 30); ok("檔數不明不加算", st(c, "2027-02")[0] == 20)
    e = L("e"); add(e, "2027-01", "是", 49); add(e, "2027-02", "是", 50); ok("剛好 50 家不算少", st(e, "2027-02")[0] == 0)
    g = L("g"); add(g, "2026-12", "是"); r = st(g, "2027-01"); ok("這個月沒紀錄回 40", r[0] == 40 and "沒啟動" in r[1])
    add(g, "2027-02", "否", 600, "有訊號", "其他"); ok("中間缺一個月回 40", st(g, "2027-02")[0] == 40)
    h = L("h"); add(h, "2027-01", "否", 600, "有訊號", "其他"); add(h, "2027-02", "延後", None, "資料不足"); r = st(h, "2027-02"); ok("延後不算", r[0] == 0 and "延長期限" in r[1])
    add(h, "2027-02", "否", None, "資料不足", "資料不足"); ok("同月後記的為準", st(h, "2027-02")[0] == 20); ok("舊列還在", len(open(h, encoding="utf-8").readlines()) == 4)
    q = L("q"); add(q, "2027-01", "否", 600, "有訊號", "其他"); add(q, "2027-02", "延後", None, "資料不足"); add(q, "2027-03", "否", 600, "有訊號", "其他")
    r = st(q, "2027-03"); ok("延後沒補記，看後面月份回 40", r[0] == 40 and "【缺結果】2027-02" in r[1])
    add(q, "2027-02", "否", 600, "有訊號", "其他"); r = st(q, "2027-03"); ok("補記後連續 3 個月", r[0] == 20 and "連續第 3 個月" in r[1])
    i = L("i"); ok("沒有名單檔也記得進去", add(i, "2027-01", "否", js=False, why="程式出錯")[0] == 0 and "沒有名單檔" in open(i, encoding="utf-8").read())
    before = open(i, "rb").read()
    ok("沒交表沒寫原因就停", add(i, "2027-02", "否")[0] == 1); ok("名單不是有訊號卻寫交出就停", add(i, "2027-02", "是", 30, "無訊號")[0] == 1)
    ok("拒收策略帳戶版", run("add", "--log", i, "--month", "2027-02", "--sig", "2027-02-12", "--delivered", "是", "--list-json", J("2027-02", f="2027-02_strategy.json"))[0] == 1)
    ok("月份不同就停", run("add", "--log", i, "--month", "2027-02", "--sig", "2027-02-12", "--delivered", "是", "--list-json", J("2027-03"))[0] == 1)
    ok("出名單日不同就停", run("add", "--log", i, "--month", "2027-02", "--sig", "2027-02-15", "--delivered", "是", "--list-json", J("2027-02"))[0] == 1)
    ok("被擋下時沒有寫入", open(i, "rb").read() == before)
    k = L("k"); open(k, "w", encoding="utf-8").write("a,b\n1,2\n"); ok("欄位不對就停", st(k, "2027-01")[0] == 1); ok("空紀錄就停", st(L("none"), "2027-01")[0] == 1)
print("全部通過" if not bad else f"{bad} 項不過"); sys.exit(bool(bad))
