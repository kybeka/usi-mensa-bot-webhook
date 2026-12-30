import json
from datetime import date

import pytest
import requests

from mensa_bot import holidays, refresh_holidays


def test_usi_parses_both_layouts_and_excludes_teaching_breaks(calendars):
    assert holidays.usi_closures(calendars[holidays.USI_URL]) == {
        date(2026, 12, 25), date(2027, 1, 1), date(2027, 1, 6), date(2028, 5, 25)
    }


def test_academy_ranges_year_rows_and_section_boundaries(calendars):
    assert holidays.academy_closures(calendars[holidays.ACADEMY_URL]) == {
        date(2026, 12, 8), date(2026, 12, 28), date(2026, 12, 29),
        date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 1), date(2027, 3, 19)
    }


def test_updates_flow_from_calendar_without_repeating_by_year(calendars):
    future = date(2029, 12, 28)
    assert not holidays.is_office_closure(future)
    url = holidays.ACADEMY_URL
    calendars[url] = calendars[url].replace("2026", "2029").replace(
        "Administtative", "Administrative"
    )
    assert holidays.is_office_closure(future)
    assert not holidays.is_office_closure(date(2026, 12, 28))


@pytest.mark.parametrize("unavailable,confirmed,unknown", [
    (holidays.USI_URL, date(2026, 12, 29), date(2026, 12, 25)),
    (holidays.ACADEMY_URL, date(2026, 12, 25), date(2026, 12, 29)),
])
def test_one_calendar_can_confirm_a_closure_independently(
    calendars, monkeypatch, unavailable, confirmed, unknown
):
    def fetch(url):
        if url == unavailable:
            raise requests.Timeout("calendar offline")
        return calendars[url]

    monkeypatch.setattr(holidays, "_fetch_calendar", fetch)
    assert holidays.is_office_closure(confirmed)
    assert not holidays.is_office_closure(unknown)


def test_invalid_dates_cannot_authorize_a_skip(calendars, capsys):
    url = holidays.ACADEMY_URL
    calendars[url] = calendars[url].replace("31 December", "33 December")
    assert not holidays.is_office_closure(date(2026, 12, 29))
    assert "calendar_unavailable" in capsys.readouterr().out


def test_committed_calendar_file_is_valid():
    for url in holidays.CALENDARS:
        assert holidays.backup_dates(url)


def test_refresh_is_repeatable_and_preserves_backup_on_failure(calendars):
    today = date(2026, 12, 30)
    calendars[holidays.USI_URL] += """
        <ul><li><strong>USI offices closed*</strong><br>31 December 2026: Eve</li></ul>
    """
    assert refresh_holidays.refresh(today)
    assert not refresh_holidays.refresh(today)
    assert today in holidays.backup_dates(holidays.ACADEMY_URL)
    original = holidays.BACKUP.read_bytes()
    calendars[holidays.USI_URL] = calendars[holidays.USI_URL].replace("25May", "26May")
    calendars[holidays.ACADEMY_URL] = "<p>Access denied</p>"
    with pytest.raises(ValueError):
        refresh_holidays.refresh(today)
    assert holidays.BACKUP.read_bytes() == original


def test_live_calendar_supersedes_saved_dates(calendars):
    removed = date(2027, 1, 4)
    holidays.BACKUP.write_text(json.dumps({url: [str(removed)] for url in calendars}))
    assert not holidays.is_office_closure(removed)
    calendars[holidays.ACADEMY_URL] = ""
    assert holidays.is_office_closure(removed)


@pytest.mark.parametrize("broken", ["{", "null", "[]", '{"bad": "data"}'])
def test_broken_backup_does_not_confirm_holidays(calendars, broken):
    holidays.BACKUP.write_text(broken)
    for url in calendars:
        calendars[url] = ""
    assert not holidays.is_office_closure(date(2026, 12, 30))
