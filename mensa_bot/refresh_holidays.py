"""Regenerate the tracked backup from both official calendars without sending menus."""

import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import requests

from . import holidays


def refresh(today: date) -> bool:
    updated = {}
    for url in holidays.CALENDARS:
        dates = holidays.live_dates(url)
        # Do not publish an empty, truncated or entirely historical calendar.
        if len(dates) < 5 or max(dates) < today:
            raise ValueError(f"Insufficient calendar coverage for {url}")
        updated[url] = sorted(day.isoformat() for day in dates)
        print(f"CALENDAR_REFRESH source={url} dates={len(dates)} through={max(dates)}")

    path = holidays.BACKUP
    contents = json.dumps(updated, indent=2) + "\n"
    if path.exists() and path.read_text(encoding="utf-8") == contents:
        return False
    temporary = path.with_suffix(".json.tmp")
    try:
        temporary.write_text(contents, encoding="utf-8")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    return True


def main() -> int:
    try:
        changed = refresh(datetime.now(ZoneInfo("Europe/Zurich")).date())
    except (requests.RequestException, ValueError, OSError) as exc:
        print(f"CALENDAR_REFRESH_FAILED error={exc}")
        return 1
    print("Calendar backup updated." if changed else "Calendar backup unchanged.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
