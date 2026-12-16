#!/usr/bin/env python3
"""7pm Bark alert: ring the phone (Bark app) when tonight's TikTok is ready to post.

Buffer's reminder is easy to miss, so at 7pm New York this sends a Bark push that rings for 30
seconds and shows even in Focus mode. It names tonight's video; long-press it to copy the caption,
tap it to open the video. At 8pm, if Buffer says tonight's post still isn't out, it rings once more.

GitHub's timer runs late, so GitHub starts this a few times each afternoon and a run waits until
7pm. BARK_TEST=1 sends a test push right away. Needs the BARK_KEY secret (the key shown in the Bark
app); BUFFER_API_KEY for the 8pm check.
"""
import json
import os
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text())
NY = ZoneInfo("America/New_York")
STATE = ROOT / "state" / "bark.json"
KEY = os.environ.get("BARK_KEY", "").strip()
BUFFER_KEY = os.environ.get("BUFFER_API_KEY", "").strip()
HOUR = int(CFG.get("post_hour_new_york", 19))
MAX_WAIT = 5.6 * 3600  # GitHub stops a job after 6 hours
STARTED = time.time()


def push(title, body, url=None, copy=None, ring=True):
    data = {"device_key": KEY, "title": title, "body": body, "group": "TikTok",
            "level": CFG.get("bark_level", "timeSensitive"), "sound": CFG.get("bark_sound", "alarm")}
    if ring and CFG.get("bark_ring", True):
        data["call"] = "1"  # repeat the sound for 30 seconds
    if url:
        data["url"] = url
    if copy:
        data["copy"] = copy
    r = requests.post("https://api.day.app/push", json=data, timeout=30)
    print(f"Bark answered {r.status_code}: {r.text[:200]}")
    r.raise_for_status()


def post_for(day):
    """The video booked for 7pm on this New York date."""
    for h in reversed(json.loads((ROOT / "state" / "history.json").read_text())):
        if "queued" in h.get("status", "") and h.get("due_at"):
            due = datetime.fromisoformat(h["due_at"].replace("Z", "+00:00")).astimezone(NY)
            if due.date() == day:
                return h
    return None


def buffer_status(post_id):
    if not (BUFFER_KEY and post_id):
        return None
    try:
        r = requests.post("https://api.buffer.com", headers={"Authorization": f"Bearer {BUFFER_KEY}"},
                          json={"query": "query($input: PostInput!) { post(input: $input) { status } }",
                                "variables": {"input": {"id": post_id}}}, timeout=60)
        return ((r.json().get("data") or {}).get("post") or {}).get("status")
    except Exception as e:  # noqa: BLE001
        print(f"Couldn't check Buffer: {e}")
        return None


def can_wait_until(t):
    left = (t - datetime.now(timezone.utc)).total_seconds()
    return left + (time.time() - STARTED) <= MAX_WAIT


def wait_until(t):
    left = (t - datetime.now(timezone.utc)).total_seconds()
    if left > 0:
        print(f"Waiting {left / 3600:.1f} hours, until {t.astimezone(NY):%I:%M%p} New York time")
        time.sleep(left)


def save(state):
    STATE.write_text(json.dumps(state, indent=2) + "\n")


def main():
    if not KEY:
        sys.exit("The BARK_KEY secret is missing: add the key from the Bark app in GitHub secrets.")
    now = datetime.now(timezone.utc)
    day = now.astimezone(NY).date()
    if os.environ.get("BARK_TEST") == "1":
        nxt = next((post_for(day + timedelta(days=d)) for d in range(0, 8) if post_for(day + timedelta(days=d))), None)
        push("Bark is connected", "At 7pm you'll get a ring like this when the night's TikTok is ready to post."
             + (f"\nNext up: {nxt['title']}" if nxt else ""), ring=False)
        return
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("date") != str(day):
        state = {"date": str(day)}
    post = post_for(day)
    if not post:
        print("Nothing is booked for tonight.")
        return
    seven = datetime(day.year, day.month, day.day, HOUR, tzinfo=NY).astimezone(timezone.utc)
    eight = seven + timedelta(hours=1)

    if not state.get("alert"):
        if not can_wait_until(seven):
            print("Too early to wait for 7pm in this run; a later one sends the alert.")
            return
        wait_until(seven)
        late = datetime.now(timezone.utc) > seven + timedelta(minutes=10)
        if late and buffer_status(post.get("buffer_post")) == "sent":
            print("Tonight's video is already posted.")
            state["alert"] = state["followup"] = True
            save(state)
            return
        push("Time to post tonight's TikTok",
             f"{post['title']}\nOpen the Buffer reminder to post it. Long-press here to copy the caption, "
             "or tap to open the video.", url=post.get("video"), copy=post.get("caption"))
        state["alert"] = True
        save(state)

    if not state.get("followup"):
        if not can_wait_until(eight):
            print("Can't wait for the 8pm check in this run.")
            return
        wait_until(eight)
        status = buffer_status(post.get("buffer_post"))
        print(f"Buffer says tonight's post is: {status}")
        if status and status != "sent":
            push("Tonight's TikTok isn't posted yet",
                 f"{post['title']}\nOpen the Buffer reminder to post it.", url=post.get("video"),
                 copy=post.get("caption"))
        state["followup"] = True
        save(state)


if __name__ == "__main__":
    main()
