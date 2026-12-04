"""The live exam: predict each investigated incident from its summons before the decision is published, then score it.

  python -m stewards.live poll --event "Abu Dhabi Grand Prix" --season 2026 [--every 180] [--push]

Each poll reads the FIA event page. A new summons -> parse its Fact / Offence, predict, write the entry with a UTC
timestamp to web/public/data/exam.json (and, with --push, commit and push it, so the git history proves the prediction
came first). A new decision -> matched to its summons and scored. Decisions with no summons (most in-race penalties are
issued without one) get a "blind" prediction from the decision's Fact only, made after publication; they are shown
apart and never counted in the exam score.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import time
import urllib.parse
from datetime import UTC, datetime

from . import fetch
from .fetch import BASE, ROOT, SEASONS, cached_html, event_docs, is_decision
from .model import CLASSES, WEB, Engine, load, target, text_of
from .parse import cars_in, fields, offence_rule, parse_text, pdf_text, session_class, turn_of

EXAM = WEB / "exam.json"
REPO = WEB.parents[2]


def now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def is_summons(name: str) -> bool:
    return "summons" in name.lower()


def summons_incident(text: str, meta: dict) -> dict | None:
    f = fields(text)
    if "Fact" not in f:
        return None
    driver = f.get("Driver", "")
    own = [int(n) for n in re.findall(r"(?:^|,|and|/)\s*(\d{1,2})\s*[-–]", driver)] or cars_in(meta["title"] or "")
    fact, infr = f["Fact"], f.get("Infringement", "")
    sc = session_class(f.get("Session", ""))
    return {"cars": own, "driver": driver, "session": f.get("Session", ""), "session_class": sc, "fact": fact,
            "infringement": infr, "offence": offence_rule(fact, infr), "turn": turn_of(fact)}


def title_incident(title: str) -> dict:
    """Fallback when the summons PDF cannot be fetched: the event page's title, e.g.
    "Doc 32 - Summons - Car 51 - Alleged impeding of Car 5 in Q2"."""
    rest = re.sub(r"^Doc \d+ - Summons - ", "", title or "")
    cars = [int(n) for n in re.findall(r"^Cars? (\d{1,2})(?:\s*(?:,|and|&)\s*(\d{1,2}))?", rest)[0] if n] if re.match(r"^Cars? \d", rest) else []
    fact = re.sub(r"^Cars? [\d ,&and]+ - ", "", rest)
    m = re.search(r"\b(FP\d|SQ\d|Q\d|Sprint Qualifying|Sprint|Qualifying|Practice|Race)\b", fact, re.IGNORECASE)
    tok = m.group(1).lower() if m else ""
    sc = ("practice" if tok.startswith("fp") else "qualifying" if re.match(r"s?q\d", tok) else session_class(tok) if tok else
          "qualifying" if offence_rule(fact, "") == "impeding" else "race")  # impeding is a qualifying offence
    return {"cars": cars, "driver": "", "session": "", "session_class": sc, "fact": fact, "infringement": "",
            "offence": offence_rule(fact, ""), "turn": turn_of(fact), "from_title": True}


def pdf_for(row: dict, season: int):
    p = fetch.DATA / "pdf" / str(season) / row["name"]
    if not p.exists():
        r = fetch.get(BASE + row["href"], wait_on_429=False)  # a throttled summons falls back to its title at once
        if r.status_code != 200 or not r.content.startswith(b"%PDF"):
            return None
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(r.content)
    return p


def prediction(eng: Engine, inc: dict) -> dict:
    p = eng.predict(inc)
    q = eng.vec.transform([text_of(inc)])
    idx, sims = eng.neighbours(q)
    top = int(p["model"].argmax())
    return {"trained_on": len(eng.train), "probs": {c: round(float(x), 4) for c, x in zip(CLASSES, p["model"])}, "predicted": CLASSES[top],
            "p": round(float(p["model"][top]), 4), "baseline": CLASSES[int(p["baseline"].argmax())],
            "baseline_p": round(float(p["baseline"].max()), 4),
            "precedents": [{"id": eng.train[i]["id"], "sim": round(float(s), 3), "cls": target(eng.train[i])} for i, s in zip(idx[:5], sims[:5])]}


def load_exam(event: str, season: int) -> dict:
    if EXAM.exists():
        ex = json.loads(EXAM.read_text())
        if ex.get("event") == event and ex.get("season") == season:
            return ex
    return {"event": event, "season": season, "started": now(), "updated": now(), "entries": []}


def poll_once(eng: Engine, event: str, season: int) -> bool:
    path = f"{ROOT}/season/{SEASONS[season]}/event/{urllib.parse.quote(event)}"
    docs = event_docs(cached_html(path, refresh=True))
    ex = load_exam(event, season)
    known = {e["key"] for e in ex["entries"]} | {e["decision"]["key"] for e in ex["entries"] if e.get("decision")}
    changed = False
    num = lambda d: int(re.search(r"Doc (\d+)", d["title"] or "Doc 0").group(1))
    tcars = lambda d: set(cars_in(d["title"] or ""))
    # oldest first, so a summons is always handled before the decision that answers it
    for d in sorted(docs, key=num):
        if d["href"] in known or not (is_summons(d["name"]) or is_decision(d["name"])):
            continue
        if is_summons(d["name"]) and (
            # already answered (the watcher was down): a prediction now would not be made before the decision
            any(is_decision(x["name"]) and num(x) > num(d) and tcars(x) & tcars(d) for x in docs)
            # both drivers of one incident are often summoned: one prediction per incident
            or any(e["kind"] == "summons" and not e["decision"] and tcars(e) & tcars(d) for e in ex["entries"])
        ):
            continue
        p = pdf_for(d, season)
        if not p and not is_summons(d["name"]):
            continue  # a decision is scored once its PDF can be read; the next poll tries again
        text = pdf_text(p) if p else ""
        if is_summons(d["name"]):
            # the prediction must be on record before the decision, so a summons the FIA won't serve yet is read from its title
            inc = summons_incident(text, d) if p else title_incident(d["title"])
            if not inc:
                continue
            ex["entries"].append({"key": d["href"], "kind": "summons", "title": d["title"], "fia_published": d["published"],
                                  "url": BASE + d["href"], "predicted_at": now(), **inc, **prediction(eng, inc), "decision": None})
            print(f"  predicted {d['title']}: {ex['entries'][-1]['predicted']} ({ex['entries'][-1]['p']:.0%})", flush=True)
        else:
            dec = parse_text(text, {"season": season, "event": event, **d})
            if not dec or not target(dec):
                continue
            dec["offence"] = dec["offence_rule"]
            outcome = {"key": d["href"], "title": d["title"], "fia_published": d["published"], "url": BASE + d["href"], "seen_at": now(),
                       "text": dec["decision"], "cls": target(dec)}
            open_s = [e for e in ex["entries"] if e["kind"] == "summons" and not e["decision"]
                      and (set(e["cars"]) & set(dec["cars"]) or tcars(e) & tcars(d))]
            if open_s:
                e = max(open_s, key=lambda e: len(set(e["fact"].lower().split()) & set(dec["fact"].lower().split())))
                e["decision"], e["result"] = outcome, "hit" if e["predicted"] == outcome["cls"] else "miss"
                print(f"  scored {e['title']}: predicted {e['predicted']}, decided {outcome['cls']}", flush=True)
            else:
                inc = {k: dec[k] for k in ("cars", "driver", "session", "session_class", "fact", "infringement", "offence", "turn")}
                pred = prediction(eng, inc)
                ex["entries"].append({"key": d["href"], "kind": "blind", "title": d["title"], "fia_published": d["published"],
                                      "url": BASE + d["href"], "predicted_at": now(), **inc, **pred, "decision": outcome,
                                      "result": "hit" if pred["predicted"] == outcome["cls"] else "miss"})
        changed = True
    if changed:
        ex["updated"] = now()
        EXAM.write_text(json.dumps(ex, indent=1))
    return changed


def push(msg: str) -> None:
    rel = EXAM.relative_to(REPO)
    subprocess.run(["git", "-C", str(REPO), "add", str(rel)], check=True)
    if subprocess.run(["git", "-C", str(REPO), "diff", "--cached", "--quiet"], check=False).returncode:
        subprocess.run(["git", "-C", str(REPO), "commit", "-q", "-m", msg], check=True)
        subprocess.run(["git", "-C", str(REPO), "push", "-q"], check=False)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["poll", "once"])
    ap.add_argument("--event", default="Abu Dhabi Grand Prix")
    ap.add_argument("--season", type=int, default=2026)
    ap.add_argument("--every", type=int, default=180)
    ap.add_argument("--push", action="store_true")
    ap.add_argument("--out", help="write somewhere else (dry runs on past events)")
    a = ap.parse_args()
    global EXAM
    if a.out:
        EXAM = __import__("pathlib").Path(a.out)
    params = json.loads((REPO / "reports" / "params.json").read_text())
    rows = [r for r in load() if not (r["season"] == a.season and r["event"] == a.event)]  # the exam event never trains
    eng = Engine(**params).fit(rows)
    print(f"engine trained on {len(rows)} decisions; polling {a.event} {a.season}", flush=True)
    while True:
        try:
            if poll_once(eng, a.event, a.season) and a.push:
                push(f"Live exam update {now()}")
        except Exception as e:  # noqa: BLE001 - a bad poll must not end the weekend's watch
            print(f"  poll failed: {e}", file=sys.stderr, flush=True)
        if a.cmd == "once":
            break
        time.sleep(a.every)


if __name__ == "__main__":
    main()
