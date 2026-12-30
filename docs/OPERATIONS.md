# Maintainer guide

This guide covers local validation, delivery configuration and the safeguards used by USI Mensa Bot.

## Architecture

- `mensa_bot/source.py` fetches and strictly parses the server-rendered 1908 page.
- `mensa_bot/models.py` defines the weekly menu structure.
- `mensa_bot/rendering.py` creates bounded Telegram HTML and Discord embeds.
- `mensa_bot/delivery.py` contains the Telegram and Discord clients.
- `mensa_bot/job.py` coordinates freshness checks, Monday pinning and daily delivery.
- `mensa_bot/snapshot.py` validates and caches the current week's source HTML.
- `mensa_bot/announcement.py` contains the guarded one-time migration announcement.
- `channel_job.py` and `announcement_job.py` are the command entry points.

## Local validation

Use an existing Python environment and install the development requirements into it:

```bash
pip install -r requirements-dev.txt
python -m pytest
DELIVERY_MODE=dry-run python channel_job.py
DELIVERY_MODE=dry-run python announcement_job.py
```

`dry-run` is the default delivery mode. It fetches and validates the live 1908 page, then prints the Telegram and Discord payloads without contacting either platform.

## Deployment

Configure at least one destination with GitHub Actions secrets:

- Telegram: `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
- Discord: `DISCORD_WEBHOOK_URL`

The official deployment publishes to Telegram. Fork owners can add their own Discord webhook URL to publish the same menu to a Discord channel.

The Telegram bot must be a channel administrator with permission to edit messages so it can pin the Monday overview.

Scheduled runs use `DELIVERY_MODE=live`. Workflow dispatches default to `dry-run` and can explicitly select `live`; a live run is accepted only from the default branch.

## Delivery safeguards

- The workflow retains a weekday 07:17 Europe/Zurich schedule for standalone forks. The hosted repository sets `DISABLE_GITHUB_SCHEDULE=true` and is instead dispatched by its external scheduler at 11:00 Europe/Zurich. Forks without that variable continue using the internal schedule.
- The local delivery gate accepts delayed GitHub schedule events from 06:00 through 17:59 Europe/Zurich.
- Live runs are serialized so two deliveries cannot start concurrently.
- Each successful live preflight caches the validated source HTML under a date-specific key for its ISO week. A later run restores the newest snapshot from that same week.
- If 1908 publishes the following week early, the bot may use the restored snapshot only when it still covers the requested date and passes the full parser validation.
- Preflight and live delivery use the same validated snapshot, avoiding a source change between validation and publication.
- Before sending, the workflow validates the complete payload and checks for a seven-day artifact named `menu-delivery-YYYY-MM-DD`.
- The artifact is acquired before either platform is contacted. A second live run for the same Zurich date stops before delivery.
- Successful or active scheduled runs made before the artifact lock existed are also recognized.
- Dry runs never create a delivery lock.

If a live run fails after acquiring its artifact, delete that artifact only after confirming that no message reached either platform.

## Monday behavior

On Monday, the bot sends the compact weekly overview before the detailed daily menu. It pins the overview on Telegram. Incoming Discord webhooks cannot manage pins, so the overview is posted there without pinning.

The overview describes the week starting that morning. It requires a current menu from 1908 or a validated current-week snapshot.

## Holiday periods

When the live menu has expired and the cache is missing or also expired, the bot reads the [USI office closures](https://www.desk.usi.ch/en/node/1837) and [Academy administrative closures](https://www.arc.usi.ch/en/practical-information/academic-calendar). An explicit match for the Zurich delivery date on either calendar lets the run skip quietly. The bot ignores teaching breaks and exam dates. It reads the published years each time, so there is no annual date list to maintain.

Office closures do not establish cafeteria hours. A current live or cached menu takes priority and bypasses the calendar lookup. If a calendar is unavailable or unreadable, the bot checks that calendar's dates in `mensa_bot/office_closures.json`. A readable calendar overrides its own backup, including removed holidays. If neither source confirms the specific date and year, the stale menu still raises an alert.

### Refresh and verification

The maintainer's weekly Codex task runs `python -m mensa_bot.refresh_holidays` on a Mac with access to both calendars. GitHub runners have received HTTP 403 responses from both sites. The command replaces the tracked JSON only after both pages yield dated closures, with at least five entries and coverage through today for each. A failed read leaves the previous file intact. The task runs tests and submits changed dates through the normal pull request checks. Forks can run the same command from a machine with calendar access.

The GitHub Actions workflow **Check menu without delivery** tests the backup and runs the same snapshot decision for today's Zurich date. It has read-only repository access, no messaging credentials and no send or delivery lock steps. It uses a fresh workspace without a cached menu.

A skip records `holiday_stale_menu` and the matching calendar URL in the log. It saves no snapshot, acquires no delivery lock and sends no announcement. A later manual run can still deliver a newly published menu that day.

## One-time migration announcement

The migration announcement workflow is manually triggered and protected against successful repeat runs. It also requires this confirmation:

```text
ANNOUNCEMENT_CONFIRM=publish-1908-migration
```

Each fork has an independent workflow history and can therefore send its own announcement once.

## Failure behavior

Menu network and parsing failures still raise alerts during holidays. A published-week mismatch requires a validated snapshot covering the requested date unless the expired-menu exception above applies. A future menu alone always fails. No subscriber-facing fallback is sent.

Closed weekdays are accepted only when the source contains an explicit closure notice. An unexplained empty panel is treated as a structural failure.
A weekday whose menu sections are all present but whose dish names are all blank is also treated as closed, matching 1908's holiday-page format. A partially blank weekday remains a structural failure.
If all five weekdays use that holiday format, the Monday overview is still published and pinned with every day marked `Chiuso`; no daily food message is fabricated. Side-dish names are accepted from both the original heading markup and 1908's paragraph-based variant.
