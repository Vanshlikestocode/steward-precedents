"""Decision PDF -> structured incident.

The stewards' documents are templated (No / Driver, Competitor, Time, Session, Fact, Infringement, Decision,
Reason), so fields are cut with rules. Penalty classes come from the Decision field by rule. The offence class
is labelled by rules and, offline, by a local Ollama model (llm.py); disagreements are reported.

  python -m stewards.parse            # data/pdf/** -> data/incidents.jsonl
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from .fetch import DATA, load_index, pdf_path

LABELS = ["No / Driver", "Driver", "Competitor", "Time", "Session", "Fact", "Offence", "Infringement", "Decision", "Reason"]
_LABEL_RE = re.compile(r"^\s*(No\s*/\s*Driver|Driver|Competitor|Time|Session|Fact|Offence|Infringement|Decision|Reason)\b[ \t:]*",
                       re.MULTILINE)
_BOILER = re.compile(r"Competitors\s+are\s+reminded|Decisions\s+of\s+the\s+Stewards\s+are\s+taken|The\s+Stewards\s*$")

PENALTIES = ["dsq", "drive_through", "grid", "time_10s", "time_5s", "time_other", "lap_deleted", "reprimand", "warning",
             "fine", "nfa", "other"]
PENALTY_NAMES = {"dsq": "Disqualification", "drive_through": "Drive-through / stop-go", "grid": "Grid penalty",
                 "time_10s": "10 s time penalty", "time_5s": "5 s time penalty", "time_other": "Other time penalty",
                 "lap_deleted": "Lap time deleted", "reprimand": "Reprimand", "warning": "Warning", "fine": "Fine only",
                 "nfa": "No further action", "other": "Other"}

OFFENCES = ["collision", "forcing_off", "track_limits_advantage", "track_limits_repeated", "impeding", "unsafe_release",
            "pit_lane_speeding", "pit_entry_exit", "yellow_flag", "red_flag", "safety_car_vsc", "blue_flags", "start_procedure",
            "erratic_driving", "power_unit", "technical", "procedural", "other_driving"]
OFFENCE_NAMES = {"collision": "Causing a collision", "forcing_off": "Forcing another car off", "track_limits_advantage":
                 "Leaving the track, gaining an advantage", "track_limits_repeated": "Repeated track limits",
                 "impeding": "Impeding", "unsafe_release": "Unsafe release", "pit_lane_speeding": "Pit lane speeding",
                 "pit_entry_exit": "Pit entry / exit line", "yellow_flag": "Yellow flags", "red_flag": "Red flag",
                 "safety_car_vsc": "Safety car / VSC", "blue_flags": "Blue flags", "start_procedure": "Start procedure",
                 "erratic_driving": "Erratic driving / change of direction", "power_unit": "Power unit components",
                 "technical": "Technical", "procedural": "Procedural", "other_driving": "Other driving"}
# Judgement calls by the stewards (the headline scorecard). Speeding, PU elements etc. follow fixed tariffs.
ON_TRACK = {"collision", "forcing_off", "track_limits_advantage", "track_limits_repeated", "impeding", "unsafe_release",
            "yellow_flag", "red_flag", "safety_car_vsc", "blue_flags", "start_procedure", "erratic_driving", "other_driving",
            "pit_entry_exit"}


def fields(text: str) -> dict[str, str]:
    """Split a decision's text at its field labels. The first occurrence of each label wins."""
    out: dict[str, str] = {}
    ms = list(_LABEL_RE.finditer(text))
    for i, m in enumerate(ms):
        key = re.sub(r"\s+", " ", m.group(1)).replace("No / Driver", "Driver")
        end = ms[i + 1].start() if i + 1 < len(ms) else len(text)
        val = text[m.end():end]
        val = re.sub(r"\s+", " ", val).strip()
        b = _BOILER.search(val)
        if b:
            val = val[: b.start()].strip()
        if key not in out and val:
            out[key] = val
    if "Offence" in out and "Infringement" not in out:
        out["Infringement"] = out.pop("Offence")
    return out


def penalty_class(decision: str) -> str:
    d = decision.lower()
    rules = [
        ("dsq", r"disqualif"),
        ("drive_through", r"drive[\s-]*through|stop[\s/-]*(and[\s-]*)?go|penalty lap"),
        ("grid", (r"grid (place|position|penalt)|back of the (starting )?grid|start(ing)? from the pit ?lane|pit lane start|"
                 r"\d+\s*places?\b|start the (race|sprint)\w* from the pit ?lane")),
        ("time", r"(\d+)[\s-]*sec(ond)?s?\b[^.]{0,30}(time )?penalty|time penalty of (\d+)"),
        ("lap_deleted", r"lap times?\b.{0,80}\b(deleted|cancell?ed|disallowed)|delet\w+ (of )?(the )?lap|cancell?ation of (the )?lap"),
        ("reprimand", r"reprimand"),
        ("warning", r"warning|black and white flag"),
        ("fine", r"fine|€|eur\b|euro"),
        ("nfa", r"no further action|no action|no penalty|not to (impose|take)|take no"),
    ]
    for cls, pat in rules:
        m = re.search(pat, d)
        if not m:
            continue
        if cls == "time":
            secs = next((int(g) for g in m.groups() if g and g.isdigit()), 0)
            return {5: "time_5s", 10: "time_10s"}.get(secs, "time_other")
        return cls
    return "other"


def penalty_points(decision: str) -> int:
    m = re.search(r"(\d+)\s*(penalty )?points?\b", decision.lower())
    return int(m.group(1)) if m and "penalty point" in decision.lower() else 0


def fine_eur(decision: str) -> int:
    m = re.search(r"(?:€|eur(?:os)?)\s*([\d][\d,.\s]*\d)|([\d][\d,.]*\d)\s*(?:€|eur)", decision.lower())
    if not m:
        return 0
    return int(re.sub(r"[^\d]", "", m.group(1) or m.group(2)))


OFFENCE_RULES = [
    ("pit_lane_speeding", r"pit ?lane speed|speeding in the pit|exceed\w* the pit ?lane speed|km/h"),
    ("unsafe_release", r"unsafe(ly)? release|released in an unsafe|released .* unsafe|released .*into the path"),
    ("impeding", r"imped"),
    ("forcing_off", r"forc\w+ (car \d+ |another (car|driver) )?off|off the track (car|another)"),
    ("collision", r"collision|collided|collison|contact (occurred|between|with)|caus\w+ an? (contact|crash)|hit car"),
    ("track_limits_repeated", (r"track limits .*(\d+|multiple|several|repeated|times)|(\d+|multiple|several|repeated)\w* .*track limits|"
                              r"leaving the track .*(multiple|times)")),
    ("track_limits_advantage", r"did not use the track|left the track|leaving the track|lasting advantage|gain\w* an advantage|track limits|off track"),
    ("yellow_flag", r"yellow"),
    ("red_flag", r"red flag"),
    ("safety_car_vsc", r"safety car|saftey car|\bvsc\b|\bsc\b|delta time|virtual"),
    ("blue_flags", r"blue flag"),
    ("start_procedure", (r"false start|jump\w* start|start procedure|grid (box|slot|position)|formation lap|incorrect.*grid|"
                        r"start(ing)? position|aborted start|prior to the start signal|practice start|before the start signal")),
    ("erratic_driving", (r"change of direction|erratic|moving under braking|weav|unnecessarily slow|dangerous|"
                        r"potentially dangerous|unsafe (driving|manner)|crowding|braking|reduced speed|driving slowly")),
    ("pit_entry_exit", r"light at the end of the pit ?lane|pit (entry|exit)|pit ?lane (entry|exit)|crossing the (white )?line|bollard"),
    ("power_unit", (r"power unit|\bpu\b|energy store|control electronics|\bice\b|mgu|turbo|exhaust|gearbox|"
                   r"element|components?")),
    ("technical", (r"technical regulations|parc ferm|fuel|plank|skid|weight|tyre|bodywork|wing|floor|scrutineer|technical delegate|"
                  r"legality|dimension")),
]


def offence_rule(fact: str, infringement: str) -> str:
    t = f"{fact} {infringement}".lower()
    for cls, pat in OFFENCE_RULES:
        if re.search(pat, t):
            return cls
    return "other_driving" if re.search(r"driv|overtak|track|car \d+", fact.lower()) else "procedural"


def turn_of(*texts: str) -> int | None:
    for t in texts:
        m = re.search(r"\b(?:T|Turns?\s*)(\d{1,2})\b", t or "")
        if m and 0 < int(m.group(1)) < 30:
            return int(m.group(1))
    return None


def cars_in(text: str) -> list[int]:
    return sorted({int(n) for n in re.findall(r"\bcars? (?:no\.?\s*)?(\d{1,2})\b", text, re.IGNORECASE)})


def session_class(s: str) -> str:
    s = (s or "").lower()
    for k, pat in [("sprint_quali", r"sprint (qualifying|shootout)"), ("sprint", r"sprint"), ("qualifying", r"qualif"),
                   ("race", r"race|grand prix|formation|start|lap \d"), ("practice", r"practice|fp\d|p\d\b")]:
        if re.search(pat, s):
            return k
    return "other"


def parse_text(text: str, meta: dict) -> dict | None:
    f = fields(text)
    if "Fact" not in f or "Decision" not in f:
        return None
    driver = f.get("Driver", "")
    own = [int(n) for n in re.findall(r"(?:^|,|and|/)\s*(\d{1,2})\s*[-–]", driver)] or cars_in(meta.get("name", "").replace("_", " "))
    head = re.search(r"Document\s+(\d+)", text)
    date = re.search(r"Date\s+(\d{1,2}\s+\w+\s+\d{4})", text)
    issued = re.search(r"\nTime\s+(\d{1,2}[:.]\d{2})", text)
    return {
        "id": f"{meta['season']}-{re.sub(r'[^a-z0-9]+', '-', meta['event'].lower()).strip('-')}-{head.group(1) if head else meta['name'][:40]}",
        "season": meta["season"], "event": meta["event"], "doc": int(head.group(1)) if head else None,
        "date": date.group(1) if date else None, "issued": issued.group(1) if issued else None, "published": meta.get("published"),
        "title": meta.get("title"), "url": "https://www.fia.com" + meta["href"],
        "driver": driver, "cars": own, "competitor": f.get("Competitor", ""), "session": f.get("Session", ""),
        "session_class": session_class(f.get("Session", "")), "time": f.get("Time", ""),
        "fact": f["Fact"], "infringement": f.get("Infringement", ""), "decision": f["Decision"], "reason": f.get("Reason", ""),
        "articles": sorted(set(re.findall(r"Article\s+([\d.]+[a-z]?(?:\)?\s*[a-z]\))?)", f.get("Infringement", "")))),
        "penalty": penalty_class(f["Decision"]), "points": penalty_points(f["Decision"]), "fine_eur": fine_eur(f["Decision"]),
        "offence_rule": offence_rule(f["Fact"], f.get("Infringement", "")),
        "turn": turn_of(f["Fact"], f.get("Reason", "")),
        "other_cars": [c for c in cars_in(f["Fact"] + " " + f.get("Reason", "")) if c not in own],
    }


def pdf_text(path: Path) -> str:
    import pypdf

    return "\n".join(p.extract_text() or "" for p in pypdf.PdfReader(path).pages)


def main() -> None:
    rows, failed = [], []
    index = [r for r in load_index() if r["decision"]]
    for i, meta in enumerate(index):
        p = pdf_path(meta)
        if not p.exists():
            continue
        try:
            inc = parse_text(pdf_text(p), meta)
        except Exception as e:  # noqa: BLE001 - a corrupt PDF must not stop the corpus build
            print(f"  error {p.name}: {e}", file=sys.stderr)
            inc = None
        (rows.append(inc) if inc else failed.append(meta["name"]))
        if i % 200 == 0:
            print(f"  {i}/{len(index)}", flush=True)
    # corrected / re-issued documents: keep the latest document per (event, car, fact)
    best: dict[tuple, dict] = {}
    for r in rows:
        k = (r["season"], r["event"], tuple(r["cars"]), r["fact"][:80].lower())
        if k not in best or (r["doc"] or 0) > (best[k]["doc"] or 0):
            best[k] = r
    out = sorted(best.values(), key=lambda r: (r["season"], r["event"], r["doc"] or 0))
    with open(DATA / "incidents.jsonl", "w") as fh:
        for r in out:
            fh.write(json.dumps(r) + "\n")
    (DATA / "parse_failed.json").write_text(json.dumps(failed, indent=1))
    print(f"{len(out)} incidents ({len(rows) - len(out)} duplicates dropped), {len(failed)} documents without Fact/Decision fields")


if __name__ == "__main__":
    main()
