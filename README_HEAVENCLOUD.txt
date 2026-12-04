DORAEMON - TORCHLITE HOSTING SETUP (AUDITED BUILD)

HOST SETTINGS
- Runtime: Python 3.12
- RAM: 512 MB (tight; avoid multiple bot processes)
- CPU: 0.3 core
- Startup command: sh start.sh
- Requirements: requirements.txt at ZIP root
- Main program: bot/bot.py
- SQLite database: bot/doraemon.db (relative DATABASE_PATH is resolved beside bot/config.py)

INSTALL
1. Stop the server and back up the complete bot/ directory, especially bot/doraemon.db.
2. Extract this ZIP into /home/container, preserving the existing bot/ folder structure.
3. Set DISCORD_TOKEN in bot/.env or in Torchlite's environment variables. Never leave the placeholder.
4. Set startup command to: sh start.sh
5. Enable the Discord Developer Portal privileged intents required by this bot: Server Members Intent and Message Content Intent.
6. Start once and inspect the full console log. If pip installation is supported in a separate build/install field, use:
   python3 -m pip install --no-cache-dir -r requirements.txt
   Then startup can be: python3 -u bot/bot.py

DATABASE SAFETY
- Keep bot/doraemon.db when updating; do not delete it.
- Back it up before every update.
- This build resolves relative DATABASE_PATH values against bot/config.py, so launch directory changes do not silently create a second database.

WHAT WAS CHECKED
- ZIP archive integrity.
- Python syntax compilation for all .py files.
- Required extension module paths referenced by config.py.
- Runtime third-party import coverage in requirements.txt (including pytz and setuptools/pkg_resources).

LIMITATIONS
- Static checks do not prove a live Discord login, permissions, slash-command registration, or every interaction works.
- 512 MB RAM / 0.3 CPU is a tight resource limit; actual capacity depends on enabled cogs, guild size, and traffic.
