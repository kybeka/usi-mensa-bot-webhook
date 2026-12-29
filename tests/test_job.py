from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from mensa_bot.config import DeliveryMode, Settings
from mensa_bot.job import run_job
from mensa_bot.source import PublishedWeekMismatch


class FakeTelegram:
    def __init__(self) -> None:
        self.events: list[tuple[str, object]] = []

    def send_html(self, text: str) -> int:
        message_id = len([event for event in self.events if event[0] == "send"]) + 1
        self.events.append(("send", text))
        return message_id

    def pin(self, message_id: int) -> None:
        self.events.append(("pin", message_id))


class FakeDiscord:
    def __init__(self) -> None:
        self.payloads: list[dict] = []

    def send(self, payload: dict) -> None:
        self.payloads.append(payload)


def live_settings() -> Settings:
    return Settings(
        delivery_mode=DeliveryMode.LIVE,
        telegram_bot_token="token",
        telegram_chat_id="chat",
        discord_webhook_url="https://discord.example/webhook",
    )


def test_monday_sends_weekly_then_daily_and_pins_weekly(weekly_menu) -> None:
    telegram = FakeTelegram()
    discord = FakeDiscord()

    outcome = run_job(
        live_settings(),
        now=datetime(2026, 9, 7, 10, tzinfo=ZoneInfo("Europe/Zurich")),
        menu=weekly_menu,
        telegram=telegram,
        discord=discord,
    )

    assert [event[0] for event in telegram.events] == ["send", "pin", "send"]
    assert telegram.events[1] == ("pin", 1)
    assert len(discord.payloads) == 2
    assert outcome.weekly_sent is True
    assert outcome.weekly_pinned is True
    assert outcome.daily_sent is True


def test_expired_menu_during_closure_sends_nothing(weekly_menu, calendars) -> None:
    telegram = FakeTelegram()
    discord = FakeDiscord()
    outcome = run_job(
        live_settings(),
        now=datetime(2026, 12, 28, 11, tzinfo=ZoneInfo("Europe/Zurich")),
        menu=weekly_menu,
        telegram=telegram,
        discord=discord,
    )
    assert outcome.skipped_reason == "holiday_stale_menu"
    assert telegram.events == []
    assert discord.payloads == []


def test_fully_closed_week_sends_only_the_monday_overview(weekly_menu) -> None:
    closed_week = replace(
        weekly_menu,
        days=tuple(replace(day, items=(), closure_note="Chiuso") for day in weekly_menu.days),
    )
    telegram = FakeTelegram()
    discord = FakeDiscord()

    outcome = run_job(
        live_settings(),
        now=datetime(2026, 9, 7, 10, tzinfo=ZoneInfo("Europe/Zurich")),
        menu=closed_week,
        telegram=telegram,
        discord=discord,
    )

    assert [event[0] for event in telegram.events] == ["send", "pin"]
    assert len(discord.payloads) == 1
    assert all(field["value"] == "Chiuso" for field in discord.payloads[0]["embeds"][0]["fields"])
    assert outcome.weekly_sent is True
    assert outcome.weekly_pinned is True
    assert outcome.daily_sent is False


def test_tuesday_sends_only_daily(weekly_menu) -> None:
    telegram = FakeTelegram()
    discord = FakeDiscord()

    outcome = run_job(
        live_settings(),
        now=datetime(2026, 9, 8, 10, tzinfo=ZoneInfo("Europe/Zurich")),
        menu=weekly_menu,
        telegram=telegram,
        discord=discord,
    )

    assert [event[0] for event in telegram.events] == ["send"]
    assert len(discord.payloads) == 1
    assert outcome.weekly_sent is False
    assert outcome.daily_sent is True


def test_stale_week_fails_before_delivery(weekly_menu, calendars) -> None:
    telegram = FakeTelegram()
    discord = FakeDiscord()

    with pytest.raises(PublishedWeekMismatch):
        run_job(
            live_settings(),
            now=datetime(2026, 9, 14, 10, tzinfo=ZoneInfo("Europe/Zurich")),
            menu=weekly_menu,
            telegram=telegram,
            discord=discord,
        )

    assert telegram.events == []
    assert discord.payloads == []


def test_dry_run_needs_no_delivery_credentials(weekly_menu, capsys) -> None:
    outcome = run_job(
        Settings(),
        now=datetime(2026, 9, 7, 10, tzinfo=ZoneInfo("Europe/Zurich")),
        menu=weekly_menu,
    )

    output = capsys.readouterr().out
    assert "DRY_RUN platform=telegram message=weekly" in output
    assert "DRY_RUN platform=discord message=daily" in output
    assert outcome.weekly_sent is False
    assert outcome.daily_sent is False


def test_job_reads_the_validated_snapshot(fixture_html: str, tmp_path, capsys) -> None:
    snapshot = tmp_path / "current-week.html"
    snapshot.write_text(fixture_html, encoding="utf-8")

    outcome = run_job(
        Settings(menu_snapshot_path=str(snapshot)),
        now=datetime(2026, 9, 11, 10, tzinfo=ZoneInfo("Europe/Zurich")),
    )

    assert "Dessert del giorno" in capsys.readouterr().out
    assert outcome.published_week == 37
    assert outcome.daily_sent is False


def test_scheduled_winter_run_is_allowed_from_06_until_18(weekly_menu) -> None:
    settings = Settings(
        github_event_name="schedule",
        send_hour_local=6,
        send_window_hours=12,
    )

    at_open = run_job(
        settings,
        now=datetime(2026, 9, 7, 6, tzinfo=ZoneInfo("Europe/Zurich")),
        menu=weekly_menu,
    )
    at_close = run_job(
        settings,
        now=datetime(2026, 9, 7, 18, tzinfo=ZoneInfo("Europe/Zurich")),
        menu=weekly_menu,
    )

    assert at_open.published_week == 37
    assert at_close.skipped_reason == "outside_send_window"
