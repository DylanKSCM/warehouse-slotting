"""Distances: worked by hand, then against the second method."""
import random, tempfile, unittest

from helper import AISLES, CROSSINGS, case, folder, item, orders
from second_distance import Squares
from demo.make_data import make
from slotting.load import load
from slotting.walk import EXACT, Floor

FOUR = ["A2", "A8", "B2", "B8"]


def floor(**k):
    f = Floor(load(folder(FOUR, ["x"], {"A2": "x"}, orders((1, "x")), **k)))
    return lambda *names: f.tour({f.point[n] for n in names}) / 100


class ByHand(unittest.TestCase):
    def test_one_stop(self):
        trip = floor()
        self.assertEqual(trip("A2"), 4)             # 2 up, 2 back
        self.assertEqual(trip("B8"), 24)            # 4 across + 8 up = 12, and back

    def test_two_stops_goes_round_the_far_end(self):
        self.assertEqual(floor()("A8", "B8"), 28)   # 8 up, 2 on, 4 across, 2 down, then 8 down and 4 back

    def test_two_stops_near_the_door(self):
        self.assertEqual(floor()("A2", "B2"), 16)   # 2, back 2, across 4, up 2, down 2, back 4

    def test_a_stop_on_the_way_is_free(self):
        self.assertEqual(floor()("B2", "B8"), floor()("B8"))

    def test_one_way_aisle(self):
        trip = floor(aisles=[AISLES[0], ["B", 4, 0, 10, "down"]])
        self.assertEqual(trip("B2"), 28)            # must enter B from the top: 10 + 4 + 8 = 22, then 2 + 4
        self.assertEqual(trip("B8"), 28)            # the same loop: 10 + 4 + 2 = 16, then 8 + 4
        trip = floor(aisles=[AISLES[0], ["B", 4, 0, 10, "up"]])
        self.assertEqual(trip("B8"), 28)            # 4 + 8 = 12, then 2 + 4 + 10

    def test_blocked_crossing(self):
        shut = CROSSINGS + [[10, "A", "B", "no"]]   # a closed row wins over the open one
        self.assertEqual(floor(crossings=shut)("A8", "B8"), 40)     # 8 up, 8 back, 4 across, 8 up, 8 down, 4 back

    def test_place_that_cannot_be_reached_or_left(self):
        f = Floor(load(folder(FOUR, ["x"], {"A2": "x"}, orders((1, "x")), crossings=[])))
        self.assertEqual([f.usable[f.point[p]] for p in FOUR], [True, True, False, False])
        f = Floor(load(folder(FOUR, ["x"], {"A2": "x"}, orders((1, "x")), crossings=[[0, "A", "B", "yes"]],
                              aisles=[AISLES[0], ["B", 4, 0, 10, "up"]])))
        self.assertEqual(f.far[0][f.point["B2"]], 600)              # you can get there
        self.assertFalse(f.usable[f.point["B2"]])                   # but not back, so it isn't used

    def test_item_in_several_places_uses_the_better_one_for_each_trip(self):
        s = case(FOUR, ["x", "y"], {"A8": "x", "B2": "x", "B8": "y"}, orders((1, "x"), (1, "x y")), weeks_ahead=1)
        # Alone, x comes from B2: 4 + 2 and back = 12 (A8 would be 16). With y at B8, B2 is on the way: 24.
        self.assertEqual(s.walking(s.data["where"]) / 100 / 8, 12 + 24)
        self.assertEqual(s.visits(s.data["where"]), {"B2": 2, "B8": 1})


class SecondMethod(unittest.TestCase):
    def test_every_distance_in_made_up_stockrooms(self):
        rnd, checked = random.Random(5), 0
        for seed in range(60, 68):
            path = tempfile.mkdtemp(prefix="slotting_test_")
            make(seed, path)
            f, sq = Floor(load(path)), Squares(path)
            names = sorted(f.point)
            for a in names[::3]:
                self.assertEqual(f.far[0][f.point[a]] / 100, sq.metres(sq.door, sq.shelf[a]))
                for b in names[::4]:
                    self.assertEqual(f.far[f.point[a]][f.point[b]] / 100, sq.metres(sq.shelf[a], sq.shelf[b]), (seed, a, b))
                    checked += 1
            reachable = [n for n in names if f.usable[f.point[n]]]
            for size in (1, 2, 3, 4, 5, 6) * 4:
                stops = rnd.sample(reachable, size)
                self.assertEqual(f.tour({f.point[n] for n in stops}) / 100, sq.trip(stops), (seed, stops))
        self.assertGreater(checked, 5000)

    def test_long_trips_use_the_stated_shortcut_and_stay_close(self):
        path = tempfile.mkdtemp(prefix="slotting_test_")
        make(61, path)
        f, rnd = Floor(load(path)), random.Random(1)
        spots, over = [n for n, u in enumerate(f.usable) if u and n], []
        for _ in range(40):
            stops = sorted(rnd.sample(spots, EXACT + 1))
            best = f._exact(stops)
            self.assertEqual(f.tour(stops), f._insert(stops))
            self.assertGreaterEqual(f.tour(stops), best)
            over.append(f.tour(stops) / best)
            self.assertEqual(f.tour(stops[:EXACT]), f._exact(stops[:EXACT]))
        self.assertLess(sum(over) / len(over), 1.10)      # about 7% longer than the shortest


if __name__ == "__main__":
    unittest.main()
