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
