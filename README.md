# astroraahu-watch

Outside watcher for AstroRaahu (MON-R10). Every 5 minutes a GitHub Actions job reads
`WATCH_URL` (our site's `/health`) from outside our server and sends a Telegram
message to the owner when:

- two checks in a row fail: 🔴 AstroRaahu DOWN, then 🟢 Resolved when it's back;
- the monitor's last run (from `/health`) is older than 15 minutes: 🔴 monitor stopped, then 🟢 Resolved.

This repo holds only `watch.py` and the two workflows. It has no app code.

Settings (repository → Settings → Secrets and variables → Actions):

| Kind     | Name                 | Value                                     |
|----------|----------------------|-------------------------------------------|
| Secret   | `TELEGRAM_BOT_TOKEN` | the bot token                             |
| Secret   | `TELEGRAM_CHAT_ID`   | the owner's chat ID                       |
| Variable | `WATCH_URL`          | staging `/health` first, production later |

`keepalive.yml` makes a small commit on the 1st of each month. This stops GitHub from
turning the schedule off after 60 days without activity.

Source of truth: `watcher/` in the main AstroRaahu repo (tests: `backend/tests/test_agents_watcher.py`).
