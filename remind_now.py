#!/usr/bin/env python3
"""Send a missed video again right now: a Buffer reminder (tap to post) plus a Bark ring.

Put the video's Buffer post id in remind-now.txt and commit. Needs BUFFER_API_KEY and BARK_KEY.
"""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import bark_alert
import buffer_queue

ROOT = Path(__file__).resolve().parent
KEY = os.environ.get("BUFFER_API_KEY", "").strip()
history_file = ROOT / "state" / "history.json"
history = json.loads(history_file.read_text())


def gql(query, variables=None):
    for _ in range(20):  # wait out Buffer's rate limit
        d = buffer_queue.gql(KEY, query, variables)
        if "RATE_LIMIT_EXCEEDED" not in str(d.get("errors", "")):
            return d
        print("  Buffer says too many requests; waiting a minute")
        time.sleep(60)
    return d


def tiktok_channel():
    for org in gql("query { account { organizations { id } } }")["data"]["account"]["organizations"]:
        q = 'query { channels(input: {organizationId: %s}) { id service } }' % json.dumps(org["id"])
        for ch in (gql(q).get("data") or {}).get("channels") or []:
            if str(ch.get("service", "")).lower() == "tiktok":
                return ch["id"]
    sys.exit("No TikTok channel found in Buffer.")


pid = re.search(r"^\s*([0-9a-f]{24})\b", (ROOT / "remind-now.txt").read_text(), re.M).group(1)
entry = next((h for h in reversed(history) if h.get("buffer_post") == pid), None)
if not entry:
    sys.exit(f"{pid} is not in state/history.json")
caption = entry.get("caption")
if not caption:
    node = (gql("query($input: PostInput!) { post(input: $input) { text } }", {"input": {"id": pid}})
            .get("data") or {}).get("post") or {}
    caption = node.get("text")
if not caption:
    sys.exit("Couldn't find the caption for that post.")

mutation = """mutation($input: CreatePostInput!) { createPost(input: $input) {
  __typename ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
base = {"channelId": tiktok_channel(), "text": caption, "schedulingType": "notification",
        "assets": [{"video": {"url": entry["video"]}}], "metadata": {"tiktok": {"isAiGenerated": True}}}
soon = (datetime.now(timezone.utc) + timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%S.000Z")
res, d = {}, {}
for attempt in ({**base, "mode": "shareNow"}, {**base, "mode": "customScheduled", "dueAt": soon}):
    d = gql(mutation, {"input": attempt})
    res = (d.get("data") or {}).get("createPost") or {}
    if res.get("__typename") == "PostActionSuccess":
        print(f"Buffer reminder sent ({attempt['mode']}): {entry['title']}")
        break
    print(f"Buffer refused {attempt['mode']}: {str(d)[:300]}")
if res.get("__typename") != "PostActionSuccess":
    sys.exit(1)
new = {k: v for k, v in entry.items() if k not in ("buffer_post", "due_at", "status", "error")}
history.append({**new, "caption": caption, "status": "queued in Buffer (reminder, sent again now)",
                "buffer_post": res["post"]["id"], "due_at": soon})
history_file.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")

bark_alert.KEY = os.environ.get("BARK_KEY", "").strip()
if bark_alert.KEY:
    bark_alert.push("Post this TikTok now", f"{entry['title']}\nOpen the Buffer reminder to post it. "
                    "Long-press here to copy the caption, or tap to open the video.",
                    url=entry["video"], copy=caption)
