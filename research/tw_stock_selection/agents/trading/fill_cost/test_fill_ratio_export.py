#!/usr/bin/env python3
"""fill_ratio_export.py 的測試；全部用假資料。python3 -I -B test_fill_ratio_export.py"""
import contextlib, csv, importlib.util, io, os, tempfile, unittest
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
        p = X.progress([.3, .5] * 9 + [.4]); self.assertEqual((p["n"], p["need"], p["left"]), (19, 70, 51)); self.assertIn("不能拿來下結論", p["verdict"])
        p = X.progress([.2, .4] * 10); self.assertEqual((p["need"], p["left"]), (20, 0)); self.assertIn("可以排除", p["verdict"])
        p = X.progress([.5, .7] * 10); self.assertIn("不能排除", p["verdict"])
        p = X.progress([-1.7, 2.3] * 10); self.assertEqual(p["need"], X.n_required(X.statistics.stdev([-1.7, 2.3] * 10))); self.assertGreater(p["left"], 0)
    def test_empty_missing(self):
        self.assertIn("還差 70 筆", run(NEW, [])[1])
        with self.assertRaises(SystemExit): run(NEW[1:], [])


if __name__ == "__main__": unittest.main(warnings="ignore")
