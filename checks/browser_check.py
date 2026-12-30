"""Optional: opens the demo page in a real headless Chrome and uses it.

    pip install playwright
    python slot.py --demo
    python checks/browser_check.py            add --shots FOLDER to keep pictures
"""
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

PAGE = Path(__file__).resolve().parent.parent / "output" / "slotting.html"
SHOTS = Path(sys.argv[sys.argv.index("--shots") + 1]) if "--shots" in sys.argv else None
failed = 0
# Every piece of text that is too close in colour to what is behind it: under 4.5 to 1, or 3 to 1 if it is large.
# See-through layers are mixed with what is under them, and a gradient counts at its worst colour.
# A box only counts as behind the text if the text really sits on it: the bar labels stand above their bars.
FAINT = """() => {
  const nums = c => { const n = (c.match(/[\\d.]+/g) || [0, 0, 0, 0]).map(Number); return [n[0], n[1], n[2], n[3] ?? 1] };
  const mix = (top, under) => [0, 1, 2].map(i => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const lum = c => { const [r, g, b] = c.map(v => (v /= 255) <= .03928 ? v / 12.92 : ((v + .055) / 1.055) ** 2.4); return .2126 * r + .7152 * g + .0722 * b };
  const ratio = (a, b) => { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + .05) / (y + .05) };
  const behind = (el, x, y) => {
    if (!el) return [[255, 255, 255, 1]];
    const at = el.getBoundingClientRect();
    if (el !== document.body && (x < at.left || x > at.right || y < at.top || y > at.bottom)) return behind(el.parentElement, x, y);
    const s = getComputedStyle(el), solid = nums(s.backgroundColor);
    let under = solid[3] === 1 ? [solid] : behind(el.parentElement, x, y).map(u => mix(solid, u));
    const colours = el === document.body ? [] : (s.backgroundImage.match(/rgba?\\([^)]*\\)/g) || []).map(nums);
    return colours.length ? colours.flatMap(c => under.map(u => mix(c, u))) : under;
  };
  const fade = el => el ? +getComputedStyle(el).opacity * fade(el.parentElement) : 1;
  const faint = [], walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  let seen = 0;
  while (walk.nextNode()) {
    const el = walk.currentNode.parentElement, words = walk.currentNode.data.trim();
    if (!words || el.closest("script,style,title,defs") || !el.getClientRects().length) continue;
    const s = getComputedStyle(el), svg = el.closest("svg"), box = el.getBoundingClientRect();
    const x = box.x + box.width / 2, y = box.y + box.height / 2;
    let under = behind(svg ? svg.parentElement : el, x, y), ink = nums(svg ? s.fill : s.color);
    if (svg) {
      for (const r of svg.querySelectorAll("rect")) {
        const b = r.getBoundingClientRect(), f = getComputedStyle(r).fill;
        if (x > b.left && x < b.right && y > b.top && y < b.bottom && f.startsWith("rgb")) under = under.map(u => mix(nums(f), u));
      }
      if (s.stroke !== "none") under = [nums(s.stroke)];
    }
    ink[3] *= fade(el);
    const size = parseFloat(s.fontSize), large = size >= 24 || size >= 18.66 && +s.fontWeight >= 700;
    const worst = Math.min(...under.map(u => ratio(mix(ink, u), u)));
    seen++;
    if (worst < (large ? 3 : 4.5)) faint.push(words.slice(0, 30).replace(/[^ -~]/g, "") + " " + worst.toFixed(2));
  }
  return [seen, faint];
}"""


def ok(name, good, detail=""):
    global failed
    failed += not good
    print(("PASS  " if good else "FAIL  ") + name + (f"  [{detail}]" if not good else ""))


with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="chrome")
    for width, height in ((1280, 900), (390, 844)):
        for theme in ("light", "dark"):
            errors, asked = [], []
            page = browser.new_page(viewport={"width": width, "height": height}, reduced_motion="reduce")
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("request", lambda r: asked.append(r.url) if not r.url.startswith(("file:", "data:")) else None)
            page.goto(PAGE.as_uri())
            if theme == "dark":
                page.click("#theme")
            page.wait_for_timeout(400)
            label = f"{width} wide, {theme}: "
            wide = page.evaluate("document.documentElement.scrollWidth")
            ok(label + "no sideways scrolling", wide <= width, wide)
            moves = page.locator("#moves li").count()
            full = page.inner_text("#tiles")
            page.locator("#k").fill("1")
            ok(label + "the slider changes the figures and dims later moves", page.inner_text("#tiles") != full and page.locator("#moves li.off").count() == moves - 1)
            page.locator("#k").fill("0")
            ok(label + "no moves means no saving", "0%" in page.inner_text("#tiles") and "NaN" not in page.inner_text("body"))
            for chosen in (0, 2, moves):
                page.locator("#k").fill(str(chosen))
                seen, faint = page.evaluate(FAINT)
                ok(label + f"all text is easy to read with {chosen} moves chosen", seen > 200 and not faint, f"{len(faint)} of {seen}: {faint[:4]}")
            later = page.evaluate("() => { document.querySelector('#k').value = 1; show(1); const c = i => getComputedStyle(document.querySelectorAll('#moves .no')[i]).color; return c(0) !== c(1) }")
            ok(label + "moves not chosen still look different", later)
            page.locator("#k").fill(str(moves))
            page.locator("#m2 [data-p]").first.click()
            ok(label + "clicking a place describes it", "stops a week" in page.inner_text("#pick"))
            ok(label + "no console errors, nothing fetched", not errors and not asked, (errors + asked)[:3])
            if SHOTS:
                SHOTS.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(SHOTS / f"{width}-{theme}.png"), full_page=True)
            page.close()
    browser.close()
print("All good" if not failed else f"{failed} failed")
sys.exit(bool(failed))
