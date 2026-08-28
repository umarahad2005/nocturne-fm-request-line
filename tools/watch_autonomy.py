"""Poll the live station until EventBridge publishes an episode on its own.

Run this after a deploy to confirm the station is genuinely unattended: it waits
for an episode tagged `eventbridge` that did not exist when the watch started.
"""

import json
import sys
import time
import urllib.request

URL = "https://7b45sgq6b4a3al66jomango2740zzvgk.lambda-url.us-east-1.on.aws/api/station"
INTERVAL = 120
DEADLINE = time.time() + 3 * 3600


def episodes():
    with urllib.request.urlopen(URL, timeout=30) as r:
        return json.load(r)["episodes"]


baseline = {e["number"] for e in episodes()}
print(f"watching from episode {max(baseline)}", flush=True)

while time.time() < DEADLINE:
    time.sleep(INTERVAL)
    for ep in episodes():
        if ep["number"] in baseline:
            continue
        tag = ep["trigger"]
        print(f"NEW EPISODE {ep['number']} [{tag}] {ep['title']} "
              f"({ep['duration']}s, {ep['writer']}, request={ep.get('request')})", flush=True)
        if tag == "eventbridge":
            print("AUTONOMY CONFIRMED", flush=True)
            sys.exit(0)
        baseline.add(ep["number"])

print("TIMED OUT with no unattended broadcast", flush=True)
sys.exit(1)
