import json

from stewards import live
from stewards.model import Engine

SUMMONS = """2026 ABU DHABI GRAND PRIX
Document 30
The Stewards have received a report from the Race Director and summon the following:
No / Driver 22 - Test Driver
Competitor Team A
Time 18:40
Session Qualifying
Fact Alleged impeding of Car 44 at Turn 9
Offence Alleged breach of Appendix L Chapter IV Article 5 e) of the International Sporting Code.
"""
DECISION = SUMMONS.replace("summon the following", "determine the following").replace("Offence", "Infringement") + \
    "Decision Drop of 3 grid positions for the Race.\nReason Car 22 impeded Car 44 on a fast lap.\n"
NO_SUMMONS = """No / Driver 5 - Other Driver
Competitor Team B
Session Race
Fact Pit lane speeding 81.2 km/h
Infringement Breach of Article B1.6.1
Decision 5 second time penalty.
Reason Mandatory.
"""


def corpus() -> list[dict]:
    base = {"season": 2025, "event": "X", "infringement": "", "turn": None}
    rows = []
    for i in range(6):
        rows.append({**base, "id": f"a{i}", "session_class": "qualifying", "fact": f"Impeding Car {i} at Turn 9", "offence": "impeding", "penalty": "grid"})
        rows.append({**base, "id": f"b{i}", "session_class": "race", "fact": f"Pit lane speeding {80 + i} km/h", "offence": "pit_lane_speeding", "penalty": "time_5s"})
        rows.append({**base, "id": f"c{i}", "session_class": "race", "fact": f"Causing a collision with Car {i}", "offence": "collision", "penalty": "nfa"})
    return rows


def doc(n, name, title):
    return {"href": f"/system/files/decision-document/{name}.pdf", "name": f"{name}.pdf", "title": f"Doc {n} - {title}", "published": "05.12.26 19:00"}


def test_summons_is_predicted_then_scored_and_unsummoned_decisions_stay_apart(tmp_path, monkeypatch):
    eng = Engine(k=4, c=1.0).fit(corpus())
    texts = {"s": SUMMONS, "d": DECISION, "n": NO_SUMMONS}
    docs = [doc(30, "2026_abu_dhabi_grand_prix_-_summons_-_car_22_-_alleged_impeding", "Summons - Car 22")]
    monkeypatch.setattr(live, "EXAM", tmp_path / "exam.json")
    monkeypatch.setattr(live, "cached_html", lambda path, refresh=False: "")
    monkeypatch.setattr(live, "event_docs", lambda html: list(docs))
    monkeypatch.setattr(live, "pdf_for", lambda row, season: row["name"][0])  # marker the text lookup below resolves
    monkeypatch.setattr(live, "pdf_text", lambda p: texts[p])
    for d in docs:
        d["name"] = "s" + d["name"]

    assert live.poll_once(eng, "Abu Dhabi Grand Prix", 2026)
    ex = json.loads((tmp_path / "exam.json").read_text())
    (e,) = ex["entries"]
    assert e["kind"] == "summons" and e["decision"] is None and e["cars"] == [22] and e["session_class"] == "qualifying"
    assert e["predicted"] == "grid" and e["predicted_at"].endswith("Z")
    assert not live.poll_once(eng, "Abu Dhabi Grand Prix", 2026)  # nothing new, nothing rewritten

    docs.append(doc(41, "d2026_abu_dhabi_grand_prix_-_decision_-_car_22_-_impeding", "Decision - Car 22"))
    docs.append(doc(42, "n2026_abu_dhabi_grand_prix_-_infringement_-_car_5_-_pit_lane_speeding", "Infringement - Car 5"))
    assert live.poll_once(eng, "Abu Dhabi Grand Prix", 2026)
    ex = json.loads((tmp_path / "exam.json").read_text())
    s, b = ex["entries"]
    assert s["decision"]["cls"] == "grid" and s["result"] == "hit"
    assert b["kind"] == "blind" and b["decision"]["cls"] == "time_5s" and b["predicted"] == "time_5s"


def test_summons_title_fallback():
    t = live.title_incident("Doc 32 - Summons - Car 51 - Alleged impeding of Car 5")
    assert (t["cars"], t["offence"], t["session_class"]) == ([51], "impeding", "qualifying")
    t = live.title_incident("Doc 12 - Summons - Cars 1 and 16 - Turn 1 incident in Q2")
    assert (t["cars"], t["session_class"], t["turn"]) == ([1, 16], "qualifying", 1)
    assert live.title_incident("Doc 9 - Summons - Car 4 - Collision with Car 81")["session_class"] == "race"


def test_answered_and_paired_summons_are_not_predicted(tmp_path, monkeypatch):
    eng = Engine(k=4, c=1.0).fit(corpus())
    docs = [doc(18, "summons18", "Summons - Car 10 - Alleged impeding of Car 27"), doc(19, "summons19", "Summons - Car 27 - Alleged impeding by Car 10"),
            doc(20, "summons20", "Summons - Car 81 - Alleged impeding by Car 18"),
            doc(26, "d2026_infringement_-_car_81_-_impeding", "Infringement - Car 81 - Unnecessarily impeding of Car 18")]
    sm = SUMMONS.replace("22 - Test Driver", "10 - Test Driver")
    texts = {"summons18.pdf": sm, "summons19.pdf": sm, "summons20.pdf": sm, docs[3]["name"]: DECISION.replace("22 - Test Driver", "81 - Other")}
    monkeypatch.setattr(live, "EXAM", tmp_path / "exam.json")
    monkeypatch.setattr(live, "cached_html", lambda path, refresh=False: "")
    monkeypatch.setattr(live, "event_docs", lambda html: list(docs))
    monkeypatch.setattr(live, "pdf_for", lambda row, season: row["name"])
    monkeypatch.setattr(live, "pdf_text", lambda p: texts[p])
    live.poll_once(eng, "Abu Dhabi Grand Prix", 2026)
    ex = json.loads((tmp_path / "exam.json").read_text())
    # Doc 18 predicted; Doc 19 is the same incident; Doc 20 was answered by Doc 26 before the watcher saw it
    assert [(e["kind"], e["title"][:6]) for e in ex["entries"]] == [("summons", "Doc 18"), ("blind", "Doc 26")]
    assert ex["entries"][0]["decision"] is None
