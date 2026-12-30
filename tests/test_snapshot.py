import json
from datetime import date

import pytest
import requests

from mensa_bot import holidays
from mensa_bot.snapshot import main, prepare_menu_snapshot
from mensa_bot.source import (
    FetchedMenuPage,
    MenuFetchError,
    MenuStructureError,
    PublishedWeekMismatch,
)


def _fetcher(html: str):
    def fetch(url: str, *, timeout_seconds: float) -> FetchedMenuPage:
        assert url == "https://menu.example/menu"
        assert timeout_seconds == 12
        return FetchedMenuPage(html, "Fri, 02 Oct 2026 08:00:00 GMT")

    return fetch


def _following_week(html: str) -> str:
    return html.replace("07-11.09.2026", "14-18.09.2026").replace(
        "SETTIMANA 37", "SETTIMANA 38"
    )


@pytest.fixture
def old_menu(fixture_html):
    return fixture_html.replace("07-11.09.2026", "21-25.12.2026").replace(
        "SETTIMANA 37", "SETTIMANA 52"
    )


@pytest.fixture
def current_menu(fixture_html):
    return fixture_html.replace("07-11.09.2026", "28.12.2026-01.01.2027").replace(
        "SETTIMANA 37", "SETTIMANA 53"
    )


def _prepare(target, path, html):
    return prepare_menu_snapshot(
        target,
        path,
        source_url="https://menu.example/menu",
        timeout_seconds=12,
        fetcher=_fetcher(html),
    )


@pytest.mark.parametrize("target", [date(2026, 12, 28), date(2026, 12, 29), date(2027, 1, 1)])
def test_expired_menu_skips_only_during_closure(old_menu, tmp_path, target, capsys, calendars):
    path = tmp_path / "menu.html"
    result = _prepare(target, path, old_menu)
    assert result is None
    assert not path.exists()
    assert "reason=holiday_stale_menu" in capsys.readouterr().out


def test_expired_cache_is_never_republished_or_replaced_with_stale_data(
    old_menu, fixture_html, tmp_path, calendars
):
    path = tmp_path / "menu.html"
    path.write_text(fixture_html, encoding="utf-8")
    assert _prepare(date(2026, 12, 29), path, old_menu) is None
    assert path.read_text(encoding="utf-8") == fixture_html


def test_holiday_fetch_errors_still_fail(tmp_path):
    def unavailable(*args, **kwargs):
        raise MenuFetchError("offline")

    with pytest.raises(MenuFetchError, match="offline"):
        prepare_menu_snapshot(
            date(2026, 12, 29), tmp_path / "menu.html", fetcher=unavailable, retries=1
        )


@pytest.mark.parametrize("target", [date(2026, 12, 23), date(2027, 1, 4), date(2027, 12, 28)])
def test_stale_menus_still_fail_outside_confirmed_dates(fixture_html, tmp_path, target, calendars):
    with pytest.raises(PublishedWeekMismatch):
        _prepare(target, tmp_path / "menu.html", fixture_html)


@pytest.mark.parametrize("source", ["live", "cache", "skip"])
def test_holiday_workflow_output(monkeypatch, tmp_path, old_menu, current_menu, source, calendars):
    path = tmp_path / "menu.html"
    output = tmp_path / "output"
    if source == "cache":
        path.write_text(current_menu, encoding="utf-8")
    if source != "skip":
        calendars.clear()  # Any unnecessary calendar request will raise KeyError.
    html = current_menu if source == "live" else old_menu
    monkeypatch.setenv("DELIVERY_DATE", "2026-12-29")
    monkeypatch.setenv("MENU_SNAPSHOT_PATH", str(path))
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    monkeypatch.setattr(
        "mensa_bot.snapshot._fetch_with_retry", lambda *args, **kwargs: FetchedMenuPage(html, None)
    )
    assert main() == 0
    if source == "skip":
        assert output.read_text() == "ready=false\n"
        assert not path.exists()
    else:
        assert output.read_text() == "ready=true\n"
        assert path.read_text() == current_menu


def test_holiday_does_not_mask_future_or_broken_menus(old_menu, tmp_path, calendars):
    path = tmp_path / "menu.html"
    target = date(2026, 12, 29)
    future = old_menu.replace("21-25.12.2026", "04-08.01.2027").replace(
        "SETTIMANA 52", "SETTIMANA 1"
    )
    with pytest.raises(PublishedWeekMismatch):
        _prepare(target, path, future)
    with pytest.raises(MenuStructureError):
        _prepare(target, path, "broken")
    path.write_text("broken", encoding="utf-8")
    with pytest.raises(PublishedWeekMismatch, match="No valid cached menu"):
        _prepare(target, path, old_menu)


def test_unrecognized_calendars_keep_failure_alert(old_menu, tmp_path, calendars):
    for url in calendars:
        calendars[url] = "<p>No calendar</p>"
    with pytest.raises(PublishedWeekMismatch):
        _prepare(date(2026, 12, 29), tmp_path / "menu.html", old_menu)


def test_github_403_uses_only_saved_holidays(old_menu, current_menu, tmp_path, monkeypatch, capsys):
    def forbidden(url):
        raise requests.HTTPError(f"403 Forbidden for {url}")

    monkeypatch.setattr(holidays, "_fetch_calendar", forbidden)
    monkeypatch.setattr(holidays, "BACKUP", tmp_path / "dates.json")
    holidays.BACKUP.write_text(json.dumps({
        holidays.ACADEMY_URL: ["2026-12-30", "2026-12-31"],
        holidays.USI_URL: ["2027-01-01", "2027-01-06"],
    }))
    path = tmp_path / "menu.html"
    for target in (date(2026, 12, 30), date(2026, 12, 31), date(2027, 1, 6)):
        assert _prepare(target, path, old_menu) is None
        assert "origin=backup" in capsys.readouterr().out
        assert not path.exists()
    with pytest.raises(PublishedWeekMismatch):
        _prepare(date(2027, 1, 4), path, old_menu)
    assert _prepare(date(2026, 12, 30), path, current_menu).source == "live"
    assert _prepare(date(2026, 12, 30), path, old_menu).source == "cache"


def test_saves_a_valid_live_week(fixture_html: str, tmp_path) -> None:
    snapshot = tmp_path / "menu-cache" / "current-week.html"

    outcome = prepare_menu_snapshot(
        date(2026, 9, 11),
        snapshot,
        source_url="https://menu.example/menu",
        timeout_seconds=12,
        fetcher=_fetcher(fixture_html),
    )

    assert outcome.source == "live"
    assert outcome.menu.week_number == 37
    assert snapshot.read_text(encoding="utf-8") == fixture_html


def test_uses_cached_current_week_when_live_page_rolls_forward(
    fixture_html: str, tmp_path
) -> None:
    snapshot = tmp_path / "current-week.html"
    snapshot.write_text(fixture_html, encoding="utf-8")

    outcome = prepare_menu_snapshot(
        date(2026, 9, 11),
        snapshot,
        source_url="https://menu.example/menu",
        timeout_seconds=12,
        fetcher=_fetcher(_following_week(fixture_html)),
    )

    assert outcome.source == "cache"
    assert outcome.menu.week_number == 37
    assert snapshot.read_text(encoding="utf-8") == fixture_html


def test_rejects_a_future_live_week_without_a_valid_cache(
    fixture_html: str, tmp_path
) -> None:
    with pytest.raises(PublishedWeekMismatch, match="No valid cached menu"):
        prepare_menu_snapshot(
            date(2026, 9, 11),
            tmp_path / "missing.html",
            source_url="https://menu.example/menu",
            timeout_seconds=12,
            fetcher=_fetcher(_following_week(fixture_html)),
        )


def test_rejects_an_invalid_cached_snapshot(fixture_html: str, tmp_path) -> None:
    snapshot = tmp_path / "current-week.html"
    snapshot.write_text("not a menu", encoding="utf-8")

    with pytest.raises(PublishedWeekMismatch, match="No valid cached menu"):
        prepare_menu_snapshot(
            date(2026, 9, 11),
            snapshot,
            source_url="https://menu.example/menu",
            timeout_seconds=12,
            fetcher=_fetcher(_following_week(fixture_html)),
        )


def test_retries_a_transient_fetch_failure(fixture_html: str, tmp_path) -> None:
    attempts = 0
    delays: list[float] = []

    def fetch(url: str, *, timeout_seconds: float) -> FetchedMenuPage:
        nonlocal attempts
        attempts += 1
        if attempts == 1:
            raise MenuFetchError("temporary failure")
        return FetchedMenuPage(fixture_html, None)

    outcome = prepare_menu_snapshot(
        date(2026, 9, 11),
        tmp_path / "current-week.html",
        source_url="https://menu.example/menu",
        timeout_seconds=12,
        retries=2,
        backoff_seconds=2,
        fetcher=fetch,
        sleep=delays.append,
    )

    assert outcome.source == "live"
    assert attempts == 2
    assert delays == [2]
