#!/usr/bin/env python3
"""fill_ratio_export.py 的測試；全部用假資料。python3 -I -B test_fill_ratio_export.py"""
import contextlib, csv, importlib.util, io, json, os, random, tempfile, unittest
H = os.path.dirname(os.path.abspath(__file__))
sp = importlib.util.spec_from_file_location("x", os.path.join(H, "fill_ratio_export.py")); X = importlib.util.module_from_spec(sp); sp.loader.exec_module(X)
OLD = ["日期", "代號", "買賣", "整股或零股", "委託價", "成交股數", "成交均價", "手續費", "交易稅", "當日整股開盤價", "備註"]
NEW = OLD + ["成交時間", "成交當下整股價"]


def run(cols, rows):
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "f.csv")
        with open(p, "w", encoding="utf-8-sig", newline="") as fh: w = csv.writer(fh); w.writerow(cols); w.writerows(rows)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf): X.main(["--fills", p, "--out", os.path.join(d, "o")])
        raw = open(os.path.join(d, "o", "fill_ratios.csv"), encoding="utf-8").read(); rep = open(os.path.join(d, "o", "fill_cost_report.txt"), encoding="utf-8").read()
        assert buf.getvalue() == rep and sorted(os.listdir(os.path.join(d, "o"))) == ["fill_cost_report.txt", "fill_ratios.csv"]
        return list(csv.DictReader(io.StringIO(raw))), rep, raw


ROW = ["2099-01-13", "9871", "買", "零股", 61.3, 7209, 56.9, 163, 0, 56.6, "", "09:00:07", 56.7]
def row(**k): r = list(ROW); [r.__setitem__(NEW.index(c), v) for c, v in k.items()]; return r


class T(unittest.TestCase):
    def test_n(self):                                   # S153 7.3 的表與實用目標
        self.assertEqual([X.n_required(s, h, 1.96, 0) for s in (1.84, .84, 1.01) for h in (.1, .2, .3)], [1301, 326, 145, 272, 68, 31, 392, 98, 44])
        self.assertEqual((X.n_required(.84), X.n_required(1.01)), (49, 70))
    def test_s153_example(self):                        # S153 7.2 的假想例：溢價 +35bp、對開盤 +53bp
        o, _, _ = run(NEW, [ROW]); self.assertEqual((o[0]["對開盤價差%"], o[0]["對當下整股價差%"], o[0]["時間分段"]), ("0.53", "0.35", "09:00-09:05"))
    def test_privacy(self):
        o, rep, raw = run(NEW, [ROW, row(成交當下整股價="壞值8888"), row(成交均價="壞值7777"), row(備註="祕密字樣")])
        self.assertEqual(list(o[0]), X.OUT_COLS)
        for s in ("9871", "7209", "56.9", "56.6", "56.7", "61.3", "163", "8888", "7777", "祕密", "09:00:07"):
            self.assertNotIn(s, raw); self.assertNotIn(s, rep)
        self.assertIn("第 3 列「成交當下整股價」", rep); self.assertIn("第 4 列「成交均價」", rep)
    def test_old_columns(self):
        o, rep, _ = run(OLD, [ROW[:11]]); self.assertEqual((o[0]["對當下整股價差%"], o[0]["時間分段"]), ("", "沒填")); self.assertIn("目前 0 筆", rep); self.assertIn("還差 70 筆", rep)
    def test_excluded(self):
        o, rep, _ = run(NEW, [row(成交股數=0, 成交均價=""), row(備註="待券商對帳單更正"), row(代號="範例A"), row(成交當下整股價=5.67), row(買賣="買進")])
        self.assertEqual(len(o), 1); self.assertEqual(o[0]["對當下整股價差%"], ""); self.assertIn("沒成交 1、暫估價 1；有欄位填錯 2 處", rep)
    def test_target_only(self):                         # 整股、賣出、0050 不算進主要筆數
        _, rep, _ = run(NEW, [ROW, row(整股或零股="整股"), row(買賣="賣"), row(代號="0050")]); self.assertIn("目前 1 筆", rep); self.assertIn("還差 69 筆", rep)
    def test_exec_log(self):
        p = os.path.join(H, "draft", "exec_log_EXAMPLE_DRAFT.csv"); rows = list(csv.reader(open(p, encoding="utf-8")))
        for r in rows[1:]: r[1] = r[1].replace("範例", "假")
        o, rep, _ = run(rows[0], rows[1:]); self.assertEqual(len(o), 5); self.assertIn("沒成交 1", rep)
        z = [r for r in o if r["標的類別"] == "個股" and r["整股或零股"] == "零股"][0]; self.assertEqual((z["對開盤價差%"], z["對當下整股價差%"]), ("0.16", "0.16"))
    def test_time(self):
        for s, b in {"09:00": "09:00-09:05", "9:04:59": "09:00-09:05", "09:05": "09:05-09:10", "09:10:00": "09:10-09:30", "09:30": "09:30-13:30", "13:30:00": "09:30-13:30",
                     "14:30": "盤後", "09:01:02～09:07:00": "09:00-09:05", "": "沒填", "九點": "看不懂", "08:59": "看不懂", "09:75": "看不懂"}.items(): self.assertEqual(X.time_bin(s), b, s)
    def test_progress(self):
        p = X.progress([.3, .5] * 9 + [.4]); self.assertEqual((p["n"], p["need"], p["left"]), (19, 70, 51))
        p = X.progress([.2, .4] * 10); self.assertEqual((p["need"], p["left"]), (20, 0))
        p = X.progress([-1.7, 2.3] * 10); self.assertEqual(p["need"], X.n_required(X.statistics.stdev([-1.7, 2.3] * 10))); self.assertGreater(p["left"], 0)
    def test_once_not_revised(self):                    # 先達標判「不能排除」，之後資料變好，結論不變；檔案內順序打亂也一樣
        bad = [(f"2099-{m:02d}-13", v) for m in range(1, 6) for v in (.5, .7, .5, .7)]; good = [(f"2100-{m:02d}-13", 0.0) for m in range(1, 13) for _ in range(9)]
        a = X.first_decision(bad); self.assertEqual((a["作成年月"], a["筆數"], a["結論"]), ("2099-05", 20, "不能排除「貴 0.6%」"))
        mix = bad + good; self.assertLess(X.progress([v for _, v in mix])["mean"] + 1.645 * X.progress([v for _, v in mix])["sd"] / len(mix) ** .5, .6)      # 若重看就會翻案
        random.Random(1).shuffle(mix); self.assertEqual(X.first_decision(mix), a)
        ok = X.first_decision([(d, v - .4) for d, v in bad]); self.assertEqual(ok["結論"], "可以排除「貴 0.6%」")
        self.assertIsNone(X.first_decision(bad[:-1])); self.assertIsNone(X.first_decision([]))
    def test_same_day_not_split(self):                  # 第 20 筆落在同一天中間，要整天 24 筆一起算
        dx = [(f"2099-{m:02d}-13", v) for m in (1, 2, 3) for v in (.2, .4) * 4]; self.assertEqual(X.first_decision(dx)["筆數"], 24)
    def test_record_file(self):                         # 走完整程式：未達標不寫紀錄；達標寫一次；之後補資料也不改；壞檔會停
        def rows(k, now): return [row(日期=f"2099-{i // 4 + 1:02d}-13", 成交均價=100.5 + .2 * (i % 2), 當日整股開盤價=100, 成交當下整股價=now) for i in range(k)]
        with tempfile.TemporaryDirectory() as d:
            p, o = os.path.join(d, "f.csv"), os.path.join(d, "o"); J = os.path.join(o, "fill_cost_decision.json")
            def go(rs):
                with open(p, "w", encoding="utf-8", newline="") as fh: w = csv.writer(fh); w.writerow(NEW); w.writerows(rs)
                b = io.StringIO()
                with contextlib.redirect_stdout(b): X.main(["--fills", p, "--out", o])
                return b.getvalue()
            self.assertIn("還沒有正式結論", go(rows(16, 100))); self.assertFalse(os.path.exists(J))
            r1 = go(rows(20, 100)); raw = open(J, "rb").read(); self.assertIn("正式結論已於 2099-05 作成，不再改：不能排除", r1); self.assertNotIn("請核對", r1); self.assertEqual(tuple(json.loads(raw)), X.DECISION_KEYS)
            r2 = go(rows(20, 100) + [row(日期="2100-01-13", 成交均價=100, 當日整股開盤價=100, 成交當下整股價=100)] * 60); self.assertIn("不能排除", r2); self.assertIn("目前 80 筆", r2); self.assertNotIn("可以排除", r2); self.assertNotIn("請核對", r2)
            r3 = go(rows(20, 100.5)); self.assertIn("不能排除", r3); self.assertIn("正式結論照原紀錄，不改", r3); self.assertEqual(open(J, "rb").read(), raw)
            open(J, "w").write("{}")
            with self.assertRaises(SystemExit): go(rows(20, 100))
    def test_false_alarm(self):                         # 模擬：真的貴 0.6% 時誤判約 5～6%；真的只貴 0.3% 時約八成看得出來
        R = random.Random(20261226)
        def rate(mu, sd, N=1500):
            k = 0
            for _ in range(N):
                a = X.first_decision([(f"{2099 + m // 12}-{m % 12 + 1:02d}-13", R.gauss(mu, sd)) for m in range(40) for _ in range(4)]); k += bool(a) and a["結論"].startswith("可以")
            return k / N
        self.assertLess(rate(.6, .84), .08); self.assertGreater(rate(.3, .84), .74)
    def test_empty_missing(self):
        self.assertIn("還差 70 筆", run(NEW, [])[1])
        with self.assertRaises(SystemExit): run(NEW[1:], [])


if __name__ == "__main__": unittest.main(warnings="ignore")
