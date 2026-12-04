"""DORAEMON Discord bot entry point for Quaxly/Pterodactyl-style hosting."""
from __future__ import annotations

import asyncio
import logging
import os
import sys
from pathlib import Path

from env_loader import load_env_file, read_env_file, PLACEHOLDERS

BASE_DIR = Path(__file__).resolve().parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

# Token loading: Quaxly may define DISCORD_TOKEN= (empty) in its Environment tab.
# An empty process variable must NOT block the real token in bot/.env.
_dotenv = read_env_file(BASE_DIR / ".env")
_file_token = (_dotenv.get("DISCORD_TOKEN") or _dotenv.get("TOKEN") or "").strip().strip('\"\'')
_env_token = (os.getenv("DISCORD_TOKEN") or os.getenv("TOKEN") or "").strip().strip('\"\'')
_token_env_wins = os.getenv("DORAEMON_ENV_TOKEN_WINS", "0").strip().lower() in {"1", "true", "yes", "on"}
_file_is_placeholder = _file_token.upper() in PLACEHOLDERS

if _token_env_wins and _env_token:
    os.environ["DISCORD_TOKEN"] = _env_token
elif _file_token and not _file_is_placeholder:
    # bot/.env wins when it contains a real token, including when Quaxly's
    # Environment tab contains an empty DISCORD_TOKEN variable.
    os.environ["DISCORD_TOKEN"] = _file_token
elif _env_token:
    os.environ["DISCORD_TOKEN"] = _env_token
else:
    os.environ.pop("DISCORD_TOKEN", None)

# Load all remaining settings without overwriting the token decision above.
load_env_file(BASE_DIR / ".env")

import config  # noqa: E402
from core import bot  # noqa: E402

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)
log = logging.getLogger("doraemon.launcher")

def _clean_token(value: str) -> str:
    value = (value or "").strip().strip('\"\'')
    if value.lower().startswith("bot "):
        value = value[4:].strip()
    # Remove accidental pasted line breaks/tabs. Do not alter internal token punctuation.
    return value.replace("\r", "").replace("\n", "").replace("\t", "").strip()

def validate_config() -> str:
    token = _clean_token(config.DISCORD_TOKEN)
    if not token:
        raise SystemExit(
            "DISCORD_TOKEN is empty. Put the raw Bot Token in /home/container/bot/.env "
            "or set it in the Quaxly Environment tab."
        )
    if token.upper() in PLACEHOLDERS:
        raise SystemExit("DISCORD_TOKEN is still a placeholder. Generate/copy a real Bot Token from Discord Developer Portal.")
    if len(token) < 50:
        raise SystemExit("DISCORD_TOKEN looks too short. Use the Bot Token from Developer Portal, not Application ID/Public Key.")
    return token

async def _token_preflight(token: str) -> None:
    """Give a clean message for Discord 401 before discord.py starts its event loop."""
    if os.getenv("TOKEN_PREFLIGHT", "1").strip().lower() in {"0", "false", "no", "off"}:
        return
    import aiohttp
    headers = {"Authorization": f"Bot {token}", "User-Agent": "DORAEMON-Quaxly/1.0"}
    timeout = aiohttp.ClientTimeout(total=10)
    try:
        async with aiohttp.ClientSession(timeout=timeout, headers=headers) as session:
            async with session.get("https://discord.com/api/v10/users/@me") as response:
                if response.status == 401:
                    raise SystemExit(
                        "Discord rejected the configured bot token (HTTP 401). "
                        "Reset the Bot Token in Discord Developer Portal and update bot/.env. "
                        "If Quaxly has a DISCORD_TOKEN environment variable, either remove it "
                        "or leave DORAEMON_ENV_TOKEN_WINS=0 so bot/.env takes priority."
                    )
                if response.status != 200:
                    body = await response.text()
                    raise SystemExit(f"Discord token preflight failed with HTTP {response.status}: {body[:200]}")
                data = await response.json()
                log.info("Discord token accepted for bot user %s (ID %s).", data.get("username", "unknown"), data.get("id", "unknown"))
    except aiohttp.ClientError as exc:
        # Network/DNS outage should not be misreported as a bad token. Let discord.py retry.
        log.warning("Token preflight could not reach Discord (%s); continuing to discord.py.", exc)

def main() -> None:
    token = validate_config()
    log.info("Token source: %s", "bot/.env" if _file_token and not _file_is_placeholder and not _token_env_wins else "Quaxly/process environment")
    log.info("Token loaded (length=%d); token value is never printed.", len(token))
    log.info("Starting DORAEMON from %s", BASE_DIR)
    try:
        asyncio.run(_token_preflight(token))
        bot.run(token)
    except KeyboardInterrupt:
        log.info("DORAEMON stopped by user.")
    except SystemExit:
        raise
    except Exception:
        log.exception("DORAEMON stopped because of an unexpected error.")
        raise

if __name__ == "__main__":
    main()
