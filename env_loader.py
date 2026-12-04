"""Small .env reader used by DORAEMON.

The token has a deliberate precedence rule for game-panel hosting: when
`bot/.env` contains a real token, it wins over a stale DISCORD_TOKEN set in
the panel environment. Set `DORAEMON_ENV_TOKEN_WINS=1` to force the panel
environment variable to win instead.
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Dict

PLACEHOLDERS = {
    "",
    "YOUR_BOT_TOKEN",
    "YOUR_DISCORD_BOT_TOKEN",
    "PASTE_YOUR_BOT_TOKEN_HERE",
    "PUT_YOUR_DISCORD_BOT_TOKEN_HERE",
    "YOUR_REAL_DISCORD_BOT_TOKEN",
}

def _parse_value(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("\"", "'"):
        value = value[1:-1]
    elif " #" in value:
        value = value.split(" #", 1)[0].rstrip()
    return value.strip()

def read_env_file(path: str | Path) -> Dict[str, str]:
    path = Path(path)
    if not path.is_file():
        return {}
    values: Dict[str, str] = {}
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[7:].lstrip()
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        if key:
            values[key] = _parse_value(value)
    return values

def load_env_file(path: str | Path, *, override_keys: set[str] | None = None) -> Dict[str, str]:
    values = read_env_file(path)
    override_keys = override_keys or set()
    for key, value in values.items():
        if key in override_keys:
            # Never replace a useful process value with a placeholder.
            if value.strip().strip("\"'").upper() in PLACEHOLDERS:
                continue
            os.environ[key] = value
        else:
            os.environ.setdefault(key, value)
    return values
