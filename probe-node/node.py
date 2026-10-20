#!/usr/bin/env python3
"""Radar probe node: a second measuring point on the same Wi-Fi.

Runs on any other computer (old laptop, Raspberry Pi) joined to the same network
as the Radar host. It asks Radar which devices to ping, pings them the same way
the Radar host does, and sends back only latency, jitter and loss. It reads no
traffic and no signal strength.

Needs Python 3.9+ and the system `ping`; no packages.

    python node.py --server http://192.168.1.10:8000 --key <key shown at registration>

The key is sent in clear text over the LAN, like the rest of Radar's local API.
"""

from __future__ import annotations

import argparse
import json
import re
import statistics
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone

PACKETS = 5
PAYLOAD_BYTES = 1400
TIMEOUT_MS = 1000
SCHEMA_VERSION = "1.0"

# "time=2ms", "čas=2ms", "Zeit<1ms": unit and =/< are stable across locales.
LATENCY = re.compile(r"[=<]\s*(\d+(?:[.,]\d+)?)\s*ms", re.IGNORECASE)
TTL = re.compile(r"ttl\s*[=:]", re.IGNORECASE)


def ping_once(host: str) -> float | None:
    if sys.platform == "win32":
        command = ["ping", "-n", "1", "-w", str(TIMEOUT_MS), "-l", str(PAYLOAD_BYTES), host]
    else:
        seconds = max(1, round(TIMEOUT_MS / 1000))
        command = ["ping", "-c", "1", "-W", str(seconds), "-s", str(PAYLOAD_BYTES), host]
    try:
        output = subprocess.run(
            command, capture_output=True, text=True, timeout=TIMEOUT_MS / 1000 + 5, check=False
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    for line in output.splitlines():
        match = LATENCY.search(line)
        if match and (TTL.search(line) or host in line):
            return float(match.group(1).replace(",", "."))
    return None


def measure(host: str) -> dict:
    latencies = [ping_once(host) for _ in range(PACKETS)]
    replies = [value for value in latencies if value is not None]
    if replies:
        rtt = statistics.median(replies)
        if len(replies) >= 2:
            quartiles = statistics.quantiles(replies, n=4, method="inclusive")
            jitter = quartiles[2] - quartiles[0]
        else:
            jitter = 0.0
    else:
        rtt = jitter = None
    return {"rtt_ms": rtt, "rtt_jitter_ms": jitter, "loss_ratio": 1.0 - len(replies) / PACKETS}


def request(server: str, key: str, path: str, body: dict | None = None) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        server.rstrip("/") + path,
        data=data,
        headers={"X-Probe-Key": key, "Content-Type": "application/json"},
        method="POST" if body is not None else "GET",
    )
    with urllib.request.urlopen(req, timeout=15) as response:
        return json.loads(response.read())


def run(args: argparse.Namespace) -> None:
    while True:
        started = time.monotonic()
        try:
            targets = request(args.server, args.key, "/api/v1/probe-nodes/targets")["targets"]
            clients = []
            for target in targets:
                clients.append({"mac": target["mac"], "ip": target["ip"], **measure(target["ip"])})
            if clients:
                payload = {
                    "schema_version": SCHEMA_VERSION,
                    "idempotency_key": str(uuid.uuid4()),
                    # Radar replaces this with its own clock.
                    "captured_at": datetime.now(timezone.utc).isoformat(),
                    "source": {
                        "source_key": args.source_key,
                        "name": args.name,
                        "kind": "remote_probe",
                    },
                    "clients": clients,
                }
                request(args.server, args.key, "/api/v1/snapshots", payload)
                print(f"sent {len(clients)} devices", flush=True)
            else:
                print("no devices to ping yet", flush=True)
        except urllib.error.HTTPError as error:
            print(f"Radar refused: {error.code} {error.read().decode(errors='replace')[:200]}", flush=True)
        except (urllib.error.URLError, OSError) as error:
            print(f"cannot reach Radar: {error}", flush=True)
        if args.once:
            return
        time.sleep(max(0.0, args.interval - (time.monotonic() - started)))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--server", required=True, help="Radar address, e.g. http://192.168.1.10:8000")
    parser.add_argument("--key", required=True, help="key shown once when the node was registered")
    parser.add_argument("--source-key", required=True, help="node-xxxxxxxx, shown with the key")
    parser.add_argument("--name", default="Probe node")
    parser.add_argument("--interval", type=float, default=15.0, help="seconds between rounds")
    parser.add_argument("--once", action="store_true", help="send one round and exit")
    run(parser.parse_args())


if __name__ == "__main__":
    main()
