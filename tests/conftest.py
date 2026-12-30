from pathlib import Path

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
def calendars(monkeypatch, tmp_path):
    monkeypatch.setattr(holidays, "BACKUP", tmp_path / "office_closures.json")
    pages = {
        holidays.USI_URL: """
            <ul><li><strong>Holidays (no courses)*</strong></li></ul>
            <p>04 January 2027: Teaching break</p>
            <ul><li><strong>USI offices closed*</strong></li></ul>
            <p>25 December 2026: Christmas</p>
            <p>01 January 2027: New Year<br>06 January 2027: Epiphany</p>
            <ul><li><strong>USI offices closed*</strong><br>
            25May 2028: Ascension Day</li></ul>
        """,
        holidays.ACADEMY_URL: """
            <table>
            <tr><td>Courses</td><td></td><td>18 December</td><td>2026</td></tr>
            <tr><td>Administtative office closure</td><td>&nbsp;</td>
            <td>8 December<br>28&nbsp;– 31 December</td><td>2026</td></tr>
            <tr><td></td><td></td><td>1 January<br>19 March</td><td>2027</td></tr>
            <tr><td>Exams</td><td></td><td>4 January</td><td>2027</td></tr>
            </table>
        """,
    }
    monkeypatch.setattr(holidays, "_fetch_calendar", pages.__getitem__)
    return pages
