"""A second way to measure walking, written separately and sharing no code with slotting/walk.py.

It paints the floor as half-metre squares straight from the CSV files and floods outwards from a square,
one step at a time. Trips are measured by trying every order of stops.
"""
import csv, json
from itertools import permutations
from pathlib import Path


class Squares:
    def __init__(self, folder):
        rows = lambda n: list(csv.DictReader(open(Path(folder) / n, encoding="utf-8")))
        half = lambda v: round(float(v) * 2)
        self.floor, self.rule, self.shelf = set(), {}, {}
        across = {r["aisle"]: half(r["x_m"]) for r in rows("aisles.csv")}
        for r in rows("aisles.csv"):
            for y in range(half(r["from_m"]), half(r["to_m"]) + 1):
                self.floor.add((across[r["aisle"]], y))
            self.rule[across[r["aisle"]]] = r["direction"]
        painted, shut = set(), set()
        for r in rows("crossings.csv"):
            a, b = sorted((across[r["from_aisle"]], across[r["to_aisle"]]))
            steps = {(x, half(r["at_m"])) for x in range(a, b + 1)}
            if r["open"] == "yes":
                painted |= steps
            else:
                shut |= {(x, y) for x, y in steps if x not in self.rule}
        self.floor |= painted - shut
        for r in rows("places.csv"):
            self.shelf[r["place"]] = (across[r["aisle"]], half(r["at_m"]))
        s = json.loads((Path(folder) / "settings.json").read_text(encoding="utf-8"))
        self.door = (across[s["door_aisle"]], half(s["door_m"]))
        self.memory = {}

    def flood(self, start):
        """Metres from one square to every square that can be walked to."""
        if start not in self.memory:
            reached, edge, steps = {start: 0}, [start], 0
            while edge:
                steps, ahead = steps + 1, []
                for x, y in edge:
                    way = self.rule.get(x, "both")
                    nexts = [(x + 1, y), (x - 1, y)] + [(x, y + 1)] * (way != "down") + [(x, y - 1)] * (way != "up")
                    for sq in nexts:
                        if sq in self.floor and sq not in reached:
                            reached[sq] = steps
                            ahead.append(sq)
                edge = ahead
            self.memory[start] = {k: v / 2 for k, v in reached.items()}
        return self.memory[start]

    def metres(self, a, b):
        return self.flood(a).get(b, float("inf"))

    def trip(self, places):
        stops = {self.shelf[p] for p in places}
        return min(sum(self.metres(a, b) for a, b in zip((self.door,) + o, o + (self.door,))) for o in permutations(stops))
