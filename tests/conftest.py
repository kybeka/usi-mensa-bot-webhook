from pathlib import Path
from unittest.mock import Mock

import pytest

from mensa_bot import holidays
from mensa_bot.models import WeeklyMenu
from mensa_bot.source import parse_weekly_menu


@pytest.fixture
def fixture_html() -> str:
    path = Path(__file__).parent / "fixtures" / "usi_supsi_week.html"
    return path.read_text(encoding="utf-8")


@pytest.fixture
def weekly_menu(fixture_html: str) -> WeeklyMenu:
    return parse_weekly_menu(fixture_html)


@pytest.fixture
def calendars(monkeypatch):
    response = Mock()
    response.json.return_value = ["2026-12-28", "2026-12-29", "2026-12-30", "2027-01-01", "2027-01-06"]
    fetch = Mock(return_value=response)
    monkeypatch.setattr(holidays.requests, "get", fetch)
    return fetch
