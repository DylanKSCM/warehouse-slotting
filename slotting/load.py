"""Reads the input folder and checks it. Anything wrong stops the run with a plain message."""
import csv, json, math
from datetime import date
from pathlib import Path


class BadInput(Exception):
    """A problem the person can fix in their files. The message is shown as it is."""


SETTINGS = {                      # settings.json may change any of these; door_aisle and door_m are required
    "name": "Stockroom",
    "door_aisle": None, "door_m": None,      # where every trip starts and ends
    "recent_weeks": 8,            # only orders from the last 8 weeks count
    "weeks_ahead": 8,             # a move must pay back within this many weeks
    "max_moves": 10,              # the list never gets longer than this
    "min_saving_percent": 0.5,    # a move must cut weekly walking by at least this much
    "min_picks": 6,               # fewer recent picks than this: too little to go on
    "new_weeks": 4,               # an item this new with few picks is left where it is
    "heavy_kg": 15, "heavy_max_height_cm": 80,
    "cart_kg": 60, "cart_litres": 250,       # what one trip with a cart can carry when moving stock
    "handling_m": 40,             # loading and unloading a cart counts as this many metres of walking
}
FILES = {                         # file: (columns it must have, columns it may have)
    "aisles.csv": ("aisle x_m from_m to_m direction", ""),
    "crossings.csv": ("at_m from_aisle to_aisle open", ""),
    "places.csv": ("place aisle bay level at_m height_cm space_litres max_kg", "area fixed"),
    "items.csv": ("item name space_litres stock_kg unit_kg", "kind area added ends_on"),
    "where_now.csv": ("place item", ""),
    "picks.csv": ("date trip item", ""),
    "keep_apart.csv": ("kind_a kind_b metres", ""),
}


def read_csv(folder, name, problems):
    must, may = (c.split() for c in FILES[name])
    path = Path(folder) / name
    if not path.is_file():
        if name == "keep_apart.csv":
            return []
        raise BadInput(f"{name} is missing from {folder}")
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = [c for c in must if c not in (reader.fieldnames or [])]
            if missing:
                raise BadInput(f"{name} has no column called {', '.join(missing)}")
            # Only the named columns are kept. A column saying who picked is never read.
            rows = [(n, {c: (r.get(c) or "").strip() for c in must + may}) for n, r in enumerate(reader, 2)]
    except UnicodeDecodeError:
        raise BadInput(f"{name} can't be read. In Excel, save it as 'CSV UTF-8'.")
    out = []
    for n, r in rows:
        if any(r.values()):
            r["row"] = f"{name} row {n}"
            out.append(r)
    return out


def load(folder):
    folder, problems = Path(folder), []
    if not folder.is_dir():
        raise BadInput(f"There is no folder called {folder}")

    def number(r, col, blank=False, low=0.0):
        """A number, or None if blank is allowed and the cell is empty (meaning: not known)."""
        if not r[col]:
            if not blank:
                problems.append(f"{r['row']}: {col} is empty")
            return None if blank else low
        try:
            v = float(r[col])
        except ValueError:
            v = math.nan
        if not math.isfinite(v) or v < low:
            problems.append(f"{r['row']}: {col} should be a number of {low:g} or more, not '{r[col]}'")
            return low
        return v

    def choice(r, col, options):
        v = r[col].lower()
        if v not in options:
            problems.append(f"{r['row']}: {col} should be {' or '.join(o or 'empty' for o in options)}, not '{r[col]}'")
            return options[0]
        return v

    def day(r, col):
        if not r[col]:
            return None
        try:
            return date.fromisoformat(r[col])
        except ValueError:
            problems.append(f"{r['row']}: {col} should look like 2026-03-31, not '{r[col]}'")

    def table(name, key):
        out = {}
        for r in read_csv(folder, name, problems):
            if not r[key]:
                problems.append(f"{r['row']}: {key} is empty")
            elif r[key] in out:
                problems.append(f"{r['row']}: {key} '{r[key]}' is listed twice")
            else:
                out[r[key]] = r
        return out

    s = dict(SETTINGS)
    try:
        given = json.loads((folder / "settings.json").read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise BadInput(f"settings.json is missing from {folder}")
    except ValueError as e:
        raise BadInput(f"settings.json can't be read: {e}")
    if not isinstance(given, dict):
        raise BadInput("settings.json should be a list of names and values inside { }")
    for k, v in given.items():
        if k not in s:
            problems.append(f"settings.json: '{k}' is not a setting")
        elif k in ("name", "door_aisle"):
            s[k] = str(v)
        elif isinstance(v, bool) or not isinstance(v, (int, float)) or not math.isfinite(v) or v < 0:
            problems.append(f"settings.json: {k} should be a number of 0 or more, not {v!r}")
        else:
            s[k] = v
    for k in ("recent_weeks", "weeks_ahead", "cart_kg", "cart_litres"):
        if not s[k]:
            problems.append(f"settings.json: {k} must be more than 0")
    s["max_moves"] = int(s["max_moves"])

    aisles = table("aisles.csv", "aisle")
    for a in aisles.values():
        a["x"], a["lo"], a["hi"] = number(a, "x_m"), number(a, "from_m"), number(a, "to_m")
        a["direction"] = choice(a, "direction", ("both", "up", "down"))
        if a["hi"] <= a["lo"]:
            problems.append(f"{a['row']}: to_m must be more than from_m")

    crossings = read_csv(folder, "crossings.csv", problems)
    for c in crossings:
        c["m"], c["open"] = number(c, "at_m"), choice(c, "open", ("yes", "no")) == "yes"
        ends = [aisles.get(c["from_aisle"]), aisles.get(c["to_aisle"])]
        if None in ends:
            problems.append(f"{c['row']}: from_aisle and to_aisle must both be in aisles.csv")
            c["over"] = []
            continue
        lo, hi = sorted(a["x"] for a in ends)
        c["over"] = sorted((n for n, a in aisles.items() if lo <= a["x"] <= hi), key=lambda n: aisles[n]["x"])
        for n in c["over"]:
            if not aisles[n]["lo"] <= c["m"] <= aisles[n]["hi"]:
                problems.append(f"{c['row']}: crosses aisle {n} at {c['m']:g} m, but that aisle doesn't reach there")

    places = table("places.csv", "place")
    for p in places.values():
        p["m"] = number(p, "at_m")
        for col in ("height_cm", "space_litres", "max_kg"):
            p[col] = number(p, col, blank=True)
        p["fixed"] = choice(p, "fixed", ("", "no", "yes")) == "yes"
        a = aisles.get(p["aisle"])
        if not a:
            problems.append(f"{p['row']}: aisle '{p['aisle']}' is not in aisles.csv")
        elif not a["lo"] <= p["m"] <= a["hi"]:
            problems.append(f"{p['row']}: at_m is outside aisle {p['aisle']}")

    items = table("items.csv", "item")
    for i in items.values():
        i["name"] = i["name"] or i["item"]
        for col in ("space_litres", "stock_kg", "unit_kg"):
            i[col] = number(i, col, blank=True)
        i["added"], i["ends_on"] = day(i, "added"), day(i, "ends_on")

    where = table("where_now.csv", "place")
    for w in where.values():
        if w["place"] not in places:
            problems.append(f"{w['row']}: place '{w['place']}' is not in places.csv")
        if w["item"] not in items:
            problems.append(f"{w['row']}: item '{w['item']}' is not in items.csv")

    apart = {}
    for r in read_csv(folder, "keep_apart.csv", problems):
        a, b, m = r["kind_a"], r["kind_b"], number(r, "metres")
        apart.setdefault(a, {})[b] = apart.setdefault(b, {})[a] = m
    kinds = {i["kind"] for i in items.values()}
    warnings = [f"keep_apart.csv: no item has the kind '{k}'. Check the spelling" for k in sorted(apart) if k not in kinds]

    picks, day_of = [], {}
    for r in read_csv(folder, "picks.csv", problems):
        d = day(r, "date")
        if not (r["date"] and r["trip"] and r["item"]):
            problems.append(f"{r['row']}: date, trip and item must all be filled in")
        elif d and day_of.setdefault(r["trip"], d) != d:
            problems.append(f"{r['row']}: trip '{r['trip']}' already has another date, {day_of[r['trip']]}")
        elif d:
            picks.append((d, r["trip"], r["item"]))
    if not picks and not problems:
        problems.append("picks.csv has no orders in it")

    door = aisles.get(s["door_aisle"])
    if s["door_m"] is None or not door:
        problems.append("settings.json: door_aisle and door_m must say where trips start, using an aisle in aisles.csv")
    elif not door["lo"] <= s["door_m"] <= door["hi"]:
        problems.append(f"settings.json: door_m is outside aisle {s['door_aisle']}")
    if problems:
        more = f"\n  ...and {len(problems) - 10} more" if len(problems) > 10 else ""
        raise BadInput("Please fix these first:\n  " + "\n  ".join(problems[:10]) + more)
    return {"settings": s, "aisles": aisles, "crossings": crossings, "places": places, "items": items,
            "where": {p: w["item"] for p, w in where.items()}, "apart": apart, "picks": picks, "warnings": warnings}
