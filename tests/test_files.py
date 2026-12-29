"""Bad input must stop with a plain message, and nothing risky may reach the page or the CSV."""
import csv, json, re, subprocess, sys, tempfile, unittest
from pathlib import Path

from helper import AISLES, folder, item, orders, place
from slot import run
from slotting.load import BadInput, load
from slotting.page import safe

ROOT = Path(__file__).resolve().parent.parent


def good(**k):
    a = dict(places=["A2", "B8"], items=["x"], where={"B8": "x"}, picks=orders((10, "x")))
    a.update(k)
    return folder(**a)


def quiet_run(path):
    import contextlib, io
    said = io.StringIO()
    with contextlib.redirect_stdout(said):
        run(path, path / "out")
    page = (path / "out" / "slotting.html").read_text(encoding="utf-8")
    data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1))
    rows = list(csv.reader(open(path / "out" / "moves.csv", encoding="utf-8-sig", newline="")))
    return said.getvalue(), page, data, rows


class BadFiles(unittest.TestCase):
    def stops(self, words, path):
        with self.assertRaises(BadInput) as e:
            load(path)
        self.assertIn(words, str(e.exception))

    def test_good_files_load(self):
        load(good())

    def test_each_problem_is_named(self):
        for words, k in (
            ("places.csv row 2: space_litres should be a number", dict(places=[place("A2", space_litres="big"), "B8"])),
            ("max_kg should be a number of 0 or more, not '-1'", dict(places=[place("A2", max_kg=-1), "B8"])),
            ("not 'nan'", dict(places=[place("A2", max_kg="nan"), "B8"])),
            ("at_m is outside aisle A", dict(places=[place("A2", at=10.5), "B8"])),
            ("aisle 'C' is not in aisles.csv", dict(places=["C2", "B8"])),
            ("place 'A2' is listed twice", dict(places=["A2", "A2", "B8"])),
            ("fixed should be", dict(places=[place("A2", fixed="maybe"), "B8"])),
            ("item 'x' is listed twice", dict(items=["x", "x"])),
            ("item 'q' is not in items.csv", dict(where={"B8": "q"})),
            ("place 'B9' is not in places.csv", dict(where={"B9": "x"})),
            ("date should look like 2026-03-31, not '03/04/2026'", dict(picks=[["03/04/2026", "T1", "x"]])),
            ("already has another date", dict(picks=[["2026-01-05", "T1", "x"], ["2026-01-06", "T1", "x"]])),
            ("picks.csv has no orders", dict(picks=[])),
            ("direction should be both or up or down", dict(aisles=[["A", 0, 0, 10, "sideways"], AISLES[1]])),
            ("to_m must be more than from_m", dict(aisles=[["A", 0, 10, 10, "both"], AISLES[1]])),
            ("doesn't reach there", dict(crossings=[[11, "A", "B", "yes"]])),
            ("must both be in aisles.csv", dict(crossings=[[0, "A", "Q", "yes"]])),
            ("'min_pick' is not a setting", dict(min_pick=3)),
            ("cart_kg must be more than 0", dict(cart_kg=0)),
            ("max_moves should be a number", dict(max_moves="ten")),
            ("door_m is outside", dict(door_m=11)),
            ("door_aisle and door_m must say", dict(door_aisle="Q")),
        ):
            with self.subTest(words):
                self.stops(words, good(**k))

    def test_missing_file_column_and_odd_encoding(self):
        path = good()
        (path / "picks.csv").unlink()
        self.stops("picks.csv is missing", path)
        (path / "picks.csv").write_text("date,trip\n", encoding="utf-8")
        self.stops("no column called item", path)
        (path / "picks.csv").write_bytes("date,trip,item\n2026-01-05,T1,caf\u00e9\n".encode("cp1252"))
        self.stops("CSV UTF-8", path)
        self.stops("There is no folder", path / "nowhere")

    def test_only_unreachable_orders(self):
        with self.assertRaises(BadInput):
            quiet_run(good(crossings=[]))

    def test_command_line_shows_the_message_without_a_traceback(self):
        done = subprocess.run([sys.executable, str(ROOT / "slot.py"), str(good(picks=[]))], capture_output=True, text=True)
        self.assertEqual((done.returncode, "Traceback" in done.stderr), (1, False))
        self.assertIn("no orders", done.stderr)


class Output(unittest.TestCase):
    def test_risky_cells(self):
        for v in ("=1+1", "+1", "-1", "@x", "\t=1", " =1", "03-2", "1/2", "007", "1E5", "123456789012", "Mar-1", "MAR1", "3 June"):
            self.assertEqual(safe(v), "'" + v)
        for v in ("A03-1", "SKU-096", "Mugs 86", "12", "Marbles 4 pack", 5, -2.5, ""):
            self.assertEqual(safe(v), v)

    def test_page_and_list_agree_and_hostile_text_stays_text(self):
        nasty = "</script><img src=x onerror=alert(1)>"
        row = item("x")
        row[1] = "=" + nasty
        path = good(items=[row], name=nasty)
        said, page, data, rows = quiet_run(path)
        self.assertEqual(page.count("<img"), 0)
        self.assertEqual(data["name"], nasty)
        self.assertEqual(rows[1][3], "'=" + nasty)
        self.assertEqual((rows[1][7], rows[1][8]), ("200", "92"))
        self.assertEqual([m["saving"] for m in data["moves"]], [200])
        self.assertEqual([v["total"] for v in data["layouts"]], [240, 40])
        self.assertIn("Suggested: 1 move,", said)

    def test_who_picked_is_never_read(self):
        path = good()
        lines = (path / "picks.csv").read_text(encoding="utf-8").splitlines()
        (path / "picks.csv").write_text("\n".join([lines[0] + ",picker"] + [s + ",Person Seven" for s in lines[1:]]), encoding="utf-8")
        said, page, _, rows = quiet_run(path)
        self.assertNotIn("Person Seven", said + page + str(rows))
        self.assertNotIn("Person Seven", str(load(path)))

    def test_says_when_nothing_is_worth_moving(self):
        said, page, data, rows = quiet_run(good(where={"A2": "x"}))
        self.assertIn("It isn't worth moving anything", said)
        self.assertEqual((data["moves"], len(rows)), ([], 1))

    def test_says_when_a_full_stockroom_is_the_problem(self):
        said, _, data, _ = quiet_run(good(items=["x", "y"], where={"B8": "x", "A2": "y"}))
        self.assertIn("need an empty place", said)
        self.assertTrue(data["full"])
        self.assertIn("x with y", str(data["notes"]))

    def test_page_carries_its_warnings_and_fetches_nothing(self):
        _, page, _, _ = quiet_run(good())
        for words in ("not anyone's speed", "must not be used to time, rank or judge", "It isn't safety advice", "a person decides"):
            self.assertIn(words, page)
        self.assertIsNone(re.search(r"""(src|href)\s*=\s*["']?(https?:)?//|@import|fetch\(""", page))

    def test_short_history_gives_no_range(self):
        said, _, data, _ = quiet_run(good(picks=orders((10, "x"), weeks=4)))
        self.assertIn("Not enough weeks", said)
        self.assertEqual(data["tests"], [])

    def test_kind_with_no_items_is_a_warning_not_a_stop(self):
        _, _, data, _ = quiet_run(good(apart=[["food", "chem", 3]]))
        self.assertIn("no item has the kind 'chem'", str(data["notes"]))

    def test_the_chart_and_the_list_give_the_same_savings(self):
        """The chart takes one total from the next. Rounding the totals first once made it 261 beside a list saying 260."""
        path = Path(tempfile.mkdtemp(prefix="slotting_test_"))
        subprocess.run([sys.executable, str(ROOT / "slot.py"), "--demo", "--out", str(path)], check=True, capture_output=True)
        page = (path / "slotting.html").read_text(encoding="utf-8")
        data = json.loads(re.search(r'<script id="data" type="application/json">(.*?)</script>', page, re.S).group(1))
        totals = [layout["total"] for layout in data["layouts"]]
        self.assertGreater(len(data["moves"]), 3)
        for before, after, move in zip(totals, totals[1:], data["moves"]):
            self.assertLessEqual(abs(before - after - move["saving"]), 0.501)


if __name__ == "__main__":
    unittest.main()
