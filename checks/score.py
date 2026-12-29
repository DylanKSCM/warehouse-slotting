"""How good are the suggestions, honestly?

    python checks/score.py              40 made-up stockrooms the rules were not tuned on (201 to 240)
    python checks/score.py --choppy     the same 40, with popularity changing three times as fast
    python checks/score.py --seeds 1-30 the ones they were tuned on
    python checks/score.py --small      tiny stockrooms where every arrangement can be tried

Each stockroom's moves are chosen from its past orders only, then measured on the four weeks that follow.
"""
import argparse, random, statistics, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
from datetime import date, timedelta
from itertools import permutations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from demo.make_data import make, write
from slotting.load import load
from slotting.plan import Stock, look_back, plan, promise, saved
from slotting.walk import Floor

median = statistics.median


def fastest_nearest(stock, limit=10 ** 6):
    """The simple rule people use: the most-picked item goes in the place nearest the door that may hold it, then
    the next, and so on. It obeys the same limits. It isn't asked for an empty place to swap through, which helps it."""
    at, far, point, done, moves = dict(stock.data["where"]), stock.floor.far, stock.point, set(), 0
    trip = lambda p: far[0][point[p]] + far[point[p]][0]
    near = sorted((p for p in stock.places if stock.reachable[p]), key=lambda p: (trip(p), p))
    for i, _ in sorted(stock.picks.items(), key=lambda t: (-t[1], t[0])):
        if moves >= limit:
            break
        now = [p for p, j in at.items() if j == i and stock.reachable[p]]
        if not now or any(stock.places[p]["fixed"] for p in now):
            continue
        p = min(now, key=trip)
        for q in near:
            if trip(q) >= trip(p):
                break
            j = at.get(q)
            if q in done or stock.fits(i, q) or (j is not None and stock.fits(j, p)):
                continue
            after = {**{k: v for k, v in at.items() if k not in (p, q)}, q: i, **({p: j} if j is not None else {})}
            if stock.clash(i, q, after) or (j is not None and stock.clash(j, p, after)):
                continue
            at, p, moves = after, q, moves + 1
            break
        done.add(p)
    return at, moves


def one(job):
    seed, drift = job
    with tempfile.TemporaryDirectory(prefix="slotting_score_") as folder:
        later = make(seed, folder, drift)
        data = load(folder)
    floor = Floor(data)
    stock = Stock(data, floor=floor)
    done, tests = plan(stock), look_back(data, floor)
    n = len(done["steps"])
    promised = 100 * (1 - done["steps"][-1]["total"] / done["start"]) if n else 0.0
    same, _ = fastest_nearest(stock, n)
    every, moves = fastest_nearest(stock)
    band = promise(promised, tests)
    return {"seed": seed, "moves": n, "promised": promised, "later": saved(data, floor, later, done["at"]), "band": band,
            "same": saved(data, floor, later, same), "every": saved(data, floor, later, every), "every_moves": moves}


def score(seeds, drift):
    print("Percent of walking saved. 'Promised' is on the past orders used to choose; the rest is on later, unseen orders.\n")
    print(f"{'stockroom':>9}{'moves':>7}{'promised':>10}{'range given':>15}{'later':>8}{'simple rule,':>14}{'simple rule,':>19}")
    print(f"{'':>49}{'same moves':>14}{'everything (moves)':>19}")
    rows = []
    with ProcessPoolExecutor(3) as pool:
        for r in pool.map(one, [(n, drift) for n in seeds]):
            rows.append(r)
            band = f"{r['band'][0]:.1f} to {r['band'][1]:.1f}" if r["band"] else "none"
            every = f"{r['every']:.1f} ({r['every_moves']})"
            print(f"{r['seed']:>9}{r['moves']:>7}{r['promised']:>10.1f}{band:>15}{r['later']:>8.1f}{r['same']:>14.1f}{every:>19}", flush=True)
    col = lambda k: [r[k] for r in rows]
    print(f"\n{len(rows)} stockrooms, middle value (lowest to highest). Leaving things alone saves 0.")
    for k, words in (("moves", "moves suggested"), ("promised", "promised on past orders, %"), ("later", "achieved on later orders, %"),
                     ("same", "simple rule, same number of moves, %"), ("every", "simple rule, move everything, %"), ("every_moves", "   moves that takes")):
        print(f"  {words:<40}{median(col(k)):>6.1f}   ({min(col(k)):.1f} to {max(col(k)):.1f})")
    drop = [r["promised"] - r["later"] for r in rows]
    print(f"  {'drop from promised to achieved, points':<40}{median(drop):>6.1f}   ({min(drop):.1f} to {max(drop):.1f})")
    print(f"  average: promised {statistics.mean(col('promised')):.1f}%, achieved {statistics.mean(col('later')):.1f}%")
    print(f"  worse than leaving things alone: {sum(v < 0 for v in col('later'))} of {len(rows)}")
    print(f"  better than the simple rule with the same number of moves: {sum(r['later'] > r['same'] for r in rows)} of {len(rows)}")
    print(f"  better than the simple rule moving everything: {sum(r['later'] > r['every'] for r in rows)} of {len(rows)}")
    banded = [r for r in rows if r["band"]]
    print(f"  achieved saving fell inside the range given: {sum(r['band'][0] <= r['later'] <= r['band'][1] for r in banded)} of {len(banded)}"
          f" (below it: {sum(r['later'] < r['band'][0] for r in banded)}, above it: {sum(r['later'] > r['band'][1] for r in banded)})")


def tiny(seed, folder):
    """Two short aisles, 8 places, 6 items, 40 trips. Moving is free here, so only the search is tested."""
    r = random.Random(seed)
    places = [[f"{a}{b}", a, b, 1, 2 * b, 20, r.choice([100, 200]), 100] for a in "AB" for b in range(1, 5)]
    items = [[f"I{n}", "", 100, 10, r.choice([1, 1, 20]), r.choice(["", "", "food", "chemical"])] for n in range(6)]
    pull = [r.expovariate(1) + .05 for _ in items]
    picks = {(date(2026, 1, 5) + timedelta(days=n // 2), f"T{n}", r.choices(items, pull)[0][0]) for n in range(40) for _ in range(r.randint(1, 4))}
    write(folder, {"aisles": [["aisle", "x_m", "from_m", "to_m", "direction"], ["A", 0, 0, 10, "both"], ["B", 4, 0, 10, r.choice(["both", "down"])]],
                   "crossings": [["at_m", "from_aisle", "to_aisle", "open"], [0, "A", "B", "yes"], [10, "A", "B", "yes"]],
                   "places": [["place", "aisle", "bay", "level", "at_m", "height_cm", "space_litres", "max_kg"]] + places,
                   "items": [["item", "name", "space_litres", "stock_kg", "unit_kg", "kind"]] + items,
                   "where_now": [["place", "item"]] + [[p[0], i[0]] for p, i in zip(r.sample(places, 6), items)],
                   "keep_apart": [["kind_a", "kind_b", "metres"]] + ([["food", "chemical", 3]] if {"food", "chemical"} <= {i[5] for i in items} else []),
                   "picks": [["date", "trip", "item"]] + sorted(picks)},
          {"door_aisle": "A", "door_m": 0, "min_picks": 0, "handling_m": 0, "weeks_ahead": 5000, "min_saving_percent": 0, "new_weeks": 0})
    data = load(folder)
    stock, order = Stock(data), [i[0] for i in items]
    while any(stock.fits(i, p) or stock.clash(i, p, data["where"]) for p, i in data["where"].items()):
        data["where"] = dict(zip(r.sample(sorted(data["places"]), 6), order))       # start from a layout that breaks no rule
    return data


def true_best(stock):
    """Tries every legal way to put the items in the places."""
    items, lowest = sorted(set(stock.data["where"].values())), None
    for chosen in permutations(stock.places, len(items)):
        at = dict(zip(chosen, items))
        if not any(stock.fits(i, p) for p, i in at.items()) and not any(stock.clash(i, p, at) for p, i in at.items()):
            lowest = min(stock.walking(at), stock.walking(at) if lowest is None else lowest)
    return lowest


def small(seeds):
    shares, hit, skipped = [], 0, 0
    print("Percent of the best possible saving that the suggested moves reach, trying every arrangement.\n")
    for seed in seeds:
        with tempfile.TemporaryDirectory(prefix="slotting_small_") as folder:
            stock = Stock(tiny(seed, folder))
        stock.held.clear()        # held-back items are a choice, not a search result, so they are off here
        now, best, done = stock.walking(stock.data["where"]), true_best(stock), plan(stock)
        got = stock.walking(done["at"])
        if best > got:
            raise SystemExit(f"case {seed}: the suggestion beats the 'true best', so one of them is wrong")
        if best >= now:
            skipped += 1
            print(f"  case {seed:>3}: nothing better exists than the layout it starts with; suggested {len(done['steps'])} moves")
            continue
        shares.append(100 * (now - got) / (now - best))
        hit += got == best
        print(f"  case {seed:>3}: now {now / 100:.0f} m, suggested {got / 100:.0f} m in {len(done['steps'])} moves, true best {best / 100:.0f} m  ({shares[-1]:.0f}%)")
    print(f"\n{len(shares)} cases ({skipped} more had nothing to gain): middle {median(shares):.0f}%, lowest {min(shares):.0f}%, exact best found in {hit}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", help="for example 1-30")
    ap.add_argument("--small", action="store_true")
    ap.add_argument("--choppy", action="store_true")
    a = ap.parse_args()
    lo, _, hi = (a.seeds or ("101-130" if a.small else "201-240")).partition("-")
    seeds = range(int(lo), int(hi or lo) + 1)
    small(seeds) if a.small else score(seeds, 3.0 if a.choppy else 1.0)
