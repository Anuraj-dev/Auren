"""Desktop recording inputs. Resolve the saved choice again for each recording."""

from __future__ import annotations

import json
import logging
import subprocess
import sys
from collections import Counter
from urllib.parse import quote

from .config import MAC


def pipewire_inputs(objects: list) -> dict[str, str]:
    devices, ports = {}, {}
    for obj in objects:
        if obj.get("type") != "PipeWire:Interface:Node":
            continue
        props = (obj.get("info") or {}).get("props") or {}
        name = props.get("node.name")
        if (props.get("media.class") in ("Audio/Source", "Audio/Source/Virtual")
                and name and not name.endswith(".monitor") and not props.get("stream.monitor")):
            key = quote(name, safe="")
            devices[key] = props.get("node.description") or props.get("node.nick") or name
            port = props.get("device.profile.description")
            if port and devices[key].endswith(" " + port):
                ports[key] = port
    # Inputs of one sound card are named "<card> <port>". The pickers cut a long card name off before the port,
    # so when a card has several inputs, each is called by its port.
    cards = Counter(devices[key].removesuffix(port) for key, port in ports.items())
    names = Counter(ports.values())
    return {key: ports[key] if key in ports and names[ports[key]] == 1 and cards[label.removesuffix(ports[key])] > 1
            else label for key, label in devices.items()}


def inputs() -> dict[str, str]:
    try:
        command = [sys.executable, "-m", "auren.mac.audio"] if MAC else ["pw-dump"]
        data = json.loads(subprocess.check_output(command, timeout=3))
        return data if MAC else pipewire_inputs(data)
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError) as e:
        logging.getLogger("auren").warning("Couldn't list microphones: %s", e)
        return {}


def choices() -> list[dict]:
    devices = inputs()
    counts = Counter(devices.values())
    return [{"label": label if counts[label] == 1 else f"{label} ({key})", "value": key}
            for key, label in devices.items()]
