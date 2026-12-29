"""Makes up a stockroom and its orders. Everything is invented; the seed decides all of it.

The orders keep changing the way real ones do: some items slowly gain or lose popularity, some have a
season, some are new, some are about to end. The mover never sees the later weeks.
"""
import csv, json, math, random
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

START, PAST_WEEKS, LATER_WEEKS = date(2026, 1, 5), 16, 4
WORDS = {
    "general": "Mugs|Tea towels|Notebooks|Picture frames|Desk lamps|Storage tins|Gift bags|Candles|Door mats|Clothes hooks|Batteries|Sticky tape|Umbrellas|Wall clocks|Lunch boxes|Water bottles",
    "food": "Oat biscuits|Green tea|Pasta|Rice|Honey|Dried fruit|Tomato sauce|Crackers",
    "chemical": "Floor cleaner|Descaler|Bleach|Drain cleaner",
    "cold": "Butter|Soft cheese|Yoghurt|Fresh juice",
    "heavy": "Paving paint|Cat litter|Cast iron pans|Bottled water",
}


def write(folder, rows, settings):
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    for name, table in rows.items():
        with open(folder / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(table)
    (folder / "settings.json").write_text(json.dumps(settings, indent=2), encoding="utf-8")


def make(seed, folder, drift=1.0):
    """Writes the input files to `folder` and returns the later orders, which are kept apart.
    A drift above 1 makes popularity change faster than usual."""
    r = random.Random(seed)
    n_aisles, n_bays = r.randint(4, 6), r.randint(7, 9)
    aisles = [chr(65 + n) for n in range(n_aisles)]
    length, middle = n_bays * 2 + 2, 2 * (n_bays // 2) + 1
    one_way = r.choice(aisles[1:-1])
    shut = r.randrange(n_aisles - 1)
    rows = {"aisles": [["aisle", "x_m", "from_m", "to_m", "direction"]], "places": [], "items": [], "where_now": [["place", "item"]]}
    for n, a in enumerate(aisles):
        rows["aisles"].append([a, n * 3.5, 0, length, r.choice(["up", "down"]) if a == one_way else "both"])
    rows["aisles"].append(["Z", n_aisles * 3.5, 0, 4, "both"])          # a caged corner no crossing leads to
    rows["crossings"] = [["at_m", "from_aisle", "to_aisle", "open"]] + [[m, aisles[0], aisles[-1], "yes"] for m in (0, middle, length)]
    rows["crossings"].append([middle, aisles[shut], aisles[shut + 1], "no"])

    places = []
    for a in aisles:
        for b in range(1, n_bays + 1):
            m = 2 * b - 1 + (2 if 2 * b - 1 >= middle else 0)        # leave room for the middle crossing
            for level, high in ((1, 20), (2, 90), (3, 160)):
                places.append({"place": f"{a}{b:02d}-{level}", "aisle": a, "bay": b, "level": level, "at_m": m, "height_cm": high,
                               "space_litres": r.choice([120, 200, 200, 300]), "max_kg": {1: 400, 2: 200, 3: 100}[level],
                               "area": "cold" if a == aisles[-1] and b <= 3 else "", "fixed": ""})
    for p in r.sample(places, 3):
        p["fixed"] = "yes"
    for p in r.sample([p for p in places if not p["fixed"]], 2):
        p["space_litres"] = ""
    places += [{"place": f"Z01-{n}", "aisle": "Z", "bay": 1, "level": n, "at_m": 3, "height_cm": 20 + 70 * (n - 1), "space_litres": 200,
                "max_kg": 200, "area": "", "fixed": ""} for n in (1, 2)]

    # Items, in small families that are often bought together.
    wanted, items, family = round(0.88 * (len(places) - 2)), [], 0
    while len(items) < wanted:
        family += 1
        kind = r.choices(list(WORDS), [66, 14, 7, 5, 8])[0]
        word, pop = r.choice(WORDS[kind].split("|")), r.gauss(0, 1.0)
        for _ in range(r.choice([1, 1, 2, 3])):
            litres = r.choice([40, 60, 90, 120, 120, 180, 250])
            unit = r.uniform(15, 25) if kind == "heavy" else r.uniform(0.2, 6)
            items.append({"item": f"SKU-{len(items) + 1:03d}", "name": f"{word} {len(items) + 1}", "space_litres": litres, "unit_kg": round(unit, 1),
                          "stock_kg": round(min(380 if kind == "heavy" else 95, unit * r.randint(6, 14))), "area": "cold" if kind == "cold" else "",
                          "kind": kind if kind in ("food", "chemical") else "", "added": "", "ends_on": "",
                          "family": family, "pop": pop + r.gauss(0, .5), "drift": r.gauss(0, .035), "life": (0, 99), "peak": None})
    last = START + timedelta(days=7 * PAST_WEEKS - 1)
    for it in r.sample(items, round(len(items) * .16)):
        what = r.choice(["season", "season", "new", "ends"])
        if what == "season":
            it["peak"], it["pop"] = r.uniform(2, 22), it["pop"] + 1
        elif what == "new":
            week = r.randint(PAST_WEEKS - 5, PAST_WEEKS - 2)
            it["life"], it["added"] = (week, 99), (START + timedelta(days=7 * week)).isoformat()
        else:
            week = r.randint(PAST_WEEKS, PAST_WEEKS + 5)
            it["life"], it["ends_on"] = (0, week), (START + timedelta(days=7 * week)).isoformat()

    # Where things are now: roughly sensible for the orders of long ago, more or less untidy.
    tidy = r.uniform(0.3, 1.5)
    from_door = lambda p: abs(aisles.index(p["aisle"]) * 3.5) + p["at_m"] if p["aisle"] != "Z" else 999
    at, by_name = {}, {p["place"]: p for p in places}
    spot = lambda p: (999 if p["aisle"] == "Z" else aisles.index(p["aisle"]) * 3.5, p["at_m"])
    order = sorted(items, key=lambda i: (i["area"] == "", i["unit_kg"] < 15, i["kind"] == "", -(i["pop"] * tidy + r.gauss(0, 1))))
    near = sorted((p for p in places if p["aisle"] != "Z"), key=lambda p: from_door(p) + r.uniform(0, 8))
    for it in order + r.sample([i for i in items if i["pop"] > 1 and not i["kind"]], 3):
        for p in near:
            foe = {"food": "chemical", "chemical": "food"}.get(it["kind"])
            if (p["place"] not in at and it["space_litres"] <= (p["space_litres"] or 0) and it["stock_kg"] <= p["max_kg"] and it["area"] == p["area"]
                    and (it["unit_kg"] < 15 or p["height_cm"] <= 80)
                    and not any(j["kind"] == foe and math.dist(spot(p), spot(by_name[q])) < 5 for q, j in at.items() if foe)):
                at[p["place"]] = it
                break
    stored = {i["item"] for i in at.values()}
    items = [i for i in items if i["item"] in stored]
    slow = min((i for i in items if not i["kind"] and not i["area"] and i["unit_kg"] < 15 and Counter(j["item"] for j in at.values())[i["item"]] == 1), key=lambda i: i["pop"])
    at = {p: i for p, i in at.items() if i is not slow}
    at["Z01-1"] = slow
    rows["where_now"] += [[p, at[p]["item"]] for p in sorted(at)]

    # Orders.
    picks, trip, per_week = [], 0, r.randint(90, 180)
    for week in range(PAST_WEEKS + LATER_WEEKS):
        for it in items:
            it["pop"] += drift * (it["drift"] + r.gauss(0, .05))
        pull = [math.exp(i["pop"] + (0 if i["peak"] is None else 1.2 * math.cos((week - i["peak"]) / 26 * 2 * math.pi)))
                * (i["life"][0] <= week < i["life"][1]) for i in items]
        for _ in range(round(per_week * r.uniform(.85, 1.15))):
            trip += 1
            lines = {}
            for _ in range(1 + min(5, int(r.expovariate(1.1)))):
                it = r.choices(items, pull)[0]
                lines[it["item"]] = 1
                for other, w in zip(items, pull):
                    if other["family"] == it["family"] and other is not it and w and r.random() < .35:
                        lines[other["item"]] = 1
            when = START + timedelta(days=7 * week + r.randrange(5))
            picks += [(when, f"T{trip:05d}", i) for i in lines]

    cols = {"places": "place aisle bay level at_m height_cm space_litres max_kg area fixed", "items": "item name space_litres stock_kg unit_kg kind area added ends_on"}
    for name, source in (("places", places), ("items", items)):
        rows[name] = [cols[name].split()] + [[x[c] for c in cols[name].split()] for x in source]
    rows["keep_apart"] = [["kind_a", "kind_b", "metres"], ["food", "chemical", 5]]
    rows["picks"] = [["date", "trip", "item"]] + [p for p in picks if p[0] <= last]
    write(folder, rows, {"name": f"Example Stockroom {seed}", "door_aisle": "A", "door_m": 0})
    return [p for p in picks if p[0] > last]
