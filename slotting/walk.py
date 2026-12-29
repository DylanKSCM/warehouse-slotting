"""Walking distance through the aisles, in whole centimetres.

The route rule, the same for every layout: a trip starts at the door, stops at every place it needs
and comes back to the door by the shortest walk there is. Up to EXACT stops, every order of stops is
considered. Above that, stops are added one by one, farthest first, each where it adds least walking.
"""
import heapq
from itertools import product

EXACT = 7
FAR = float("inf")
cm = lambda metres: int(round(metres * 100))


class Floor:
    def __init__(self, data):
        s, aisles = data["settings"], data["aisles"]
        door = (s["door_aisle"], cm(s["door_m"]))
        spots = [door] + sorted({(p["aisle"], cm(p["m"])) for p in data["places"].values()} - {door})
        self.point = {name: spots.index((p["aisle"], cm(p["m"]))) for name, p in data["places"].items()}

        links, stops = {}, {a: {cm(v["lo"]), cm(v["hi"])} for a, v in aisles.items()}
        closed = {(c["m"], a, b) for c in data["crossings"] if not c["open"] for a, b in zip(c["over"], c["over"][1:])}
        for a, m in spots:
            stops[a].add(m)
        for c in data["crossings"]:
            for a in c["over"]:
                stops[a].add(cm(c["m"]))
            for a, b in zip(c["over"], c["over"][1:]):
                if (c["m"], a, b) not in closed:        # a closed row wins over an open one
                    one, two, far = (a, cm(c["m"])), (b, cm(c["m"])), cm(aisles[b]["x"]) - cm(aisles[a]["x"])
                    links.setdefault(one, []).append((two, far))
                    links.setdefault(two, []).append((one, far))
        for a, ms in stops.items():
            ms = sorted(ms)
            for lo, hi in zip(ms, ms[1:]):
                if aisles[a]["direction"] != "down":
                    links.setdefault((a, lo), []).append(((a, hi), hi - lo))
                if aisles[a]["direction"] != "up":
                    links.setdefault((a, hi), []).append(((a, lo), hi - lo))
        self.links, self.known = links, {}
        self.far = []
        for spot in spots:
            seen = self._from(spot)
            self.far.append([seen.get(t, FAR) for t in spots])
        # Usable means you can walk there from the door and also get back.
        self.usable = [self.far[0][n] < FAR and self.far[n][0] < FAR for n in range(len(spots))]

    def _from(self, start):
        """Shortest distance from one spot to everywhere (Dijkstra)."""
        best, queue = {start: 0}, [(0, start)]
        while queue:
            d, at = heapq.heappop(queue)
            if d > best[at]:
                continue
            for to, step in self.links.get(at, ()):
                if d + step < best.get(to, FAR):
                    best[to] = d + step
                    heapq.heappush(queue, (d + step, to))
        return best

    def tour(self, points):
        """Length of the walk door -> every point -> door."""
        key = frozenset(points)
        if key not in self.known:
            stops = sorted(key - {0})
            self.known[key] = self._exact(stops) if len(stops) <= EXACT else self._insert(stops)
        return self.known[key]

    def _exact(self, stops):
        far, n = self.far, len(stops)
        if n == 0:
            return 0
        if n == 1:
            return far[0][stops[0]] + far[stops[0]][0]
        if n == 2:
            a, b = stops
            return min(far[0][a] + far[a][b] + far[b][0], far[0][b] + far[b][a] + far[a][0])
        ends = {(1 << k, k): far[0][p] for k, p in enumerate(stops)}      # (stops done, last stop): distance
        for _ in range(n - 1):
            longer = {}
            for (done, last), d in ends.items():
                row = far[stops[last]]
                for k in range(n):
                    if not done >> k & 1:
                        to, new = (done | 1 << k, k), d + row[stops[k]]
                        if new < longer.get(to, FAR):
                            longer[to] = new
            ends = longer
        return min(d + far[stops[last]][0] for (_, last), d in ends.items())

    def _insert(self, stops):
        far, route = self.far, [0, 0]
        for p in sorted(stops, key=lambda p: (-(far[0][p] + far[p][0]), p)):
            adds = [far[a][p] + far[p][b] - far[a][b] for a, b in zip(route, route[1:])]
            route.insert(adds.index(min(adds)) + 1, p)
        return sum(far[a][b] for a, b in zip(route, route[1:]))

    def trip(self, items, spots):
        """(length, points used) for one trip. spots gives each item's usable points. An item kept in several
        places is taken from whichever makes the trip shortest."""
        fixed = {spots[i][0] for i in items if len(spots[i]) == 1}
        several = [spots[i] for i in sorted(items) if len(spots[i]) > 1 and not fixed.intersection(spots[i])]
        if not several:
            return self.tour(fixed), fixed
        ways = 1
        for k, options in enumerate(several):
            ways *= len(options)
            if ways > 256:       # a very long list of choices: the rest use their place nearest the door
                several[k] = (min(options, key=lambda p: (self.far[0][p] + self.far[p][0], p)),)
                ways //= len(options)
        return min(((self.tour(fixed.union(c)), fixed.union(c)) for c in product(*several)), key=lambda t: (t[0], sorted(t[1])))
