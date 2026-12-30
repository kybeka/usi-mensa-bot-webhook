"""Read dated office closures only when 1908 has left an expired menu online."""

import json
import re
from datetime import date
from pathlib import Path

import requests
from bs4 import BeautifulSoup


USI_URL = "https://www.desk.usi.ch/en/node/1837"
ACADEMY_URL = "https://www.arc.usi.ch/en/practical-information/academic-calendar"
BACKUP = Path(__file__).with_name("office_closures.json")
MONTHS = "January February March April May June July August September October November December".split()
DATE_ENTRY = re.compile(
    r"(\d{1,2})(?:\s*[-–—]\s*(\d{1,2}))?\s*([A-Za-z]+)\s+(\d{4})"
)


def _dates(entry: str) -> set[date]:
    match = DATE_ENTRY.fullmatch(entry.strip())
    if not match:
        raise ValueError(f"Unexpected calendar date: {entry!r}")
    first, last, name, year = match.groups()
    month = MONTHS.index(name.title()) + 1
    if last and int(last) < int(first):
        raise ValueError("Reversed holiday range.")
    return {date(int(year), month, day) for day in range(int(first), int(last or first) + 1)}


def usi_closures(html: str) -> set[date]:
    soup = BeautifulSoup(html, "html.parser")
    dates = set()
    for heading in soup.select("li > strong"):
        if heading.get_text(" ", strip=True).rstrip("*").lower() != "usi offices closed":
            continue
        # Some semesters use the list item itself, others use adjacent paragraphs.
        item = heading.parent
        entries = list(item.stripped_strings)[1:]
        if not entries:
            for paragraph in item.parent.find_next_siblings():
                if paragraph.name != "p" or not paragraph.get_text(strip=True)[:1].isdigit():
                    break
                entries.extend(paragraph.stripped_strings)
        for entry in entries:
            dates.update(_dates(entry.partition(":")[0]))
    return dates


def academy_closures(html: str) -> set[date]:
    soup = BeautifulSoup(html, "html.parser")
    dates = set()
    for table in soup.find_all("table"):
        in_closures = False
        for row in table.find_all("tr"):
            cells = row.find_all(["th", "td"], recursive=False)
            if len(cells) != 4:
                in_closures = False
                continue
            label, section, entries, year = cells
            title = label.get_text(" ", strip=True).lower()
            if title:
                # The Academy also spells the heading "Administtative office closure".
                in_closures = title.startswith("admin") and title.endswith("office closure")
            if section.get_text(strip=True):
                in_closures = False
            if in_closures:
                for entry in entries.stripped_strings:
                    dates.update(_dates(f"{entry} {year.get_text(strip=True)}"))
    return dates


def _fetch_calendar(url: str) -> str:
    response = requests.get(
        url,
        timeout=10,
        headers={
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en",
            "User-Agent": "usi-mensa-bot/2.0 (+https://github.com/kybeka/usi-mensa-bot-webhook)",
        },
    )
    response.raise_for_status()
    return response.text


CALENDARS = {USI_URL: usi_closures, ACADEMY_URL: academy_closures}


def live_dates(url: str) -> set[date]:
    dates = CALENDARS[url](_fetch_calendar(url))
    if not dates:
        raise ValueError("No office closure dates found.")
    return dates


def backup_dates(url: str) -> set[date]:
    data = json.loads(BACKUP.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or not isinstance(data.get(url), list) or not data[url]:
        raise ValueError("Missing calendar backup.")
    return {date.fromisoformat(value) for value in data[url]}


def is_office_closure(target: date) -> bool:
    confirmed = False
    for url in CALENDARS:
        origin = "live"
        try:
            dates = live_dates(url)
        except (requests.RequestException, ValueError) as exc:
            print(f"WARN calendar_unavailable source={url} error={exc}")
            origin = "backup"
            try:
                dates = backup_dates(url)
            except (OSError, ValueError, TypeError) as exc:
                print(f"WARN backup_unavailable source={url} error={exc}")
                continue
        if target in dates:
            print(f"CALENDAR_CLOSURE date={target} source={url} origin={origin}")
            confirmed = True
    return confirmed
