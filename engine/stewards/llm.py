"""Offline labelling with a local Ollama model: offence class and circumstances for each incident.

Only the pre-decision text (session, Fact, Infringement) is shown for the offence; circumstances may also read the
Reason, since they are used for display and the consistency view, never as a prediction input.

  python -m stewards.llm [--model llama3.2]     # data/incidents.jsonl -> data/labels.jsonl (resumable)
  python -m stewards.llm merge                  # incidents + labels -> data/corpus.jsonl
"""

from __future__ import annotations

import argparse
import json

import requests

from .fetch import DATA
from .parse import OFFENCE_NAMES, OFFENCES

CIRCUMSTANCES = ["lap_one", "overtaking_attempt", "defending", "wet_conditions", "under_safety_car_or_vsc", "in_pit_lane",
                 "on_a_flying_lap", "slow_car_on_track", "rejoining_track", "contact_made", "other_car_retired_or_damaged",
                 "position_gained", "position_given_back", "mechanical_problem", "team_error"]

PROMPT = """You label Formula One stewards' decisions. Reply with JSON only.

Session: {session}
Fact: {fact}
Infringement: {infringement}
Stewards' reasoning (for circumstances only): {reason}

Return {{"offence": one of [{offences}], "circumstances": list chosen only from [{circ}]}}.
Offence meanings: {meanings}.
Choose circumstances only when the text states them."""


def label(inc: dict, model: str) -> dict:
    prompt = PROMPT.format(session=inc["session"], fact=inc["fact"], infringement=inc["infringement"], reason=inc["reason"][:900],
                           offences=", ".join(OFFENCES), circ=", ".join(CIRCUMSTANCES),
                           meanings="; ".join(f"{k} = {v}" for k, v in OFFENCE_NAMES.items()))
    r = requests.post("http://localhost:11434/api/generate", timeout=180, json={
        "model": model, "prompt": prompt, "format": "json", "stream": False, "options": {"temperature": 0, "num_predict": 120}})
    r.raise_for_status()
    try:
        out = json.loads(r.json()["response"])
    except json.JSONDecodeError:
        out = {}
    off = out.get("offence") if out.get("offence") in OFFENCES else None
    circ = [c for c in out.get("circumstances") or [] if c in CIRCUMSTANCES]
    return {"id": inc["id"], "offence_llm": off, "circumstances": sorted(set(circ))}


GENERIC = {"other_driving", "procedural"}


def merge() -> None:
    """incidents + labels -> corpus.jsonl. The rule label wins when it is specific (it reads the cited article and fixed
    phrases); the local model decides when the rules fall through to a generic bucket."""
    labels = {json.loads(line)["id"]: json.loads(line) for line in (DATA / "labels.jsonl").open()} if (DATA / "labels.jsonl").exists() else {}
    n = used = 0
    with (DATA / "corpus.jsonl").open("w") as fh:
        for line in (DATA / "incidents.jsonl").open():
            inc = json.loads(line)
            lab = labels.get(inc["id"], {})
            off = inc["offence_rule"]
            if off in GENERIC and lab.get("offence_llm") and lab["offence_llm"] not in GENERIC:
                off, used = lab["offence_llm"], used + 1
            fh.write(json.dumps({**inc, "offence": off, "offence_llm": lab.get("offence_llm"),
                                 "circumstances": lab.get("circumstances", [])}) + "\n")
            n += 1
    print(f"corpus: {n} incidents, {len(labels)} model-labelled, model label used for {used}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="label", choices=["label", "merge"])
    ap.add_argument("--model", default="llama3.2")
    ap.add_argument("--all", action="store_true", help="label every incident, not only those the rules leave generic")
    a = ap.parse_args()
    if a.cmd == "merge":
        return merge()
    out = DATA / "labels.jsonl"
    done = {json.loads(line)["id"] for line in out.open()} if out.exists() else set()
    incs = [json.loads(line) for line in (DATA / "incidents.jsonl").open()]
    if not a.all:  # shortcut: ~35 s per call on this shared machine, so the model only decides what the rules cannot
        incs = [i for i in incs if i["offence_rule"] in GENERIC]
    with out.open("a") as fh:
        for i, inc in enumerate(incs):
            if inc["id"] in done:
                continue
            fh.write(json.dumps({**label(inc, a.model), "model": a.model}) + "\n")
            fh.flush()
            if i % 20 == 0:
                print(f"  {i}/{len(incs)}", flush=True)
    labels = {json.loads(line)["id"]: json.loads(line) for line in out.open()}
    agree = sum(labels[i["id"]]["offence_llm"] == i["offence_rule"] for i in incs if i["id"] in labels)
    print(f"{len(labels)} labelled; rule and model agree on offence for {agree / max(1, len(labels)):.0%}")


if __name__ == "__main__":
    main()
