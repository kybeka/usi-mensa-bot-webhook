# Running the bot

Fork the repository, enable Actions and add at least one destination under **Settings → Secrets and variables → Actions**.

- Telegram uses `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`. Give the bot permission to post and pin.
- Discord uses `DISCORD_WEBHOOK_URL` for your channel.

Forks run on weekdays at 07:17 Zurich time. To preview without posting, run **Check menu without delivery**. For local tests, install `requirements-dev.txt` and run `python -m pytest` and `node --test tests/worker.test.mjs`.

## Hosted bot

Cloudflare runs [worker.mjs](../worker.mjs) at 09:00 and 10:00 UTC on weekdays. Only the 11:00 Zurich trigger dispatches delivery using the Worker’s `GITHUB_TOKEN`. Keep `DISABLE_GITHUB_SCHEDULE=true` on the hosted repo.

At 09:00 UTC the Worker refreshes [closure dates](https://usi-mensa-scheduler.kylabkaplan.workers.dev/closures) from [USI](https://www.desk.usi.ch/en/node/1837) and the [Academy](https://www.arc.usi.ch/en/practical-information/academic-calendar). The `CALENDAR` KV binding retains the last valid result if either read fails. Deploy Worker changes separately through Cloudflare.

A current live or cached menu wins. An expired menu skips only on a listed closure. Before retrying manually, check both channels and the day’s `menu-delivery-YYYY-MM-DD` lock. A partial send can leave a lock.
