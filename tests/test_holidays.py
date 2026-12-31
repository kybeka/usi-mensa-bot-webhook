from datetime import date

import pytest
import requests

from mensa_bot import holidays


def test_only_explicit_dates_match(calendars):
    assert holidays.is_office_closure(date(2026, 12, 30))
    calendars.assert_called_once_with(holidays.CALENDAR_URL, timeout=10)
    assert not holidays.is_office_closure(date(2027, 12, 30))


@pytest.mark.parametrize("bad", [None, [], {}, ["2026-12-30", "bad"], [None]])
def test_invalid_calendar_cannot_authorize_skip(calendars, bad):
    calendars.return_value.json.return_value = bad
    assert not holidays.is_office_closure(date(2026, 12, 30))


def test_calendar_error_cannot_authorize_skip(calendars):
    calendars.return_value.raise_for_status.side_effect = requests.HTTPError("503")
    assert not holidays.is_office_closure(date(2026, 12, 30))
