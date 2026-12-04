"""Everything the browser needs to run the same engine: TF-IDF vocabulary, logistic weights, offence baselines and the
case corpus with its sparse vectors. The browser port (web/src/lib/engine.ts) is checked against Python by a parity
test (tests/test_export.py writes the expected answers to web/src/lib/parity.json).
"""

from __future__ import annotations

import json

import numpy as np

from .circuits import circuit_for
from .fetch import load_index, pdf_path
from .model import CLASS_NAMES, CLASSES, SESSION_WORDS, WEB, Engine, text_of
from .parse import OFFENCE_NAMES, ON_TRACK


def case_card(r: dict) -> dict:
    c = circuit_for(r["season"], r["event"])
    return {"id": r["id"], "season": r["season"], "event": r["event"], "doc": r["doc"], "session": r["session"],
            "sc": r["session_class"], "driver": r["driver"], "competitor": r["competitor"], "fact": r["fact"],
            "infringement": r["infringement"], "decision": r["decision"], "reason": r["reason"][:700], "penalty": r["penalty"],
            "cls": next(c for c in CLASSES if c == r["cls"]), "offence": r["offence"], "points": r["points"], "turn": r["turn"],
            "circuit": c[0] if c else None, "url": r["url"], "published": r["published"], "circ": r.get("circumstances", [])}


def coverage(rows: list[dict]) -> dict:
    """Per season: decision documents the FIA lists, how many are downloaded, how many became incidents. Shown on the site."""
    out: dict = {}
    for d in load_index():
        if d["decision"]:
            c = out.setdefault(str(d["season"]), {"documents": 0, "downloaded": 0, "incidents": 0})
            c["documents"] += 1
            c["downloaded"] += pdf_path(d).exists()
    for r in rows:
        out.setdefault(str(r["season"]), {"documents": 0, "downloaded": 0, "incidents": 0})["incidents"] += 1
    return dict(sorted(out.items()))


def export(rows: list[dict], params: dict) -> dict:
    eng = Engine(**params).fit(rows)
    vocab = eng.vec.vocabulary_
    terms = [None] * len(vocab)
    for t, i in vocab.items():
        terms[i] = t
    coef = np.zeros((len(CLASSES), len(terms)))
    intercept = np.full(len(CLASSES), -30.0)  # classes never seen in training get ~0 probability
    for row, cls in enumerate(eng.lr_classes):
        coef[cls] = eng.lr.coef_[row]
        intercept[cls] = eng.lr.intercept_[row]
    X = eng.X.tocsr()
    cases = []
    for i, r in enumerate(rows):
        r = {**r, "cls": CLASSES[eng.y[i]]}
        s, e = X.indptr[i], X.indptr[i + 1]
        cases.append({**case_card(r), "v": [[int(j), round(float(x), 4)] for j, x in zip(X.indices[s:e], X.data[s:e])]})
    out = {
        "version": 1, "params": {"k": eng.k, "power": eng.power, "prior": eng.prior, "c": eng.c, "blend": eng.blend}, "classes": CLASSES, "class_names": CLASS_NAMES, "offence_names": OFFENCE_NAMES,
        "on_track": sorted(ON_TRACK), "session_words": SESSION_WORDS,
        "terms": terms, "idf": [round(float(x), 5) for x in eng.vec.idf_],
        "coef": [[round(float(x), 4) for x in row] for row in coef], "intercept": [round(float(x), 4) for x in intercept],
        "baseline": {o: [round(float(x), 5) for x in p] for o, p in eng.by_offence.items()},
        "global_prior": [round(float(x), 5) for x in eng.global_prior], "cases": cases, "coverage": coverage(rows),
    }
    WEB.mkdir(parents=True, exist_ok=True)
    (WEB / "model.json").write_text(json.dumps(out, separators=(",", ":")))
    # parity fixtures: a few held-in and free-text queries with the Python answers
    probes = [rows[0], rows[len(rows) // 2], rows[-1],
              {"session_class": "race", "fact": "Car 1 caused a collision with Car 16 at Turn 1 on lap 1", "infringement": "", "offence": "collision"},
              {"session_class": "qualifying", "fact": "Unnecessarily impeding Car 44 at Turn 9", "infringement": "", "offence": "impeding"}]
    parity = []
    for p in probes:
        pred = eng.predict(p)
        q = eng.vec.transform([text_of(p)])
        idx, sims = eng.neighbours(q)
        parity.append({"session": p["session_class"], "text": f"{p['fact']} {p['infringement']}", "offence": p["offence"], "model": [round(float(x), 5) for x in pred["model"]],
                       "neighbours": [rows[i]["id"] for i in idx[:5]], "sims": [round(float(s), 4) for s in sims[:5]]})
    (WEB.parents[1] / "src" / "lib" / "parity.json").write_text(json.dumps(parity, indent=1))
    print(f"model.json: {len(terms)} terms, {len(cases)} cases, {(WEB / 'model.json').stat().st_size / 1e6:.1f} MB")
    return out
