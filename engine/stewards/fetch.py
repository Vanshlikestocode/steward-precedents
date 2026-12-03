"""Polite, cached crawl of the FIA's public Formula One document pages.

  python -m stewards.fetch index            # event pages 2019-2026 -> data/index.json (small HTML only)
  python -m stewards.fetch size             # HEAD a sample of decision PDFs, estimate total download
  python -m stewards.fetch pdf [--season Y] # download decision PDFs (cached, rate-limited)
  python -m stewards.fetch event "Abu Dhabi Grand Prix" --season 2026   # refresh one event (live weekend)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
import urllib.parse
from pathlib import Path

import requests

BASE = "https://www.fia.com"
ROOT = "/documents/championships/fia-formula-one-world-championship-14"
SEASONS = {2019: "season-2019-971", 2020: "season-2020-1059", 2021: "season-2021-1108", 2022: "season-2022-2005",
           2023: "season-2023-2042", 2024: "season-2024-2043", 2025: "season-2025-2071", 2026: "season-2026-2072"}
DATA = Path(__file__).resolve().parents[2] / "data"
UA = {"User-Agent": "Mozilla/5.0 (non-commercial research; stewards-decision precedents; polite crawler, 1 request every 3 s)"}
DELAY = 3.0  # the site answered 429 at 1.5 s; 3 s plus backoff stays under its limit

# Documents that record a stewards' ruling on an incident. Classifications, timetables, notes etc. are skipped.
DECISION = re.compile(r"(decision|infringement|offence|penalty|reprimand|_no_further_action|stewards_report|_-_car_\d+)", re.IGNORECASE)
NOT_DECISION = re.compile(r"(classification|timetable|entry_list|championship_points|scrutineering|starting_grid|"
                          r"pirelli|notes|power_unit_information|car_display|summons|lap_chart|history_chart|"
                          r"speed_trap|pit_stop_summary|tyre|fuel|weather|briefing|deleted_lap|pole_position|"
                          r"_appointment|bulletin|parc_ferme|curfew|race_director|event_notes)", re.IGNORECASE)

_last = 0.0
_session = requests.Session()  # keeps the site's cookies between requests, like a browser does
_session.headers.update(UA)


def get(url: str, method: str = "GET", wait_on_429: bool = True) -> requests.Response:
    """One request at a time, DELAY apart. A 429 means the site wants fewer requests: wait 5 minutes, then keep the
    slower pace for the rest of the run (the delay grows by half each time, up to 20 s)."""
    global _last, DELAY
    errors = 0
    while True:
        wait = DELAY - (time.time() - _last)
        if wait > 0:
            time.sleep(wait + random.random() * 0.5)
        _last = time.time()
        try:
            r = _session.request(method, url, timeout=60, allow_redirects=True)
        except requests.RequestException as e:
            errors += 1
            if errors > 4:
                raise RuntimeError(f"giving up on {url}: {e}") from e
            print(f"  retry {errors} {url}: {e}", file=sys.stderr)
            time.sleep(10 * errors)
            continue
        if r.status_code == 429:
            DELAY = min(DELAY * 1.5, 20.0)
            if not wait_on_429:
                return r
            print(f"  429 at {time.strftime('%H:%M:%S')}, pausing 300 s, then one request every {DELAY:.1f} s", file=sys.stderr, flush=True)
            time.sleep(300)
            continue
        if r.status_code in (502, 503, 504) and errors < 4:
            errors += 1
            time.sleep(30 * errors)
            continue
        return r


ARCHIVE_DELAY = 4.0
_last_archive = 0.0
_fia_cool_until = 0.0


def archived(url: str) -> bytes | None:
    """The Internet Archive's saved copy of a public FIA PDF (raw bytes via the id_ flag), or None if it has none."""
    global _last_archive
    wait = ARCHIVE_DELAY - (time.time() - _last_archive)
    if wait > 0:
        time.sleep(wait)
    _last_archive = time.time()
    try:
        r = _session.get(f"https://web.archive.org/web/2026id_/{url}", timeout=90, allow_redirects=True)
    except requests.RequestException as e:
        print(f"  archive error {url}: {e}", file=sys.stderr)
        return None
    if r.status_code == 429:
        print("  archive 429, pausing 60 s", file=sys.stderr, flush=True)
        time.sleep(60)
        return None
    return r.content if r.status_code == 200 and r.content.startswith(b"%PDF") else None


def fetch_pdf(row: dict) -> tuple[bytes, str] | None:
    """FIA first. When the FIA answers 429 it cools down for 5 minutes, and meanwhile the Archive's copy is used
    (approved by the project owner on 3 Dec 2026). Files the Archive lacks are left for a later FIA attempt."""
    global _fia_cool_until
    url = BASE + row["href"]
    if time.time() >= _fia_cool_until:
        r = get(url, wait_on_429=False)
        if r.status_code == 200 and r.content.startswith(b"%PDF"):
            return r.content, "fia"
        if r.status_code == 429:
            _fia_cool_until = time.time() + 300
            print(f"  FIA 429 at {time.strftime('%H:%M:%S')}: archive copies for 5 min", file=sys.stderr, flush=True)
        else:
            return None
    body = archived(url)
    return (body, "archive") if body else None


def cached_html(path: str, refresh: bool = False) -> str:
    f = DATA / "html" / (hashlib.sha1(path.encode()).hexdigest()[:16] + ".html")
    if f.exists() and not refresh:
        return f.read_text()
    r = get(BASE + path)
    r.raise_for_status()
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(r.text)
    return r.text


def is_decision(name: str) -> bool:
    name = re.sub(r"[\s()]+", "_", name.lower())  # 2019-21 file names use spaces: "Decision - Car 18 (T2 Incident).pdf"
    if re.search(r"summons|deleted_lap_times", name):  # summons precede a decision; deleted-lap lists are not rulings
        return False
    if re.search(r"decision|infringe?ment|offence|penalty|reprimand", name):
        return True
    return bool(DECISION.search(name)) and not NOT_DECISION.search(name)


def event_docs(html: str) -> list[dict]:
    """PDF links on an event page with the publication time the page shows next to each, when present."""
    out = []
    for m in re.finditer(r'href="(/(?:system|sites/default)/files/decision-document/[^"]+\.pdf)"', html):
        href = m.group(1)
        tail = html[m.end(): m.end() + 1500]
        t = re.search(r'class="date-display-single"[^>]*>([^<]+)<', tail)  # "07.12.25 15:59", CET
        title = re.search(r'class="title">\s*(.*?)\s*</div>', tail, re.DOTALL)
        out.append({"href": urllib.parse.quote(urllib.parse.unquote(href)), "name": urllib.parse.unquote(href.rsplit("/", 1)[1]),
                    "title": re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", title.group(1))).strip() if title else None,
                    "published": t.group(1).strip() if t else None})
    return out


def index_season(year: int, refresh: bool = False) -> list[dict]:
    season_path = f"{ROOT}/season/{SEASONS[year]}"
    html = cached_html(season_path, refresh)
    events = sorted(set(re.findall(rf'value="({re.escape(season_path)}/event/[^"]+)"', html)))
    rows = []
    for ev in events:
        name = urllib.parse.unquote(ev.rsplit("/", 1)[1])
        if "test" in name.lower():
            continue
        for d in event_docs(cached_html(ev, refresh)):
            rows.append({"season": year, "event": name, **d, "decision": is_decision(d["name"])})
        print(f"  {year} {name}: {sum(r['event'] == name for r in rows)} docs", flush=True)
    return rows


def load_index() -> list[dict]:
    return json.loads((DATA / "index.json").read_text())


def pdf_path(row: dict) -> Path:
    return DATA / "pdf" / str(row["season"]) / row["name"]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("phase", choices=["index", "size", "pdf", "event"])
    ap.add_argument("event_name", nargs="?")
    ap.add_argument("--season", type=int)
    ap.add_argument("--sample", type=int, default=40)
    a = ap.parse_args()

    if a.phase == "index":
        rows = []
        for y in ([a.season] if a.season else SEASONS):
            rows += index_season(y)
        DATA.mkdir(exist_ok=True)
        (DATA / "index.json").write_text(json.dumps(rows, indent=1))
        dec = [r for r in rows if r["decision"]]
        print(f"{len(rows)} documents, {len(dec)} decision documents")
        for y in sorted({r['season'] for r in rows}):
            print(y, sum(r["season"] == y for r in dec))
    elif a.phase == "size":
        # the server sends no Content-Length, so measure by downloading 2 per season into the cache
        dec = [r for r in load_index() if r["decision"]]
        random.seed(0)
        sizes = {}
        for y in sorted({r["season"] for r in dec}):
            for r in random.sample([d for d in dec if d["season"] == y], 2):
                if not pdf_path(r).exists():
                    resp = get(BASE + r["href"])
                    if resp.status_code == 200 and resp.content.startswith(b"%PDF"):
                        pdf_path(r).parent.mkdir(parents=True, exist_ok=True)
                        pdf_path(r).write_bytes(resp.content)
                if pdf_path(r).exists():
                    sizes.setdefault(y, []).append(pdf_path(r).stat().st_size)
        total = 0
        for y, v in sizes.items():
            n = sum(d["season"] == y for d in dec)
            total += n * sum(v) / len(v)
            print(f"  {y}: {n} PDFs, sample mean {sum(v) / len(v) / 1e3:.0f} KB")
        print(f"estimated total {total / 1e6:.0f} MB")
    elif a.phase == "pdf":
        dec = [r for r in load_index() if r["decision"] and (not a.season or r["season"] == a.season)]
        got, src, missing = 0, {"fia": 0, "archive": 0}, 0
        log = (DATA / "pdf_sources.jsonl").open("a")
        for i, r in enumerate(dec):
            f = pdf_path(r)
            if f.exists():
                continue
            try:
                res = fetch_pdf(r)
            except RuntimeError as e:  # keep going; a rerun picks it up from the cache gap
                print(f"  {e}", file=sys.stderr)
                continue
            if not res:
                missing += 1
                continue
            body, origin = res
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(body)
            log.write(json.dumps({"name": r["name"], "season": r["season"], "source": origin}) + "\n")
            log.flush()
            got += len(body)
            src[origin] += 1
            if i % 25 == 0:
                print(f"  {i}/{len(dec)} {got / 1e6:.0f} MB {src} missing {missing} {time.strftime('%H:%M:%S')}", flush=True)
        print(f"done, {got / 1e6:.0f} MB new {src}, {missing} not available yet")
    elif a.phase == "event":
        year = a.season or 2026
        path = f"{ROOT}/season/{SEASONS[year]}/event/{urllib.parse.quote(a.event_name)}"
        docs = event_docs(cached_html(path, refresh=True))
        rows = [{"season": year, "event": a.event_name, **d, "decision": is_decision(d["name"])} for d in docs]
        new = 0
        for r in rows:
            if r["decision"] and not pdf_path(r).exists():
                resp = get(BASE + r["href"])
                if resp.status_code == 200 and resp.content.startswith(b"%PDF"):
                    pdf_path(r).parent.mkdir(parents=True, exist_ok=True)
                    pdf_path(r).write_bytes(resp.content)
                    new += 1
        print(json.dumps({"event": a.event_name, "docs": len(rows), "decisions": sum(r["decision"] for r in rows), "new": new}))
        (DATA / f"live_{year}_{a.event_name.replace(' ', '_')}.json").write_text(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
