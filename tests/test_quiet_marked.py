from datetime import datetime

from quire.application.inputs import EventInput
from quire.application.services.quiet import QuietSettings, marked_quiet, with_quiet_mark


def test_the_quiet_mark_is_a_word_in_title_or_details():
    assert marked_quiet("Exam #quiet", "")
    assert marked_quiet("Exam", "room 4\n#Quiet")
    assert not marked_quiet("Exam", "#quietly")
    assert with_quiet_mark("room 4", True) == "room 4\n#quiet"
    assert with_quiet_mark("room 4\n#quiet", False) == "room 4"
    assert with_quiet_mark("", True) == "#quiet"


def test_only_marked_events_silence(services, clock):
    day = clock.today()
    services.planner.save_event(None, EventInput(day, 10 * 60, 11 * 60, "Gym"))
    services.planner.save_event(None, EventInput(day, 14 * 60, 15 * 60, "Exam", details=with_quiet_mark("", True)))
    now = datetime.combine(day, datetime.min.time())
    all_events = QuietSettings(enabled=True, classes=False, events=True)
    assert len(services.quiet.periods(now, all_events)) == 2
    marked = QuietSettings(enabled=True, classes=False, events=True, marked_only=True)
    [(start, _end)] = services.quiet.periods(now, marked)
    assert start.hour == 14
    no_events = QuietSettings(enabled=True, classes=False, events=False)
    assert len(services.quiet.periods(now, no_events)) == 1  # marked: always
