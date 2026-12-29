"""Chooses a short list of moves, best first, and works every total out again after each one."""
import math
from collections import Counter
from datetime import timedelta
from itertools import combinations

from .walk import Floor


class Stock:
    """The floor, the rules about what may go where, and the recent orders."""

    def __init__(self, data, picks=None, floor=None, weeks=None):
        self.data, self.s = data, data["settings"]
        self.places, self.items = data["places"], data["items"]
        self.floor = floor or Floor(data)
        self.point = self.floor.point
        self.reachable = {p: self.floor.usable[n] for p, n in self.point.items()}
        picks = data["picks"] if picks is None else picks
        first, self.last = min(p[0] for p in picks), max(p[0] for p in picks)
        days = min((self.last - first).days + 1, round(7 * (weeks or self.s["recent_weeks"])))
        self.start, self.weeks = self.last - timedelta(days=days - 1), max(1, days / 7)
        recent = [p for p in picks if p[0] >= self.start]
        can_walk = {i for p, i in data["where"].items() if self.reachable[p]}
        self.left_out = Counter(i for _, _, i in recent if i not in can_walk)
        trips = {}
        for _, trip, item in recent:
            if item in can_walk:
                trips.setdefault(trip, set()).add(item)
        self.trips = Counter(frozenset(t) for t in trips.values())
        self.trips_of = {}
        for t in self.trips:
            for i in t:
                self.trips_of.setdefault(i, []).append(t)
        self._hold_back(picks, recent)

    def _hold_back(self, picks, recent):
        """Items that must not be moved closer on this evidence, and why. 'frozen' ones don't move at all."""
        s, half = self.s, self.last - timedelta(days=round(self.weeks * 3.5) - 1)
        count, late, first = Counter(), Counter(), {}
        for d, _, i in recent:
            count[i] += 1
            late[i] += d >= half
        for d, _, i in picks:
            first[i] = min(d, first.get(i, d))
        self.picks, self.held, self.frozen, self.why = count, set(), set(), {}
        began = min(p[0] for p in picks)
        for i, it in self.items.items():
            since, n, early = it["added"] or first.get(i), count[i], count[i] - late[i]
            is_new = since and (it["added"] or since - began > timedelta(days=13)) \
                and since > self.last - timedelta(days=7 * s["new_weeks"])
            if it["space_litres"] is None or it["stock_kg"] is None or it["unit_kg"] is None:
                self.frozen.add(i)
                self.why[i] = "Size or weight isn't known, so it isn't moved"
            elif is_new and n < s["min_picks"]:
                self.frozen.add(i)
                self.why[i] = f"New, with only {n} picks so far. Left where it is until there is more to go on"
            elif it["ends_on"] and it["ends_on"] < self.last + timedelta(days=7 * s["weeks_ahead"]):
                self.held.add(i)
                self.why[i] = f"Ends on {it['ends_on']}, so it isn't moved closer"
            elif early >= 8 and late[i] <= early / 2:
                self.held.add(i)
                self.why[i] = f"Orders are falling ({early} picks, then {late[i]}), so it isn't moved closer"
            elif n < s["min_picks"]:
                self.held.add(i)      # ordinary slow items: too many to list, so no note
        self.held |= self.frozen

    # ---- what may go where
    def fits(self, i, p):
        """Why item i may not go in place p on its own account, or '' if it may."""
        it, pl, s = self.items[i], self.places[p], self.s
        if pl["fixed"]:
            return "nobody may touch this place"
        if not self.reachable[p]:
            return "the place can't be reached from the door and back"
        if None in (pl["space_litres"], pl["max_kg"]) or None in (it["space_litres"], it["stock_kg"], it["unit_kg"]):
            return "a size or weight isn't known"
        if it["space_litres"] > pl["space_litres"]:
            return "too big"
        if it["stock_kg"] > pl["max_kg"]:
            return "too heavy for the shelf"
        if it["unit_kg"] >= s["heavy_kg"] and (pl["height_cm"] is None or pl["height_cm"] > s["heavy_max_height_cm"]):
            return "heavy items must stay low"
        if it["area"] != pl["area"]:
            return "wrong area"
        return ""

    def clash(self, i, p, at):
        """The place of something item i must stay apart from, if it were put in p. Straight-line metres."""
        rules = self.data["apart"].get(self.items[i]["kind"])
        if rules:
            spot = lambda q: (self.data["aisles"][self.places[q]["aisle"]]["x"], self.places[q]["m"])
            for q, j in at.items():
                need = rules.get(self.items[j]["kind"])
                if need is not None and q != p and math.dist(spot(p), spot(q)) < need:
                    return q
        return None

    # ---- walking
    def spots(self, at):
        out = {}
        for p, i in at.items():
            if self.reachable[p]:
                out.setdefault(i, []).append(self.point[p])
        return {i: tuple(sorted(v)) for i, v in out.items()}

    def walking(self, at):
        """Total walking for the recent trips, in centimetres, with everything stored as in `at`."""
        spots = self.spots(at)
        return sum(n * self.floor.trip(t, spots)[0] for t, n in self.trips.items())

    def visits(self, at):
        """Stops per week at each place."""
        spots, out = self.spots(at), Counter()
        home = {(i, self.point[p]): p for p, i in sorted(at.items(), reverse=True)}
        for t, n in self.trips.items():
            used = self.floor.trip(t, spots)[1]
            for i in t:
                out[home[i, next(q for q in spots[i] if q in used)]] += n
        return {p: n / self.weeks for p, n in out.items()}

    # ---- the work of moving
    def carry(self, i, a, b):
        """Metres of work (in cm) to take item i from a to b, starting and ending at the door."""
        it, s, far, a, b = self.items[i], self.s, self.floor.far, self.point[a], self.point[b]
        loads = max(1, math.ceil(it["stock_kg"] / s["cart_kg"]), math.ceil(it["space_litres"] / s["cart_litres"]))
        return far[0][a] + loads * (far[a][b] + far[b][a] + round(100 * s["handling_m"])) + far[a][0]

    def carries(self, at, i, p, q, empty):
        """The cheapest order of work that puts item i (now in p) in q, or None. A swap needs an empty place that
        may hold one of the two for a while; every step on the way must obey the same rules."""
        j = at.get(q)
        if j is None:
            return [(i, p, q)]
        best = None
        for first, a, second, b in ((j, q, i, p), (i, p, j, q)):
            rest = {k: v for k, v in at.items() if k != a}
            half_way = {k: v for k, v in rest.items() if k != b}
            for e in empty:
                if self.fits(first, e) or self.clash(first, e, rest) or self.clash(second, a, {**half_way, e: first}):
                    continue
                steps = [(first, a, e), (second, b, a), (first, e, b)]
                cost = sum(self.carry(*c) for c in steps)
                if best is None or cost < best[0]:
                    best = (cost, steps)
        return best and best[1]


class View:
    """One layout, and what each move away from it would do to total walking."""

    def __init__(self, stock, at, old=None, changed=()):
        self.stock, self.at, self.spots = stock, at, stock.spots(at)
        self.empty = [p for p in stock.places if p not in at]
        near = {k for m in changed for t in stock.trips_of.get(m, ()) for k in t} | set(changed)
        self.table = {k: v for k, v in old.table.items() if k[0] not in near} if old else {}

    def with_move(self, i, a, b):
        left, point = list(self.spots.get(i, ())), self.stock.point
        if point[a] in left:
            left.remove(point[a])
        return tuple(sorted(left + [point[b]]))

    def change(self, i, p, without=None):
        """How total walking changes if item i alone goes from p to each place it fits, one figure per spot.
        `without` leaves another item off those trips, to see where i would go if that item came along too."""
        if without is None and (i, p) in self.table:
            return self.table[i, p]
        stock, trip, row = self.stock, self.stock.floor.trip, {}
        trips = [(t - {without}, stock.trips[t]) for t in stock.trips_of.get(i, ())]
        only = {k: self.spots[k] for t, _ in trips for k in t}
        now = [trip(t, only)[0] for t, _ in trips]
        for q in stock.ok[i]:
            if stock.point[q] not in row:
                only[i] = self.with_move(i, p, q)
                row[stock.point[q]] = sum(n * (trip(t, only)[0] - was) for (t, n), was in zip(trips, now))
        if without is None:
            self.table[i, p] = row
        return row

    def together(self, i, p, j, q):
        """What swapping i and j adds on trips that need both, over and above the two single changes."""
        extra, trip = 0, self.stock.floor.trip
        for t in self.stock.trips_of.get(i, ()):
            if j in t:
                here = {k: self.spots[k] for k in t}
                a, b = {**here, i: self.with_move(i, p, q)}, {**here, j: self.with_move(j, q, p)}
                extra += self.stock.trips[t] * (trip(t, {**a, j: b[j]})[0] - trip(t, a)[0] - trip(t, b)[0] + trip(t, here)[0])
        return extra

    def free(self, moved):
        s = self.stock
        return {p: i for p, i in self.at.items() if i not in moved and i not in s.frozen and not s.places[p]["fixed"] and s.reachable[p]}

    def options(self, i, p, free, least, without=None):
        """(gain, i, p, q) for each place q that i may go to and that saves at least `least`."""
        stock, row = self.stock, self.change(i, p, without)
        for q in stock.ok[i]:
            gain, j = -row[stock.point[q]], self.at.get(q)
            if gain <= 0 or j == i:
                continue
            if j is not None:
                if q not in free or j == without or stock.fits(j, p):
                    continue
                other = self.change(j, q)[stock.point[p]]
                if other < 0 and j in stock.held:
                    continue
                gain -= other + self.together(i, p, j, q)
            if gain > 0 and gain >= least:
                yield gain, i, p, q

    def make(self, i, p, q, no_gap):
        """The move carried out: a dict, or None if a rule or the lack of an empty place prevents it."""
        stock, j = self.stock, self.at.get(q)
        after = {**{k: v for k, v in self.at.items() if k not in (p, q)}, q: i, **({p: j} if j is not None else {})}
        if stock.clash(i, q, after) or (j is not None and stock.clash(j, p, after)):
            return None
        work = stock.carries(self.at, i, p, q, self.empty)
        if work is None:
            no_gap.add((i, j))
            return None
        return {"item": i, "from": p, "to": q, "swap": j, "work": work, "at": after, "effort": sum(stock.carry(*c) for c in work)}

    def best(self, moved, least, horizon, no_gap, only=None):
        """The one move that saves most over the weeks ahead after paying for its own work: (net, move) or None."""
        free, best = self.free(moved), None
        found = [o for p, i in free.items() if i not in self.stock.held and (only is None or i == only)
                 for o in self.options(i, p, free, least)]
        for gain, i, p, q in sorted(found, key=lambda o: (-o[0], o[1:])):
            if best and gain * horizon <= best[0]:
                break                                   # even free of work it can't beat the best so far
            move = self.make(i, p, q, no_gap)
            net = move and gain * horizon - move["effort"]
            if move and net > 0 and (best is None or net > best[0]):
                best = (net, move)
        return best

    def best_pair(self, moved, least, horizon):
        """Two items picked together can both be far away, so that moving either alone saves nothing. For the 20 pairs
        picked together most, try moving one as if the other were coming too, then find the other's best move."""
        free, pairs, best = self.free(moved), Counter(), None
        able = set(free.values()) - self.stock.held
        for t, n in self.stock.trips.items():
            for pair in combinations(sorted(able & t), 2):
                pairs[pair] += n
        for pair, _ in sorted(pairs.items(), key=lambda t: (-t[1], t[0]))[:20]:
            for i, j in (pair, pair[::-1]):
                for p in [p for p, k in free.items() if k == i]:
                    for _, _, _, q in sorted(self.options(i, p, free, least, without=j), key=lambda o: (-o[0], o[3]))[:3]:
                        one = self.make(i, p, q, set())
                        if one is None:
                            continue
                        two = View(self.stock, one["at"], self, [i, one["swap"]]).best(moved | {i}, 0, horizon, set(), only=j)
                        if two:
                            gain = self.stock.walking(self.at) - self.stock.walking(two[1]["at"])
                            net = gain * horizon - one["effort"] - two[1]["effort"]
                            if gain >= 2 * least and net > 0 and (best is None or net > best[0]):
                                best = (net, one, two[1])
        return best


def plan(stock, max_moves=None):
    """Take the best move, work everything out again, and repeat. Stop when nothing pays for itself any more."""
    s, moved, steps, no_gap = stock.s, set(), [], set()
    stock.ok = {i: [p for p in stock.places if not stock.fits(i, p)] for i in stock.items}
    view = View(stock, dict(stock.data["where"]))
    start = total = stock.walking(view.at)
    horizon = s["weeks_ahead"] / stock.weeks            # past walking -> walking over the weeks ahead
    least, limit = start * s["min_saving_percent"] / 100, s["max_moves"] if max_moves is None else max_moves
    while len(steps) < limit:
        best = view.best(moved, least, horizon, no_gap)
        if best is None and limit - len(steps) >= 2:
            best = view.best_pair(moved, least, horizon)
        if best is None:
            break
        for n, move in enumerate(best[1:]):
            before, total = total, stock.walking(move["at"])
            view = View(stock, move["at"], view, [k for k in (move["item"], move["swap"]) if k is not None])
            moved.add(move["item"])                     # an item moved closer stays put; one that made way may move again
            saving, both = before - total, len(best) == 3 and n == 0
            steps.append({**move, "saving": saving / stock.weeks, "total": total / stock.weeks, "with_next": both,
                          "payback": move["effort"] * stock.weeks / saving if saving > 0 else None})
    return {"start": start / stock.weeks, "steps": steps, "at": view.at, "no_gap": sorted(no_gap)}


def saved(data, floor, picks, after):
    """Percent of walking saved on a set of orders by layout `after`, against where things are now."""
    stock = Stock(data, picks, floor, weeks=10 ** 4)
    before = stock.walking(data["where"])
    return 100 * (before - stock.walking(after)) / before if before else 0.0


def look_back(data, floor, test_weeks=4, checks=3):
    """Would the list have worked before? Hide the latest weeks, choose moves from the weeks before them, and
    measure on the hidden weeks. Done from up to three points in time. Returns [(promised %, achieved %)]."""
    s, out, picks = data["settings"], [], data["picks"]
    first, last = min(p[0] for p in picks), max(p[0] for p in picks)
    for n in range(checks):
        end = last - timedelta(days=7 * (test_weeks + 2 * n))
        if (end - first).days + 1 < 7 * min(s["recent_weeks"], 4):
            break
        past = [p for p in picks if p[0] <= end]
        later = [p for p in picks if end < p[0] <= end + timedelta(days=7 * test_weeks)]
        if past and later:
            done = plan(Stock(data, past, floor))
            if done["steps"]:
                out.append((100 * (1 - done["steps"][-1]["total"] / done["start"]), saved(data, floor, later, done["at"])))
    return out


SPREAD = 0.25       # set on stockrooms 1 to 30, where the look-back alone gave a range that was far too narrow


def promise(percent, tests):
    """The range to expect: the lowest and highest share of its promise the list kept in the look-back, widened by
    SPREAD each way. None if there isn't enough history to look back at least twice."""
    kept = [b / a for a, b in tests]
    if len(kept) < 2:
        return None
    return percent * (min(kept) - SPREAD), min(100, percent * (max(kept) + SPREAD))


def breaches(stock):
    """Rules the current layout already breaks. Reported, not fixed."""
    out, at = [], stock.data["where"]
    for p, i in at.items():
        it, pl = stock.items[i], stock.places[p]
        if None not in (it["space_litres"], pl["space_litres"]) and it["space_litres"] > pl["space_litres"]:
            out.append((p, i, "needs more space than the place is listed with"))
        if None not in (it["stock_kg"], pl["max_kg"]) and it["stock_kg"] > pl["max_kg"]:
            out.append((p, i, "is over the weight limit of the shelf"))
        if (it["unit_kg"] or 0) >= stock.s["heavy_kg"] and (pl["height_cm"] or 0) > stock.s["heavy_max_height_cm"]:
            out.append((p, i, "is heavy and stored high"))
        if it["area"] != pl["area"]:
            out.append((p, i, f"is in the wrong area (needs '{it['area'] or 'ordinary'}')"))
        q = stock.clash(i, p, at)
        if q and p < q:
            out.append((p, i, f"is too close to {stock.items[at[q]]['name']} in {q}"))
    return out
