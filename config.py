"""DORAEMON configuration loaded from .env."""
import os
from pathlib import Path
from env_loader import load_env_file, read_env_file, PLACEHOLDERS

_ENV_FILE = Path(__file__).resolve().parent / ".env"
_ENV_VALUES = read_env_file(_ENV_FILE)
# Explicitly load file values even when the hosting panel exported an empty
# variable such as DISCORD_TOKEN=. os.environ.setdefault() cannot do that.
for _key, _value in _ENV_VALUES.items():
    if _key in {"DISCORD_TOKEN", "TOKEN"}:
        if _value.strip().strip("\"'").upper() not in PLACEHOLDERS:
            os.environ[_key] = _value
    else:
        os.environ.setdefault(_key, _value)

def _int(name, default=0):
    try: return int(os.getenv(name, str(default)) or default)
    except ValueError: return default

def _csv_ints(name):
    """Parse comma-separated Discord IDs, ignoring empty or malformed entries."""
    values = []
    for item in os.getenv(name, "").split(","):
        item = item.strip()
        if not item:
            continue
        try:
            value = int(item)
        except (TypeError, ValueError):
            print(f"[DORAEMON] Ignoring invalid integer in {name}: {item!r}")
            continue
        if value > 0:
            values.append(value)
        else:
            print(f"[DORAEMON] Ignoring non-positive ID in {name}: {item!r}")
    return values

# Resolve relative SQLite paths against this config.py directory, not the host's
# current working directory. This keeps bot/doraemon.db stable whether the host
# starts from /home/container or from /home/container/bot.
_DB_CONFIG_PATH = Path(os.getenv("DATABASE_PATH", "doraemon.db")).expanduser()
if not _DB_CONFIG_PATH.is_absolute():
    _DB_CONFIG_PATH = Path(__file__).resolve().parent / _DB_CONFIG_PATH
_DB_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
DB_PATH = str(_DB_CONFIG_PATH)
TORTOISE = {
    "connections": {"default": {"engine": "tortoise.backends.sqlite", "credentials": {"file_path": DB_PATH}}},
    "apps": {"models": {"models": ["models"], "default_connection": "default"}}
}
EXTENSIONS = ["cogs.esports", "cogs.events", "cogs.mod", "cogs.premium", "cogs.quomisc", "cogs.sync", "cogs.reminder", "cogs.utility", "cogs.teamverify", "cogs.custombot", "cogs.botstatus", "cogs.community", "cogs.emoji_gallery", "cogs.health", "cogs.sticky", "cogs.admin_panels", "cogs.namestyle"]
def _clean_token(value: str) -> str:
    value = (value or "").strip().strip("\"\'")
    # Discord.py expects the raw bot token, not the HTTP Authorization prefix.
    if value.lower().startswith("bot "):
        value = value[4:].strip()
    return value

# Quaxly can provide environment variables. Accept DISCORD_TOKEN first,
# then TOKEN as a compatibility fallback, and normalize common copy/paste forms.
DISCORD_TOKEN = _clean_token(os.getenv("DISCORD_TOKEN") or os.getenv("TOKEN") or "")
COLOR = _int("COLOR", 0x00FFB3)
FOOTER = os.getenv("FOOTER", "DORAEMON • PUBG Mobile Scrims")
PREFIX = os.getenv("PREFIX", "d")
PRIME_EMOJI = os.getenv("PRIME_EMOJI", "⚡")
OWNER_ID = _int("OWNER_ID", 0)
DEVS = _csv_ints("DEVS")
SERVER_LINK = os.getenv("SERVER_LINK", "1508743907507179573")
SERVER_ID = _int("SERVER_ID", 1508743907507179573)
TOURNEY_CSV_CHANNEL = _int("TOURNEY_CSV_CHANNEL", 0)
EMOJIS_SERVER = _csv_ints("EMOJIS_SERVER")
BOT_INVITE = os.getenv("BOT_INVITE", "")
# Discord presence status configurable from bot/.env: online, idle, dnd, or invisible.
BOT_STATUS = os.getenv("BOT_STATUS", "online").strip().lower()
if BOT_STATUS not in {"online", "idle", "dnd", "invisible"}:
    print(f"[DORAEMON] Invalid BOT_STATUS={BOT_STATUS!r}; using online.")
    BOT_STATUS = "online"

ACTIVITIES = [
    {"type": "playing", "name": "PUBG Mobile scrims • DORAEMON"},
    {"type": "watching", "name": "{servers} servers | {members} players"},
]
SHARD_LOG = os.getenv("SHARD_LOG", "")
ERROR_LOG = os.getenv("ERROR_LOG", "")
PUBLIC_LOG = os.getenv("PUBLIC_LOG", "")
WEBSITE = os.getenv("WEBSITE", "")
REPOSITORY = os.getenv("REPOSITORY", "")
FASTAPI_URL = os.getenv("FASTAPI_URL", "")
FASTAPI_KEY = os.getenv("FASTAPI_KEY", "")
PROXY_URI = os.getenv("PROXY_URI", "") or None

# Optional integrations. Keeping these empty disables external payment/dashboard/socket services.
PREMIUM_ROLE = _int("PREMIUM_ROLE", 0)
PREMIUM_AVATAR = os.getenv("PREMIUM_AVATAR", "")
PRO_LINK = os.getenv("PRO_LINK", BOT_INVITE)
GUILD_LOGS = os.getenv("GUILD_LOGS", "")
PAYU_KEY = os.getenv("PAYU_KEY", "")
PAYU_SALT = os.getenv("PAYU_SALT", "")
PAYU_PAYMENT_LINK = os.getenv("PAYU_PAYMENT_LINK", "")
SUCCESS_URL = os.getenv("SUCCESS_URL", "")
FAILED_URL = os.getenv("FAILED_URL", "")
SERVER_PORT = _int("SERVER_PORT", 8080)
SOCKET_URL = os.getenv("SOCKET_URL", "")
SOCKET_AUTH = os.getenv("SOCKET_AUTH", "")
VOTER_ROLE = _int("VOTER_ROLE", 0)
RILP_HEADERS = {}
RILP_PREMIUM = os.getenv("RILP_PREMIUM", "")

GAME_NAME = "PUBG MOBILE / BGMI"
