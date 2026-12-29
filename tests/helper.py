"""A tiny stockroom whose distances can be checked by hand.

        A        B          Aisles A and B, 4 m apart, each 10 m long.
    10  +--------+          Crossings at 0 m and 10 m.
     8  A8       B8         Door at A, 0 m. A place's name says its aisle and how far along it is.
     2  A2       B2
     0  +--------+
        door
"""
import sys, tempfile
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from demo.make_data import write
from slotting.load import load
from slotting.plan import Stock, plan

AISLES = [["A", 0, 0, 10, "both"], ["B", 4, 0, 10, "both"]]
CROSSINGS = [[0, "A", "B", "yes"], [10, "A", "B", "yes"]]


def place(name, **k):
    v = {"height_cm": 20, "space_litres": 100, "max_kg": 100, "area": "", "fixed": "", "level": 1, "at": float(name[1:].split("-")[0]), **k}
    return [name, name[0], name[1:], v["level"], v["at"], v["height_cm"], v["space_litres"], v["max_kg"], v["area"], v["fixed"]]


def item(name, **k):
    v = {"space_litres": 50, "stock_kg": 10, "unit_kg": 1, "kind": "", "area": "", "added": "", "ends_on": "", **k}
    return [name, name, v["space_litres"], v["stock_kg"], v["unit_kg"], v["kind"], v["area"], v["added"], v["ends_on"]]


def orders(*groups, weeks=8, start=date(2026, 1, 5)):
    """Each group is (how many trips a week, items on the trip). The first is on a Monday and the last on a Sunday."""
    out, n = [], 0
    for w in range(weeks):
        for many, names in groups:
            for k in range(many):
                n += 1
                day = start + timedelta(days=7 * w + (0 if n == 1 else 6 if k == many - 1 else k % 6))
                out += [[day.isoformat(), f"T{n}", i] for i in names.split()]
    return out


def folder(places, items, where, picks, aisles=AISLES, crossings=CROSSINGS, apart=(), **settings):
    path = Path(tempfile.mkdtemp(prefix="slotting_test_"))
    write(path, {
        "aisles": [["aisle", "x_m", "from_m", "to_m", "direction"]] + aisles,
        "crossings": [["at_m", "from_aisle", "to_aisle", "open"]] + crossings,
        "places": [["place", "aisle", "bay", "level", "at_m", "height_cm", "space_litres", "max_kg", "area", "fixed"]]
                  + [place(p) if isinstance(p, str) else p for p in places],
        "items": [["item", "name", "space_litres", "stock_kg", "unit_kg", "kind", "area", "added", "ends_on"]]
                 + [item(i) if isinstance(i, str) else i for i in items],
        "where_now": [["place", "item"]] + [list(t) for t in where.items()],
        "keep_apart": [["kind_a", "kind_b", "metres"]] + list(apart),
        "picks": [["date", "trip", "item"]] + picks,
    }, {"door_aisle": "A", "door_m": 0, **settings})
    return path


def case(*a, **k):
    return Stock(load(folder(*a, **k)))


def moves(stock, **k):
    return [(m["item"], m["from"], m["to"]) for m in plan(stock, **k)["steps"]]
