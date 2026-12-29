"""Writes the page and the move list. Nothing here decides anything."""
import csv, json, re
from pathlib import Path

HERE = Path(__file__).resolve().parent
# Text Excel would run as a formula or quietly change: =1+1, 03-2 or MAR-1 (dates), 007, 1E5, very long numbers.
MONTH = "(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*"
RISKY = re.compile(r"^\s*[=+\-@\t\r]|^\d+[-/.]\d+([-/.]\d+)?$|^0\d+$|^\d+e\d+$|^\d{12,}$"
                   rf"|^{MONTH}[- /.]?\d{{1,4}}$|^\d{{1,2}}[- /.]?{MONTH}$", re.I)


def safe(v):
    """Text for a CSV cell. Risky text gets a leading apostrophe, so Excel shows it and does nothing with it."""
    return "'" + v if isinstance(v, str) and RISKY.search(v) else v


def pays(step):
    return "only with the next move" if step["with_next"] else round(step["payback"], 1)


def rows_for(result, items):
    for n, step in enumerate(result["steps"], 1):
        for k, (i, a, b) in enumerate(step["work"], 1):
            first = k == 1        # the figures belong to the whole move, so they are given once and can be added up
            yield [n, k, i, items[i]["name"], a, b, "for now" if k == 1 and len(step["work"]) == 3 else "to stay",
                   round(step["saving"] / 100) if first else "", round(step["effort"] / 100) if first else "",
                   pays(step) if first else "", ""]


def write_csv(path, result, items):
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        out = csv.writer(f)
        out.writerow(["move", "step", "item", "name", "from", "to", "stays there", "walking saved per week (m)",
                      "work to make the move (m)", "pays back in (weeks)", "approved by"])
        out.writerows([safe(v) for v in row] for row in rows_for(result, items))


def page_data(data, stock, result, tests, notes):
    places, s = data["places"], data["settings"]
    layouts = [data["where"]] + [step["at"] for step in result["steps"]]
    totals = [result["start"]] + [step["total"] for step in result["steps"]]
    name = lambda i: data["items"][i]["name"]
    return {
        "name": s["name"], "from": stock.start.isoformat(), "to": stock.last.isoformat(), "weeks": round(stock.weeks, 1),
        "ahead": s["weeks_ahead"], "handling": s["handling_m"], "trips": round(sum(stock.trips.values()) / stock.weeks),
        "door": [s["door_aisle"], s["door_m"]],
        "aisles": [[a, v["direction"]] for a, v in sorted(data["aisles"].items(), key=lambda t: t[1]["x"])],
        "crossings": [[c["m"], c["over"], c["open"]] for c in data["crossings"]],
        "places": [[p, v["aisle"], v["m"], v["bay"], v["height_cm"], v["fixed"], stock.reachable[p],
                    None in (v["space_litres"], v["max_kg"]), v["area"]] for p, v in places.items()],
        "layouts": [{"total": t / 100, "at": {p: name(i) for p, i in at.items()},
                     "visits": {p: round(v, 1) for p, v in stock.visits(at).items()}} for at, t in zip(layouts, totals)],
        "moves": [{"item": name(m["item"]), "code": m["item"], "from": m["from"], "to": m["to"], "swap": m["swap"] and name(m["swap"]),
                   "work": [[name(i), a, b] for i, a, b in m["work"]], "saving": round(m["saving"] / 100),
                   "effort": round(m["effort"] / 100), "payback": pays(m)} for m in result["steps"]],
        "full": not result["steps"] and bool(result["no_gap"]), "tests": [[round(a, 1), round(b, 1)] for a, b in tests], "notes": notes,
    }


def write_page(path, content):
    kit = lambda f: (HERE / "kit" / f).read_text(encoding="utf-8")
    html = (HERE / "template.html").read_text(encoding="utf-8")
    # "<" is written as an escape, so text in the data can never end the script block or become a tag.
    blob = json.dumps(content, ensure_ascii=False).replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029")
    for mark, text in (("/*KIT_CSS*/", kit("brand.css") + kit("dashboard.css") + kit("glass-motion.css")),
                       ("/*KIT_JS*/", kit("motion.js")), ("/*DATA*/", blob)):
        html = html.replace(mark, text, 1)
    Path(path).write_text(html, encoding="utf-8")
