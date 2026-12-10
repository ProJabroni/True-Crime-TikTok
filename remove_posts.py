#!/usr/bin/env python3
"""Delete booked posts from Buffer: the post ids listed in remove-posts.txt (one per line).

Run by editing remove-posts.txt. Each removed post is marked "removed from Buffer" in
state/history.json, so its 7pm slot counts as free again. Needs BUFFER_API_KEY.
"""
import json
import os
import re
import sys
from pathlib import Path

from buffer_queue import gql

ROOT = Path(__file__).resolve().parent
key = os.environ.get("BUFFER_API_KEY", "").strip()
ids = re.findall(r"^\s*([0-9a-f]{24})\b", (ROOT / "remove-posts.txt").read_text(), re.M)
history_file = ROOT / "state" / "history.json"
history = json.loads(history_file.read_text())
mutation = ("mutation($input: DeletePostInput!) { deletePost(input: $input) "
            "{ __typename ... on DeletePostSuccess { id } } }")
failed = 0
for pid in ids:
    entry = next((h for h in history if h.get("buffer_post") == pid), {})
    name = entry.get("title", pid)
    if "removed" in entry.get("status", ""):
        print(f"already removed: {name}")
        continue
    d = gql(key, mutation, {"input": {"id": pid}})
    kind = ((d.get("data") or {}).get("deletePost") or {}).get("__typename")
    if kind == "DeletePostSuccess":
        entry["status"] = "removed from Buffer"
        print(f"removed: {name}")
    else:
        failed += 1
        print(f"could not remove {name}: {str(d)[:300]}")
history_file.write_text(json.dumps(history, indent=2, ensure_ascii=False) + "\n")
sys.exit(1 if failed else 0)
