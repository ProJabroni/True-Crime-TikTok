#!/usr/bin/env python3
"""Buffer helpers for the daily run: how many TikTok posts are waiting, and which 7pm slot is free.

    python buffer_queue.py          prints how many TikTok posts are waiting (scheduled) in Buffer
    python buffer_queue.py slot     prints the next free 7pm (New York) slot, in UTC
    python buffer_queue.py hours    prints how many hours until that slot (the daily run's check)

Every video is booked for an exact time (7pm New York), at most one a day and never within
20 hours of the last one: posts that went out close together were blocked by TikTok as spam.
Prints 0 / a best-guess slot if Buffer can't be read, so a Buffer hiccup never blocks a video.
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests

API = "https://api.buffer.com"
ROOT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
CFG = json.loads((ROOT / "config.json").read_text())


def gql(key, query, variables=None):
    r = requests.post(API, headers={"Authorization": f"Bearer {key}"},
                      json={"query": query, "variables": variables or {}}, timeout=60)
    return r.json()


def org_ids(key):
    return [o["id"] for o in gql(key, "query { account { organizations { id } } }")["data"]["account"]["organizations"]]


def tiktok_posts(key, statuses):
    """TikTok posts in Buffer with these statuses (the plain query that is known to work)."""
    query = ("query($input: PostsInput!) { posts(input: $input, first: 50) "
             "{ edges { node { id status dueAt sentAt channelService } } } }")
    found = []
    for org in org_ids(key):
        data = gql(key, query, {"input": {"organizationId": org, "filter": {"status": statuses}}})
        if data.get("errors"):
            raise RuntimeError(str(data["errors"])[:300])
        for edge in data["data"]["posts"]["edges"]:
            node = edge["node"]
            if str(node.get("channelService", "")).lower() == "tiktok" and node.get("status") in statuses:
                found.append(node)
    return found


def booked_ahead():
    """Videos this project booked for a time still to come (from state/history.json)."""
    history = ROOT / "state" / "history.json"
    if not history.exists():
        return 0
    now = datetime.now(timezone.utc)
    return sum(1 for h in json.loads(history.read_text())
               if "queued" in h.get("status", "") and h.get("due_at") and _when(h["due_at"]) > now)


def waiting_tiktok_posts(key):
    return len(tiktok_posts(key, ["scheduled"]))


def _when(text):
    return datetime.fromisoformat(text.replace("Z", "+00:00")) if text else None


def next_slot(key=None, now=None):
    """The next 7pm (New York) that has no TikTok post yet and is at least 20 hours after the last one."""
    now = now or datetime.now(timezone.utc)
    hour = int(CFG.get("post_hour_new_york", 19))
    taken = []  # times of posts already out or booked
    history = ROOT / "state" / "history.json"
    if history.exists():
        for h in json.loads(history.read_text()):
            if h.get("due_at") and "queued" in h.get("status", ""):
                taken.append(_when(h["due_at"]))
    if key:
        try:
            for p in tiktok_posts(key, ["scheduled", "sending", "sent"]):
                t = _when(p.get("sentAt") or p.get("dueAt"))
                if t:
                    taken.append(t)
        except Exception as e:  # noqa: BLE001
            print(f"could not read Buffer's posts: {e}", file=sys.stderr)
    taken_days = {t.astimezone(NY).date() for t in taken}
    latest = max(taken, default=None)
    day = now.astimezone(NY).date()
    while True:
        slot = datetime(day.year, day.month, day.day, hour, 0, tzinfo=NY)
        ok = (slot - now >= timedelta(minutes=45) and day not in taken_days
              and (latest is None or slot - latest >= timedelta(hours=20)))
        if ok:
            return slot.astimezone(timezone.utc)
        day += timedelta(days=1)


if __name__ == "__main__":
    key = os.environ.get("BUFFER_API_KEY", "").strip()
    if sys.argv[1:] == ["hours"]:  # whole hours until the next open 7pm slot
        print(int((next_slot(key) - datetime.now(timezone.utc)).total_seconds() // 3600))
        sys.exit(0)
    if sys.argv[1:] == ["slot"]:
        print(next_slot(key).strftime("%Y-%m-%dT%H:%M:%S.000Z"))
        sys.exit(0)
    # Our own record of bookings counts too, so a Buffer hiccup can't let videos pile up again.
    ahead = booked_ahead()
    try:
        print(max(waiting_tiktok_posts(key) if key else 0, ahead))
    except Exception as e:  # noqa: BLE001
        print(f"could not read the Buffer queue: {e}", file=sys.stderr)
        print(ahead)
