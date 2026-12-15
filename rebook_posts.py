#!/usr/bin/env python3
"""Re-book TikTok posts as 7pm reminders ("tap to post"), in the order listed in rebook-posts.txt.

TikTok blocks many videos that apps post for you ("spam_risk"), but not ones posted in its own
app. A reminder post makes Buffer ping your phone at 7pm; tap it, and TikTok opens with the video
and caption ready to post. Each listed post (booked or blocked) is deleted from Buffer and booked
again as a reminder for the next free 7pm, keeping the listed order (so Part 1 comes before Part 2).
Run by editing rebook-posts.txt. Needs BUFFER_API_KEY.
"""
import json
import os
import re
import sys
from pathlib import Path

from buffer_queue import NY, gql, next_slot

ROOT = Path(__file__).resolve().parent
CFG = json.loads((ROOT / "config.json").read_text())
key = os.environ.get("BUFFER_API_KEY", "").strip()
ids = re.findall(r"^\s*([0-9a-f]{24})\b", (ROOT / "rebook-posts.txt").read_text(), re.M)
history_file = ROOT / "state" / "history.json"
history = json.loads(history_file.read_text())


def tiktok_channel():
    for org in gql(key, "query { account { organizations { id } } }")["data"]["account"]["organizations"]:
        q = 'query { channels(input: {organizationId: %s}) { id name service } }' % json.dumps(org["id"])
        for ch in (gql(key, q).get("data") or {}).get("channels") or []:
            if str(ch.get("service", "")).lower() == "tiktok":
                return ch["id"]
    sys.exit("No TikTok channel found in Buffer.")


channel = tiktok_channel()
todo = []
for pid in ids:  # 1) take them all out first, so their old slots are free again
    entry = next((h for h in history if h.get("buffer_post") == pid), None)
    if not entry or "re-booked" in entry.get("status", ""):
        print(f"skipping {pid}: not in history or already re-booked")
        continue
    post = gql(key, "query($input: PostInput!) { post(input: $input) { id status text } }", {"input": {"id": pid}})
    node = (post.get("data") or {}).get("post")
    if not node:
        print(f"skipping {entry['title']}: Buffer has no such post ({str(post)[:200]})")
        continue
    if node["status"] in ("sent", "sending"):
        print(f"skipping {entry['title']}: already {node['status']}")
        continue
    d = gql(key, "mutation($input: DeletePostInput!) { deletePost(input: $input) { __typename } }",
            {"input": {"id": pid}})
    if ((d.get("data") or {}).get("deletePost") or {}).get("__typename") != "DeletePostSuccess":
        print(f"could not take out {entry['title']}: {str(d)[:300]}")
        continue
    entry["status"] = "re-booked as a reminder"
    todo.append((entry, node["text"]))
history_file.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")

mutation = """mutation($input: CreatePostInput!) { createPost(input: $input) {
  __typename ... on PostActionSuccess { post { id } } ... on MutationError { message } } }"""
failed = 0
for entry, text in todo:  # 2) book them again, in order, at the next free 7pm
    due = next_slot(key)
    post = {"channelId": channel, "text": text, "schedulingType": CFG.get("buffer_scheduling", "notification"),
            "mode": "customScheduled", "dueAt": due.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
            "assets": [{"video": {"url": entry["video"]}}]}
    for attempt in ({**post, "metadata": {"tiktok": {"isAiGenerated": True}}}, post):
        d = gql(key, mutation, {"input": attempt})
        res = (d.get("data") or {}).get("createPost") or {}
        if res.get("__typename") == "PostActionSuccess":
            break
    if res.get("__typename") != "PostActionSuccess":
        failed += 1
        print(f"could not re-book {entry['title']}: {str(d)[:400]}")
        continue
    new = {k: v for k, v in entry.items() if k not in ("buffer_post", "due_at", "status", "error")}
    history.append({**new, "status": "queued in Buffer (7pm reminder)", "buffer_post": res["post"]["id"],
                    "due_at": post["dueAt"]})
    history_file.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")
    print(f"booked as a 7pm reminder for {due.astimezone(NY):%a %b %d}: {entry['title']}")
sys.exit(1 if failed else 0)
