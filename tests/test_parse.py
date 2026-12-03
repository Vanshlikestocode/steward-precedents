from pathlib import Path

import pytest
from stewards.fetch import is_decision
from stewards.parse import fields, offence_rule, parse_text, penalty_class, penalty_points, session_class, turn_of

FIX = Path(__file__).parent / "fixtures"
META = {"season": 2025, "event": "Abu Dhabi Grand Prix", "name": "x.pdf", "href": "/system/files/decision-document/x.pdf"}


def test_fields_and_incident_from_real_document():
    inc = parse_text((FIX / "nfa_car4.txt").read_text(), META)
    assert inc["cars"] == [4] and inc["session_class"] == "race" and inc["penalty"] == "nfa"
    assert inc["fact"].startswith("Car 4 left the track on the straight between T5 and T6")
    assert inc["articles"] == ["33.3"] and inc["offence_rule"] == "track_limits_advantage"
    assert inc["turn"] == 5 and inc["other_cars"] == [22] and inc["doc"] == 48
    assert "Competitors are reminded" not in inc["reason"]


def test_speeding_document():
    inc = parse_text((FIX / "speeding_car23.txt").read_text(), META)
    assert (inc["penalty"], inc["offence_rule"], inc["cars"]) == ("time_5s", "pit_lane_speeding", [23])


@pytest.mark.parametrize("text,cls", [
    ("5 second time penalty.", "time_5s"), ("10 Second Time Penalty and 2 penalty points", "time_10s"),
    ("Drive through penalty", "drive_through"), ("10 second stop and go penalty", "drive_through"),
    ("Drop of 5 grid positions for the next race", "grid"), ("Required to start from the pit lane", "grid"),
    ("Reprimand (driving infringement)", "reprimand"), ("Warning", "warning"), ("Fine of €5,000", "fine"),
    ("No further action.", "nfa"), ("Disqualified from the qualifying session", "dsq"),
    ("Deletion of lap time 1:23.456 set on lap 7", "lap_deleted"), ("20 second time penalty", "time_other"),
    ("Required to start the Race from the pit lane.", "grid"), ("1 Penalty Lap.", "drive_through"),
    ("The lap time of 1.30.988 of Car 23 recorded in SQ1 is hereby deleted.", "lap_deleted"),
])
def test_penalty_classes(text, cls):
    assert penalty_class(text) == cls


def test_points_turns_sessions():
    assert penalty_points("5 second time penalty and 2 penalty points (total of 7 in the 12-month period)") == 2
    assert penalty_points("Reprimand") == 0
    assert turn_of("Collision with Car 16 at Turn 1") == 1 and turn_of("no corner") is None
    assert session_class("Sprint Qualifying") == "sprint_quali" and session_class("Qualifying") == "qualifying"
    assert session_class("Practice 2") == "practice"


def test_offence_rules():
    assert offence_rule("Causing a collision with Car 16 at Turn 1", "Article 2 d) of Appendix L") == "collision"
    assert offence_rule("Unnecessarily impeding Car 44 at Turn 9", "") == "impeding"
    assert offence_rule("Unsafe release in the pit lane", "") == "unsafe_release"
    assert offence_rule("Leaving the track and gaining an advantage at Turn 4", "33.3") == "track_limits_advantage"
    assert offence_rule("More than one change of direction", "") == "erratic_driving"
    assert offence_rule("Car 14 was released from the garage into the path of Car 43", "") == "unsafe_release"
    assert offence_rule("The F1 cars below did not use the track at turn 10", "") == "track_limits_advantage"
    assert offence_rule("Car 31 left the pit lane when the light at the end of the pit lane was red.", "") == "pit_entry_exit"


def test_fields_ignore_missing_labels():
    assert fields("Fact Something\nDecision Warning\n") == {"Fact": "Something", "Decision": "Warning"}


def test_decision_filter_both_name_styles():
    assert is_decision("2019 Spanish Grand Prix - Decision - Car 18 (T2 Incident).pdf")
    assert not is_decision("2019 Spanish Grand Prix - Final Race Classification.pdf")
    assert not is_decision("2025_abu_dhabi_grand_prix_-_summons_-_car_4.pdf")
