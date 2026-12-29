"""Suggests a short list of moves that cut walking when picking orders.

    python slot.py --demo                  made-up stockroom, writes output/slotting.html
    python slot.py my_folder               your own files (see README)
    python slot.py my_folder --out where   where to write the page and the list
"""
import argparse, sys
from pathlib import Path

from slotting.load import BadInput, load
from slotting.page import page_data, write_csv, write_page
from slotting.plan import SPREAD, Stock, breaches, look_back, plan, promise

DEMO_SEED = 3


def notes_for(data, stock, result):
    """What the person should know, as (heading, [lines])."""
    name = lambda i: data["items"][i]["name"] if i in data["items"] else i
    cut = [f"{p}: {name(data['where'][p]) if p in data['where'] else 'empty'}" for p in data["places"] if not stock.reachable[p]]
    unsure = [p for p, v in data["places"].items() if None in (v["space_litres"], v["max_kg"]) and not v["fixed"]]
    swaps = [f"{name(i)} with {name(j)}" for i, j in result["no_gap"]]
    swaps[5:] = [f"and {len(swaps) - 5} more"] if len(swaps) > 5 else []
    return [(head, lines) for head, lines in (
        ("Check these first: the layout you have now already breaks a rule", [f"{p}: {name(i)} {why}" for p, i, why in breaches(stock)]),
        ("Can't be reached from the door and back, so nothing is sent there", cut),
        ("Size or weight limit not known, so nothing is sent there", unsure),
        ("Items held back", [f"{name(i)}: {why}" for i, why in sorted(stock.why.items())]),
        ("Orders left out of both layouts, because the item has no reachable place", [f"{name(i)}: {n} order line{'s' if n > 1 else ''}" for i, n in stock.left_out.most_common()]),
        ("Good swaps not suggested, because no empty place may hold either item meanwhile", swaps),
        ("In your files", data["warnings"]),
    ) if lines]


def run(folder, out):
    data = load(folder)
    stock = Stock(data)
    if not stock.trips:
        raise BadInput("None of the recent orders are for an item that is stored in a place people can reach")
    result, tests = plan(stock), look_back(data, stock.floor)
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    notes = notes_for(data, stock, result)
    write_csv(out / "moves.csv", result, data["items"])
    content = page_data(data, stock, result, tests, notes)
    content["spread"] = SPREAD
    write_page(out / "slotting.html", content)

    km = lambda cm: f"{cm / 100000:.2f} km"
    print(f"{data['settings']['name']}: picking walks {km(result['start'])} a week, on orders from {stock.start} to {stock.last}.")
    if content["full"]:
        print("Nothing can be moved yet: the swaps that would help need an empty place to go through. Free one up and run this again.")
    elif not result["steps"]:
        print("It isn't worth moving anything: no move saves enough walking to pay for its own work in time.")
    else:
        last = result["steps"][-1]
        percent = 100 * (1 - last["total"] / result["start"])
        band = promise(percent, tests)
        print(f"Suggested: {len(result['steps'])} move{'s' if len(result['steps']) > 1 else ''}, bringing that to {km(last['total'])} ({percent:.0f}% less).")
        print(f"On later orders, expect about {band[0]:.0f}% to {band[1]:.0f}%." if band else "Not enough weeks of orders to say how well that will hold.")
    print(f"Open {out / 'slotting.html'}. The move list for Excel is {out / 'moves.csv'}. Nothing moves until a person decides.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="Suggests a short list of moves that cut walking when picking orders.")
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--demo", action="store_true", help="use a made-up stockroom")
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "output"))
    a = ap.parse_args()
    try:
        if a.demo:
            from demo.make_data import make
            a.folder = Path(a.out) / "demo_data"
            make(DEMO_SEED, a.folder)
        if not a.folder:
            ap.error("give a folder, or --demo")
        run(a.folder, a.out)
    except BadInput as e:
        sys.exit(str(e))
