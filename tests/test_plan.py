"""The rules and the choices, worked by hand on the little stockroom in helper.py."""
import random, unittest

from helper import AISLES, CROSSINGS, case, item, moves, orders, place
from slotting.plan import Stock, breaches, look_back, plan, promise, saved
from slotting.load import load

BUSY = orders((10, "x"))          # x is picked alone, ten times a week


def one(places, x="x", at="B8", **k):
    """Item x sits in B8 (24 m a trip) and may go to `places`."""
    return moves(case([at] + places, [x], {at: "x"}, k.pop("picks", BUSY), **k))


class Money(unittest.TestCase):
    def test_saving_work_and_payback(self):
        s = case(["A2", "B8"], ["x"], {"B8": "x"}, BUSY)
        m = plan(s)["steps"][0]
        self.assertEqual(m["saving"] / 100, 10 * (24 - 4))       # 24 m a trip becomes 4 m
        # Door to B8 is 12 m. B8 to A2 is 14 m and back 14 m, plus 40 m handling. B8 to the door is 12 m.
        self.assertEqual(m["effort"] / 100, 12 + 14 + 14 + 40 + 12)
        self.assertAlmostEqual(m["payback"], 92 / 200)

    def test_two_cart_loads_double_the_carrying(self):
        for kg, loads in ((60, 1), (61, 2)):                     # a cart takes 60 kg
            s = case(["A2", "B8"], [item("x", stock_kg=kg)], {"B8": "x"}, BUSY)
            self.assertEqual(plan(s)["steps"][0]["effort"] / 100, 24 + loads * 68)

    def test_not_worth_it_when_work_costs_more_than_it_saves(self):
        # A8 to A2 saves 12 m a trip. One trip a week for 8 weeks saves 96 m. Work: 8 + 6 + 6 + handling + 8.
        for handling, want in ((67, [("x", "A8", "A2")]), (68, [])):       # 95 m is worth it, 96 m is not
            self.assertEqual(one(["A2"], at="A8", picks=orders((1, "x")), handling_m=handling, min_picks=0), want)

    def test_short_history_is_scaled_to_the_weeks_ahead(self):
        # The same 12 m a week, seen over only 4 weeks. Over the 8 weeks ahead it is still worth 96 m; over 4, 48 m.
        for ahead, want in ((8, 1), (4, 0)):
            got = one(["A2"], at="A8", picks=orders((1, "x"), weeks=4), handling_m=67, min_picks=0, weeks_ahead=ahead)
            self.assertEqual(len(got), want)

    def test_smallest_saving_worth_listing(self):
        # x at A8 costs 16 m, y at B8 24 m. Moving x to A2 saves 12 of 40 m, which is 30%.
        for least, want in ((30, 1), (30.1, 0)):
            s = case(["A2", "A8", "B8"], ["x", "y"], {"A8": "x", "B8": "y"}, orders((10, "x"), (10, "y")),
                     min_saving_percent=least, max_moves=1)
            s.held.add("y")
            self.assertEqual(len(plan(s)["steps"]), want)

    def test_already_best_means_no_moves(self):
        self.assertEqual(one(["A8", "B2"], at="A2"), [])

    def test_never_more_than_the_most_moves(self):
        s = case(["A1", "A2", "A8", "B8"], ["x", "y"], {"A8": "x", "B8": "y"}, orders((10, "x"), (9, "y")))
        self.assertEqual([len(plan(s, n)["steps"]) for n in (0, 1, 2)], [0, 1, 2])


class WhatMayGoWhere(unittest.TestCase):
    def test_size_limit(self):
        for litres, want in ((100, "A2"), (100.1, "B2")):
            self.assertEqual(one(["A2", place("B2", space_litres=500)], item("x", space_litres=litres))[0][2], want)

    def test_weight_limit(self):
        for kg, want in ((100, "A2"), (101, "B2")):
            self.assertEqual(one(["A2", place("B2", max_kg=500)], item("x", stock_kg=kg))[0][2], want)

    def test_heavy_items_stay_low(self):
        for unit, high, want in ((15, 80, "A2"), (15, 81, "B2"), (14.9, 81, "A2"), (15, "", "B2")):
            self.assertEqual(one([place("A2", height_cm=high), "B2"], item("x", unit_kg=unit))[0][2], want, (unit, high))

    def test_items_that_must_stay_apart(self):
        # f is food in A3. Chemical x would like A2, 1 m away. B2 is 4.12 m from A3 in a straight line.
        for metres, want in ((1, "A2"), (1.1, "B2"), (4.2, None)):
            s = case(["A2", place("A3", fixed="yes"), "B2", "B8"], [item("x", kind="chem"), item("f", kind="food")], {"B8": "x", "A3": "f"},
                     BUSY, apart=[["food", "chem", metres]])
            got = moves(s)
            self.assertEqual(got and got[0][2], want or [])

    def test_special_area_both_ways(self):
        cold = place("A2", area="cold")
        self.assertEqual(one([cold, "B2"])[0][2], "B2")                                  # ordinary items stay out
        self.assertEqual(one(["A2", place("B2", area="cold")], item("x", area="cold"))[0][2], "B2")   # cold goes only there

    def test_places_nobody_may_touch(self):
        self.assertEqual(one([place("A2", fixed="yes"), "B2"])[0][2], "B2")              # not into one
        s = case([place("B8", fixed="yes"), "A2"], ["x"], {"B8": "x"}, BUSY)
        self.assertEqual(moves(s), [])                                                   # not out of one
        s = case([place("A2", fixed="yes"), "B2", "B8"], ["x", "y"], {"B8": "x", "A2": "y"}, BUSY)
        self.assertEqual(moves(s), [("x", "B8", "B2")])                                  # and no swapping with one

    def test_place_of_unknown_size(self):
        self.assertEqual(one([place("A2", space_litres=""), "B2"])[0][2], "B2")
        self.assertEqual(one([place("A2", max_kg=""), "B2"])[0][2], "B2")

    def test_item_of_unknown_size_stays(self):
        self.assertEqual(one(["A2"], item("x", space_litres="")), [])

    def test_place_that_cannot_be_reached(self):
        cut = dict(aisles=AISLES + [["C", 1, 0, 3, "both"]], crossings=[r for r in CROSSINGS])
        cut["crossings"] = [[0, "A", "C", "no"], [10, "A", "A", "yes"]]
        s = case([place("C1"), "A2", "A8"], ["x", "y"], {"A8": "x", "C1": "y"}, orders((10, "x"), (3, "y")), **cut)
        self.assertEqual(moves(s), [("x", "A8", "A2")])           # C1 is nearer but cut off
        self.assertEqual(s.left_out, {"y": 24})                   # y's orders are left out, and counted
        self.assertEqual(s.walking(s.data["where"]) / 800, 160)

    def test_rules_already_broken_are_reported(self):
        s = case([place("A2", height_cm=150), "B2"], [item("x", unit_kg=20, space_litres=300), "y"], {"A2": "x", "B2": "y"}, BUSY)
        self.assertEqual([why for _, _, why in breaches(s)], ["needs more space than the place is listed with", "is heavy and stored high"])


class Swaps(unittest.TestCase):
    def test_a_swap_goes_through_an_empty_place(self):
        # y holds A2. The only empty place is B9, which may hold either.
        s = case(["A2", "B8", "B9"], ["x", "y"], {"B8": "x", "A2": "y"}, BUSY)
        m = plan(s)["steps"][0]
        self.assertEqual((m["item"], m["to"], m["swap"]), ("x", "A2", "y"))
        self.assertEqual(m["work"], [("y", "A2", "B9"), ("x", "B8", "A2"), ("y", "B9", "B8")])
        # y to B9: 2 + 13 + 13 + 40 + 2 = 70. x to A2: 12 + 14 + 14 + 40 + 12 = 92. y to B8: 13 + 1 + 1 + 40 + 13 = 68.
        self.assertEqual(m["effort"] / 100, 70 + 92 + 68)

    def test_parks_whichever_item_is_less_work(self):
        for heavy, first in (("x", "y"), ("y", "x")):             # the heavy one needs two cart loads, so it isn't parked
            s = case(["A2", "B8", "B9"], [item(n, stock_kg=61 if n == heavy else 10) for n in "xy"], {"B8": "x", "A2": "y"}, BUSY)
            self.assertEqual(plan(s)["steps"][0]["work"][0][0], first)

    def test_no_empty_place_means_no_swap_and_says_so(self):
        s = case(["A2", "B8"], ["x", "y"], {"B8": "x", "A2": "y"}, BUSY)
        done = plan(s)
        self.assertEqual((done["steps"], done["no_gap"]), ([], [("x", "y")]))

    def test_the_empty_place_must_obey_the_rules_too(self):
        for gap in (place("B9", space_litres=10), place("B9", fixed="yes"), place("B9", area="cold"), place("B9", max_kg="")):
            s = case(["A2", "B8", gap], ["x", "y"], {"B8": "x", "A2": "y"}, BUSY)
            self.assertEqual(moves(s), [])
        # Food z in B7 is 2 m from B9. Chemicals x and y may not wait there, and z itself is not to be touched.
        chem = dict(kind="chem")
        for metres, want in ((2, 1), (2.1, 0)):
            s = case(["A2", place("B5"), place("B7", fixed="yes"), "B9"], [item("x", **chem), item("y", **chem), item("z", kind="food")],
                     {"B5": "x", "A2": "y", "B7": "z"}, BUSY, apart=[["food", "chem", metres]])
            self.assertEqual(len(moves(s)), want)

    def test_an_item_moved_closer_is_not_moved_again(self):
        import tempfile
        from checks.score import tiny
        for seed in range(1, 41):
            s, settled = Stock(tiny(seed, tempfile.mkdtemp(prefix="slotting_test_"))), set()
            s.held.clear()
            for m in plan(s)["steps"]:
                self.assertFalse(settled & {m["item"], m["swap"]}, seed)
                settled.add(m["item"])

    def test_every_step_can_really_be_carried_out(self):
        """Walk through the work of whole lists: each carry goes from where the item is to a place that is empty."""
        from demo.make_data import make
        import tempfile
        for seed in (71, 72, 73):
            path = tempfile.mkdtemp(prefix="slotting_test_")
            make(seed, path)
            s = Stock(load(path))
            at, done = dict(s.data["where"]), plan(s)
            self.assertTrue(done["steps"])
            for m in done["steps"]:
                before = s.walking(at)
                for i, a, b in m["work"]:
                    self.assertEqual(at.pop(a), i)
                    self.assertNotIn(b, at)
                    self.assertFalse(s.fits(i, b) or s.clash(i, b, at), (i, b))
                    at[b] = i
                self.assertEqual(at, m["at"])
                self.assertAlmostEqual((before - s.walking(at)) / s.weeks, m["saving"])      # worked out afresh


class Together(unittest.TestCase):
    PLACES = ["A1", "A2", "A8", place("B8-1"), place("B8-2")]

    def test_savings_do_not_add_up(self):
        # x and y are picked together from A8 and B8: 28 m. Only x moved to A2: still 28, as A2
        # isn't on the way to B8. Only y to A2: 16. Both near: 4.
        s = case(["A1", "A2", "A8", "B8"], ["x", "y"], {"A8": "x", "B8": "y"}, orders((10, "x y")))
        walk = lambda **at: s.walking({p: i for i, p in at.items()}) / 800
        self.assertEqual([walk(x="A8", y="B8"), walk(x="A2", y="B8"), walk(x="A8", y="A2"), walk(x="A1", y="A2")], [280, 280, 160, 40])
        done = plan(s)["steps"]           # one at a time they would save 0 and 120. Together they save 240.
        self.assertEqual(sum(m["saving"] for m in done) / 100, 240)
        self.assertEqual([m["item"] for m in done], ["y", "x"])

    def test_two_items_that_only_pay_off_together(self):
        # Both in B8, always picked together: 24 m. Moving one to A1 makes it 26, because the trip still goes to B8.
        s = case(self.PLACES, ["x", "y"], {"B8-1": "x", "B8-2": "y"}, orders((10, "x y")))
        done = plan(s)["steps"]
        self.assertEqual({m["to"] for m in done}, {"A1", "A2"})
        self.assertEqual([m["with_next"] for m in done], [True, False])
        self.assertEqual([m["saving"] / 100 for m in done], [-20, 220])
        self.assertIsNone(done[0]["payback"])
        self.assertEqual(plan(s, 1)["steps"], [])                 # with room for one move only, neither is worth it

    def test_goes_next_to_its_partner(self):
        # x is only picked with y, which is fixed in B8. Going round by A8 is 28 m; B2 is on the way.
        s = case(["B2", "A8", place("B8", fixed="yes")], ["x", "y"], {"A8": "x", "B8": "y"}, orders((10, "x y")))
        self.assertEqual(moves(s), [("x", "A8", "B2")])           # 28 m becomes 24 m


class Evidence(unittest.TestCase):
    def held(self, x="x", picks=BUSY, **k):
        s = case(["A2", "B8", "B2"], [x, "y"], {"B8": "x", "B2": "y"}, picks, **k)
        return moves(s), s.why.get("x", "")

    def test_too_few_picks(self):
        few = lambda n: orders((1, "y")) + [["2026-03-0%d" % (d + 1), f"F{d}", "x"] for d in range(n)]
        self.assertEqual(self.held(picks=few(6), handling_m=0, weeks_ahead=50)[0][0][0], "x")
        self.assertNotIn("x", [m[0] for m in self.held(picks=few(5), handling_m=0, weeks_ahead=50)[0]])

    def test_new_item_with_few_picks_is_left_alone(self):
        picks = orders((1, "y")) + [["2026-02-2%d" % d, f"N{d}", "x"] for d in range(5)]
        got, why = self.held(picks=picks)
        self.assertIn("New, with only 5 picks", why)
        s = case(["A2", "B8", "B2"], ["x", "y"], {"A2": "x", "B8": "y"}, orders((9, "y")) + picks[-5:])
        self.assertEqual(moves(s), [("y", "B8", "B2")])           # y may not push new x out of A2

    def test_item_about_to_end(self):
        # The last order is on 1 March 2026, and 8 weeks later is 26 April.
        for ends, want in (("2026-04-25", 0), ("2026-04-26", 1)):
            got, why = self.held(item("x", ends_on=ends))
            self.assertEqual((len(got), "Ends on" in why), (want, not want))

    def test_falling_orders(self):
        # Four weeks at 10 a week, then four at 5 or 6. Half or less counts as falling.
        for late, want in ((5, 0), (6, 1)):
            picks = [r for r in orders((10, "x")) if r[0] < "2026-02-02"]
            picks += [[r[0], "L" + r[1], r[2]] for r in orders((late, "x")) if r[0] >= "2026-02-02"]
            got, why = self.held(picks=picks)
            self.assertEqual((len(got), "falling" in why), (want, not want), late)

    def test_held_item_is_not_brought_closer_by_someone_elses_swap(self):
        # x is picked with b and y with a, so swapping x and y would help both. But y is about to end.
        stay = dict(fixed="yes")
        for ends, want in (("", "y"), ("2026-03-10", None)):
            s = case(["A8", "B8", "B7", place("A9", **stay), place("B9", **stay)], ["x", item("y", ends_on=ends), "a", "b"],
                     {"A8": "x", "B8": "y", "A9": "a", "B9": "b"}, orders((10, "x b"), (10, "y a")))
            self.assertEqual(plan(s)["steps"][0]["swap"], want)

    def test_only_recent_weeks_count(self):
        # x was busy long ago. In the last 8 weeks only y is picked.
        old = [[r[0].replace("2026", "2025"), "O" + r[1], "x"] for r in orders((20, "x"))]
        s = case(["A2", "B8", "A8"], ["x", "y"], {"B8": "x", "A8": "y"}, old + orders((5, "y")))
        self.assertEqual((moves(s), s.picks["x"], round(s.weeks)), ([("y", "A8", "A2")], 0, 8))


class LookingBack(unittest.TestCase):
    def test_promise_is_a_range(self):
        # Kept 80% and 110% of the promise. Widened by 25 points: 55% to 135% of a 20% saving.
        low, high = promise(20, [(10, 8), (10, 11)])
        self.assertAlmostEqual(low, 11)
        self.assertAlmostEqual(high, 27)
        self.assertEqual(promise(90, [(10, 8), (10, 11)])[1], 100)
        self.assertIsNone(promise(20, [(10, 8)]))

    def test_steady_orders_keep_their_promise(self):
        s = case(["A2", "B8"], ["x"], {"B8": "x"}, orders((10, "x"), weeks=16))
        tests = look_back(s.data, s.floor)
        self.assertEqual([(round(a, 6), round(b, 6)) for a, b in tests], [(round(100 * 20 / 24, 6),) * 2] * 3)

    def test_the_hidden_weeks_stay_hidden(self):
        # Twelve weeks of x, then four of y. Without the last four, only x is moved, which does nothing for y.
        first = orders((10, "x"), weeks=12)
        then = [[r[0], "L" + r[1], r[2]] for r in orders((10, "y"), weeks=16) if r[0] > first[-1][0]]
        s = case(["A2", "B8", "A8"], ["x", "y"], {"B8": "x", "A8": "y"}, first + then)
        promised, achieved = look_back(s.data, s.floor)[0]
        self.assertAlmostEqual(promised, 100 * 20 / 24)
        self.assertEqual(achieved, 0)

    def test_measured_on_other_orders(self):
        s = case(["A2", "B8", "A8"], ["x", "y"], {"B8": "x", "A8": "y"}, orders((10, "x"), (10, "y")))
        later = [r for r in s.data["picks"] if r[2] == "y"]
        self.assertEqual(saved(s.data, s.floor, later, {"A2": "x", "A8": "y"}), 0)      # only y was ordered later


if __name__ == "__main__":
    unittest.main()
