DORAEMON — HeavenCloud SQLite build

Database: SQLite (doraemon.db), created automatically. No PostgreSQL server and no port 5432 are required.
Prefix: d

Required environment:
DISCORD_TOKEN=your_bot_token
DATABASE_PATH=doraemon.db

Start:
python3 bot.py

For HeavenCloud with ~715 MB storage, install without pip cache:
python3 -m pip cache purge
python3 -m pip install --no-cache-dir -r requirements.txt

Scrims and Esports/Tournament command code is retained; only the database implementation was changed from PostgreSQL arrays/raw SQL to SQLite-compatible storage.

Presence status is configurable in bot/.env using BOT_STATUS=dnd (or online, idle, invisible). Restart after editing.


BOT CUSTOMIZATION / STATUS
- Prefix-only command: dcustombot (also available as dcustombot color/footer/avatar/banner/bio).
- Server managers can set embed colour and footer for normal prefix-command replies.
- The bot owner can change the bot avatar using an image URL or attached image.
- Discord does not provide the standard bot API with a banner or About Me bio editing endpoint; use Developer Portal profile settings where available.
- Slash-only command: /botstatus with Online, Idle, Do Not Disturb, and Invisible choices. The selection is saved in data/bot_status.json and respected by activity rotation.
- Ordinary text replies sent through the prefix command context are branded embeds by default. Existing custom embeds, files, and Discord component responses keep their existing formats.
