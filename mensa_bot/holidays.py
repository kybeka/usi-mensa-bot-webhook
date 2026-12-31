from datetime import date

import requests

CALENDAR_URL = "https://usi-mensa-scheduler.kylabkaplan.workers.dev/closures"


def is_office_closure(target: date) -> bool:
    """Only consult Cloudflare when the menu is stale and no current snapshot exists."""
    try:
        response = requests.get(CALENDAR_URL, timeout=10)
        response.raise_for_status()
        days = response.json()
        if not isinstance(days, list) or not days:
            raise ValueError("Missing closure dates")
        return target in {date.fromisoformat(day) for day in days}
    except (requests.RequestException, TypeError, ValueError) as exc:
        print(f"WARN calendar_unavailable error={exc}")
        return False
