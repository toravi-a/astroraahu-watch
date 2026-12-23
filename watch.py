"""
AstroRaahu outside watcher (MON-R10, specs/agents/AG-01.md).

Runs every 5 minutes as a GitHub Actions job in the public repo astroraahu-watch
(only this script and its workflows - no app code). It reads WATCH_URL
(the staging /health first, production later) from outside our server and sends
a Telegram message to the owner:

    🔴 two failed checks in a row            -> AstroRaahu DOWN
    🔴 monitor (AG-01) last run > 15 min ago -> AstroRaahu monitor stopped
    🟢 recovery                              -> Resolved

State between runs is a small JSON file kept with actions/cache.
Secrets: TELEGRAM_BOT_TOKEN, TELEGRAM_CHAT_ID (GitHub secrets) - never printed.
No other outside service is used.
"""

import json
import os
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

FMT = "%Y-%m-%d %H:%M:%S"
IST = timedelta(hours=5, minutes=30)
STALE_MINUTES = 15
TIMEOUT_SECONDS = 15
STATE_FILE = os.environ.get("WATCH_STATE_FILE", ".watch-state.json")


def _ist(now_utc: str) -> str:
    return (datetime.strptime(now_utc, FMT) + IST).strftime("%H:%M")


def _minutes(a: str, b: str) -> int:
    return int(round((datetime.strptime(b, FMT) - datetime.strptime(a, FMT)).total_seconds() / 60))


def check(url: str) -> dict:
    """{"ok": answered with status ok, "minutes": the monitor's last run (None = unknown/never)}"""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "astroraahu-watch"})
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            body = json.loads(resp.read().decode("utf-8") or "{}")
    except Exception:
        return {"ok": False, "minutes": None}
    minutes = body.get("monitor_last_run_minutes")
    return {"ok": body.get("status") == "ok",
            "minutes": minutes if isinstance(minutes, int) and not isinstance(minutes, bool) else None}


def step(state: dict, result: dict, now_utc: str):
    """One check -> (new state, message or None)."""
    state = dict(state or {})
    msgs = []
    if not result.get("ok"):
        state["fails"] = state.get("fails", 0) + 1
        state.setdefault("since", now_utc)
        if state["fails"] >= 2 and not state.get("down_sent"):
            state["down_sent"] = True
            msgs.append(f"🔴 AstroRaahu DOWN · /health not answering since {_ist(state['since'])} IST (outside check)")
        return state, "\n".join(msgs) or None
    if state.get("down_sent"):
        msgs.append(f"🟢 Resolved · site back at {_ist(now_utc)} IST (down {_minutes(state['since'], now_utc)} min)")
    for k in ("fails", "since", "down_sent"):
        state.pop(k, None)
    minutes = result.get("minutes")
    stale = minutes is None or minutes > STALE_MINUTES
    if stale and not state.get("stale_sent"):
        state["stale_sent"] = True
        ago = "never ran" if minutes is None else f"last run {minutes} min ago"
        msgs.append(f"🔴 AstroRaahu monitor stopped · {ago} (outside check)")
    elif not stale and state.get("stale_sent"):
        state.pop("stale_sent", None)
        msgs.append(f"🟢 Resolved · monitor running again at {_ist(now_utc)} IST")
    return state, "\n".join(msgs) or None


def _telegram(text: str) -> None:
    token = os.environ["TELEGRAM_BOT_TOKEN"].strip()
    body = urllib.parse.urlencode({"chat_id": os.environ["TELEGRAM_CHAT_ID"].strip(), "text": text,
                                   "disable_web_page_preview": "true"}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=body, method="POST")
    with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
        if not json.loads(resp.read().decode("utf-8") or "{}").get("ok"):
            raise RuntimeError("telegram answered not ok")


def notify(text: str) -> bool:
    if not (os.environ.get("TELEGRAM_BOT_TOKEN", "").strip() and os.environ.get("TELEGRAM_CHAT_ID", "").strip()):
        print("telegram secrets not set - alert not sent")
        return False
    try:
        _telegram(text)
    except Exception as e:                       # the type only: never the URL (it holds the token)
        print(f"telegram send failed ({type(e).__name__})")
        return False
    print("alert sent")
    return True


def main() -> int:
    url = os.environ.get("WATCH_URL", "").strip()
    if not url:
        print("WATCH_URL is not set (repository variable)")
        return 1
    try:
        with open(STATE_FILE, encoding="utf-8") as f:
            state = json.load(f)
    except (OSError, ValueError):
        state = {}
    now = datetime.now(timezone.utc).strftime(FMT)
    result = check(url)
    print(f"check: ok={result['ok']} monitor_last_run_minutes={result['minutes']}")
    new_state, msg = step(state, result, now)
    if msg and not notify(msg):
        new_state = state                        # not sent: try again next run
    with open(STATE_FILE, "w", encoding="utf-8") as f:
        json.dump(new_state, f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
