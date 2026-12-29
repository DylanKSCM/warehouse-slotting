# Warehouse Slotting

Suggests which items to move in a small warehouse or stockroom so people walk less when picking orders. It shows how much walking each move would save before anyone lifts a box.

![The page: walking saved, the map now and after the moves, and the start of the move list](docs/page.png)

The stockroom, items and orders are all made up.

## Try it

Needs Python 3.9 or later. Nothing to install.

```
python slot.py --demo
```

It takes a few seconds, then tells you to open `output/slotting.html`. The move list for Excel is `output/moves.csv`.

## How it works

1. **Measures the walking.** For every recent trip: from the door, to each place it needs, back to the door, by the shortest way through the aisles. One-way aisles and closed crossings count. The same rule is used for every layout.
2. **Finds the best single move,** after paying for the work of making it. If no single move pays, it tries pairs of items that are often picked together.
3. **Works everything out again,** then looks for the next move. Moving one item changes what moving another is worth, so savings can't just be added up.
4. **Stops** at 10 moves, or when nothing more would pay for itself within 8 weeks. Sometimes the answer is that nothing is worth moving.
5. **Writes steps you can carry out.** Most moves are swaps, so it names an empty place to use in between.

**What it respects:** size and weight limits, heavy items kept low, items that must stay apart, special areas, and places nobody may touch. It sends nothing to a place it can't reach or whose size isn't known.

**What it won't bring closer:** new items with few picks, items about to end, and items whose orders are falling. Only the last 8 weeks count, and the page says so.

It suggests. A person decides.

## How well it does

**On later orders it hadn't seen.** For 40 made-up stockrooms, moves were chosen from past orders and measured on the next four weeks.

| | Middle result | Lowest to highest |
|---|---|---|
| Leave things alone | 0% | |
| "Fastest sellers nearest the door", same number of moves | 7.9% less walking | -1.3% to 37.9% |
| **This tool** (middle: 6 or 7 moves) | **13.9% less walking** | 2.6% to 39.0% |
| "Fastest sellers nearest the door", move everything (middle: 75 moves) | 21.7% less walking | 8.6% to 47.2% |

- **Moving everything saves more.** The simple rule beat this tool in 39 of 40 stockrooms when it could move everything, but that took about ten times the moves. If you're emptying the shelves anyway, use the simple rule.
- **For the same number of moves,** this tool did better in 34 of 40.
- **Promised against achieved:** the average saving was 16.3% on the past orders and 15.1% on the later ones. The worst drop was 12.9 points.
- **The promise is a range.** The tool hides your own latest weeks, chooses moves without them, and sees how well they would have held up. The later saving landed inside the range in 34 of 40. The range is wide: 7% to 21% in the demo.

**When popularity changes three times as fast,** the middle saving was 26.2% against 22.0% promised, and the range held in 30 of 40. That isn't a harder test in every way: the busiest items got busier, which helps any tool that puts them near the door.

**Against the true best.** In 30 tiny stockrooms (6 items, 8 places) every arrangement was tried. The suggestions reached 90% of the best possible saving in the middle case and 50% in the worst. They found the exact best in 3.

**Distances.** A second method, written separately, floods a grid of half-metre squares instead. It agreed on every one of more than 5,000 distances and 192 trips.

### What to know about these numbers

- **The data is made up, and that flatters them.** Real orders have promotions, stockouts and mistakes. How much you can save also depends on how untidy the stockroom is to begin with, and that was made up too.
- **The rules changed once after a look at unseen data.** The first run was on 40 other stockrooms: 17.4% achieved, 16.9% promised, range held in 29 of 40. Writing the tests showed that two far-away items always picked together were missed, so step 2's pairs were added. The table above is from 40 new stockrooms. The first runs are saved unchanged in `docs/` as `first-*.txt`. They came from the earlier rules, so today's code won't repeat them exactly.
- **The tiny-stockroom check changed too.** It first counted starting layouts that already broke a rule, then left the "orders are falling" rule switched on. Both made the comparison unfair. The result above is on 30 new cases.
- **The width of the range was set on stockrooms 1 to 30,** which aren't in the table.

```
python checks/score.py             the table above (saved in docs/scores.txt)
python checks/score.py --choppy    popularity changing faster (docs/scores-choppy.txt)
python checks/score.py --small     every arrangement tried (docs/small-cases.txt)
python tests/run_all.py            the tests
```

The first two take a few minutes each.

## Use your own files

Put these in a folder and run `python slot.py my_folder`. The demo writes a full example to `output/demo_data`.

| File | What's in it |
|---|---|
| `aisles.csv` | Each aisle: where it is, where it starts and ends, `both`, `up` or `down` for one-way (up means away from 0 m) |
| `crossings.csv` | Where you can cross between aisles. `open` is `no` for a blocked one |
| `places.csv` | Each place: aisle, metres along it, shelf height, space, weight limit, area, `fixed` if nobody may touch it |
| `items.csv` | Each item: space and weight of its usual stock, weight of one unit, kind, area, dates added and ending |
| `where_now.csv` | What is in each place |
| `picks.csv` | Past order lines: date, trip, item. A column saying who picked is ignored |
| `keep_apart.csv` | Optional: kinds that must stay a number of metres apart |
| `settings.json` | Where the door is, and any limits you want to change (listed at the top of `slotting/load.py`) |

Leave a size or weight empty if you don't know it. If something is wrong, it stops and names the file and row.

## Limits

- **It measures walking distance, not a person's speed.** Don't use it to time, rank or judge the people who pick.
- **It isn't safety advice.** It only knows the limits in your files. Check them yourself before moving anything.
- Real walks are longer than the shortest walk. For trips with 8 or more stops it uses a shortcut that came out about 7% too long in a test.
- One place holds one item, and size is litres only. It can't tell that a long box won't fit a short shelf.
- Reaching, climbing, queues, busy aisles and restocking aren't counted.
- Loading and unloading a cart counts as 40 metres of walking. That is a guess, so change it to suit.
- It can't see a season coming. Give an item an end date, or mark its place as fixed, if you know better.
- It needs a free place to swap through. In a full stockroom it says so and suggests nothing.
- Tried on up to about 160 places. Much bigger sites will be slow.
- The page was checked in Chrome only.

---

*Built by Dylan Krpan*
