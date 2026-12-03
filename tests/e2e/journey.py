"""Browser journey through the production build: look up an example -> verdict and precedents -> a real past case with
its actual outcome -> a turn on the map -> live exam page -> scorecard. At 1440 px and 375 px.

  cd web && npm run build && npx next start -p 3701 &
  .venv/bin/python tests/e2e/journey.py --web http://localhost:3701

Uses installed Google Chrome. Fails on any console error, failed request or horizontal overflow.
"""

from __future__ import annotations

import argparse
import sys
import time

from playwright.sync_api import expect, sync_playwright

errors: list[str] = []


def step(name: str, t0: float) -> None:
    print(f"  ok  {name} ({time.time() - t0:.1f}s)", flush=True)


def no_overflow(page, width: int) -> None:
    sw = page.evaluate("document.documentElement.scrollWidth")
    assert sw <= width + 1, f"horizontal overflow at {width}px: scrollWidth {sw}"


def journey(page, web: str, width: int) -> None:
    t = time.time()
    page.goto(web, wait_until="load")
    expect(page.get_by_role("heading", name="What did the stewards do last time?")).to_be_visible()
    expect(page.get_by_text("Most likely outcome")).to_be_visible(timeout=30_000)
    expect(page.locator("ol[aria-label='Closest past decisions'] > li").first).to_be_visible()
    no_overflow(page, width)
    step(f"{width}px landing shows a prediction and its precedents", t)

    t = time.time()
    page.get_by_role("button", name="Impeding in Q2").click()
    expect(page.get_by_role("radio", name="Qualifying")).to_be_checked()
    expect(page.get_by_label("Offence")).to_have_value("impeding")
    slips = page.locator("ol[aria-label='Closest past decisions'] > li")
    expect(slips.first).to_be_visible()
    top3 = " ".join(slips.all_inner_texts()[:3]).lower()
    assert any(w in top3 for w in ("imped", "hinder", "slow")), f"no impeding precedent in the top three: {top3[:300]}"
    step("example incident retrieves impeding precedents", t)

    t = time.time()
    page.get_by_label("What happened").fill("Car 16 was pushed off the track at Turn 4 by Car 1 while overtaking around the outside")
    expect(page.get_by_label("Offence")).to_have_value("forcing_off")  # guessed from the text
    page.get_by_role("button", name="Find precedents").click()
    expect(page.get_by_text("Most likely outcome")).to_be_visible()
    step("free text guesses the offence and predicts", t)

    t = time.time()
    page.get_by_role("button", name="A real 2025-26 case").click()
    expect(page.get_by_text("Actual decision:")).to_be_visible()
    step("a real past case reveals the stewards' actual decision", t)

    t = time.time()
    pins = page.locator("svg [role=button]")
    if pins.count():
        pins.first.click()
        expect(page.get_by_role("heading", name="Turn ", exact=False).last).to_be_visible()
    no_overflow(page, width)
    step(f"map pins open the decisions at a turn ({pins.count()} pinned turns)", t)

    t = time.time()
    page.get_by_role("link", name="Exam" if width < 640 else "Abu Dhabi exam").click()
    expect(page.get_by_role("heading", name="Abu Dhabi 2026: the live exam")).to_be_visible()
    expect(page.get_by_text("Predictions scored")).to_be_visible()
    no_overflow(page, width)
    step("live exam page", t)

    t = time.time()
    page.get_by_role("link", name="Scorecard").click()
    expect(page.get_by_role("heading", name="How often it is right")).to_be_visible()
    expect(page.get_by_text("Baseline: most common for the offence").first).to_be_visible(timeout=15_000)
    expect(page.get_by_role("heading", name="Where it was most wrong")).to_be_visible()
    no_overflow(page, width)
    step("scorecard with baseline and misses", t)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--web", default="http://localhost:3701")
    a = ap.parse_args()
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, channel="chrome")
        for width, height in ((1440, 900), (375, 812)):
            page = browser.new_page(viewport={"width": width, "height": height})
            page.on("console", lambda m: m.type == "error" and errors.append(m.text[:200]))
            page.on("pageerror", lambda e: errors.append(str(e)[:200]))
            page.on("requestfailed", lambda r: r.failure != "net::ERR_ABORTED" and errors.append(f"request failed: {r.url} {r.failure}"))
            journey(page, a.web, width)
            page.close()
        browser.close()
    if errors:
        print("console / network errors:", *errors, sep="\n  ")
        sys.exit(1)
    print("journey passed")


if __name__ == "__main__":
    main()
